import unittest
from bench import Bigram, measure, run, stream, summarize


class Metrics(unittest.TestCase):
    lines = [
        b'data: {"choices":[{"delta":{"role":"assistant"}}]}',
        b'data: {"choices":[{"delta":{"content":"Hello there"}}]}',
        b'data: {"choices":[],"usage":{"completion_tokens":3}}',
        b"data: [DONE]",
    ]

    def test_chunk_count(self):
        self.assertEqual(list(stream(self.lines)), ["Hello there", 3])

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            list(stream(self.lines[:-1]))

    def test_missing_usage(self):
        with self.assertRaises(ValueError):
            list(stream(self.lines[:2] + self.lines[-1:]))

    def test_timing(self):
        clock = iter([0, 0.125, 0.5])
        row = measure(lambda: stream(self.lines), lambda: next(clock))
        self.assertEqual(row, dict(first_ms=125, total_ms=500, tokens=3))

    def test_nearest_rank(self):
        rows = [dict(first_ms=i, total_ms=i + 1, tokens=2) for i in range(1, 21)]
        result = summarize(rows, 2)
        self.assertEqual(result["p95_first_ms"], 19)
        self.assertEqual(result["tokens_per_second"], 20)

    def test_parallel(self):
        model = Bigram("abcabc")
        rows = run(lambda: model.generate("a", 15), 2, 8)["samples"]
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(r["tokens"] == 15 for r in rows))
