import asyncio
import json
from datetime import datetime

import pytest

from iot_platform.evaluation.comparison import OUTPUT, PERIODS, generate, matrix, summarize
from iot_platform.impact import AlertCosts, Assumptions, money


def test_offline_reproduction():
    ledger = asyncio.run(generate())
    report = summarize(ledger)
    assert report == json.loads(OUTPUT.read_text())
    ref = report["reference"]
    for key, expected in [
        ("detection", (982, 12, 0, 25, 945)),
        ("forecast", (953, 6, 12, 12, 923)),
    ]:
        assert tuple(ref[key][k] for k in ["n", "tp", "fp", "fn", "tn"]) == expected
    assert ref["unissued"] == 5 and ref["pending"] == 26 and ref["withheld"] == 2
    windows = list(PERIODS.values())
    for (_, end), (start, _) in zip(windows, windows[1:], strict=False):
        assert start - 8 > end + 3
    for row in ledger["rows"]:
        assert (
            datetime.fromisoformat(row["target_at"]) - datetime.fromisoformat(row["cutoff"])
        ).total_seconds() == 10800
        if row["slope"] is not None:
            assert row["prior_1h"] is not None and row["original"] is not None
    paired = report["holdout"]["paired"]
    assert {m["n"] for m in paired.values()} == {566}
    assert {m["positives"] for m in paired.values()} == {7}
    assert paired["persistence"]["precision"] is None
    assert matrix([])["recall"] is None
    costs = AlertCosts()
    assert costs.cost(paired["slope"]) == 2700 and costs.cost(paired["original"]) == 3600


def test_monthly_break_even():
    m = Assumptions().monthly()
    assert (m.exposure, m.avoided, m.remaining, m.total_cost, m.with_intervention, m.net) == (
        16000,
        4000,
        12000,
        1500,
        13500,
        2500,
    )
    assert m.roi_label == "166.67%" and m.break_even == 9.375
    zero = Assumptions(avoidable=0).monthly()
    assert money(zero.net) == "−$1,500.00" and zero.roi == -100
    assert Assumptions(intervention=0, platform=0).monthly().roi_label == "undefined"
    assert Assumptions(hours=0).monthly().break_even_label == "undefined"
    assert "unreachable" in Assumptions(hourly=100).monthly().break_even_label
    for field in Assumptions.model_fields:
        with pytest.raises(ValueError):
            Assumptions(**{field: -1})
    for value in (1.1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            Assumptions(avoidable=value)
    with pytest.raises(ValueError):
        AlertCosts(miss=-1)
