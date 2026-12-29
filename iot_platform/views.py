import json

import streamlit as st

from .charts import badge, chart, queue, stats
from .contracts import DATA, DEVICES, SITES, site
from .impact import Assumptions
from .inference import Explanation
from .retrieval import QUESTIONS
from .service import answer

s = st.session_state


def switch(view, device=None):
    s.view = view
    if device and device != s.device:
        s.device = device
        s.scenario = "normal"
        s.why = False


def scenario(mode):
    s.scenario = mode
    s.playing = False
    s.why = False


def change_device():
    switch(1, s.picker)


def test_buttons(show_why=False):
    with st.container(horizontal=True):
        if show_why and st.button(
            "Why this result?", type="primary", icon=":material/account_tree:"
        ):
            s.why = not s.why
        st.button(
            "Test stale sensor", icon=":material/sensors_off:", on_click=scenario, args=("stale",)
        )
        st.button(
            "Test invalid AI evidence",
            icon=":material/fact_check:",
            on_click=scenario,
            args=("invalid",),
        )
        st.button("Reset", icon=":material/restart_alt:", on_click=scenario, args=("normal",))


def banner(run):
    if run.request.scenario != "normal":
        st.info(
            {
                "stale": "Stale sensor test · Only the latest 60 minutes of temperature are unavailable.",
                "invalid": "Invalid AI evidence test · An unknown passage ID was injected. "
                + run.explanation.validation
                + " Verified fallback shown.",
                "no_peers": "No peers test · Peer observations excluded.",
                "outage": "Tool outage test · Primary readings unavailable.",
                "offline": "Model disabled · Source records only.",
            }[run.request.scenario]
        )
    if run.decision.priority is None:
        st.error("Assessment withheld · " + " ".join(run.decision.reasons))


def top(run):
    d = run.request.device
    dec = run.decision
    score = (
        f'<span class="number">{dec.priority}</span><span class="nummini"> / 100</span>'
        if dec.priority is not None
        else "—"
    )
    st.html(
        f'<div class="line"><div><div class="chiprow" style="justify-content:start"><span class="device">{d}</span>{badge(dec.status)}</div><div class="desc">{site(d)} · R-series pump</div></div><div style="text-align:right"><div class="sub">Review priority</div>{score}</div></div>'
    )
    if dec.factors:
        temp, vib, peers = (f.finding for f in dec.factors)
        if temp.delta is not None and vib.delta is not None:
            st.html(
                f'<div class="metricline"><div><div class="sub">Temperature change</div><strong>{temp.delta:+.2f} °C</strong></div><div><div class="sub">Vibration change</div><strong>{vib.delta:+.2f} mm/s</strong></div><div><div class="sub">Evidence coverage</div><strong>{dec.coverage}%</strong></div></div>'
            )
        st.caption(peers.note)


def overview(runs):
    with st.container(horizontal=True, vertical_alignment="center", key="filters"):
        with st.container(width="stretch"):
            st.subheader("Fleet overview")
        location = st.selectbox(
            "Site", ["All sites", *SITES], width=148, label_visibility="collapsed"
        )
        state = st.selectbox(
            "Assessment",
            ["All states", "Review", "Monitor", "Assessment withheld"],
            width=166,
            label_visibility="collapsed",
        )
    subset = [r for r in runs if location == "All sites" or site(r.request.device) == location]
    n = len(subset)
    flagged = sum(r.decision.status == "Review" for r in subset)
    held = sum(r.decision.priority is None for r in subset)
    coverage = sum(r.decision.coverage for r in subset) / n
    received = sum(sum(r.device == run.request.device for r in run.records) for run in subset)
    stats(
        [
            ("Monitored pumps", n, f"{received} / {33 * n} readings in 8 h", "#122f47"),
            ("Flagged for review", flagged, f"of {n} monitored", "#ae5a0b"),
            ("Withheld", held, "Insufficient evidence", "#9a3545"),
            ("Evidence coverage", f"{coverage:.1f}%", f"Mean across {n} pumps", "#00766c"),
        ]
    )
    shown = [r for r in subset if state == "All states" or r.decision.status == state]
    if not shown:
        st.info("No pumps match these filters.")
        return
    current = shown[0]
    if s.scenario != "normal":
        current = next((r for r in shown if r.request.device == s.device), current)
    d = current.request.device
    left, right = st.columns([1.58, 1], gap="medium")
    with left, st.container(key="feature"):
        st.html('<div class="kicker">Priority focus &nbsp; / &nbsp; last 8 hours</div>')
        top(current)
        banner(current)
        st.button(
            f"Investigate {d}",
            key="investigate",
            icon=":material/arrow_forward:",
            icon_position="right",
            type="primary",
            width="stretch",
            on_click=switch,
            args=(1, d),
        )
        chart(current, True)
    with right, st.container(key="queue"):
        st.html(
            f'<div class="line"><div class="em">Investigation queue</div><span class="sub">{len(shown)} pumps</span></div>'
        )
        st.caption("Highest priority first · Scale of 0–100")
        queue(shown[:6])
        with st.popover("Open any pump", width="stretch", icon=":material/search:"):
            q = st.selectbox("Pump", [r.request.device for r in shown])
            st.button("Investigate selection", on_click=switch, args=(1, q))
    with st.expander("Full queue and telemetry coverage"):
        st.dataframe(
            [
                {
                    "Pump": r.request.device,
                    "Site": site(r.request.device),
                    "Assessment": r.decision.status,
                    "Priority / 100": r.decision.priority,
                    "Coverage %": r.decision.coverage,
                    "Readings / 33": sum(x.device == r.request.device for x in r.records),
                    "Reason": " ".join(r.decision.reasons),
                }
                for r in shown
            ],
            hide_index=True,
        )
    st.caption(
        "Simulated monitoring only. Use the replay controls to change the UTC cutoff. Scores indicate review priority, never failure probability."
    )


def passage(hit):
    st.html(f'<div class="excerpt">{hit.text}</div>')
    st.caption(
        f"{hit.id}  ·  Revision {hit.revision}  ·  Effective {hit.effective:%Y-%m-%d %H:%M UTC}  ·  {hit.applies if hit.applies != '*' else 'All R-series pumps'}  ·  Similarity {hit.similarity:.3f}"
    )


def explanation(exp: Explanation, hits):
    st.markdown(f"**{exp.mode}** · {exp.validation}")
    st.write(exp.text)
    if exp.selection:
        for hit in hits:
            if hit.id == exp.selection.passage:
                passage(hit)


def sources(run):
    if not run.decision.factors:
        return
    mapping = {f.finding.family: f.finding for f in run.decision.factors}
    family = st.selectbox("Finding", list(mapping))
    f = mapping[family]
    st.write(f.note)
    rows = {r.event_id: r for r in run.records if r.event_id in f.ids}
    if rows:
        uid = st.selectbox(
            "Supporting receipt",
            list(reversed(rows)),
            format_func=lambda i: f"{rows[i].device} · {rows[i].observed:%H:%M} UTC · {i}",
        )
        st.json(rows[uid].model_dump(mode="json"))
        from .storage import provenance

        with st.expander("Bronze payload and Silver receipt history"):
            st.json(provenance(uid, run.request.cutoff))
        with st.expander("All inputs to this finding"):
            st.dataframe([r.model_dump(mode="json") for r in rows.values()], hide_index=True)


def timeline(run):
    st.markdown("### Run timeline")
    st.caption(
        f"{run.request.run_id} · {run.request.dataset} · {run.request.policy} · elapsed time per component, including retries. Concurrent tools appear in dispatch order."
    )
    for i, e in enumerate(run.trace, 1):
        state = "Conflict" if e.conflict else "Passed" if e.validated else "Check"
        with st.expander(f"{i:02}   {e.step}  ·  {state}  ·  {e.elapsed_ms:.2f} ms"):
            st.write(e.kind + " · " + e.transport)
            st.write(e.summary)
            st.json(e.model_dump(mode="json"))
    st.download_button(
        "Export run JSON",
        run.model_dump_json(indent=2),
        file_name=f"{run.request.device}-assessment.json",
        mime="application/json",
        icon=":material/download:",
    )


def math_detail():
    st.markdown("""**Worked example** · With complete independent groups, 100 × (0.40 × 0.8 + 0.35 × 0.6 + 0.25 × 0.4) / 1.00 gives **63/100** and 100% coverage. Stale temperature overrides the calculation.

- Compare the last hour’s median (4 samples) against running samples 8 to 6 hours earlier (9 expected). Divide positive changes by 12 °C or 3.5 mm/s. For peers divide the simultaneous difference from the peer median by 12 °C. Clip to [0, 1].
- Trend quality uses the smaller observed fraction, capped at 1. Require 6 baseline and 3 recent samples. Peer quality is count / 4, capped at 1 with at least two peers. Missing groups have zero usable weight.
- Weighted severity = family weight × quality × severity. Priority = 100 × total weighted severity / total usable weight. Coverage = 100 × usable weight / configured weight (1.00). Round half up to one decimal. Review begins at 50.
- Temperature and peer difference share one channel and at most 65% of configured weight. Each channel counts once. Manuals never vote. Withhold below two channels, 60% coverage or 26 readings, with zero usable weight, during service or when primary age exceeds 30 minutes. These are illustrative thresholds.
""")


def breakdown(run):
    dec = run.decision
    if dec.factors:
        st.markdown("### Priority calculation")
        st.dataframe(
            [
                {
                    "Family": f.finding.family,
                    "State": f.finding.status,
                    "Weight": f.weight,
                    "Quality": round(f.finding.quality, 4),
                    "Severity": round(f.finding.severity, 4)
                    if f.finding.severity is not None
                    else None,
                    "Usable": round(f.usable, 4),
                    "Weighted severity": round(f.points, 5),
                }
                for f in dec.factors
            ],
            hide_index=True,
        )
        if dec.priority is not None:
            st.write(
                f"100 × {sum(f.points for f in dec.factors):.5f} / {dec.denominator:.5f} = **{dec.priority}/100** · Coverage {dec.coverage}% · {dec.sources} distinct channels."
            )
        for factor in dec.factors:
            st.caption(factor.finding.family + " · " + factor.finding.note)
        with st.expander("Scoring policy and numeric example"):
            math_detail()
        st.markdown("### Cited explanation")
        explanation(run.explanation, run.passages)
        for h in run.passages:
            if h.id.startswith("GUIDE.") and (
                not run.explanation.selection or run.explanation.selection.passage != h.id
            ):
                passage(h)
        sources(run)
    timeline(run)


def investigate(run):
    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(width="stretch"):
            st.subheader("Device investigation")
        st.selectbox(
            "Pump",
            DEVICES,
            index=DEVICES.index(s.device),
            key="picker",
            on_change=change_device,
            width=140,
            label_visibility="collapsed",
        )
    test_buttons(True)
    banner(run)
    if s.why:
        breakdown(run)
    elif run.request.scenario == "invalid" and run.decision.priority is not None:
        explanation(run.explanation, run.passages)
    with st.container(key="graph"):
        top(run)
        if run.decision.priority is not None:
            chart(run)
            for item in run.decision.conflicts:
                st.warning("Counterevidence · " + item)
            if run.forecast:
                f = run.forecast
                st.caption(
                    f"Experimental 3 h forecast · {'Rise ≥3 °C' if f.rise else 'Rise below 3 °C'} from {f.baseline_c:.2f} °C at {run.request.cutoff:%H:%M UTC}. Pending an exact observation at {f.target_time[:16].replace('T', ' ')} UTC."
                )


def workflow(run):
    st.subheader("Agent workflow")
    st.write(
        f"**{s.device}** · {run.decision.status} · Read-only tools run in process. Independent lookups share the same cutoff."
    )
    banner(run)
    timeline(run)
    with st.expander("Recorded MCP exchange · local integration test"):
        st.caption(
            "Captured with the official SDK over stdio. This is separate from your current run."
        )
        st.json(json.loads((DATA / "mcp.json").read_text()))


def knowledge(run):
    st.subheader("Knowledge assistant")
    st.caption(
        f"{s.device} · Ask about this pump, simulated maintenance history, load comparison, vibration, stale sensor or alert definitions. Similarity measures text overlap in the selected index, never reliability."
    )
    for i, q in enumerate(QUESTIONS):
        if st.button(q, key=f"ask{i}"):
            s.query = q
    q = st.text_input("Equipment question", key="query", max_chars=180)
    lexical = st.checkbox("Use lexical fallback")
    if not q or len(q.strip()) < 2:
        return
    st.caption(
        "Lexical · token Jaccard" if lexical else "Local vector search · sparse section embeddings"
    )
    if st.button("Ask", type="primary"):
        s.questions.append((run.request.run_id, q, lexical))
        s.questions = s.questions[-40:]
    if s.questions and s.questions[-1][0] == run.request.run_id:
        st.caption(
            "Session questions · "
            + "  /  ".join(item[1] for item in s.questions[-3:] if item[0] == run.request.run_id)
        )
    if q == QUESTIONS[0] and s.device != "P-017":
        st.info("This question refers to another device. Open P-017 to inspect that record.")
        return
    hits, exp = answer(run, q.strip(), lexical)
    st.write(f"{s.device} · {run.decision.status}")
    explanation(exp, hits)
    for hit in hits:
        if not exp.selection or hit.id != exp.selection.passage:
            passage(hit)
    if st.button("Mark for review"):
        s.feedback.append((run.request.run_id, q))
        s.feedback = s.feedback[-40:]
        st.success("Saved for this session only. Feedback does not train a model.")


def lab(run):
    st.subheader("Reliability lab")
    st.write(f"**{s.device}** · Select one isolated test. Results recompute at the same cutoff.")
    test_buttons()
    with st.container(horizontal=True):
        for text, mode in [
            ("No peers", "no_peers"),
            ("Tool timeout", "outage"),
            ("Disable model", "offline"),
        ]:
            st.button(text, on_click=scenario, args=(mode,))
    banner(run)
    st.write(f"**Current** · {run.decision.status} · {run.decision.coverage}% evidence coverage")
    explanation(run.explanation, run.passages)
    st.markdown("### Session history")
    st.caption(
        "Previous results are historical. Reset starts a new normal assessment. Questions marked for review in this session: "
        + str(len(s.feedback))
    )
    st.dataframe(list(reversed(s.history)), hide_index=True)
    if s.feedback:
        with st.expander("Questions marked for review"):
            st.dataframe(s.feedback)
    st.markdown("### Held-out replay")
    report = json.loads((DATA / "evaluation.json").read_text())
    st.write(
        "11–16 January 2026 UTC · Three-hour sampling · 984 requests. Of 982 issued assessments, 12 of 37 planted positives were flagged. No false alarms here, but 25 positives were missed."
    )
    st.write(
        "On 953 settled outcomes the experimental forecast found 6 of 18 rises with 12 false alarms. Persistence predicted no rises. Results are specific to this simulator."
    )
    st.dataframe(
        [
            {"Method": k, **{a: str(b) for a, b in report[k].items()}}
            for k in ("detection", "forecast", "persistence")
        ],
        hide_index=True,
    )
    st.json(report)


def impact():
    st.subheader("Business impact")
    st.write("One simulated month · Editable assumptions in USD. These figures are projections.")
    a, b = st.columns(2)
    hours = a.number_input("Hours at risk", 0, 744, 8)
    rate = a.number_input("Cost per hour ($)", 0, 100000, 2000)
    fraction = a.slider("Avoidable fraction (%)", 0, 100, 25)
    cost = b.number_input("Intervention cost ($)", 0, 1000000, 1000)
    platform = b.number_input("Platform cost ($)", 0, 1000000, 500)
    result = Assumptions(
        hours=hours, hourly=rate, avoidable=fraction / 100, intervention=cost, platform=platform
    ).estimate()
    for name, value in result.items():
        st.metric(name, f"${value:,.2f}")
    st.write(
        "Exposure = hours × hourly cost. Avoidable loss = exposure × avoidable fraction. Subtract both costs once for net modeled benefit. At zero avoidable loss the default costs yield −$1,500."
    )
    st.caption(
        "Validate against matched downtime intervals, closed maintenance tickets and costs reconciled with operations and finance. Count labor once. No measured savings are claimed."
    )
