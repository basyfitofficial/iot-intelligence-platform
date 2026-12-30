"""Grounded question service for the UI and ASGI endpoint."""

import asyncio
from datetime import timedelta
from statistics import median
from typing import Literal

from .contracts import MIN, START, Device, Receipt, Record, Request, Service, site
from .impact import DISCLAIMER, money
from .inference import Explanation, select
from .questions import METRICS, Ask, Route, route
from .retrieval import Passage, Query
from .tools import Window, get_device_window, get_maintenance_events, search_manuals


class Answer(Record):
    request: Request
    question: str
    route: Route
    decision: str
    source: Literal[
        "Telemetry",
        "Computed result",
        "Decision record",
        "Fleet",
        "Retrieved guide",
        "Service history",
        "Modeled scenario",
        "Clarification",
        "No evidence",
    ]
    explanation: Explanation
    passages: tuple[Passage, ...] = ()
    readings: tuple[Receipt, ...] = ()
    events: tuple[Service, ...] = ()
    citations: tuple[str, ...] = ()
    link_device: Device | None = None
    investigation_link: str | None = None


def display(x):
    return f"{x:.2f}"


def recent(rows, key, cutoff):
    return [
        r
        for r in rows
        if r.status == "running"
        and getattr(r, key) is not None
        and cutoff - 60 * MIN < r.observed <= cutoff
    ]


def windows(cut):
    def stamp(minutes):
        at = cut - minutes * MIN
        return at.strftime("%H:%M" if at.date() == cut.date() else "%d %b %H:%M")

    return f"Recent ({stamp(60)}, {stamp(0)}] UTC · baseline [{stamp(480)}, {stamp(360)}] UTC"


def guides(q, plan, held):
    if not plan.guide:
        return ()
    topic = q.question if plan.intent == "decision" else plan.guide

    def lookup(text):
        if plan.at and plan.at < START + 480 * MIN:
            return ()
        return search_manuals(
            Query(
                question=text,
                cutoff=plan.at or q.cutoff,
                device=q.device,
                lexical=q.lexical,
                limit=q.limit,
            )
        ).hits

    hits = lookup(topic)
    if not hits and plan.intent == "decision":
        hits = lookup("stale sensor" if held else "alert definition")
    return hits


def ranked(runs, location):
    return sorted(
        (r for r in runs if location == "All sites" or site(r.request.device) == location),
        key=lambda r: (
            -(r.decision.priority if r.decision.priority is not None else -1),
            r.request.device,
        ),
    )


def respond(run, q: Ask, *, runs=None, provider=None):
    from .service import fleet, question_body

    req = run.request
    if (q.device, q.cutoff, q.scenario) != (req.device, req.cutoff, req.scenario):
        raise ValueError("Question and assessment contexts differ.")
    d, cut = q.device, q.cutoff
    decision = run.decision
    plan = route(q)
    local = tuple(r for r in run.records if r.device == d)

    def linked(ids):
        # Default to the selected pump's latest input, then list older and peer receipts.
        return tuple(
            sorted(
                (r for r in run.records if r.event_id in ids),
                key=lambda r: (r.device == d, r.observed),
                reverse=True,
            )
        )

    def reply(source, text, *, rows=(), hits=(), events=(), link=None, model=None):
        reasoning = (
            model.model_copy(update={"text": text})
            if model
            else Explanation(
                mode="Deterministic fallback"
                if source in ("Retrieved guide", "No evidence", "Clarification")
                else "Deterministic rendering",
                validation="Abstained"
                if source in ("No evidence", "Clarification")
                else "Verified source records",
                text=text,
            )
        )
        return Answer(
            request=req,
            question=q.question,
            route=plan,
            decision=decision.status,
            source=source,
            explanation=reasoning,
            passages=hits,
            readings=rows,
            events=events,
            citations=tuple(
                dict.fromkeys(
                    [r.event_id for r in rows] + [e.id for e in events] + [p.id for p in hits]
                )
            ),
            link_device=link,
            investigation_link=f"?device={link}&cutoff={cut:%Y-%m-%dT%H:%M}Z" if link else None,
        )

    if plan.message:
        return reply(
            "Clarification" if plan.intent in ("unknown", "clarify", "scope") else "No evidence",
            plan.message,
            link=plan.target,
        )
    if plan.at and plan.at != cut and plan.intent != "point":
        return reply(
            "No evidence",
            "Move the replay clock to that cutoff for a historical comparison or guide.",
        )
    if plan.intent == "fleet":
        if runs is None:
            runs = asyncio.run(fleet(cut, d, q.scenario, explain=False))
        if any(
            r.request.cutoff != cut
            or r.request.dataset != req.dataset
            or r.request.policy != req.policy
            or r.request.scenario != (req.scenario if r.request.device == d else "normal")
            for r in runs
        ):
            raise ValueError("Fleet results are out of scope")
        selected = ranked(runs, q.site)
        held = sum(r.decision.priority is None for r in selected)
        reviews = [r for r in selected if r.decision.status == "Review"]
        winner = reviews[0] if reviews else None
        text = (
            f"Review {winner.request.device} first at {winner.decision.priority}/100."
            if winner
            else "No eligible pump meets the review threshold."
        )
        return reply(
            "Fleet",
            f"{text} {q.site} · {cut:%d %b %Y %H:%M UTC} · {len(reviews)} for review, {held} withheld.",
            link=winner.request.device if winner else None,
        )
    if plan.intent == "cost":
        a = q.assumptions
        if a is None:
            return reply(
                "No evidence",
                "Open Business impact to set monthly assumptions. No scenario is active.",
            )
        m = a.monthly()
        return reply(
            "Modeled scenario",
            f"{DISCLAIMER}. Monthly net benefit {money(m.net)}, ROI {m.roi_label}, break-even {m.break_even_label}. {a.hours:g} h × {money(a.hourly)}/h = {money(m.exposure)} exposure. {a.avoidable:.1%} avoidable = {money(m.avoided)} modeled avoided loss. Intervention {money(a.intervention)} plus platform {money(a.platform)}. With intervention {money(m.with_intervention)}.",
        )
    hits = guides(q, plan, decision.priority is None)
    if plan.intent == "maintenance":
        events = get_maintenance_events(q).events
        if not events:
            return reply("No evidence", f"No service event for {d} by this cutoff.")
        event = events[-1]
        return reply(
            "Service history",
            f"{d} · {event.at:%d %b %Y %H:%M UTC} · {event.text} [{event.id}]"
            + (" No applicable maintenance guide was found." if not hits else ""),
            events=(event,),
            hits=hits,
        )
    if plan.intent == "manual":
        if not hits:
            return reply(
                "No evidence",
                f"No effective guide supports this question for {d}. Try the alert definition or load comparison.",
            )
        return reply("Retrieved guide", f"{d} · {hits[0].text} [{hits[0].id}]", hits=hits)
    if plan.intent == "decision":
        if decision.priority is None:
            last = next((r for r in reversed(local) if r.temp is not None), None)
            return reply(
                "Decision record",
                f"{d} · Assessment withheld. " + " ".join(decision.reasons),
                rows=(last,) if last else (),
                hits=hits,
            )
        why = "meets" if decision.status == "Review" else "is below"
        factors = decision.factors
        lead = max(factors, key=lambda f: f.points)
        text = f"{d} · {decision.status}. Priority {decision.priority}/100 {why} the review threshold of 50. "
        text += (
            f"The largest contribution comes from {lead.finding.family.lower()}. "
            if lead.points
            else "No usable signal contributed positive points. "
        )
        text += " ".join(f.finding.family + " · " + f.finding.note for f in factors)
        text += (
            " "
            + windows(cut)
            + ". "
            + "".join(note.partition(" Guide ")[0] + " " for note in decision.conflicts)
            + "This ranks review, without diagnosing a failure."
        )
        ids = {i for factor in factors for i in factor.finding.ids}
        model = select(question_body(run, q.question, hits), q.scenario, provider) if hits else None
        return reply(
            "Decision record",
            text,
            rows=linked(ids),
            events=run.services,
            hits=hits,
            model=model,
        )
    if plan.intent in ("peers", "trend"):
        if decision.priority is None:
            return reply("No evidence", f"{d} · Assessment withheld. " + " ".join(decision.reasons))
        family = (
            "Peers"
            if plan.intent == "peers"
            else {"temp": "Temperature", "vibration": "Vibration"}.get(plan.metric)
        )
        f = next((x.finding for x in decision.factors if x.finding.family == family), None)
        if f is None or not f.quality:
            return reply(
                "No evidence",
                f.note if f else "Comparisons are available for temperature and vibration only.",
            )
        if family == "Peers":
            text = f"{d} at {cut:%H:%M UTC} · {f.note}"
        else:
            unit = METRICS[plan.metric][1]
            x = median(getattr(r, plan.metric) for r in recent(local, plan.metric, cut))
            text = (
                f"{d} · {family} change {f.delta:+.2f} {unit}. One-hour median {display(x)} {unit} vs baseline {display(f.baseline)} {unit}. "
                + windows(cut)
                + "."
            )
        return reply(
            "Computed result",
            text,
            rows=linked(f.ids),
            hits=hits,
        )
    key = plan.metric
    label, unit, _ = METRICS[key]
    if q.scenario == "outage":
        return reply(
            "No evidence", f"{d} · Assessment withheld. Primary telemetry tool unavailable."
        )
    if plan.at:
        if plan.at < START:
            return reply("No evidence", "The requested time precedes this dataset.")
        # Use the selected decision boundary for exact samples and the requested
        # boundary for as-of questions. Never let a later revision flow backwards.
        as_of = "as of" in q.question.lower()
        boundary = plan.at if as_of else cut
        if boundary < START + 480 * MIN:
            return reply("No evidence", "That cutoff precedes the replay warmup.")
        if plan.at < boundary - timedelta(hours=24):
            return reply("No evidence", "Select a replay cutoff within 24 hours of that sample.")
        rows = get_device_window(Window(device=d, cutoff=boundary, hours=24)).rows
        row = next((r for r in rows if r.observed == plan.at and getattr(r, key) is not None), None)
        if q.scenario == "stale" and key == "temp" and plan.at > cut - 60 * MIN:
            row = None
    else:
        row = next((r for r in reversed(local) if getattr(r, key) is not None), None)
    if not row:
        return reply(
            "No evidence",
            f"{d} has no eligible {label} sample at {(plan.at or cut):%d %b %H:%M UTC}. No substitute was used.",
        )
    age = (cut - row.observed) // MIN
    prefix = "Historical reading" if age > 30 or (plan.at and age) else "Latest reading"
    text = f"{d} · {prefix} · {label} {display(getattr(row, key))} {unit} at {row.observed:%H:%M UTC} ({row.observed:%d %b %Y}). Received {row.received:%d %b %H:%M UTC} · {age} min old · {row.event_id}."
    evidence = [row]
    if decision.priority is None:
        text += " Assessment withheld. " + decision.reasons[0]
    if not plan.at and age > 30:
        text += " This reading is not current."
    if (
        (not plan.at or plan.at == cut)
        and decision.priority is not None
        and key in ("temp", "vibration")
    ):
        group = recent(local, key, cut)
        if len(group) >= 3:
            text += f" One-hour median {display(median(getattr(x, key) for x in group))} {unit} ({cut - 60 * MIN:%H:%M}–{cut:%H:%M UTC})."
            evidence.extend(r for r in group if r != row)
    return reply("Telemetry", text, rows=evidence, hits=hits)
