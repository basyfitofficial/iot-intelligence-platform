"""Offline, label-isolated comparison. See docs/experiment-v2.md for frozen settings."""

import argparse
import asyncio
import json
from pathlib import Path

from ..contracts import DATA, DATASET, MIN, POLICY, START
from ..service import fleet
from ..storage import digest, snapshot
from .labels import abnormal

PERIODS = {"development": (24, 117), "holdout": (144, 213), "reference": (240, 360)}
OUTPUT = DATA / "comparison-v2.json"


def percent(a, b):
    return round(100 * a / b, 2) if b else None


def matrix(pairs):
    tp = fp = fn = tn = 0
    for predicted, actual in pairs:
        if predicted:
            if actual:
                tp += 1
            else:
                fp += 1
        elif actual:
            fn += 1
        else:
            tn += 1
    n = tp + fp + fn + tn
    return dict(
        n=n,
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        positives=tp + fn,
        precision=percent(tp, tp + fp),
        recall=percent(tp, tp + fn),
        alerts_per_100=percent(tp + fp, n),
    )


def project(run):
    """Produce only predictions and available inputs, before any labels are read."""
    d = run.request.device
    at = run.request.cutoff
    temps = {r.observed: r.temp for r in run.records if r.device == d and r.status == "running"}
    f = run.forecast
    previous = temps.get(at - 60 * MIN)
    slope = None
    if f and previous is not None:
        # Compare in sensor hundredths to keep threshold boundaries exact.
        slope = 3 * (round(f.baseline_c * 100) - round(previous * 100)) >= 300
    return dict(
        device=d,
        cutoff=at.isoformat(),
        priority=run.decision.priority,
        temperature=temps.get(at),
        prior_1h=previous,
        prior_3h=temps.get(at - 180 * MIN),
        target_at=(at + 180 * MIN).isoformat(),
        original=f.rise if f else None,
        slope=slope,
    )


async def generate():
    rows = []
    for split, (start, end) in PERIODS.items():
        for hour in range(start, end + 1, 3):
            at = START + hour * 60 * MIN
            predictions = [project(run) for run in await fleet(at, explain=False)]
            target = at + 180 * MIN
            outcomes = (
                {
                    r.device: r.temp
                    for r in snapshot(target)
                    if r.observed == target and r.status == "running"
                }
                if target <= START + 360 * 60 * MIN
                else {}
            )
            for p in predictions:
                observed = outcomes.get(p["device"])
                rise = (
                    observed - p["temperature"] >= 3
                    if observed is not None and p["original"] is not None
                    else None
                )
                rows.append(
                    dict(
                        split=split,
                        **p,
                        label=abnormal(p["device"], at),
                        target_c=observed,
                        rise=rise,
                    )
                )
    return {
        "version": "comparison-v2",
        "dataset": DATASET,
        "policy": POLICY,
        "seed": 631,
        "rows": rows,
    }


def examples(rows):
    errors = {}
    for row in rows:
        if row["original"] == row["rise"]:
            continue
        kind = "false_alarm" if row["original"] else "miss"
        if kind not in errors:
            errors[kind] = row
    return errors


def summarize(ledger):
    rows = ledger["rows"]
    report = {k: v for k, v in ledger.items() if k != "rows"}
    report["ledger_sha256"] = digest(ledger)
    for split in PERIODS:
        sample = [r for r in rows if r["split"] == split]
        scored = [r for r in sample if r["priority"] is not None]
        issued = [r for r in sample if r["original"] is not None]
        settled = [r for r in issued if r["rise"] is not None]
        n = len(sample)

        def detection(threshold, scored=scored):
            return matrix((r["priority"] >= threshold, r["label"]) for r in scored)

        summary = dict(
            first=sample[0]["cutoff"],
            last=sample[-1]["cutoff"],
            requests=n,
            withheld=n - len(scored),
            unissued=n - len(issued),
            pending=len(issued) - len(settled),
            issued_coverage=percent(len(issued), n),
            review_coverage=percent(len(scored), n),
            detection=detection(50),
            forecast=matrix((r["original"], r["rise"]) for r in settled),
            persistence=matrix((False, r["rise"]) for r in settled),
        )
        if split == "development":
            summary["thresholds"] = [dict(threshold=t, **detection(t)) for t in range(20, 81, 10)]
        if split == "holdout":
            common = [r for r in settled if r["slope"] is not None]
            summary["common_coverage"] = percent(len(common), n)
            summary["extra_exclusions"] = len(settled) - len(common)
            summary["paired"] = {
                name: matrix((r.get(name, False), r["rise"]) for r in common)
                for name in ("persistence", "original", "slope")
            }
        if split == "reference":
            summary["errors"] = examples(settled)
        report[split] = summary
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.ledger and args.ledger.exists():
        parser.error("Choose an unused ledger path")
    ledger = asyncio.run(generate())
    if args.ledger:
        with args.ledger.open("x") as out:
            json.dump(ledger, out, indent=2)
    report = summarize(ledger)
    if args.check:
        if json.loads(OUTPUT.read_text()) != report:
            raise SystemExit("Comparison differs from the published fixture.")
    else:
        OUTPUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
