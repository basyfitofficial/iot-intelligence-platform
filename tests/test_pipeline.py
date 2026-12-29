import pytest

from iot_platform.contracts import Request
from iot_platform.impact import Assumptions
from iot_platform.service import assess
from iot_platform.storage import Gold


def test_replay():
    run = assess(Request())
    assert run.decision.status == "Review" and run.decision.conflicts
    assert run.forecast.rise
    assert assess(Request(device="P-001")).decision.status == "Monitor"
    assert {i for f in run.decision.factors for i in f.finding.ids} <= {
        r.event_id for r in run.records
    }
    assert run.decision.factors[2].finding.roots.count("P-017/temp") == 1
    assert assess(Request(scenario="no_peers")).decision.coverage == 75
    for scenario in ("stale", "outage"):
        r = assess(Request(scenario=scenario))
        assert r.decision.priority is None and r.forecast is None and not r.explanation.selection
        if scenario == "outage":
            assert r.trace[0].attempts == 2
        else:
            assert "60 min" in r.decision.reasons[0]
    db = Gold()
    assert db.save(run) == db.save(run)
    assert db.db.execute("SELECT count(*) FROM runs").fetchone()[0] == 1


def test_impact():
    assert tuple(Assumptions().estimate().values()) == (16000, 4000, 2500)
    assert Assumptions(hours=0).estimate()["Net modeled benefit"] == -1500


def test_tool_recovery():
    from iot_platform.tools import TOOLS

    tried = []

    async def retry(name, args):
        if not tried:
            tried.append(name)
            raise TimeoutError()
        return TOOLS[name](args)

    r = assess(Request(), client=retry)
    assert r.trace[0].attempts == 2 and r.decision.status == "Review"
    with pytest.raises(ValueError):
        Request(device="P-025")


def test_transport_is_bound_to_snapshot():
    from iot_platform.tools import TOOLS

    async def duplicate(name, args):
        value = TOOLS[name](args)
        if name == "get_peer_summary":
            return value.model_copy(update={"rows": value.rows + value.rows})
        return value

    async def forged(name, args):
        value = TOOLS[name](args)
        if name == "get_device_window":
            other = value.rows[-1].model_copy(update={"temp": 120})
            return value.model_copy(update={"rows": (*value.rows[:-1], other)})
        return value

    assert assess(Request(), client=duplicate).decision == assess(Request()).decision
    assert assess(Request(), client=forged).decision.priority is None


def test_receipt_links():
    from iot_platform.storage import digest, provenance

    r = assess(Request())
    for f in r.decision.factors:
        for key, (observed, received) in zip(f.finding.ids, f.finding.observations, strict=True):
            assert observed <= received <= r.request.cutoff
            data = provenance(key, r.request.cutoff)
            assert key == "EV-" + digest(data["raw"])[:16]
