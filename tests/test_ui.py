from streamlit.testing.v1 import AppTest


def app():
    t = AppTest.from_file("../streamlit_app.py", default_timeout=60).run()
    assert not t.exception
    return t


def press(t, name):
    next(b for b in t.button if b.label == name).click().run()
    assert not t.exception


def test_walkthrough():
    first = app()
    second = app()
    press(first, "Investigate P-017")
    press(first, "Why this result?")
    assert first.session_state["why"]
    press(first, "Test stale sensor")
    assert first.error and "60 min" in first.error[0].value
    assert not first.session_state["why"]
    assert second.session_state["scenario"] == "normal"
    press(first, "Test invalid AI evidence")
    assert "rejected" in first.info[0].value
    press(first, "Reset")
    assert not first.error and first.session_state["scenario"] == "normal"
    first.selectbox(key="picker").select("P-004").run()
    assert first.session_state["device"] == "P-004"
    press(first, "+15 min")
    assert second.session_state["cutoff"] < first.session_state["cutoff"]
    press(first, "Reset replay")
    assert first.session_state["device"] == "P-017"
    for i in range(8):
        first.button(key=f"page{i}").click().run()
        assert not first.exception
        assert first.session_state["view"] == i


def linked(device):
    t = AppTest.from_file("../streamlit_app.py", default_timeout=60)
    t.query_params["device"] = device
    t.run()
    assert not t.exception and t.session_state["view"] == 1
    return t


def test_device_sequence_and_live_questions():
    import asyncio
    import json

    from iot_platform.asgi import request
    from iot_platform.session import export

    t = linked("P-017")
    other = linked("P-012")
    press(other, "Knowledge assistant")
    visitor = other.session_state["answer"]
    for d, preset, value, receipt, detail in [
        ("P-017", "Why is P-017 flagged?", "71.88 °C", "EV-6b170e0eaedb6b7d", "93.6/100"),
        ("P-004", "Why is P-004 being monitored?", "64.82 °C", "EV-fdc11587b1fbf9bb", "44.5/100"),
        ("P-023", "Why was P-023 withheld?", "60.94 °C", "EV-ed198598326be497", "75 min"),
        ("P-017", "Why is P-017 flagged?", "71.88 °C", "EV-6b170e0eaedb6b7d", "93.6/100"),
    ]:
        if t.session_state["device"] != d:
            press(t, "Device investigation")
            t.selectbox(key="picker").select(d).run()
            assert t.session_state["answer"] is None
        press(t, "Knowledge assistant")
        assert any(x.value == f"Knowledge assistant · {d}" for x in t.subheader)
        assert t.text_input(key="query").value == t.button(key="ask0").label == preset
        assert t.session_state["questions"] == [preset]
        press(t, preset)
        initial = t.session_state["answer"]
        assert detail in initial.explanation.text
        assert receipt in initial.citations
        assert initial.request.device == d
        press(t, "What is the latest bearing temperature?")
        a = t.session_state["answer"]
        assert a.readings[0].device == d and a.citations[0] == receipt
        assert value in a.explanation.text
        assert any(receipt in x.value for x in t.caption)
        run = t.session_state["active"]
        obj = json.loads(export(run))
        assert obj["request"]["device"] == d and obj["request"]["run_id"] == a.request.run_id
        assert any(r["event_id"] == receipt and r["device"] == d for r in obj["records"])
        api = asyncio.run(
            request(
                "POST",
                "/v1/knowledge/query",
                dict(device=d, question=a.question, cutoff=a.request.cutoff.isoformat()),
            )
        ).json()
        assert api["explanation"]["text"] == a.explanation.text and api["citations"] == list(
            a.citations
        )
    other.run()
    assert other.session_state["answer"] == visitor and visitor.request.device == "P-012"


def test_scenarios_and_late_results():
    from iot_platform.session import is_current

    t = linked("P-017")
    press(t, "Knowledge assistant")
    old = t.session_state["active"]
    press(t, "What is the latest bearing temperature?")
    press(t, "+15 min")
    assert t.session_state["active"].decision.priority == 95.1
    assert not is_current(
        t.session_state, t.session_state["active"].model_copy(update={"request": old.request})
    )
    assert t.session_state["answer"].request != old.request
    assert t.text_input(key="query").value == "Why is P-017 flagged?"
    press(t, "Reset replay")
    assert t.session_state["active"].decision.priority == 93.6
    assert t.session_state["answer"] is None
    for label, mode in [
        ("Test stale sensor", "stale"),
        ("Tool timeout", "outage"),
        ("Disable model", "offline"),
        ("Test invalid AI evidence", "invalid"),
        ("No peers", "no_peers"),
        ("Reset", "normal"),
    ]:
        press(t, "Reliability lab")
        press(t, label)
        assert t.session_state["answer"] is None
        press(t, "Knowledge assistant")
        run = t.session_state["active"]
        reply = t.session_state["answer"]
        assert reply.request == run.request and run.request.scenario == mode
        if mode in ("stale", "outage"):
            assert run.decision.priority is None and "withheld" in reply.explanation.text
            assert t.error and reply.explanation.selection is None
        elif mode == "no_peers":
            assert run.decision.coverage == 75 and "93.6/100" not in reply.explanation.text
        else:
            assert run.decision.priority == 93.6 and "93.6/100" in reply.explanation.text
            if mode == "invalid":
                assert "rejected" in reply.explanation.validation
    t.text_input(key="query").set_value("Load of P-004?").run()
    assert not t.session_state["answer"].readings
    press(t, "Switch to P-004")
    assert t.text_input(key="query").value == "Why is P-004 being monitored?"


def test_impact_state_and_reset():
    t = app()
    press(t, "Business impact")
    t.slider(key="monthly_fraction").set_value(0).run()
    assert t.metric[0].value == "−$1,500.00"
    press(t, "Knowledge assistant")
    t.text_input(key="query").set_value("Monthly ROI?").run()
    assert "−$1,500.00" in t.session_state["answer"].explanation.text
    press(t, "Business impact")
    assert t.slider(key="monthly_fraction").value == 0
    press(t, "Reset to example")
    assert t.metric[0].value == "$2,500.00"
    t.number_input(key="monthly_intervention").set_value(0)
    t.number_input(key="monthly_platform").set_value(0).run()
    assert t.metric[1].value == "undefined"
    t.number_input(key="monthly_hours").set_value(0).run()
    assert t.metric[2].value == "undefined"
    press(t, "Reset to example")
    t.number_input(key="monthly_hourly").set_value(100).run()
    assert "unreachable" in t.warning[0].value
    press(t, "Reset to example")
    assert t.metric[2].value == "9.375%"


def test_reset_after_filter_and_fault():
    t = app()
    t.selectbox(key="site_filter").select("Cedar Basin").run()
    t.selectbox(key="assessment_filter").select("Review").run()
    assert any("No pumps match" in item.value for item in t.info)
    press(t, "Knowledge assistant")
    t.text_input(key="query").set_value("Which pump needs review first?").run()
    assert not t.session_state["answer"].link_device
    press(t, "Fleet overview")
    t.selectbox(key="site_filter").select("Alder Quay").run()
    t.selectbox(key="assessment_filter").select("Assessment withheld").run()
    assert t.session_state["device"] == "P-023"
    press(t, "Reset replay")
    assert t.selectbox(key="site_filter").value == "All sites"
    assert t.selectbox(key="assessment_filter").value == "All states"
    press(t, "Reliability lab")
    press(t, "No peers")
    press(t, "Knowledge assistant")
    assert t.session_state["answer"].request.device == "P-017"
    assert t.session_state["answer"].request.scenario == "no_peers"
    t.text_input(key="query").set_value("What was the temperature at 11:15 UTC?").run()
    before = t.session_state["answer"]
    press(t, "Which record supports this observation?")
    assert before.readings and t.session_state["answer"].readings == before.readings
    press(t, "Reset replay")
    t.selectbox(key="assessment_filter").select("Monitor").run()
    assert t.session_state["device"] == "P-004"
    press(t, "Reliability lab")
    press(t, "Test stale sensor")
    press(t, "Fleet overview")
    assert t.selectbox(key="assessment_filter").value == "All states"
    assert t.button(key="investigate").label == "Investigate P-004"
    press(t, "Knowledge assistant")
    assert t.session_state["answer"].request.device == "P-004"
    assert "withheld" in t.session_state["answer"].explanation.text
