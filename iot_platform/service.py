"""Coordinate bounded, read-only work against one replay version and cutoff."""

import asyncio
import os
from time import perf_counter

from . import tools
from .agents import maintenance, peer, quality, trend
from .contracts import DEVICES, MIN, Decision, Event, Receipt, Record, Request, Scope, Service
from .inference import Explanation, payload, select
from .policy import score
from .retrieval import Passage, Query


class Forecast(Record):
    baseline_c: float
    target_time: str
    rise: bool


class Run(Record):
    request: Request
    decision: Decision
    records: tuple[Receipt, ...]
    services: tuple[Service, ...]
    passages: tuple[Passage, ...]
    trace: tuple[Event, ...]
    explanation: Explanation
    forecast: Forecast | None


def forecast(rows, cutoff):
    by_time = {r.observed: r.temp for r in rows if r.status == "running"}
    current = by_time.get(cutoff)
    prior = by_time.get(cutoff - 180 * MIN)
    if current is None or prior is None:
        return None
    return Forecast(
        baseline_c=current, target_time=(cutoff + 180 * MIN).isoformat(), rise=current - prior >= 3
    )


def facts(run_decision, events):
    supporting = {}
    for factor in run_decision.factors:
        f = factor.finding
        if factor.usable and f.family != "Peers":
            key = f.ids[-1]
            supporting[key] = (supporting.get(key, "") + " " + f.family + " · " + f.note).strip()
    opposing = {e.id: e.text for e in events if e.id == "LOG-417"}
    return supporting, opposing


def question_body(run, question, hits):
    return payload(run.request, question, *facts(run.decision, run.services), hits)


def answer(run, question, lexical=False, provider=None, limit=3):
    """Preserve the two-field Python API while sharing the typed router."""
    from .knowledge import respond
    from .questions import Ask

    req = run.request
    result = respond(
        run,
        Ask(
            device=req.device,
            cutoff=req.cutoff,
            scenario=req.scenario,
            question=question,
            lexical=lexical,
            limit=limit,
        ),
        provider=provider,
    )
    return result.passages, result.explanation


async def analyze(req: Request, client=None, provider=None, explain=True):
    trace = []
    scope = Scope(device=req.device, cutoff=req.cutoff)

    def log(step, kind, start, summary, ids=(), ok=True, conflict=False, **kwargs):
        return Event(
            step=step,
            kind=kind,
            inputs=kwargs.pop("inputs", scope.model_dump(mode="json")),
            ids=tuple(ids),
            summary=summary,
            elapsed_ms=round((perf_counter() - start) * 1000, 3),
            validated=ok,
            conflict=conflict,
            **kwargs,
        )

    async def fetch(name, args):
        start = perf_counter()
        value = None
        for _attempt in (1, 2):
            try:
                async with asyncio.timeout(12 if client else 8):
                    if req.scenario == "outage" and name == "get_device_window":
                        raise TimeoutError()
                    value = (
                        await client(name, args)
                        if client
                        else await asyncio.to_thread(tools.TOOLS[name], args)
                    )
                    expected = tools.TOOLS[name].__annotations__["return"]
                    value = expected.model_validate(value)
                    if client:
                        # Remote data must agree with the same frozen local replay.
                        reference = tools.TOOLS[name](args)
                        if isinstance(value, tools.Readings):
                            by_id = {row.event_id: row for row in value.rows}
                            if any(by_id[r.event_id] != r for r in value.rows) or by_id != {
                                r.event_id: r for r in reference.rows
                            }:
                                raise ValueError("Receipt mismatch")
                            value = reference
                        elif value != reference:
                            raise ValueError("Out-of-scope tool output")
                    if isinstance(value, tools.Readings):
                        if any(
                            r.received > req.cutoff
                            or r.observed > r.received
                            or r.observed < req.cutoff - 480 * MIN
                            or (r.device == req.device) != (name == "get_device_window")
                            for r in value.rows
                        ):
                            raise ValueError()
                        ids = [r.event_id for r in value.rows]
                    elif isinstance(value, tools.Events):
                        if any(e.device != req.device or e.at > req.cutoff for e in value.events):
                            raise ValueError()
                        ids = [e.id for e in value.events]
                    else:
                        if value.hits != tools.search_manuals(args).hits:
                            raise ValueError()
                        ids = [h.id for h in value.hits]
                    break
            except (TimeoutError, ConnectionError, OSError):
                value = None
            except (RuntimeError, ValueError, KeyError, TypeError):
                value = None
                break
        ok = value is not None
        return value, log(
            name,
            "Read-only tool",
            start,
            f"{len(ids)} verified records" if ok else "Tool unavailable or invalid response",
            ids if ok else (),
            ok,
            tool=name,
            transport="MCP stdio" if client else "In-process",
            inputs=args.model_dump(mode="json"),
            attempts=_attempt,
        )

    win, ev = await fetch("get_device_window", tools.Window(**scope.model_dump()))
    trace.append(ev)
    rows = win.rows if win else ()
    start = perf_counter()
    blocks = quality.check(rows, req.cutoff, req.scenario == "stale")
    if win is None:
        blocks.insert(0, "Primary telemetry tool unavailable after validation or retry.")
    if req.scenario == "stale":
        rows = tuple(
            r.model_copy(update={"temp": None, "quality": "gap"})
            if r.observed > req.cutoff - 60 * MIN
            else r
            for r in rows
        )
    trace.append(
        log(
            "Data quality",
            "Python gate",
            start,
            " ".join(blocks) or f"{len(rows)} readings · units and freshness accepted",
            [r.event_id for r in rows[-1:]],
            not blocks,
        )
    )
    results = []
    opposition = []
    peers = events = hits = ()
    if not blocks:
        replies = await asyncio.gather(
            fetch("get_peer_summary", scope),
            fetch("get_maintenance_events", scope),
            fetch("search_manuals", Query(**scope.model_dump(), question="review evidence")),
        )
        trace.extend(event for _, event in replies)
        ps, logs, docs = (v for v, _ in replies)
        peers = ps.rows if ps and req.scenario != "no_peers" else ()
        events = logs.events if logs else ()
        hits = docs.hits if docs else ()
        start = perf_counter()
        results = trend.compare(rows, req.cutoff)
        trace.append(
            log(
                "Trend",
                "Deterministic specialist",
                start,
                " ".join(f.note for f in results),
                dict.fromkeys(i for f in results for i in f.ids),
            )
        )
        start = perf_counter()
        pf = peer.compare(rows[-1], peers)
        results.append(pf)
        trace.append(
            log("Load peers", "Deterministic specialist", start, pf.note, pf.ids, bool(pf.quality))
        )
        start = perf_counter()
        note, opposes = maintenance.context(events, hits)
        if opposes and any((f.severity or 0) >= 0.6 for f in results):
            opposition.append(note)
        trace.append(
            log(
                "Maintenance",
                "Deterministic specialist",
                start,
                note,
                [e.id for e in events] + [h.id for h in hits],
                bool(events and hits),
                bool(opposition),
            )
        )
    start = perf_counter()
    linked = {r.event_id: r for r in rows + peers}
    results = [
        f.model_copy(
            update={"observations": tuple((linked[i].observed, linked[i].received) for i in f.ids)}
        )
        for f in results
    ]
    decision = score(results, blocks, opposition)
    trace.append(
        log(
            "Score and validate",
            "Policy",
            start,
            f"{decision.status} · {decision.coverage}% coverage",
            dict.fromkeys(i for f in results for i in f.ids),
            not decision.reasons,
            bool(decision.conflicts),
        )
    )
    start = perf_counter()
    if decision.priority is None or not explain:
        exp = Explanation(
            mode="Deterministic fallback",
            validation="Selection skipped",
            text=" ".join(decision.reasons) or "Evaluation only",
        )
    else:
        question = (
            f"Why was {req.device} flagged?"
            if decision.status == "Review"
            else f"Why is {req.device} being monitored?"
        )
        body = payload(req, question, *facts(decision, events), hits)
        if provider or os.getenv("IOT_INFERENCE") == "local":
            try:
                exp = await asyncio.wait_for(
                    asyncio.to_thread(select, body, req.scenario, provider), 65
                )
            except TimeoutError:
                exp = select(body, "offline")
        else:
            exp = select(body, req.scenario)
    selection = exp.selection
    trace.append(
        log(
            "Explanation",
            "Evidence selector",
            start,
            exp.mode + " · " + exp.validation,
            [x for x in selection.model_dump().values() if x] if selection else [],
            "rejected" not in exp.validation,
        )
    )
    return Run(
        request=req,
        decision=decision,
        records=rows + peers,
        services=events,
        passages=hits,
        trace=tuple(trace),
        explanation=exp,
        forecast=forecast(rows, req.cutoff) if decision.priority is not None else None,
    )


def assess(req, **kwargs):
    return asyncio.run(analyze(req, **kwargs))


async def fleet(cutoff, device="P-017", scenario="normal", explain=True):
    data = []
    for d in DEVICES:
        data.append(
            await analyze(
                Request(device=d, cutoff=cutoff, scenario=scenario if d == device else "normal"),
                explain=explain and d == device,
            )
        )
    return sorted(
        data,
        key=lambda r: (
            -(r.decision.priority if r.decision.priority is not None else -1),
            r.request.device,
        ),
    )
