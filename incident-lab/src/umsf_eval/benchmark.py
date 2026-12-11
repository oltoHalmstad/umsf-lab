"""Ingestion and as-of query benchmark: full scan (release function) versus indexed query.

Streams of the requested sizes are built by replicating the synthetic incident stream with distinct
identities (each copy is shifted by the scenario duration and uses a new boot_id), ingested into a
file-backed store (WAL, synchronous=FULL), and queried at the end of the stream for every site:

* scan: ``physio_current_state(store.records("physio", site_id=...), roster, at)`` (release path);
* indexed: ``umsf_eval.asof.physio_current_state_indexed(store, roster, at)``.

Both must return identical per-device states. Results depend on the machine; the paper reports the
machine used.
"""

from __future__ import annotations

import csv
import json
import os
import platform
import resource
import shutil
import sqlite3
import statistics
import tempfile
import time
from typing import List, Optional

from umsf_dataset.store import Store
from umsf_dataset.summaries import physio_current_state
from umsf_dataset.synth import incident as inc
from umsf_dataset.timeutil import from_epoch, to_epoch

from .asof import ensure_index, physio_current_state_indexed


def replicate(n: int) -> list:
    base = inc.generate()["physio"]
    out = []
    k = 0
    while len(out) < n:
        shift = k * inc.DURATION_S
        for r in base:
            if len(out) >= n:
                break
            rr = dict(r)
            rr["boot_id"] = r["boot_id"] + k
            rr["measured_at"] = from_epoch(to_epoch(r["measured_at"]) + shift)
            rr["received_at"] = from_epoch(to_epoch(r["received_at"]) + shift)
            out.append(rr)
        k += 1
    return out


def _states(res: dict) -> dict:
    return {d: (s["status"], s["age_s"], s["last_measured_at"]) for d, s in res["devices"].items()}


def run_one(n: int, workdir: str) -> dict:
    recs = replicate(n)
    at = max(r["received_at"] for r in recs)
    path = os.path.join(workdir, f"bench_{n}.sqlite")
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(path + ext):
            os.remove(path + ext)
    st = Store(path)
    lines = [json.dumps(r) for r in recs]
    t = time.perf_counter()
    st.ingest_jsonl(lines, source="bench")
    t_ingest = time.perf_counter() - t
    rosters = inc.rosters()
    t = time.perf_counter()
    scan = {s: physio_current_state(st.records("physio", site_id=s), ro, at) for s, ro in rosters.items()}
    t_scan = time.perf_counter() - t
    t = time.perf_counter()
    ensure_index(st)
    t_index_build = time.perf_counter() - t
    t = time.perf_counter()
    idx = {s: physio_current_state_indexed(st, ro, at, create_index=False) for s, ro in rosters.items()}
    t_idx = time.perf_counter() - t
    same = all(_states(scan[s]) == _states(idx[s]) for s in rosters)
    st.close()
    size = sum(os.path.getsize(path + e) for e in ("", "-wal") if os.path.exists(path + e))
    return {"records": n, "ingest_s": t_ingest, "scan_query_s": t_scan, "index_build_s": t_index_build,
            "indexed_query_s": t_idx, "db_bytes": size, "states_identical": same}


def run(sizes: List[int], repeats: int = 3, outdir: Optional[str] = None, workdir: Optional[str] = None) -> dict:
    tmp = workdir or tempfile.mkdtemp(prefix="umsf-bench-")
    rows = []
    for n in sizes:
        reps = [run_one(n, tmp) for _ in range(repeats)]
        row = {"records": n, "repeats": repeats,
               "states_identical": all(r["states_identical"] for r in reps)}
        for k in ("ingest_s", "scan_query_s", "index_build_s", "indexed_query_s"):
            v = [r[k] for r in reps]
            row[k + "_mean"] = round(statistics.fmean(v), 4)
            row[k + "_sd"] = round(statistics.stdev(v), 4) if len(v) > 1 else 0.0
        row["db_mb"] = round(reps[-1]["db_bytes"] / 1e6, 1)
        rows.append(row)
    env = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
           "machine": platform.machine(), "processor": platform.processor(), "cpus": os.cpu_count(),
           "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)}
    res = {"rows": rows, "environment": env}
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        with open(os.path.join(outdir, "asof_benchmark.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        with open(os.path.join(outdir, "asof_benchmark.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    if workdir is None:
        shutil.rmtree(tmp, ignore_errors=True)
    return res
