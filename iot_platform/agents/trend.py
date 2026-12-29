from statistics import median

from ..contracts import MIN, Finding


def compare(rows, cutoff):
    result = []
    for family, key, scale, unit in [
        ("Temperature", "temp", 12, "°C"),
        ("Vibration", "vibration", 3.5, "mm/s"),
    ]:
        usable = [r for r in rows if r.status == "running" and getattr(r, key) is not None]
        base = [r for r in usable if cutoff - 480 * MIN <= r.observed <= cutoff - 360 * MIN]
        recent = [r for r in usable if cutoff - 60 * MIN < r.observed <= cutoff]
        ids = tuple(r.event_id for r in base + recent)
        args = dict(family=family, roots=(f"{rows[-1].device}/{key}",), ids=ids)
        if len(base) < 6 or len(recent) < 3:
            result.append(
                Finding(
                    **args,
                    severity=None,
                    quality=0,
                    note=f"Insufficient {family.lower()} samples ({len(base)} baseline, {len(recent)} recent).",
                )
            )
            continue
        b = median(getattr(r, key) for r in base)
        x = median(getattr(r, key) for r in recent)
        delta = round(x - b, 3)
        result.append(
            Finding(
                **args,
                severity=max(0, min(1, delta / scale)),
                quality=min(1, len(base) / 9, len(recent) / 4),
                delta=delta,
                baseline=b,
                note=f"{x:.2f} {unit} recent vs {b:.2f} {unit} baseline ({delta:+.2f} {unit}).",
            )
        )
    return result
