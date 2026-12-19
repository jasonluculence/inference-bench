import json, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from fastapi.testclient import TestClient
from server import app
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def sample():
    return json.loads(Path("example.json").read_text())
from bench import measure, remote


class Api(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def compare(self, b):
        return self.client.post(
            "/api/compare", json=dict(baseline=sample(), candidate=b)
        )

    def test_recompute(self):
        b = sample()
        b["runs"]["1"]["p95_total_ms"] = 9999
        r = self.compare(b).json()
        self.assertEqual(r["baseline"], r["candidate"])

    def test_mismatch(self):
        for k, v in [("prompt", "another"), ("limit", 99)]:
            b = sample()
            b["config"][k] = v
            self.assertEqual(self.compare(b).status_code, 409)

    def test_invalid(self):
        b = sample()
        b["runs"]["1"]["samples"][0]["first_ms"] = 500000
        self.assertEqual(self.compare(b).status_code, 422)

    def test_truncated(self):
        b = sample()
        b["runs"]["1"]["samples"].pop()
        self.assertEqual(self.compare(b).status_code, 400)

    def test_local_stream(self):
        class Stub(BaseHTTPRequestHandler):
            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if not req["stream_options"]["include_usage"]:
                    return self.send_error(400)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    b'data: {"choices":[{"delta":{"content":"test"}}]}\n\ndata: {"choices":[],"usage":{"completion_tokens":4}}\n\ndata: [DONE]\n\n'
                )

        with HTTPServer(("127.0.0.1", 0), Stub) as server:
            t = Thread(target=server.handle_request, daemon=True)
            t.start()
            result = measure(lambda: remote(server.server_port, "test", "demo", 8))
            self.assertEqual(result["tokens"], 4)
            t.join(timeout=2)


class Capture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, BENCH_PORT="", APP_DB=tmp.name+"/runs.db"))
        self.client = TestClient(app)
        self.config = dict(model="test",limit=10,prompt="abc",requests=2,parallel=[1,2])

    def test_offline(self):
        self.assertEqual(self.client.get("/api/history").json()["items"],[])
        self.assertEqual(self.client.get("/api/sample").status_code,404)
        self.assertEqual(self.client.post("/api/measure",json=self.config).status_code,409)

    def test_limits(self):
        for changes in [dict(port=80),dict(parallel=[3]),dict(parallel=[1,1]),dict(requests=101)]:
            self.assertEqual(self.client.post("/api/measure",json={**self.config,**changes}).status_code,422)

    def test_no_partial_capture(self):
        with patch.dict(os.environ, BENCH_PORT="1234"), patch("server.request_once",side_effect=ValueError("bad")):
            self.assertEqual(self.client.post("/api/measure",json=self.config).status_code,502)
        self.assertEqual(self.client.get("/api/history").json()["items"],[])
