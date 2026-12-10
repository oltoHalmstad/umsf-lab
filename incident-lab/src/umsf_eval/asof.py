"""Indexed as-of (current-state) query over the ``umsf_dataset`` SQLite store.

``umsf_dataset.summaries.physio_current_state`` receives all records and scans them, so its cost
grows linearly with the stored history (about 2.2 s for 200,000 records in the paper). The query
here adds a covering index on (site_id, device_id, measured_ts, received_ts) and, for each rostered
device, walks backwards from the cutoff to the newest measurement that had been received by then.
Its cost depends on the roster size and the number of not-yet-received records near the cutoff,
not on the length of the history. It returns the same per-device states as the release function
(checked in tests/test_umsf_eval.py and by ``benchmark``).
"""

from __future__ import annotations

import json
from typing import Optional

from umsf_dataset.store import Store
from umsf_dataset.summaries import FRESHNESS_S, roster_personnel_devices
from umsf_dataset.timeutil import to_epoch, to_kyiv

INDEX_DDL = ("CREATE INDEX IF NOT EXISTS physio_asof "
             "ON physio (site_id, device_id, measured_ts, received_ts)")

_Q = ("SELECT measured_ts, record_json FROM physio INDEXED BY physio_asof "
      "WHERE site_id=? AND device_id=? AND measured_ts<=? AND received_ts<=? AND quarantined=0 "
      "ORDER BY measured_ts DESC, id ASC LIMIT 1")


def ensure_index(store: Store) -> None:
    store.conn.execute(INDEX_DDL)
    store.conn.commit()


def physio_current_state_indexed(store: Store, roster: dict, at: str,
                                 freshness_s: int = FRESHNESS_S, *, create_index: bool = True) -> dict:
    """Same output as ``physio_current_state(store.records('physio'), roster, at, freshness_s)``."""
    if create_index:
        ensure_index(store)
    t = to_epoch(at)
    devices = roster_personnel_devices(roster)
    states = {}
    for d in sorted(devices):
        row = store.conn.execute(_Q, (roster["site_id"], d, t, t)).fetchone()
        if row is None:
            states[d] = {"status": "missing", "age_s": None, "last_measured_at": None}
            continue
        m, js = row
        rec = json.loads(js)
        age = round(t - m, 3)
        states[d] = {"status": "fresh" if age <= freshness_s else "stale", "age_s": age,
                     "last_measured_at": rec["measured_at"], "quality": rec.get("quality")}
    fresh = sum(1 for s in states.values() if s["status"] == "fresh")
    return {"site_id": roster["site_id"], "at": at, "at_local": to_kyiv(at), "roster_devices": len(devices),
            "fresh_devices": fresh, "device_coverage": round(fresh / len(devices), 4) if devices else None,
            "devices": states}


def query_plan(store: Store) -> Optional[str]:
    ensure_index(store)
    rows = store.conn.execute("EXPLAIN QUERY PLAN " + _Q, ("S", "D", 0.0, 0.0)).fetchall()
    return "; ".join(str(r[-1]) for r in rows)
