"""Aggregate repeated API-compatible reports under a fixed latency budget."""
import argparse
from pathlib import Path
import statistics
import json

from server import Report, checked


def aggregate(raw, budget, first_budget=None):
    if len(raw) < 2 or budget <= 0 or (first_budget is not None and first_budget <= 0):
        raise ValueError("Provide repeated trials and a positive budget")
    reports = [Report.model_validate(data) for data in raw]
    def settings(report):
        return (report.unit, report.backend, report.config.model, report.config.prompt,
                report.config.requests, report.config.limit, report.config.max_in_flight, sorted(report.config.parallel))
    if any(settings(r) != settings(reports[0]) for r in reports):
        raise ValueError("Mixed workloads")
    runs = [checked(report)["runs"] for report in reports]
    groups = {}
    for level in sorted(runs[0], key=int):
        rates = [run[level]["tokens_per_second"] for run in runs]
        worst = max(run[level]["p95_total_ms"] for run in runs)
        first = max(run[level]["p95_first_ms"] for run in runs)
        groups[level] = dict(worst_first_ms=first,median_rate=statistics.median(rates),
                             range_rate=[min(rates), max(rates)], worst_trial_p95_ms=worst)
    eligible = [k for k,v in groups.items() if v["worst_trial_p95_ms"]<=budget and
                (first_budget is None or v["worst_first_ms"]<=first_budget)]
    best = max(eligible,key=lambda k:groups[k]["median_rate"],default=None)
    return dict(trials=len(raw),unit=reports[0].unit, budget_ms=budget,first_budget_ms=first_budget,levels=groups, choice=best)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--budget",type=int,required=True)
    args.add_argument("--first-budget", type=int)
    args.add_argument("paths",type=Path,nargs="+")
    opts = args.parse_args()
    print(json.dumps(aggregate([json.loads(p.read_text()) for p in opts.paths],opts.budget,opts.first_budget),indent=2))
