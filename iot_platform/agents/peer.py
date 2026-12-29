from statistics import median

from ..contracts import Finding


def match(rows, target):
    return tuple(
        r
        for r in rows
        if r.device != target.device
        and r.observed == target.observed
        and r.status == "running"
        and r.temp is not None
        and abs(r.load - target.load) <= 5
    )


def compare(target, peers):
    peers = match(peers, target)
    args = dict(
        family="Peers",
        ids=(target.event_id, *(r.event_id for r in peers)),
        roots=(target.device + "/temp", *(r.device + "/temp" for r in peers)),
    )
    if len(peers) < 2 or target.temp is None:
        return Finding(
            **args,
            quality=0,
            severity=None,
            note=f"Peer comparison unavailable ({len(peers)} matches, minimum 2 and current temperature required).",
        )
    ref = median(r.temp for r in peers)
    delta = round(target.temp - ref, 3)
    return Finding(
        **args,
        quality=min(1, len(peers) / 4),
        severity=min(1, max(0, delta / 12)),
        baseline=ref,
        delta=delta,
        note=f"{delta:+.2f} °C vs {len(peers)} peers at {ref:.2f} °C, within 5 load points. Shares the target temperature.",
    )
