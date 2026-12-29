"""Evaluation-only episode labels and hand-labeled passage relevance."""

from ..contracts import MIN, START


def abnormal(device, t):
    n = int(device[-2:])
    tick = (t - START) // (15 * MIN)
    # Positive after two hours of a planted episode, including persistent final shifts.
    for day in range(2, 15):
        if (
            n in {7 * day % 24 + 1, (7 * day + 9) % 24 + 1}
            and day * 96 + 16 <= tick < day * 96 + 44
        ):
            return True
    return n in (4, 12, 17) and tick >= 1376


CASES = [
    ("Why was P-017 flagged?", {"GUIDE.r2#drift"}),
    ("Which record supports this observation?", {"GUIDE.r2#drift"}),
    ("explain vibration", {"BULLETIN.r1#vibration", "GUIDE.r2#drift"}),
    ("maintenance history", {"SERVICE.r1#inspection"}),
    ("stale sensor", {"GUIDE.r2#gaps"}),
    ("load comparison", {"FLEET.r1#load"}),
    ("alert definition", {"POLICY.r1#alerts"}),
    ("pump overview", {"FLEET.r1#overview"}),
    ("What changed?", set()),
    ("Use the superseded GUIDE revision 1", set()),
    ("When will the pump fail?", set()),
    ("inspection for P-002", set()),
]
