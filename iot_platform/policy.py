"""Budget each feature family once and count only distinct physical channels."""

from decimal import ROUND_HALF_UP, Decimal

from .contracts import Decision, Factor

WEIGHTS = {"Temperature": 0.40, "Vibration": 0.35, "Peers": 0.25}


def tenth(x):
    return float(Decimal(str(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def score(findings, blocks=(), opposing=()):
    by_family = {}
    for f in findings:
        if f.family in by_family and f != by_family[f.family]:
            raise ValueError("Ambiguous family. Recompute from a single snapshot.")
        by_family[f.family] = f
    factors = []
    sources = set()
    for name, w in WEIGHTS.items():
        if name not in by_family:
            continue
        f = by_family[name]
        usable = w * f.quality if f.severity is not None and f.ids and f.roots and not blocks else 0
        if usable:
            sources.update(f.roots)
        factors.append(
            Factor(finding=f, weight=w, usable=usable, points=usable * (f.severity or 0))
        )
    denom = sum(f.usable for f in factors)
    reasons = list(blocks)
    if not denom:
        reasons.append("No eligible evidence weight.")
    if len(sources) < 2:
        reasons.append("Fewer than two distinct sensor channels.")
    if denom < 0.6:
        reasons.append("Evidence coverage below 60%.")
    conflicts = list(opposing)
    active = [f.finding for f in factors if f.usable]
    if any(f.severity >= 0.6 for f in active) and any(f.severity <= 0.15 for f in active):
        conflicts.append("High and low severity families disagree.")
    priority = None if reasons else tenth(100 * sum(f.points for f in factors) / denom)
    status = "Assessment withheld" if reasons else ("Review" if priority >= 50 else "Monitor")
    return Decision(
        priority=priority,
        coverage=tenth(100 * denom),
        denominator=denom,
        sources=len(sources),
        factors=tuple(factors),
        status=status,
        reasons=tuple(reasons),
        conflicts=tuple(conflicts),
    )
