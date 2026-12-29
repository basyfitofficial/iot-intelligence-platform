"""Immutable replay archive and per-session gold materializations."""

import json
import sqlite3
from functools import lru_cache
from hashlib import sha256

from pydantic import ValidationError

from .contracts import MIN, START, Reading, Receipt
from .telemetry import deliveries


def canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":"))


def digest(body):
    return sha256(canonical(body).encode()).hexdigest()


def minute(t):
    return int((t - START) // MIN)


def rebuild(db):
    db.executescript("""
 CREATE TABLE bronze(receipt INTEGER PRIMARY KEY, event_id TEXT, digest TEXT, source TEXT,
 observed TEXT, received INTEGER, raw TEXT);
 CREATE TABLE silver(device TEXT, observed INTEGER, received INTEGER, receipt INTEGER,
 event_id TEXT UNIQUE, PRIMARY KEY(device, observed, received, receipt));
 CREATE INDEX by_time ON silver(observed,received);
 CREATE TABLE rejects(receipt INTEGER,reason TEXT);
 """)
    for received, body in sorted(deliveries(), key=lambda item: item[0]):
        h = digest(body)
        eid = "EV-" + h[:16]
        at = minute(received)
        rid = db.execute(
            "INSERT INTO bronze VALUES(NULL,?,?,?,?,?,?)",
            (eid, h, "simulator", body.get("observed"), at, canonical(body)),
        ).lastrowid
        try:
            r = Reading.model_validate(body)
            if r.observed > received:
                raise ValueError("received before observation")
            db.execute(
                "INSERT OR IGNORE INTO silver VALUES(?,?,?,?,?)",
                (r.device, minute(r.observed), at, rid, eid),
            )
        except (ValueError, ValidationError) as exc:
            db.execute("INSERT INTO rejects VALUES(?,?)", (rid, str(exc)))
    db.commit()
    return db


@lru_cache(maxsize=1)
def archive():
    db = rebuild(sqlite3.connect(":memory:", check_same_thread=False))
    db.execute("PRAGMA query_only=ON")
    return db


@lru_cache(maxsize=32)
def snapshot(cutoff, hours=8):
    at = minute(cutoff)
    rows = archive().execute(
        """
 SELECT b.raw,b.received,b.event_id,b.digest,b.source FROM (
 SELECT receipt, row_number() OVER(PARTITION BY device,observed ORDER BY received DESC,receipt DESC) AS rev
 FROM silver WHERE observed BETWEEN ? AND ? AND received<=?) s
 JOIN bronze b ON s.receipt=b.receipt WHERE rev=1 ORDER BY b.observed,b.event_id
 """,
        (at - hours * 60, at, at),
    )
    return tuple(
        Receipt(**json.loads(raw), received=START + rec * MIN, event_id=event, digest=h, source=src)
        for raw, rec, event, h, src in rows
    )


class Gold:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript("""
  CREATE TABLE runs(ref TEXT PRIMARY KEY, device TEXT, cutoff TEXT, policy TEXT, result TEXT);
  CREATE TABLE fleet(ref TEXT PRIMARY KEY, cutoff TEXT, monitored INTEGER, flagged INTEGER, withheld INTEGER, mean_coverage REAL, snapshots TEXT);
  """)

    def save(self, run):
        obj = run.model_dump(mode="json")
        ref = digest(obj)
        self.db.execute(
            "INSERT OR IGNORE INTO runs VALUES(?,?,?,?,?)",
            (
                ref,
                run.request.device,
                run.request.cutoff.isoformat(),
                run.request.policy,
                canonical(obj),
            ),
        )
        return ref

    def fleet(self, runs):
        data = [
            dict(
                request=r.request.model_dump(mode="json"),
                decision=r.decision.model_dump(mode="json"),
                reference=self.save(r),
            )
            for r in runs
        ]
        ref = digest(data)
        counts = [
            sum(r.decision.status == s for r in runs) for s in ("Review", "Assessment withheld")
        ]
        self.db.execute(
            "INSERT OR IGNORE INTO fleet VALUES(?,?,?,?,?,?,?)",
            (
                ref,
                runs[0].request.cutoff.isoformat(),
                len(runs),
                *counts,
                sum(r.decision.coverage for r in runs) / len(runs),
                canonical(data),
            ),
        )
        return ref


if __name__ == "__main__":
    import sys
    from pathlib import Path

    path = Path(sys.argv[1])
    path.touch(exist_ok=False)
    with sqlite3.connect(path) as db:
        rebuild(db)
        for table in ("bronze", "silver", "rejects"):
            print(table, db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])


def provenance(event_id, cutoff):
    rows = (
        archive()
        .execute(
            """
        SELECT b.receipt,b.raw,b.received,s.receipt IS NOT NULL
        FROM bronze b LEFT JOIN silver s ON s.receipt=b.receipt
        WHERE b.event_id=? AND b.received<=? ORDER BY b.receipt
    """,
            (event_id, minute(cutoff)),
        )
        .fetchall()
    )
    return {
        "raw": json.loads(rows[0][1]) if rows else None,
        "deliveries": [
            {"receipt": rid, "received": (START + t * MIN).isoformat(), "silver": bool(accepted)}
            for rid, _, t, accepted in rows
        ],
    }
