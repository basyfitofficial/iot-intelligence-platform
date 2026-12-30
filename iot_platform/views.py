import json

import streamlit as st

from .charts import badge, chart, queue, stats
from .contracts import DATA, DEVICES, SITES, site
from .inference import Explanation
from .knowledge import ranked, respond
from .questions import Ask, suggestions
from .session import choose, export, is_current
from .storage import provenance

s = st.session_state


def switch(view, device=None):
    s.view = view
    if device:
        choose(s, device)


def shortcuts(repo):
    with st.container(horizontal=True, key="shortcuts", gap="small"):
        if st.button(
            "End tour" if s.tour else "Start 60-second tour",
            icon=":material/explore:",
            type="tertiary",
        ):
            s.tour = not s.tour
            st.rerun()
        st.button("Ask", key="go_ask", type="tertiary", on_click=switch, args=(3,))
        st.button("Reliability lab", key="go_lab", type="tertiary", on_click=switch, args=(4,))
        st.button(
            "Architecture & Evidence", key="go_arch", type="tertiary", on_click=switch, args=(6,)
        )
        st.link_button("GitHub", repo, type="tertiary")


def tour():
    st.info(
        "1 · Investigate a pump and select a chart point.  2 · Open Why this result? and inspect the receipt.  3 · Try Test stale sensor, Test invalid AI evidence, then Reset.  4 · Choose Ask to challenge a value or open Reliability lab to compare errors."
    )
    with st.container(horizontal=True):
        st.button("Featured investigation", on_click=featured)
        st.button("Business impact", key="tour_value", on_click=switch, args=(5,))


def featured():
    from .contracts import FEATURED, MIN, START

    s.cutoff = FEATURED
    s.signature = None
    s.playing = False
    s.scenario = "normal"
    s.clock = int((s.cutoff - START) // (15 * MIN))
    s.picker = "P-017"
    switch(1, "P-017")


def filter_changed():
    location = s.site_filter
    state = s.assessment_filter
    eligible = [
        r for r in ranked(s.runs, location) if state == "All states" or r.decision.status == state
    ]
    candidates = eligible or ranked(s.runs, location)
    if candidates:
        choose(s, candidates[0].request.device)
    s.location = location
    s.state_filter = state


def summary(runs):
    if not runs:
        return "No pumps match these filters."
    if all(r.decision.priority is None for r in runs):
        return (
            "All visible assessments are withheld. Check sensor availability before ranking pumps."
        )
    first = next((r for r in runs if r.decision.status == "Review"), None)
    if not first:
        return "No visible pump reaches the review threshold. Check withheld readings separately."
    t, v, _ = (f.finding for f in first.decision.factors)
    reason = (
        "Heat and vibration rose together"
        if (t.delta or 0) > 0 and (v.delta or 0) > 0
        else "The combined sensor departures exceeded the review threshold"
    )
    if any(e.id == "LOG-417" for e in first.services):
        reason += ", while an earlier inspection found no visible wear"
    return f"Review {first.request.device} first. {reason}."


def scenario(mode):
    s.signature = None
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
        st.caption(
            peers.note
            + " Priority ranks pumps for review. It does not estimate failure likelihood."
        )


def overview(runs):
    if "site_filter" not in s:
        s.site_filter = s.location
    if "assessment_filter" not in s:
        s.assessment_filter = s.state_filter
    with st.container(horizontal=True, vertical_alignment="center", key="filters"):
        with st.container(width="stretch"):
            st.subheader("Fleet overview")
        location = st.selectbox(
            "Site",
            ["All sites", *SITES],
            key="site_filter",
            on_change=filter_changed,
            width=148,
            label_visibility="collapsed",
        )
        state = st.selectbox(
            "Assessment",
            ["All states", "Review", "Monitor", "Assessment withheld"],
            key="assessment_filter",
            on_change=filter_changed,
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
    st.html(f'<div class="decisionline">{summary(shown)}</div>')
    current = s.active
    d = current.request.device
    left, right = st.columns([1.58, 1], gap="medium")
    with left, st.container(key="feature"):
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
        top(current)
        banner(current)
        chart(current, True)
        st.caption(
            "Last eight hours · UTC. The shaded regions mark the baseline and recent comparison windows."
        )
    with right, st.container(key="queue"):
        st.html(
            f'<div class="line"><div class="em">Investigation queue</div><span class="sub">{len(shown)} {"pump" if len(shown) == 1 else "pumps"}</span></div>'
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
        export(run),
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
    if "picker" not in s or s.picker != s.device:
        s.picker = s.device
    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(width="stretch"):
            st.subheader("Device investigation")
        st.selectbox(
            "Pump",
            DEVICES,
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
        if run.decision.priority is None:
            if run.records:
                st.caption(
                    "Last available observations · historical only. No assessment was issued."
                )
                readings(run)
        else:
            st.caption(
                "Recent medians cover the last hour. The shaded baseline spans 8 to 6 hours before cutoff."
            )
            readings(run)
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


def readings(run):
    from statistics import median

    from .knowledge import display, recent, windows

    local = [r for r in run.records if r.device == run.request.device]
    result = []
    for key, unit, label in (
        ("temp", "°C", "Bearing temperature"),
        ("vibration", "mm/s", "Vibration"),
    ):
        row = next((r for r in reversed(local) if getattr(r, key) is not None), None)
        if not row:
            continue
        group = recent(local, key, run.request.cutoff)
        result.append(
            {
                "Channel": label,
                "Latest": f"{getattr(row, key):.2f} {unit}",
                "Observed UTC": row.observed.strftime("%H:%M"),
                "1 h median": f"{display(median(getattr(r, key) for r in group))} {unit}"
                if len(group) >= 3
                else "Unavailable",
            }
        )
    if result:
        st.dataframe(result, hide_index=True)
    st.caption(windows(run.request.cutoff))


def use_question(q):
    s.query = q
    s.text = q
    if q != suggestions(s.active)[2]:
        s.previous_route = None
    s.answer = None


def source_reading(run, reply):
    with st.expander("View source reading"):
        records = {r.event_id: r for r in reply.readings}
        rid = st.selectbox(
            "Evidence ID",
            list(records),
            key=f"citation-{run.request.run_id}-{reply.route.intent}-{next(iter(records))}",
            format_func=lambda k: f"{records[k].device} · {records[k].observed:%H:%M UTC} · {k}",
        )
        row = records[rid]
        st.markdown("**Bronze · original payload and receipt history**")
        st.json(provenance(rid, run.request.cutoff))
        st.markdown("**Silver · eligible revision**")
        st.json(row.model_dump(mode="json"))
        st.markdown("**Gold · active assessment**")
        st.caption("A historical sample may fall outside the active feature windows.")
        st.json(
            {
                "request": run.request.model_dump(mode="json"),
                "state": run.decision.status,
                "priority": run.decision.priority,
                "families": [
                    f.finding.family for f in run.decision.factors if rid in f.finding.ids
                ],
            }
        )


def knowledge(run):
    st.subheader(f"Knowledge assistant · {run.request.device}")
    st.caption(
        f"{run.decision.status} · {run.request.cutoff:%d %b %Y %H:%M UTC} · {s.location} · {run.request.scenario} · {run.request.dataset} / {run.request.policy}"
    )
    banner(run)
    if "query" not in s:
        s.query = s.text
    with st.container(horizontal=True, gap="small"):
        for i, q in enumerate(suggestions(run)):
            st.button(q, key=f"ask{i}", on_click=use_question, args=(q,))
    raw = st.text_input(
        "Equipment question",
        key="query",
        max_chars=180,
        placeholder="Try temperature at 11:30 UTC or compare with peers",
    )
    s.text = raw
    q = raw.strip()
    with st.container(horizontal=True, vertical_alignment="center"):
        submit = st.button("Ask", type="primary", key="submit_ask")
        lexical = st.checkbox("Use lexical fallback")
    if len(q) < 2:
        s.answer = None
        st.caption("Ask about a sensor, a decision, the fleet or monthly costs.")
        return
    key = (run.request.run_id, q, lexical, s.location, s.get("assumptions"))
    if submit or s.get("ask_key") != key or s.answer is None:
        s.answer = None
        prior = s.previous_route
        question = Ask(
            device=run.request.device,
            cutoff=run.request.cutoff,
            scenario=run.request.scenario,
            site=s.location,
            assumptions=s.get("assumptions"),
            question=q,
            lexical=lexical,
            previous_metric=prior.metric if prior else None,
            previous_at=prior.at if prior else None,
            previous_aggregation=prior.aggregation if prior else None,
        )
        reply = respond(run, question, runs=s.runs)
        if not is_current(s, run) or s.query.strip() != q:
            return
        s.answer = reply
        s.ask_key = key
        s.previous_route = reply.route if reply.readings else None
        s.questions = (s.questions + [q])[-6:]
    reply = s.answer
    if not is_current(s, run) or not reply or reply.request != run.request:
        return
    with st.container(key="panel"):
        st.markdown(f"**{reply.source}** · {reply.explanation.mode}")
        st.markdown(reply.explanation.text.replace("$", r"\$"))
        if reply.explanation.selection:
            c = reply.explanation.selection
            st.caption(f"{reply.explanation.validation} · {c.supporting} · {c.passage}")
        if reply.link_device:
            target = reply.link_device
            if reply.route.intent == "scope":
                st.button(f"Switch to {target}", on_click=switch, args=(3, target))
            else:
                st.button(f"Investigate {target}", on_click=switch, args=(1, target))
        if reply.route.intent == "cost" and not s.get("assumptions"):
            st.button("Open calculator", on_click=switch, args=(5,))
        if reply.readings:
            point = reply.readings[0]
            st.caption(f"Receipt · {point.device} · {point.observed:%H:%M UTC} · {point.event_id}")
            source_reading(run, reply)
        for event in reply.events:
            st.caption(f"{event.id} · {event.at:%d %b %Y %H:%M UTC} · {event.text}")
        if reply.passages:
            st.caption(
                (
                    "Lexical · token Jaccard"
                    if lexical
                    else "Sparse vector retrieval · signed hashing"
                )
                + " · similarity measures text alignment only."
            )
            for hit in reply.passages:
                passage(hit)
    with st.container(horizontal=True):
        st.download_button(
            "Export run JSON",
            export(run),
            f"{run.request.device}-assessment.json",
            "application/json",
        )
        if st.button("Mark for review"):
            s.feedback = (s.feedback + [(run.request.run_id, q)])[-40:]
            st.success("Saved for this session only.")
    with st.expander("Question history · current run"):
        for question in s.questions:
            st.text(question)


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
    priority = f"{run.decision.priority}/100" if run.decision.priority is not None else "No score"
    st.write(
        f"**Current** · {run.decision.status} · {priority} · {run.decision.coverage}% evidence coverage"
    )
    st.caption(
        f"{run.request.cutoff:%d %b %Y %H:%M UTC} · {run.request.scenario} · {run.request.dataset} / {run.request.policy} · Run {run.request.run_id}"
    )
    explanation(run.explanation, run.passages)
    st.download_button(
        "Export run JSON", export(run), f"{s.device}-assessment.json", "application/json"
    )
    st.markdown("### Session history")
    st.caption(
        "Previous results are historical. Reset starts a new normal assessment. Questions marked for review in this session: "
        + str(len(s.feedback))
    )
    st.dataframe(list(reversed(s.history)), hide_index=True)
    if s.feedback:
        with st.expander("Questions marked for review"):
            st.dataframe(s.feedback)
    from .analysis_views import reliability

    reliability()
