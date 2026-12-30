# Complete the import under Python's module lock before concurrent Plotly
# sessions can inspect a partially loaded pandas module via sys.modules.
import pandas  # noqa: F401
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from .contracts import MIN, site


def color(status):
    return {"Review": "review", "Monitor": "", "Assessment withheld": "stop"}[status]


def badge(status):
    return f'<span class="pill {color(status)}">{status}</span>'


def stats(items):
    st.html(
        '<div class="stats">'
        + "".join(
            f'<div class="stat"><div class="sub">{title}</div><div class="number" style="color:{hue}">{num}</div><div class="foot">{note}</div></div>'
            for title, num, note, hue in items
        )
        + "</div>"
    )


def chart(run, compact=False):
    rows = [r for r in run.records if r.device == run.request.device]
    end = run.request.cutoff
    if not rows:
        return
    traces = [
        ("temp", "Bearing temperature", "°C", "#057d76", "rgba(16,159,147,.09)"),
        ("vibration", "Vibration", "mm/s", "#3164aa", "rgba(55,107,180,.08)"),
    ]
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.22 if compact else 0.2
    )
    for i, (key, name, unit, hue, fill) in enumerate(traces, 1):
        values = [getattr(r, key) for r in rows]
        valid = [x for x in values if x is not None]
        if not valid:
            continue
        spread = max(max(valid) - min(valid), 1)
        lower = max(0, min(valid) - 0.18 * spread)
        fig.add_trace(
            go.Scatter(
                x=[r.observed for r in rows],
                y=values,
                name=name,
                line=dict(width=2.6, color=hue),
                fill="tozeroy",
                fillcolor=fill,
                mode="lines+markers",
                marker=dict(size=4 if compact else 5),
                customdata=[r.event_id for r in rows],
                hovertemplate="%{x|%H:%M UTC} · %{y:.2f} " + unit + "<extra></extra>",
            ),
            row=i,
            col=1,
        )
        fig.update_yaxes(
            row=i,
            col=1,
            range=[lower, max(valid) + spread * 0.2],
            gridcolor="#e7edf1",
            nticks=4,
            zeroline=False,
        )
        title = name + f"  ·  {unit}"
        fig.add_annotation(
            text=f"<b>{title}</b>",
            x=0,
            y=1.03,
            xref="x domain",
            yref="y domain",
            xanchor="left",
            yanchor="bottom",
            showarrow=False,
            font=dict(size=12, color=hue),
            row=i,
            col=1,
        )
        if run.decision.factors:
            f = run.decision.factors[i - 1].finding
            if f.baseline is not None:
                fig.add_hline(
                    y=f.baseline,
                    line_dash="dot",
                    line_color="#77909e",
                    line_width=1.5,
                    row=i,
                    col=1,
                )
        fig.add_vrect(
            x0=end - 480 * MIN,
            x1=end - 360 * MIN,
            fillcolor="#9fbbc9",
            opacity=0.12,
            line_width=0,
            row=i,
            col=1,
        )
        fig.add_vline(x=end, line_color="#223f59", line_width=1.4, row=i, col=1)
        if run.decision.status == "Review":
            fig.add_vrect(
                x0=end - 60 * MIN,
                x1=end,
                fillcolor="#eba836",
                opacity=0.13,
                line_width=0,
                row=i,
                col=1,
            )
            if f.baseline is not None:
                point = next(
                    (
                        r
                        for r in rows
                        if getattr(r, key) is not None
                        and getattr(r, key) - f.baseline >= (3 if i == 1 else 0.9)
                    ),
                    None,
                )
                if point:
                    fig.add_trace(
                        go.Scatter(
                            x=[point.observed],
                            y=[getattr(point, key)],
                            customdata=[point.event_id],
                            mode="markers",
                            name="First departure",
                            marker=dict(size=9, color="#c46b0b", line=dict(width=1, color="white")),
                            hovertemplate="First departure · %{x|%H:%M}<extra></extra>",
                        ),
                        row=i,
                        col=1,
                    )
    fig.update_xaxes(
        range=[end - 480 * MIN, end + 5 * MIN],
        tickformat="%H:%M",
        nticks=5,
        showgrid=False,
        fixedrange=True,
    )
    fig.update_layout(
        template="none",
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Arial", size=11, color="#415d71"),
        showlegend=False,
        margin=dict(l=36, r=20, t=27, b=24),
        height=252 if compact else 394,
        hovermode="closest",
    )
    event = st.plotly_chart(
        fig,
        key="plot-" + run.request.run_id + str(compact),
        on_select="rerun",
        selection_mode="points",
        theme=None,
        config={"displayModeBar": False, "scrollZoom": False},
        alt="Eight hours of bearing temperature and vibration with baseline and cutoff.",
    )
    if event.selection.points:
        event_id = event.selection.points[0].get("customdata")
        for row in rows:
            if row.event_id == event_id:
                st.json(row.model_dump(mode="json"))
    st.caption(
        "UTC  ·  Dotted baseline  ·  Right edge = cutoff"
        + (
            "  ·  Amber marks first +3 °C or +0.9 mm/s and the last hour"
            if run.decision.status == "Review"
            else ""
        )
    )


def queue(runs):
    html = '<div class="qrow kicker"><span>Pump</span><span>State</span><span>Priority</span></div>'
    for run in runs:
        d = run.request.device
        dec = run.decision
        val = dec.priority
        state = "Withheld" if val is None else dec.status
        bar = (
            f'<div class="track"><div style="width:{val}%;background:{"#c47918" if state == "Review" else "#238b82"}"></div></div>'
            if val is not None
            else ""
        )
        html += f'<div class="qrow"><div><b>{d}</b><div class="foot">{site(d)}</div></div><div><span class="label {color(dec.status)}">{state}</span></div><div><b>{val if val is not None else "—"}</b>{bar}</div></div>'
    st.html("<div>" + html + "</div>")
