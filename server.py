"""Compare measurements offline. Uploaded files never select a server URL."""

import json
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator
from fastapi import HTTPException
from base import ROOT, app
from bench import summarize


class Sample(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, strict=True)
    first_ms: float = Field(ge=0, le=86400000)
    total_ms: float = Field(ge=0, le=86400000)
    tokens: int = Field(gt=0, le=10000000)

    @model_validator(mode="after")
    def order(self):
        if self.first_ms > self.total_ms:
            raise ValueError("First content after completion")
        return self


class Group(BaseModel):
    wall_seconds: float = Field(gt=0.000000001, le=86400)
    samples: list[Sample] = Field(min_length=1, max_length=10000)


class Config(BaseModel):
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
        requests=cfg.requests,
        runs=result,
    )


class Comparison(BaseModel):
    baseline: Report
    candidate: Report | None = None


@app.get("/api/sample")
def sample():
    return json.loads((ROOT / "example.json").read_text())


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
