from streamlit.testing.v1 import AppTest


def app():
    t = AppTest.from_file("../streamlit_app.py", default_timeout=25).run()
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
