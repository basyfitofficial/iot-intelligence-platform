"""Offline replay. No outcomes are fed to the assessment service."""

import asyncio
import json
from collections import Counter

from ..contracts import DATA, DATASET, END, MIN, START, Request
from ..inference import select
from ..retrieval import Query, search
from ..service import assess, fleet, question_body
from ..storage import snapshot
from .labels import CASES, abnormal


def ratio(n, d):
    return round(n / d, 4) if d else "insufficient data"


def metrics(cases):
    tp = sum(p and actual for p, actual in cases)
    positives = sum(p for p, _ in cases)
    actuals = sum(a for _, a in cases)
    return dict(
        cases=len(cases),
        positives=actuals,
        true_positives=tp,
        false_alarms=positives - tp,
        precision=ratio(tp, positives),
        recall=ratio(tp, actuals),
    )


def retrieval():
    run = assess(Request())
    modes = Counter()
    relevant = found = valid = answers = unsupported = errors = abstentions = 0
    for q, expected in CASES:
        # Frozen v1 passage-selection benchmark, independent of the interactive router.
        hits = search(Query(question=q))
        exp = select(question_body(run, q, hits))
        modes[exp.mode] += 1
        ids = {h.id for h in hits}
        relevant += len(expected)
        found += len(ids & expected)
        unsupported += not expected
        if exp.selection:
            answers += 1
            c = exp.selection
            valid += (
                c.passage in ids
                and c.supporting in {r.event_id for r in run.records}
                and (not c.opposing or c.opposing in {e.id for e in run.services})
            )
            errors += not expected
        else:
            abstentions += not expected
    return dict(
        questions=len(CASES),
        modes=dict(modes),
        passage_recall_at_3=ratio(found, relevant),
        verified_citation_rate=ratio(valid, answers),
        unsupported_answer_rate=ratio(errors, unsupported),
        unsupported=unsupported,
        correct_abstentions=abstentions,
        answered=answers,
    )


async def evaluate():
    first = START + 10 * 1440 * MIN
    detection = []
    predictions = []
    ledger = []
    n = withheld = pending = unissued = 0
    for i in range(41):
        cutoff = first + 180 * i * MIN
        runs = await fleet(cutoff, explain=False)
        target = cutoff + 180 * MIN
        # Settlement uses only an exact target event available at the target cutoff.
        settled = (
            {
                r.device: r.temp
                for r in snapshot(target)
                if r.observed == target and r.status == "running"
            }
            if target <= END
            else {}
        )
        for run in runs:
            n += 1
            d = run.request.device
            if run.decision.priority is None:
                withheld += 1
            else:
                detection.append((run.decision.status == "Review", abnormal(d, cutoff)))
            f = run.forecast
            if not f:
                unissued += 1
                continue
            outcome = None
            if settled.get(d) is None:
                pending += 1
            else:
                outcome = settled[d] - f.baseline_c >= 3
                predictions.append((f.rise, outcome))
            ledger.append(
                dict(device=d, issued=cutoff.isoformat(), forecast=f.model_dump(), outcome=outcome)
            )
    report = dict(
        dataset=DATASET,
        first=first.isoformat(),
        last=END.isoformat(),
        stride_hours=3,
        requests=n,
        withheld=withheld,
        issued_coverage=ratio(n - withheld, n),
        detection=metrics(detection),
        forecast=metrics(predictions),
        persistence=metrics([(False, a) for _, a in predictions]),
        pending=pending,
        forecast_unissued=unissued,
        forecast_coverage=ratio(n - unissued, n),
        retrieval=await asyncio.to_thread(retrieval),
    )
    return report, ledger


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path)
    args = parser.parse_args()
    report, ledger = asyncio.run(evaluate())
    if args.ledger:
        with args.ledger.open("x") as out:
            json.dump(ledger, out, indent=2)
    text = json.dumps(report, indent=2)
    print(text)
    (DATA / "evaluation.json").write_text(text + "\n")
