import json
from pathlib import Path
from unittest import TestCase
from trials import aggregate


class Trials(TestCase):
    def setUp(self):
        self.data=[json.loads(p.read_text()) for p in sorted(Path("results").glob("trial-*.json"))]

    def test_recompute(self):
        self.data[0]["runs"]["1"]["tokens_per_second"]=9999
        self.assertEqual(aggregate(self.data,1500)["choice"],"2")
        self.assertEqual(aggregate(self.data,950)["choice"],"1")
        self.assertIsNone(aggregate(self.data,500)["choice"])

    def test_different_model(self):
        self.data[1]["config"]["model"]="another"
        with self.assertRaises(ValueError):
            aggregate(self.data,1500)
