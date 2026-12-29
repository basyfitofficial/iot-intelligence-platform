from iot_platform.contracts import MIN, START
from iot_platform.storage import archive, snapshot


def test_duplicates_and_rejects():
    db = archive()
    assert db.execute("select count(*)-count(distinct event_id) from bronze").fetchone()[0] > 0
    assert db.execute("select count(*)-count(distinct event_id) from silver").fetchone()[0] == 0
    assert db.execute("select count(*) from rejects").fetchone()[0] == 2


def test_late():
    def late(m):
        return [
            r.temp
            for r in snapshot(START + m * MIN)
            if r.device == "P-001" and r.observed == START + 598 * MIN
        ]

    assert late(600) == []
    assert late(603) == [61.5]
    assert late(617) == [62]
    snapshot.cache_clear()
    assert late(600) == []
