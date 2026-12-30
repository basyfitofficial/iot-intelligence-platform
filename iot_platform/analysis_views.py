"""Lightweight views of offline artifacts and visitor-owned assumptions."""

import json
from datetime import datetime

import plotly.graph_objects as go
import streamlit as st

from .contracts import DATA
from .impact import DISCLAIMER, AlertCosts, Assumptions, money

TEAL = "#087b71"
BLUE = "#3164aa"
AMBER = "#b65d12"
NAVY = "#183950"


def figure(fig, alt, height=265):
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(t=36, l=10, r=18, b=12),
        font=dict(color=NAVY, size=12),
        legend=dict(orientation="h", y=1.2),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_yaxes(gridcolor="#dbe6ec", automargin=True)
    fig.update_xaxes(automargin=True)
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False}, alt=alt)


def report():
    return json.loads((DATA / "comparison-v2.json").read_text())


def period(sample):
    return f"{datetime.fromisoformat(sample['first']):%d %b %Y %H:%M} – {datetime.fromisoformat(sample['last']):%d %b %Y %H:%M} UTC"


def pct(n):
    return "undefined" if n is None else f"{n:.2f}%"


def matrix(title, m, unit):
    st.markdown("### " + title)
    st.write(
        f"Detected **{m['tp']} of {m['positives']}** {unit} · {m['fp']} false alarms · {m['fn']} misses."
    )
    st.dataframe(
        [
            {"Prediction": "Positive", "Actual +": m["tp"], "Actual −": m["fp"]},
            {"Prediction": "Negative", "Actual +": m["fn"], "Actual −": m["tn"]},
        ],
        hide_index=True,
    )
    st.caption(
        f"{m['n']} scored · {m['positives']} positive / {m['n'] - m['positives']} negative · Precision {pct(m['precision'])} · Recall {pct(m['recall'])}"
    )


def reliability():
    data = report()
    ref = data["reference"]
    st.markdown("### Held-out replay")
    st.caption(
        f"{data['version']} · {data['dataset']} · {data['policy']} · {period(ref)} · {ref['requests']} requests every three hours. Pump-time samples can overlap within one incident."
    )
    cols = st.columns(2)
    with cols[0]:
        matrix("Review detection", ref["detection"], "positive samples")
        st.caption(
            f"{ref['withheld']} withheld · {pct(ref['review_coverage'])} issued. Few false alarms can coexist with missed positives."
        )
    with cols[1]:
        matrix("Experimental 3 h forecast", ref["forecast"], "rises of at least 3 °C")
        st.caption(
            f"{ref['unissued']} unissued · {ref['pending']} pending · {pct(ref['issued_coverage'])} issued. Persistence missed all {ref['persistence']['fn']} rises. Its precision is {pct(ref['persistence']['precision'])}."
        )
    fig = go.Figure()
    for name, key, color in [("Misses", "fn", AMBER), ("False alarms", "fp", BLUE)]:
        fig.add_bar(
            name=name,
            x=["Review detection", "3 h rise forecast"],
            y=[ref[method][key] for method in ("detection", "forecast")],
            marker_color=color,
            texttemplate="%{y}",
            textposition="auto",
        )
    fig.update_yaxes(title="Pump-time samples", rangemode="tozero")
    figure(fig, "Missed positive samples and false alarms by task", 240)
    with st.expander("Trace a forecast error"):
        for key, r in ref["errors"].items():
            st.markdown(
                f"**{key.replace('_', ' ').title()} · {r['device']} · {r['cutoff'][:16].replace('T', ' ')} UTC**"
            )
            st.write(
                f"Prior 3 h {r['temperature'] - r['prior_3h']:+.2f} °C → next 3 h {r['target_c'] - r['temperature']:+.2f} °C. "
                + (
                    "The earlier change stayed below the alert threshold before a later rise."
                    if key == "miss"
                    else "The rise slowed below the target."
                )
            )
    st.markdown("### Explore the review threshold")
    dev = data["development"]
    st.caption(
        f"Development only · {period(dev)} · {dev['detection']['n']} eligible · {pct(dev['review_coverage'])} coverage. The application threshold stays at 50."
    )
    choices = dev["thresholds"]
    thresholds = [t["threshold"] for t in choices]
    value = st.select_slider("Illustrative threshold", options=thresholds, value=50)
    cur = choices[thresholds.index(value)]
    st.write(
        f"Recall **{pct(cur['recall'])}** · Precision **{pct(cur['precision'])}** · {cur['alerts_per_100']} alerts per 100 eligible checks · {cur['fn']} missed positives."
    )
    fig = go.Figure()
    for label, key, color in [("Recall", "recall", TEAL), ("Precision", "precision", BLUE)]:
        fig.add_scatter(
            name=label,
            x=thresholds,
            y=[r[key] for r in choices],
            mode="lines+markers",
            line_color=color,
            customdata=[[r["alerts_per_100"], r["fn"]] for r in choices],
            hovertemplate="%{y}% · %{customdata[0]} alerts/100 · %{customdata[1]} misses",
        )
    fig.add_vline(x=value, line_dash="dot", line_color=AMBER)
    fig.update_xaxes(title="Review threshold / 100")
    fig.update_yaxes(range=[0, 106], ticksuffix="%")
    figure(fig, "Precision and recall as the review threshold changes")
    st.markdown("### Forecast comparison · separate holdout")
    hold = data["holdout"]
    paired = hold["paired"]
    st.caption(
        f"{period(hold)} · {paired['slope']['n']} of {hold['requests']} paired ({pct(hold['common_coverage'])}) · {hold['unissued']} unissued · {hold['pending']} pending · {hold['extra_exclusions']} missing lookback."
    )
    st.dataframe(
        [
            {
                "Rule": label,
                "Scored": m["n"],
                "Hits": m["tp"],
                "Misses": m["fn"],
                "False alarms": m["fp"],
                "Precision": pct(m["precision"]),
                "Recall": pct(m["recall"]),
            }
            for k, label in [
                ("persistence", "Persistence"),
                ("original", "Current 3 h rule"),
                ("slope", "1 h slope × 3"),
            ]
            for m in [paired[k]]
        ],
        hide_index=True,
    )
    base, alt = paired["original"], paired["slope"]
    st.write(
        f"The one-hour projection caught {alt['tp']} of {alt['positives']} rises versus {base['tp']} for the current rule. It raised {alt['fp']} false alarms versus {base['fp']}. A small synthetic holdout cannot establish performance on plant data."
    )
    with st.expander("Method and assistant evaluation"):
        st.write(
            "Seed 631 · Fixed rules · 27 hours between split boundaries. Each issue uses at most eight hours of prior available data. Exact target readings settle three hours later. The new rule extrapolates the prior hour. Persistence assumes no change."
        )
        original = json.loads((DATA / "evaluation.json").read_text())["retrieval"]
        st.write(
            f"Original {original['questions']}-question retrieval benchmark · Recall at 3 {original['passage_recall_at_3']:.0%} · {original['correct_abstentions']} appropriate abstentions."
        )
        assistant = json.loads((DATA / "answers-v2.json").read_text())
        st.write(
            f"Assistant checks · {assistant['correct']}/{assistant['answerable']} answers matched the expected evidence · {assistant['abstained']}/{assistant['unsupported']} appropriate abstentions. These authored checks measure regression coverage only."
        )
    with st.expander("Offline results JSON"):
        st.json(data)
        st.json(json.loads((DATA / "evaluation.json").read_text()))


def reset_example():
    s = st.session_state
    s.assumptions = Assumptions()
    for k in ("hours", "hourly", "intervention", "platform"):
        s["monthly_" + k] = float(getattr(s.assumptions, k))
    s.monthly_fraction = round(s.assumptions.avoidable * 100)


def boxes(items):
    cols = st.columns(len(items))
    for col, (name, value) in zip(cols, items, strict=True):
        with col:
            st.metric(name, value)


def impact():
    s = st.session_state
    st.subheader("Business impact")
    st.markdown(f"**{DISCLAIMER}** · One month · USD")
    a = s.get("assumptions", Assumptions())
    for k in ("hours", "hourly", "intervention", "platform"):
        if "monthly_" + k not in s:
            s["monthly_" + k] = float(getattr(a, k))
    if "monthly_fraction" not in s:
        s.monthly_fraction = round(a.avoidable * 100)
    st.button("Reset to example", on_click=reset_example, icon=":material/restart_alt:")
    left, right = st.columns(2)
    hours = left.number_input("Hours at risk", 0.0, 744.0, step=1.0, key="monthly_hours")
    hourly = left.number_input("Cost per hour ($)", 0.0, 100000.0, step=100.0, key="monthly_hourly")
    intervention = right.number_input(
        "Intervention cost ($)",
        0.0,
        1000000.0,
        step=100.0,
        key="monthly_intervention",
    )
    platform = right.number_input(
        "Platform cost ($)", 0.0, 1000000.0, step=100.0, key="monthly_platform"
    )
    fraction = st.slider("Avoidable fraction (%)", 0, 100, key="monthly_fraction")
    s.assumptions = Assumptions(
        hours=hours,
        hourly=hourly,
        intervention=intervention,
        platform=platform,
        avoidable=fraction / 100,
    )
    m = s.assumptions.monthly()
    boxes(
        [
            ("Net modeled benefit", money(m.net)),
            ("Modeled ROI", m.roi_label),
            ("Break-even fraction", m.break_even_label.split(" ·")[0]),
        ]
    )
    if m.break_even is None:
        st.info("Break-even is undefined at zero exposure.")
    elif m.break_even > 100:
        st.warning(
            "Break-even is unreachable under these inputs, even if every dollar of exposure were avoided."
        )
    else:
        st.write(
            f"At least **{m.break_even_label}** of monthly exposure must be avoided to cover {money(m.total_cost)} in total costs."
        )
    boxes(
        [
            ("Gross exposure", money(m.exposure)),
            ("Modeled avoided loss", money(m.avoided)),
            ("With intervention", money(m.with_intervention)),
        ]
    )
    left, right = st.columns(2)
    with left:
        st.markdown("### Monthly loss and costs")
        fig = go.Figure()
        fig.add_bar(
            name="Loss",
            x=["Baseline", "Intervention"],
            y=[m.exposure, m.remaining],
            marker_color=BLUE,
        )
        fig.add_bar(
            name="Costs", x=["Baseline", "Intervention"], y=[0, m.total_cost], marker_color=AMBER
        )
        fig.update_layout(barmode="stack")
        fig.update_yaxes(tickprefix="$", rangemode="tozero")
        figure(fig, "Baseline exposure versus remaining loss and total costs")
    with right:
        st.markdown("### Net benefit sensitivity")
        fig = go.Figure()
        fig.add_scatter(
            x=[0, 100], y=[-m.total_cost, m.exposure - m.total_cost], mode="lines", line_color=TEAL
        )
        fig.add_hline(y=0, line_color=NAVY, line_dash="dot")
        fig.add_scatter(x=[fraction], y=[m.net], mode="markers", marker=dict(color=TEAL, size=10))
        if m.break_even is not None and m.break_even <= 100:
            fig.add_scatter(
                x=[m.break_even],
                y=[0],
                mode="markers",
                marker=dict(color=AMBER, size=12, symbol="diamond"),
            )
            fig.add_vline(x=m.break_even, line_color=AMBER, line_dash="dash")
        fig.update_layout(showlegend=False)
        fig.update_yaxes(tickprefix="$")
        fig.update_xaxes(title="Avoidable fraction", ticksuffix="%")
        figure(
            fig,
            "Net benefit at 0 to 100 percent avoidable loss with break-even highlighted when reachable",
        )
    st.caption(
        f"Remaining loss {money(m.remaining)} + costs {money(m.total_cost)} = {money(m.with_intervention)} with intervention. Net = exposure less this amount. ROI = net / total cost. Break-even = cost / exposure. No score or probability supplies these inputs.".replace(
            "$", r"\$"
        )
    )
    st.markdown("### Alert costs · separate sensitivity")
    st.caption(
        f"{DISCLAIMER} · USD per pump-time sample. Overlapping checks can belong to one outage. These totals are excluded from monthly ROI."
    )
    data = report()
    task = st.radio("Evaluation", ["Forecast holdout", "Review development"], horizontal=True)
    if task == "Forecast holdout":
        sample = data["holdout"]
        options = {
            "One-hour slope": sample["paired"]["slope"],
            "Persistence": sample["paired"]["persistence"],
            "Current three-hour rule": sample["paired"]["original"],
        }
        baseline = "Current three-hour rule"
    else:
        sample = data["development"]
        options = {f"Threshold {r['threshold']}": r for r in sample["thresholds"]}
        baseline = "Threshold 50"
    selected = st.selectbox("Evaluated policy", list(options))
    a, b = st.columns(2)
    costs = AlertCosts(
        false_alarm=a.number_input("Cost per false alarm ($)", 0, 1000000, 100),
        miss=b.number_input("Cost per missed positive ($)", 0, 1000000, 500),
    )
    st.caption(
        f"{period(sample)} · {options[baseline]['n']} identical eligible checks · FP × false alarm cost + FN × miss cost"
    )
    st.dataframe(
        [
            {
                "Comparison": kind,
                "Policy": name,
                "FP": options[name]["fp"],
                "FN": options[name]["fn"],
                "Period cost": money(costs.cost(options[name])),
            }
            for kind, name in [("Selected", selected), ("Baseline", baseline)]
        ],
        hide_index=True,
    )
    st.write(
        "Selected minus baseline · "
        + money(costs.cost(options[selected]) - costs.cost(options[baseline]))
    )
    st.markdown("### Evidence needed for actual ROI")
    st.dataframe(
        [
            {"Measure": k, "Modeled": v, "Actual": "Not measured", "Validation": method}
            for k, v, method in [
                (
                    "Avoided downtime",
                    f"{hours * fraction / 100:,.2f} h",
                    "Match operating periods and downtime logs",
                ),
                ("Net benefit", money(m.net), "Reconcile work orders and Finance-verified costs"),
                (
                    "Time released",
                    "Excluded from cash benefit",
                    "Measure triage minutes separately",
                ),
            ]
        ],
        hide_index=True,
    )
