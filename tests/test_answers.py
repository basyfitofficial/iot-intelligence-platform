import asyncio
import json

import pytest

from iot_platform.asgi import request
from iot_platform.contracts import DEVICES, FEATURED, MIN, START, Request
from iot_platform.evaluation.answers import OUTPUT, evaluate
from iot_platform.impact import Assumptions
from iot_platform.knowledge import Ask, respond
from iot_platform.service import assess
from iot_platform.tools import Window, get_device_window


def ask(question, device="P-017", cutoff=FEATURED, scenario="normal", **options):
    scope = dict(device=device, cutoff=cutoff, scenario=scenario)
    return respond(
        assess(Request(**scope), explain=False), Ask(**scope, question=question, **options)
    )


def test_answer_fixtures():
    report = evaluate()
    assert not report["failures"]
    assert report == json.loads(OUTPUT.read_text())


@pytest.mark.parametrize(
    ("question", "channel", "unit"),
    [
        ("How warm is THIS pump?!", "temp", "°C"),
        ("What's the latest motor power?", "kw", "kW"),
        ("Check load.", "load", "%"),
        ("Last VIBRATION?", "vibration", "mm/s"),
    ],
)
def test_arbitrary_fleet_readings(question, channel, unit):
    for idx, device in enumerate(DEVICES):
        cutoff = FEATURED - (idx + 1) * 15 * MIN
        result = ask(question, device, cutoff)
        window = get_device_window(Window(device=device, cutoff=cutoff))
        row = next(r for r in reversed(window.rows) if getattr(r, channel) is not None)
        assert result.readings[0] == row and result.citations[0] == row.event_id
        assert f"{getattr(row, channel):.2f} {unit}" in result.explanation.text
        assert all(r.received <= cutoff and r.device == device for r in result.readings)


def test_receipt_time_and_revision():
    def value(minute, question="Show temperature at 09:58 UTC"):
        return ask(question, "P-001", START + minute * MIN)

    assert not value(600).readings
    assert value(603).readings[0].temp == 61.5
    assert value(617).readings[0].temp == 62
    assert not value(617, "Temperature as of 09:58 UTC").readings
    assert not ask("What was the temperature at 11:30 UTC?", scenario="stale").readings
    for q in [
        "temperature at 25:03",
        "load at noon",
        "vibration at 07:00 PDT",
        "temperature 10:00 and 11:00",
        "compare temperature and power",
        "temperature at 2026-01-14 10:00 UTC",
        "bearing temp on 2026-01-16 at 11:00",
    ]:
        assert not ask(q).readings
    assert not ask("compare to peers at 11:30 UTC").readings


def test_guides_history_and_scope():
    mixed = ask("Show the latest bearing temperature and explain the heat drift guide.")
    assert mixed.readings and any(p.id == "GUIDE.r2#drift" for p in mixed.passages)
    for lexical in [True, False]:
        history = ask("Show maintenance history", lexical=lexical)
        assert history.events[0].id == "LOG-417" and history.passages[0].applies == "P-017"
        assert not ask("maintenance guide", "P-004", lexical=lexical).passages
    early = ask("bearing heat guide", cutoff=START + 1440 * MIN)
    assert all(p.effective <= early.request.cutoff for p in early.passages)
    assert not any("GUIDE.r2" in p.id for p in early.passages)
    assert not ask("Which pump needs review first?", site="Cedar Basin").link_device
    assert ask("Which pump at Cedar Basin needs review first?").route.intent == "clarify"
    assert ask("Which pump needs review first?", site="Alder Quay").link_device == "P-017"
    for q in [
        "P001 and P002 load",
        "pump 17 heat and power",
        "why is P-999 flagged?",
        "what is p-ABC's vibration?",
    ]:
        assert not ask(q).citations
    with pytest.raises(ValueError):
        respond(assess(Request()), Ask(device="P-004", question="temperature"))


def test_followup_boundaries():
    assert ask("And the median?", previous_metric="temp").route.aggregation == "median"
    assert not ask("And the median?").readings
    assert ask("Vibration compared to peers?").source == "No evidence"
    assert not ask("How does this compare to peers?", scenario="no_peers").readings
    assert ask("How much could downtime cost?").source == "No evidence"
    cost = ask("What is the ROI?", assumptions=Assumptions(avoidable=0))
    assert "−$1,500.00" in cost.explanation.text and "no realized savings" in cost.explanation.text
    assert not ask("What's the temperature?", scenario="outage").readings


def test_exact_identity_and_api():
    original = ask("Why was P-017 flagged?")
    assert original.explanation.mode == "Recorded LLM output"
    for reply in [
        ask("Why is P-017 flagged?"),
        ask("Why was P-017 flagged?", cutoff=FEATURED - 15 * MIN),
        ask("Why was P-017 flagged?", scenario="no_peers"),
        ask("Why was P-004 flagged?", "P-004"),
    ]:
        assert reply.explanation.mode == "Deterministic fallback"
    path = "/v1/knowledge/query"
    for d in ["P-004", "P-023", "P-017"]:
        for q in (
            "What is the bearing temperature?",
            "Explain the decision",
            "How much did vibration change?",
        ):
            a = ask(q, d)
            b = asyncio.run(request("POST", path, {"question": q, "device": d})).json()
            assert b["citations"] == list(a.citations)
            assert b["explanation"] == a.explanation.model_dump(mode="json")
    assert (
        asyncio.run(
            request("POST", path, {"question": "ROI", "assumptions": {"avoidable": 2}})
        ).status_code
        == 422
    )
