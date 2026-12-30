from datetime import timedelta
from pathlib import Path

import streamlit as st

from iot_platform import evidence, views
from iot_platform.contracts import DEVICES, END, FEATURED, MIN, START, Scope
from iot_platform.session import activate
from iot_platform.storage import Gold

st.set_page_config(
    page_title="IoT Intelligence Platform", layout="wide", initial_sidebar_state="auto"
)
st.html(Path(__file__).parent / "iot_platform" / "theme.css")
s = st.session_state
pages = [
    "Fleet overview",
    "Device investigation",
    "Agent workflow",
    "Knowledge assistant",
    "Reliability lab",
    "Business impact",
    "Architecture & Evidence",
    "About the creator",
]
icons = [
    "dashboard",
    "query_stats",
    "account_tree",
    "book_4",
    "experiment",
    "monitoring",
    "schema",
    "person",
]
if "gold" not in s:
    s.gold = Gold()
    target = st.query_params.get("device")
    s.view = 1 if target in DEVICES else 0
    s.device = target if target in DEVICES else "P-017"
    s.location = "All sites"
    s.state_filter = "All states"
    s.tour = False
    if target and target not in DEVICES:
        st.warning("Requested pump unavailable. Showing fleet overview.")
    s.scenario = "normal"
    s.cutoff = FEATURED
    s.why = False
    s.history = []
    s.questions = []
    s.feedback = []
    s.playing = False
    if st.query_params.get("cutoff"):
        try:
            t = Scope(cutoff=st.query_params["cutoff"]).cutoff
            if t.minute % 15:
                raise ValueError
            s.cutoff = t
        except ValueError:
            st.warning("Invalid replay cutoff. Showing default time.")


def reset():
    s.signature = None
    s.location = "All sites"
    s.state_filter = "All states"
    # Push the reset to the browser as well as the Python state. Deleting a
    # widget key lets the frontend send back its previous filter on navigation.
    s.site_filter = s.location
    s.assessment_filter = s.state_filter
    s.tour = False
    s.cutoff = FEATURED
    s.device = "P-017"
    s.scenario = "normal"
    s.playing = False
    s.why = False
    s.clock = int((s.cutoff - START) // (15 * MIN))
    s.picker = s.device
    s.view = 0


def step():
    s.cutoff = min(END, s.cutoff + 15 * MIN)
    s.clock = int((s.cutoff - START) // (15 * MIN))
    s.why = False
    if s.cutoff == END:
        s.playing = False


def toggle():
    s.playing = not s.playing


def change_time():
    s.cutoff = START + s.clock * 15 * MIN
    s.playing = False
    s.why = False


mark = '<svg viewBox="0 0 42 42" width="40" height="40" aria-hidden="true"><rect width="42" height="42" rx="11" fill="#0b3445"/><path d="M5 22h8l4-11 7 20 4-12h9" stroke="#6ce5d3" stroke-linejoin="round" stroke-width="3" fill="none"/><circle cx="35" cy="19" r="3" fill="white"/></svg>'
with st.sidebar:
    st.html(
        f"""<div class="brand">{evidence.image(mark, "Operations", 40)}<div><b>IoT Intelligence</b><div class="foot">Operations console</div></div></div>"""
    )
    for i, name in enumerate(pages):
        if i in (0, 4, 6):
            category = {0: "Operations", 4: "Analysis", 6: "Project"}[i]
            st.html(f'<div class="kicker sidegap">{category}</div>')
        st.button(
            name,
            icon=f":material/{icons[i]}:",
            type="primary" if i == s.view else "tertiary",
            key=f"page{i}",
            on_click=views.switch,
            args=(i,),
            width="stretch",
        )
    st.divider()
    st.html(
        f'<div class="kicker">Replay clock · {"Running" if s.playing else "Paused"}</div><div class="desc">{s.cutoff:%d %b %Y · %H:%M UTC}</div>'
    )
    with st.container(horizontal=True):
        st.button(
            "Pause" if s.playing else "Play",
            icon=":material/pause:" if s.playing else ":material/play_arrow:",
            on_click=toggle,
            disabled=s.cutoff == END,
        )
        st.button("+15 min", on_click=step, disabled=s.cutoff == END)
    with st.expander("Change replay time"):
        if "clock" not in s:
            s.clock = int((s.cutoff - START) // (15 * MIN))
        st.slider(
            "15-minute interval",
            32,
            1440,
            key="clock",
            on_change=change_time,
        )
        st.caption("1 January 08:00 to 16 January 00:00 UTC")
    st.button("Reset replay", on_click=reset, icon=":material/restart_alt:", type="tertiary")
    with st.expander("60-second tour"):
        st.write(
            "Investigate P-017. Compare the last hour against the shaded baseline. Choose Why this result? to inspect sources. Try a stale sensor and an invalid citation. Reset, then open Architecture & Evidence."
        )
        st.markdown("[Featured investigation](?device=P-017)")


@st.fragment(run_every=timedelta(seconds=5) if s.playing else None)
def clock():
    if s.playing:
        if s.get("last_tick") == s.cutoff:
            step()
            st.rerun()
        s.last_tick = s.cutoff
    else:
        s.last_tick = None


clock()

run = activate(s)
if run is None:
    st.stop()
st.html(f"""<div class="heading"><div><h1 class="title">IoT Intelligence Platform</h1><div class="desc">Created by Basem Moustafa</div></div>
<div class="stamp"><span class="pill">Synthetic telemetry • replay</span><div class="desc">{s.cutoff:%d %b %Y · %H:%M UTC} &nbsp; / &nbsp; In-process tools</div></div></div>""")
views.shortcuts(evidence.REPO)
if s.tour:
    views.tour()
if s.view == 0:
    views.overview(s.runs)
elif s.view == 1:
    views.investigate(run)
elif s.view == 2:
    views.workflow(run)
elif s.view == 3:
    views.knowledge(run)
elif s.view == 4:
    views.lab(run)
elif s.view == 5:
    from iot_platform.analysis_views import impact

    impact()
elif s.view == 6:
    evidence.architecture(run)
else:
    evidence.about()
