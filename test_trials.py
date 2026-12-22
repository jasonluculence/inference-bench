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

    def test_first_content_is_independent(self):
        self.assertIsNone(aggregate(self.data,3000,100)["choice"])
        self.assertEqual(aggregate(self.data,3000,180)["choice"],"1")

    def test_caps_are_distinct(self):
        trials=json.loads(Path("results/reliability.json").read_text())
        with self.assertRaises(ValueError):
            aggregate(trials,3000)
        self.assertIsNone(aggregate([t for t in trials if t["config"]["max_in_flight"]],3000,500)["choice"])
