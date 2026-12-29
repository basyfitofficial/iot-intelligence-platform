import asyncio
import json

from iot_platform.contracts import DATA
from iot_platform.evaluation.__main__ import evaluate, metrics


def test_evaluation():
    report, ledger = asyncio.run(evaluate())
    assert report == json.loads((DATA / "evaluation.json").read_text())
    assert report["pending"] == sum(x["outcome"] is None for x in ledger) > 0
    assert report["forecast"]["cases"] == report["persistence"]["cases"]
    assert report["retrieval"]["unsupported_answer_rate"] == 0
    assert metrics([])["precision"] == "insufficient data"
