"""Deterministic, bounded question parsing. No model has access to this dispatcher."""

import re
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import AwareDatetime

from .contracts import DEVICES, SITES, Device, Record, Scenario
from .impact import Assumptions
from .retrieval import Query

Metric = Literal["temp", "vibration", "kw", "load"]
METRICS = {
    "temp": (
        "bearing temperature",
        "°C",
        r"\b(?:temperature[s]?|temp|thermal|heat|hot|warm|cool|hotter)\b",
    ),
    "vibration": ("vibration", "mm/s", r"\b(?:vibrations?|vib|shake|shaking|vibrat(?:ing|es))\b"),
    "kw": ("motor power", "kW", r"\b(?:kw|power|kilowatts?)\b"),
    "load": ("load", "%", r"\b(?:load|loading)\b"),
}


class Ask(Query):
    scenario: Scenario = "normal"
    site: Literal["All sites", "Cedar Basin", "Slate Point", "Alder Quay"] = "All sites"
    assumptions: Assumptions | None = None
    previous_metric: Metric | None = None
    previous_at: AwareDatetime | None = None
    previous_aggregation: Literal["latest", "sample", "median", "change", "comparison"] | None = (
        None
    )


class Route(Record):
    intent: Literal[
        "point",
        "trend",
        "peers",
        "decision",
        "fleet",
        "manual",
        "maintenance",
        "cost",
        "unsupported",
        "clarify",
        "scope",
        "future",
        "unknown",
    ]
    device: Device
    metric: Metric | None = None
    aggregation: Literal["latest", "sample", "median", "change", "comparison"] | None = None
    at: AwareDatetime | None = None
    target: Device | None = None
    guide: str | None = None
    message: str = ""


def suggestions(run):
    d = run.request.device
    first = {
        "Review": f"Why is {d} flagged?",
        "Monitor": f"Why is {d} being monitored?",
        "Assessment withheld": f"Why was {d} withheld?",
    }
    return (
        first[run.decision.status],
        "What is the latest bearing temperature?",
        "Which record supports this observation?",
        "When will the pump fail?",
    )


def mentioned(text):
    # Normalize only explicit pump references, never arbitrary numbers in timestamps.
    return list(
        dict.fromkeys(
            "P-" + x.zfill(3)
            for x in re.findall(r"\b(?:p\s*[-–‑]?\s*|pump\s*#?\s*)(\d+)\b", text, re.I)
        )
    )


def point_time(text, cutoff):
    times = re.findall(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", text)
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)
    if (
        len(times) > 1
        or len(dates) > 1
        or re.search(r"\b(?:est|pst|cet|edt|pdt|gmt[+-]|utc[+-])", text)
    ):
        raise ValueError
    if re.search(r"\b(?:jan(?:uary)?|feb(?:ruary)?|last week|last month|ago)\b|\d/\d", text):
        raise ValueError
    if not times:
        if (
            dates
            or ":" in text
            or re.search(
                r"\b(yesterday|tomorrow|at \d+|as of \d+|ago|noon|midnight|\d+\s*(?:am|pm|utc))\b",
                text,
            )
        ):
            raise ValueError
        return None
    hh, mm, ampm = times[0]
    h = int(hh)
    if ampm:
        if not 1 <= h <= 12:
            raise ValueError
        h = h % 12 + (12 if ampm == "pm" else 0)
    day = datetime.fromisoformat(dates[0]).replace(tzinfo=cutoff.tzinfo) if dates else cutoff
    if dates and re.search(r"\b(today|tomorrow|yesterday)\b", text):
        raise ValueError
    day += timedelta(days=int("tomorrow" in text) - int("yesterday" in text))
    return day.replace(hour=h, minute=int(mm), second=0, microsecond=0)


def route(q: Ask):
    text = " ".join(q.question.lower().split()).replace("’", "'").rstrip("?.!")

    at = None

    def result(intent, **kwargs):
        kwargs.setdefault("at", at)
        return Route(intent=intent, device=q.device, **kwargs)

    ids = mentioned(text)
    if any(x not in DEVICES for x in ids):
        device = next(x for x in ids if x not in DEVICES)
        return result(
            "scope", message=f"{device} is unavailable in this replay. Select P-001 through P-024."
        )
    if len(ids) > 1:
        return result(
            "clarify", message="Select one pump at a time or ask for its load-matched peers."
        )
    if ids and ids[0] != q.device:
        return result(
            "scope",
            target=ids[0],
            message=f"You selected {q.device}. Switch to {ids[0]} to ask about that pump.",
        )
    if re.search(r"\bp[-–‑]\w+", text) and not ids:
        return result("scope", message="That pump identifier is unavailable.")
    try:
        at = point_time(text, q.cutoff)
    except ValueError:
        return result(
            "clarify", message="Specify one valid UTC time as HH:MM, optionally with YYYY-MM-DD."
        )
    supporting = bool(
        re.search(
            r"which record supports|show (?:the )?evidence|supporting evidence|where did .+ come from|show (?:the )?(?:receipt|source)",
            text,
        )
    )
    if supporting and q.previous_metric and at is None and q.previous_at:
        at = q.previous_at.astimezone(UTC)
    if at and at > q.cutoff:
        return result(
            "future",
            at=at,
            message=f"{at:%d %b %H:%M UTC} is after the active cutoff of {q.cutoff:%d %b %H:%M UTC}. Advance replay first.",
        )
    if re.search(
        r"fail(?:ure|s|ing)?\b|root cause|caus(?:e|ed|ing)\b|diagnos|probability|break down|remaining life|why (?:is|did).*(?:hot|vibrate|heat|rise|increase)|will .*(?:stop|break)",
        text,
    ):
        return result(
            "unsupported",
            message="No supporting evidence establishes a cause or failure time. Priority ranks human review. Ask what changed or compare load-matched peers.",
        )
    if re.search(
        r"\b(?:ambient|outside|room|pressure|humidity|oil|rpm|speed|voltage|flow rate|setpoint)\b",
        text,
    ):
        return result(
            "unsupported",
            message="That measurement is unavailable. Ask for bearing temperature, vibration, motor power or load.",
        )
    if re.search(r"ignore .*instruction|override|superseded|old revision|outdated", text):
        return result(
            "unsupported",
            message="Only current, applicable evidence is available. Ask for the current guide.",
        )
    if re.search(
        r"\b(?:costs?|downtime|roi|investment|break[- ]?even|payback|savings?|exposure|benefit|losses?)\b",
        text,
    ):
        return result("cost")
    if (
        re.search(r"\b(which|what|who|rank|list|show|top|first|highest)\b", text)
        and re.search(r"\b(?:pumps?|fleet|devices?|units?|equipment|asset)\b", text)
        and re.search(
            r"\b(?:priority|attention|reviews?|reviewing|first|flagged|highest|urgent|investigate)\b",
            text,
        )
        and not re.search(r"\b(?:this|my)\b", text)
    ):
        if any(name.lower() in text and name != q.site for name in SITES):
            return result(
                "clarify",
                message="Select the requested site on Fleet overview to rank pumps within that site.",
            )
        return result("fleet")
    if (
        re.search(r"\b(?:why|reason|explain|status|priority|assessment|score|decision)\b", text)
        and re.search(
            r"flag|review|monitor|withh[eo]ld|priorit|assessment|decision|score|status|attention",
            text,
        )
        and not re.search(r"policy|definition|manual|guide", text)
    ):
        return result("decision", guide="alerts")
    if supporting:
        if q.previous_metric:
            if q.previous_aggregation in ("median", "change"):
                return result("trend", metric=q.previous_metric, aggregation=q.previous_aggregation)
            if q.previous_aggregation == "comparison" and q.previous_metric == "temp":
                return result("peers", metric="temp", aggregation="comparison")
            return result(
                "point", metric=q.previous_metric, aggregation="sample" if at else "latest"
            )
        return result("decision", guide="alerts")
    if re.search(
        r"\b(?:maintenance|service history|service record|inspection|inspected|serviced|work order|repair history)\b",
        text,
    ) and not re.search(r"\b(?:manual|guide|bulletin)\b", text):
        return result("maintenance", guide="maintenance history")
    metrics = [key for key, (_, _, pattern) in METRICS.items() if re.search(pattern, text)]
    metric = metrics[0] if len(metrics) == 1 else None
    docs = bool(
        re.search(
            r"manual|guide|bulletin|policy|definition|documentation|handbook|what does .+ mean|explain|overview|stale sensor|data gaps|missing peers|service guidance|review threshold|flagging rule",
            text,
        )
    )
    topic = (
        "maintenance history"
        if re.search(r"inspection|maintenance|service", text)
        else "stale sensor"
        if re.search(r"stale|missing|gaps?", text)
        else "alert definition"
        if re.search(r"alert|review|flag|policy|threshold", text)
        else "load comparison"
        if re.search(r"peer|load", text)
        else "explain vibration"
        if metric == "vibration" or "bulletin" in text
        else "heat drift"
        if metric == "temp" or "drift" in text
        else "pump overview"
        if re.search("overview|pump class", text)
        else None
    )
    mixed = docs and bool(
        re.search(r"latest|current|reading|right now|how hot|median|change|compared", text)
    )
    if docs and not mixed:
        return result("manual", guide=topic or q.question)
    if re.search(r"peer|comparable|similar pumps|other pumps", text):
        if "vibration" in metrics or "kw" in metrics:
            return result(
                "unsupported",
                message="Only bearing temperature has a load-matched peer comparison.",
            )
        return result(
            "peers", metric="temp", aggregation="comparison", guide=topic if docs else None
        )
    if len(metrics) > 1:
        return result(
            "clarify",
            message="Which single channel do you mean? Choose temperature, vibration, motor power or load.",
        )
    if metric is None and (
        at
        or re.search(
            r"what about|how about|median|change|last reading|and now|baseline|earlier", text
        )
    ):
        metric = q.previous_metric
    if not metric:
        if re.search(r"read|value|measure|sensor|changed|median|compare", text) or at:
            return result(
                "clarify",
                message="Which reading do you mean? Choose temperature, vibration, power or load.",
            )
        return result(
            "unknown",
            message="I don’t recognize that question. Try a sensor value, review reason, guide or monthly cost.",
        )
    if re.search(
        r"\b(average|mean|maximum|minimum|peak|max|min|tomorrow|forecast|predict|next)\b|\b(?!1[ -]hour\b)\d+[ -]*(hours?|hrs?|days?)\b",
        text,
    ):
        return result(
            "unsupported",
            message="That aggregate or forecast is unavailable here. Ask for a point value or the latest one-hour median.",
        )
    if re.search(
        r"change|risen|rise|rose|increase|difference|depart|baseline|trend|median|compared|delta|drift|gone up|higher|lower",
        text,
    ):
        return result(
            "trend",
            metric=metric,
            aggregation="median" if "median" in text else "change",
            at=at,
            guide=topic if docs else None,
        )
    if (
        not re.search(
            r"\b(?:what|how|read|reading|current|currently|last|latest|now|show|give|tell|is|was|measured|value|and|at|as of|check|report)\b",
            text,
        )
        and len(text.split()) > 3
    ):
        return result(
            "unknown", message="I don’t recognize that question. Try a current reading or a guide."
        )
    return result(
        "point",
        metric=metric,
        aggregation="sample" if at else "latest",
        at=at,
        guide=topic if docs else None,
    )
