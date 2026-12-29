def context(events, passages):
    latest = events[-1] if events else None
    note = (
        f"{latest.at:%d %b %H:%M UTC} · {latest.text}"
        if latest
        else "No service history available."
    )
    if passages:
        note += f" Guide {passages[0].id} available."
    return note, latest.id == "LOG-417" if latest else False
