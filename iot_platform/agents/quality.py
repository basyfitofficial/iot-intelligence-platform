from ..contracts import MIN


def check(rows, cutoff, stale=False):
    primary = [
        r for r in rows if r.temp is not None and (not stale or r.observed <= cutoff - 60 * MIN)
    ]
    reasons = []
    if not primary:
        reasons.append("No primary bearing temperature within the 8 h window.")
    elif (age := (cutoff - primary[-1].observed) // MIN) > 30:
        reasons.append(
            f"Primary temperature is {age} min old (limit 30 min). Last available at {primary[-1].observed:%H:%M UTC}."
        )
    if rows and rows[-1].status != "running":
        reasons.append("Pump is in simulated service.")
    if len(rows) < 26:
        reasons.append(f"Only {len(rows)} of 33 expected receipts in 8 h. Minimum 26.")
    return reasons
