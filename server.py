"""Compare recorded measurements or run an explicitly configured local endpoint."""

import asyncio
import json
import os
import sqlite3
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import httpx
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator
from fastapi import HTTPException
from base import app
from bench import summarize


class Sample(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, strict=True)
    wait_ms: float | None = Field(default=None, ge=0)
    first_ms: float = Field(ge=0, le=86400000)
    total_ms: float = Field(ge=0, le=86400000)
    tokens: int = Field(gt=0, le=10000000)

    @model_validator(mode="after")
    def order(self):
        if self.wait_ms is not None and self.wait_ms > self.first_ms:
            raise ValueError("Queue wait exceeds first content latency")
        if self.first_ms > self.total_ms:
            raise ValueError("First content after completion")
        return self


class Group(BaseModel):
    wall_seconds: float = Field(gt=0.000000001, le=86400)
    samples: list[Sample] = Field(min_length=1, max_length=10000)


class Config(BaseModel):
    max_in_flight: int | None = Field(default=None,ge=1,strict=True)
    prompt: str
    limit: int = Field(gt=0)
    model: str | None = None
    requests: int = Field(gt=0)
    parallel: list[int]


class Report(BaseModel):
    backend: Literal["character-bigram-demo", "chat-sse"]
    unit: Literal["characters", "reported completion tokens"]
    config: Config
    runs: dict[str, Group] = Field(min_length=1, max_length=64)


def checked(report):
    cfg = report.config
    demo = report.backend == "character-bigram-demo"
    if cfg.max_in_flight and any(s.wait_ms is None for group in report.runs.values() for s in group.samples):
        raise ValueError("Limited runs must include queue wait")
    if demo != (report.unit == "characters") or demo == bool(cfg.model):
        raise ValueError("Inconsistent backend, model and units")
    if (
        len(cfg.parallel) != len(report.runs)
        or any(x <= 0 for x in cfg.parallel)
        or set(map(str, cfg.parallel)) != report.runs.keys()
    ):
        raise ValueError("Concurrency levels do not match configuration")
    result = {}
    for key, group in report.runs.items():
        if len(group.samples) != cfg.requests:
            raise ValueError("Wrong request count")
        if max(s.total_ms for s in group.samples) > group.wall_seconds * 1000 + 0.001:
            raise ValueError("A request exceeds the entire wall time")
        result[key] = summarize(
            [s.model_dump() for s in group.samples], group.wall_seconds
        )
    return dict(
        backend=report.backend,
        unit=report.unit,
        model=cfg.model,
        max_in_flight=cfg.max_in_flight,
        requests=cfg.requests,
        runs=result,
    )


class Comparison(BaseModel):
    baseline: Report
    candidate: Report | None = None


@app.post("/api/compare")
def compare(data: Comparison):
    a, b = data.baseline, data.candidate
    result = {"baseline": checked(a)}
    if b:
        for key in ("prompt", "limit", "requests"):
            if getattr(a.config, key) != getattr(b.config, key):
                raise HTTPException(
                    409, "Different " + key + ". Repeat with matched settings."
                )
        if (a.backend, a.unit, a.runs.keys()) != (b.backend, b.unit, b.runs.keys()):
            raise HTTPException(409, "Match backends, units and concurrency levels.")
        result["candidate"] = checked(b)
    return result


class Workload(BaseModel):
    max_in_flight: int | None = Field(default=None,ge=1,le=8)
    model_config = ConfigDict(extra="forbid", strict=True)
    model: str = Field(min_length=1, max_length=160, pattern=r"\S")
    prompt: str = Field(min_length=1, max_length=8000, pattern=r"\S")
    limit: int = Field(ge=1, le=1024)
    requests: int = Field(ge=1, le=100)
    parallel: list[int] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def valid_levels(self):
        if len(set(self.parallel)) != len(self.parallel) or not all(
            1 <= level <= min(8, self.requests) for level in self.parallel
        ):
            raise ValueError("Choose distinct levels between one and the request count (maximum eight)")
        return self


def port():
    raw = os.getenv("BENCH_PORT", "")
    if raw.isascii() and raw.isdigit() and len(raw) <= 5 and 0 < int(raw) < 65536:
        return int(raw)
    return None


def database():
    path = Path(os.getenv("APP_DB", "local/bench.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS captures (id TEXT PRIMARY KEY, created TEXT, model TEXT, body TEXT)")
    return db


@app.get("/api/history")
def history():
    with closing(database()) as db:
        rows = db.execute("SELECT id,created,model FROM captures ORDER BY created DESC LIMIT 100")
        return {"port":port(), "items":[dict(id=k, created=c, model=m) for k,c,m in rows]}


@app.get("/api/history/{key}")
def restore(key:str):
    with closing(database()) as db:
        row = db.execute("SELECT body FROM captures WHERE id=?", (key,)).fetchone()
        if row is None:
            raise HTTPException(404,"Unknown measurement")
        return json.loads(row[0])


async def request_once(client, body):
    start = time.perf_counter()
    first = count = None
    size = 0
    async with asyncio.timeout(60):
        async with client.stream("POST", "/v1/chat/completions", json=body) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                size += len(line)
                if size > 2_000_000:
                    raise ValueError("Response too large")
                if not line.strip() or line.startswith(":"):
                    continue
                if not line.startswith("data:"):
                    raise ValueError("Expected a data event")
                data = line[5:].strip()
                if data == "[DONE]":
                    if first is None or type(count) is not int or not 0 < count <= 10_000_000:
                        raise ValueError("Missing content or token usage")
                    return dict(first_ms=(first-start)*1000,
                                total_ms=(time.perf_counter()-start)*1000,tokens=count)
                chunk = json.loads(data)
                if "error" in chunk:
                    raise ValueError("Model error")
                if chunk.get("usage"):
                    count = chunk["usage"]["completion_tokens"]
                for choice in chunk["choices"]:
                    text = choice["delta"].get("content")
                    if isinstance(text,str) and text and first is None:
                        first = time.perf_counter()
    raise ValueError("Truncated stream")


async def measure_group(client, payload, parallel, requests, max_in_flight=None):
    service = asyncio.Semaphore(min(parallel, max_in_flight or parallel))
    slots = asyncio.Semaphore(parallel)

    async def one():
        async with slots:
            entered = time.perf_counter()
            async with service:
                wait = (time.perf_counter() - entered)*1000
                row = await request_once(client,payload)
                return dict(row, wait_ms=wait, first_ms=row["first_ms"]+wait,
                            total_ms=row["total_ms"]+wait)

    async def batch(count):
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(one()) for _ in range(count)]
        return [t.result() for t in tasks]

    await batch(parallel)
    start = time.perf_counter()
    rows = await batch(requests)
    return summarize(rows,time.perf_counter()-start)


running = asyncio.Lock()


@app.post("/api/measure")
async def measure_service(config:Workload):
    target = port()
    if target is None:
        raise HTTPException(409,"Set BENCH_PORT on the server to enable measurements.")
    if running.locked():
        raise HTTPException(409,"Another benchmark is running.")
    body = dict(model=config.model, max_tokens=config.limit, temperature=0,
                stream=True, stream_options={"include_usage":True},
                messages=[{"role":"user","content":config.prompt}])
    runs = {}
    async with running:
        try:
            async with asyncio.timeout(180), httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{target}", timeout=60,
                follow_redirects=False, trust_env=False
            ) as client:
                for level in config.parallel:
                    runs[str(level)] = await measure_group(client,body,level,config.requests,config.max_in_flight)
        except TimeoutError as exc:
            raise HTTPException(504,"Three-minute limit reached. No report saved.") from exc
        except ExceptionGroup as exc:
            raise HTTPException(502,"Stream failed. Check the server, model ID, completion usage and [DONE] event. No report saved.") from exc
    report = dict(backend="chat-sse",unit="reported completion tokens",
                  config=config.model_dump(),runs=runs,port=target,
                  created=datetime.now(timezone.utc).isoformat(),id=uuid.uuid4().hex)
    checked(Report.model_validate(report))
    with closing(database()) as db, db:
        db.execute("INSERT INTO captures VALUES (?,?,?,?)",
                   (report["id"],report["created"],config.model,json.dumps(report)))
    return report
