"""Measure first visible content and completion throughput with raw samples."""

import argparse
import json
import math
import platform
import random
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen


def stream(lines):
    """Strict single-line SSE subset. Tokens come from usage, never chunk counts."""
    count = None
    for line in lines:
        line = line.decode().strip()
        if not line or line.startswith(":"):
            continue
        if not line.startswith("data:"):
            raise ValueError("Expected data event")
        payload = line[5:].strip()
        if payload == "[DONE]":
            if type(count) is not int or count < 1:
                raise ValueError("Missing positive completion token usage")
            yield count
            return
        data = json.loads(payload)
        if "error" in data:
            raise ValueError("Server reported error")
        if data.get("usage"):
            count = data["usage"]["completion_tokens"]
        for choice in data["choices"]:
            if text := choice["delta"].get("content"):
                yield text
    raise ValueError("Truncated stream")


def remote(port, model, prompt, limit):
    payload = {
        "model": model,
        "max_tokens": limit,
        "temperature": 0,
        "stream": True,
        "stream_options": {"include_usage": True},
        "messages": [{"role": "user", "content": prompt}],
    }
    req = Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=90) as response:
        yield from stream(response)


class Bigram:
    """Tiny character predictor for offline harness checks."""

    def __init__(self, corpus):
        self.table = {}
        for x, y in zip(corpus, corpus[1:]):
            self.table.setdefault(x, []).append(y)

    def generate(self, prompt, limit):
        rng = random.Random(42)
        char = prompt[-1]
        for _ in range(limit):
            char = rng.choice(self.table.get(char, [" "]))
            yield char
        yield limit


def measure(source, clock=time.perf_counter):
    start = clock()
    first = count = None
    for item in source():
        if isinstance(item, int):
            count = item
        elif item and first is None:
            first = clock()
    end = clock()
    if first is None or not count:
        raise ValueError("No visible output or usage")
    return {
        "first_ms": (first - start) * 1000,
        "total_ms": (end - start) * 1000,
        "tokens": count,
    }


def summarize(rows, elapsed):
    result = {
        "tokens_per_second": sum(r["tokens"] for r in rows) / elapsed,
        "wall_seconds": elapsed,
        "samples": rows,
    }
    for key in ("first_ms", "total_ms"):
        values = sorted(row[key] for row in rows)
        for p in (50, 95):
            result[f"p{p}_{key}"] = values[math.ceil(len(rows) * p / 100) - 1]
    return result


def run(source, parallel, requests, max_in_flight=None):
    """Closed-loop clients. A FIFO executor caps service concurrency without hiding wait."""
    if not 1 <= parallel <= requests or (max_in_flight is not None and max_in_flight < 1):
        raise ValueError("Invalid concurrency")
    cap = min(parallel, max_in_flight or parallel)

    def dispatch(entered):
        wait_ms = (time.perf_counter() - entered) * 1000
        result = measure(source)
        result["wait_ms"] = wait_ms
        for field in ("first_ms", "total_ms"):
            result[field] += wait_ms
        return result

    with ThreadPoolExecutor(cap) as service, ThreadPoolExecutor(parallel) as clients:
        def send(_):
            return service.submit(dispatch, time.perf_counter()).result()

        list(clients.map(send, range(parallel)))
        start = time.perf_counter()
        rows = list(clients.map(send, range(requests)))
        return summarize(rows, time.perf_counter() - start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--model", help="Local chat model ID.")
    mode.add_argument("--self-test", action="store_true", help="Explicit offline character test")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--requests", type=int, default=30)
    parser.add_argument("--parallel", type=int, nargs="+", default=[1, 4])
    parser.add_argument("--limit", type=int, default=128)
    parser.add_argument("--prompt", default="Describe a walk along the river.")
    parser.add_argument("--max-in-flight",type=int, help="Limit active requests. Timings include queue wait.")
    args = parser.parse_args()
    if args.max_in_flight is not None and args.max_in_flight < 1:
        parser.error("Provide a positive cap")
    if min(args.requests, args.limit, *args.parallel) < 1 or not args.prompt:
        parser.error("Need positive counts and nonempty prompt")
    if len(set(args.parallel)) != len(args.parallel) or max(args.parallel) > args.requests:
        parser.error("Use distinct concurrency levels no higher than the request count")
    demo = Bigram("A river runs through the city. The rain falls on the water. ")

    def generate():
        if args.model:
            return remote(args.port, args.model, args.prompt, args.limit)
        return demo.generate(args.prompt, args.limit)

    print(
        json.dumps(
            {
                "backend": "chat-sse" if args.model else "character-bigram-demo",
                "unit": "reported completion tokens" if args.model else "characters",
                "python": platform.python_version(),
                "system": platform.system(),
                "machine": platform.machine(),
                "config": vars(args),
                "runs": {p: run(generate, p, args.requests, args.max_in_flight) for p in args.parallel},
            },
            indent=2,
        )
    )
