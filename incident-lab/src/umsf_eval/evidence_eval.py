"""Configuration comparison and sensitivity analysis of the evidence-state rule.

Paper: Section 3, "Comparison of configurations on identical streams" (Table 5) and the
sensitivity analysis over the freshness horizon h, the gate parameters n_min and C_min, and (on the
constructed cases of paper Table 4) the event parameters theta and m_min.

Design
------
Streams are derived from the released synthetic incident scenario
(``umsf_dataset.synth.incident.generate``; two sites, 12 personnel devices, 10 s cadence) and
replayed at 30 one-minute receipt-time cutoffs per site. Each seed regenerates the scenario and
draws the perturbations:

* S1 reference stream (device A03 falls silent at 08:00 + 8 min; A02 has a buffered outage);
* S2 = S1 + a 10-min outage of one randomly drawn gateway from minute 8; the node buffer keeps the
  newest 30 records per device, which arrive at reconnection, older ones are evicted;
* S3 = S2 + two randomly drawn devices behind that gateway stop measuring at minute 9;
* S4 = S3 + one additional rostered device, in a randomly drawn zone, that never reports
  (roster size 13, so 390 device-cutoffs per run instead of 360).

Ground truth is taken from the scenario script, not from the rule under test: a device is
*sensing* at cutoff t if it took a measurement in (t - 20 s, t] (two sampling intervals), whether
or not that measurement has arrived. It therefore does not depend on h.

Configurations (all use the newest measurement received by t):

* C1  last received value shown as current; coverage over devices that have reported;
* C2  last received value shown as current; coverage over the roster;
* C3(h) evidence-state rule (``umsf_dataset.summaries.physio_current_state``): current only if the
  newest received measurement is at most h old; coverage over the roster. h = 60 s is the default.

A display of the last value with its age (baseline B) carries the same information as C3; a reader
who discounts values older than a seconds reproduces C3(h = a), and one who does not reproduces C2.
The horizon sweep therefore characterises B for any reader threshold.

Metrics per run (device-cutoffs unless stated):

* stale_as_current: shown current while the newest received measurement is older than 60 s or
  absent. This is a verification check: C3(60) satisfies it by construction.
* false_current: shown current while the device is not sensing (h-independent truth).
* withheld: device sensing but not shown current (the cost of conservatism).
* coverage_error: |coverage - true sensing fraction of the roster|, mean over site-cutoffs.
* detection_delay_s: for every device that stops (A03 and, in S3-S4, the two stopped devices),
  time from its last measurement to the first cutoff at which it is no longer shown current.
  ``None`` (not detected) if it is shown current until the end.
* gate errors: the evidence part of the group gate (n >= n_min and n/N >= C_min) evaluated per
  site-cutoff with n = devices shown current, against the same gate with n = devices sensing.
* theta and m_min (theta_sensitivity.csv): they act on persistent individual flags, which the
  decision-support module produces and the stream scenarios do not contain, so their effect is
  shown on the constructed cases of Table 4 (outcome of each case and flags needed at n = 12).
"""

from __future__ import annotations

import csv
import json
import math
import os
import random
import statistics
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Sequence

from umsf_dataset.summaries import physio_current_state
from umsf_dataset.synth import incident as inc
from umsf_dataset.timeutil import from_epoch, to_epoch

from .gate import GateParams, gate_open, group_outcome, min_flags_required

BASE_SEED = inc.SEED
N_SEEDS = 5
CADENCE_S = 10
TRUTH_WINDOW_S = 2 * CADENCE_S
DEFAULT_H = 60
HORIZONS = (20, 30, 60, 120, 300)          # plus math.inf (= C2)
OUTAGE_START_S, OUTAGE_END_S = 480, 1080   # minute 8 to minute 18
STOP_S = 540                               # minute 9
GATEWAYS = ("AG1", "AG2", "BG1", "BG2")
SCENARIOS = ("S1", "S2", "S3", "S4")
GATE_GRID = {"n_min": (3, 4, 5), "c_min": (0.5, 0.7, 0.9)}
CUTOFFS_S = tuple(60 * k for k in range(1, 31))


# --------------------------------------------------------------------------- scenarios
def _rel(ts: str, t0: float) -> float:
    return to_epoch(ts) - t0


def build_scenario(name: str, seed: int) -> dict:
    """Return records, rosters, truth sensing times and stop times for one scenario and seed."""
    if name not in SCENARIOS:
        raise ValueError(name)
    t0 = to_epoch(inc.T0)
    rng = random.Random(f"umsf-eval/{seed}")
    gen = inc.generate(seed=seed)
    rosters = json.loads(json.dumps(inc.rosters()))
    records = [dict(r) for r in gen["physio"]]
    gw_of = {r["device_id"]: r["gateway_id"] for r in records}
    site_of = {r["device_id"]: r["site_id"] for r in records}
    # Truth: every device measures at 10 s cadence for the whole scenario, except A03, which
    # falls silent at T_LINK_A03 in the generator script. Evicted A02 records were measured.
    sensing = {d: [t for t in range(0, inc.DURATION_S, CADENCE_S)]
               for d in sorted(set(inc.DEVICE_OF.values()))}
    sensing["A03"] = [t for t in sensing["A03"] if t < inc.T_LINK_A03]
    stops = {"A03": float(max(sensing["A03"]))}
    info = {"scenario": name, "seed": seed}
    # draws are made for every scenario so that S2-S4 share them for a given seed
    gw = rng.choice(GATEWAYS)
    # devices behind the gateway that are still sensing (A03 is already silent in the reference)
    behind = sorted(d for d, g in gw_of.items() if g == gw and d != "A03")
    stopped = sorted(rng.sample(behind, 2))
    zone_choices = [(s, z["zone_id"]) for s, ro in sorted(rosters.items()) for z in ro["zones"]
                    if z["expected_workers"]]
    silent_site, silent_zone = rng.choice(zone_choices)
    if name in ("S2", "S3", "S4"):
        info["outage_gateway"] = gw
        by_dev = defaultdict(list)
        keep = []
        for r in records:
            m = _rel(r["measured_at"], t0)
            if r["gateway_id"] == gw and OUTAGE_START_S <= m < OUTAGE_END_S:
                by_dev[r["device_id"]].append((m, r))
            else:
                keep.append(r)
        for d, lst in by_dev.items():
            lst.sort(key=lambda x: x[0])
            buffered = lst[-inc.NODE_BUFFER:]
            for i, (m, r) in enumerate(buffered):
                rc = max(_rel(r["received_at"], t0), OUTAGE_END_S + 1 + 0.2 * i)
                r["received_at"] = from_epoch(t0 + rc)
                keep.append(r)
        records = keep
    if name in ("S3", "S4"):
        info["stopped_devices"] = stopped
        records = [r for r in records
                   if not (r["device_id"] in stopped and _rel(r["measured_at"], t0) >= STOP_S)]
        for d in stopped:
            sensing[d] = [t for t in sensing[d] if t < STOP_S]
            if sensing[d]:
                stops[d] = float(max(sensing[d]))
    if name == "S4":
        dev, worker = "X01", "W13"
        ro = rosters[silent_site]
        for z in ro["zones"]:
            if z["zone_id"] == silent_zone:
                z["expected_workers"].append(worker)
        ro["device_map"][dev] = worker
        sensing[dev] = []
        site_of[dev] = silent_site
        info["silent_device"] = {"device_id": dev, "site_id": silent_site, "zone_id": silent_zone}
    records.sort(key=lambda r: (r["received_at"], r["device_id"]))
    return {"info": info, "records": records, "rosters": rosters, "sensing": sensing,
            "stops": stops, "site_of": site_of, "t0": t0}


# --------------------------------------------------------------------------- replay
def replay(sc: dict) -> List[dict]:
    """One row per (site, cutoff, device) with the age of the newest received measurement.

    Uses the release function ``physio_current_state`` (default 60 s horizon); states for other
    horizons are derived from the returned age, and the derivation is checked against the release
    function at 60 s.
    """
    t0 = sc["t0"]
    rows = []
    by_site = defaultdict(list)
    for r in sc["records"]:
        by_site[r["site_id"]].append(r)
    for site, roster in sorted(sc["rosters"].items()):
        recs = by_site[site]
        for c in CUTOFFS_S:
            st = physio_current_state(recs, roster, from_epoch(t0 + c))
            for d, s in st["devices"].items():
                age = s["age_s"]
                derived = "missing" if age is None else ("fresh" if age <= DEFAULT_H else "stale")
                if derived != s["status"]:
                    raise AssertionError(f"derived state {derived} != release state {s['status']} ({d}, {c})")
                sens = any(c - TRUTH_WINDOW_S < t <= c for t in sc["sensing"].get(d, ()))
                rows.append({"site": site, "cutoff_s": c, "device": d, "age_s": age, "sensing": sens,
                             "N": st["roster_devices"]})
    return rows


def _shown(row: dict, config: str, h: float) -> bool:
    if config in ("C1", "C2"):
        return row["age_s"] is not None
    return row["age_s"] is not None and row["age_s"] <= h


def evaluate_run(sc: dict, rows: List[dict], config: str, h: float = DEFAULT_H,
                 gate_grid: Optional[Dict[str, Sequence]] = None) -> dict:
    out = {"device_cutoffs": len(rows), "stale_as_current": 0, "false_current": 0, "withheld": 0}
    groups = defaultdict(list)
    for r in rows:
        groups[(r["site"], r["cutoff_s"])].append(r)
        shown = _shown(r, config, h)
        if shown and (r["age_s"] is None or r["age_s"] > DEFAULT_H):
            out["stale_as_current"] += 1
        if shown and not r["sensing"]:
            out["false_current"] += 1
        if r["sensing"] and not shown:
            out["withheld"] += 1
    errs = []
    gate_err = defaultdict(lambda: [0, 0])
    params = []
    if gate_grid:
        params = [GateParams(n_min=n, c_min=cm) for n in gate_grid["n_min"] for cm in gate_grid["c_min"]]
    for (_site, _c), grp in groups.items():
        N = grp[0]["N"]
        shown_n = sum(_shown(r, config, h) for r in grp)
        reported = sum(r["age_s"] is not None for r in grp)
        true_n = sum(r["sensing"] for r in grp)
        if config == "C1":
            cov = (shown_n / reported) if reported else 0.0
        else:
            cov = shown_n / N
        errs.append(abs(cov - true_n / N))
        for p in params:
            # C1 has no roster: its denominator is the set of devices that have reported
            N_eff = N if config != "C1" else max(reported, 1)
            g_cfg, g_true = gate_open(shown_n, N_eff, p), gate_open(true_n, N, p)
            if g_cfg and not g_true:
                gate_err[(p.n_min, p.c_min)][0] += 1
            if g_true and not g_cfg:
                gate_err[(p.n_min, p.c_min)][1] += 1
    out["coverage_error"] = statistics.fmean(errs)
    out["site_cutoffs"] = len(groups)
    delays = []
    for d, stop in sorted(sc["stops"].items()):
        det = None
        for c in CUTOFFS_S:
            if c <= stop:
                continue
            r = next((x for x in rows if x["device"] == d and x["cutoff_s"] == c), None)
            if r is not None and not _shown(r, config, h):
                det = c - stop
                break
        delays.append(det)
    out["stopped_devices"] = len(delays)
    out["stops_detected"] = sum(x is not None for x in delays)
    det = [x for x in delays if x is not None]
    out["detection_delay_s"] = statistics.fmean(det) if det else None
    out["detection_delay_min_s"] = min(det) if det else None
    out["detection_delay_max_s"] = max(det) if det else None
    if gate_grid:
        out["gate"] = {f"{k[0]}|{k[1]}": {"false_open": v[0], "false_closed": v[1]} for k, v in gate_err.items()}
    return out


# --------------------------------------------------------------------------- aggregate
def _ms(vals: Iterable[Optional[float]]):
    v = [x for x in vals if x is not None]
    if not v:
        return None, None
    return statistics.fmean(v), (statistics.stdev(v) if len(v) > 1 else 0.0)


def run(outdir: Optional[str] = None, n_seeds: int = N_SEEDS, base_seed: int = BASE_SEED) -> dict:
    seeds = [base_seed + i for i in range(n_seeds)]
    configs = [("C1", math.inf), ("C2", math.inf)] + [("C3", h) for h in HORIZONS]
    raw = []
    meta = []
    for s in seeds:
        for name in SCENARIOS:
            sc = build_scenario(name, s)
            rows = replay(sc)
            meta.append(sc["info"])
            for cfg, h in configs:
                res = evaluate_run(sc, rows, cfg, h, GATE_GRID)
                raw.append({"scenario": name, "seed": s, "config": cfg, "h_s": h, **res})
    summary = []
    keys = ("device_cutoffs", "stale_as_current", "false_current", "withheld", "coverage_error",
            "stops_detected", "stopped_devices", "detection_delay_s")
    for name in SCENARIOS:
        for cfg, h in configs:
            sel = [r for r in raw if r["scenario"] == name and r["config"] == cfg and r["h_s"] == h]
            row = {"scenario": name, "config": cfg, "h_s": "inf" if h == math.inf else int(h), "runs": len(sel)}
            for k in keys:
                m, sd = _ms(r[k] for r in sel)
                row[k + "_mean"] = None if m is None else round(m, 4)
                row[k + "_sd"] = None if sd is None else round(sd, 4)
            # range over individual stopped devices in all runs (the means above are per run)
            lo = [r["detection_delay_min_s"] for r in sel if r["detection_delay_min_s"] is not None]
            hi = [r["detection_delay_max_s"] for r in sel if r["detection_delay_max_s"] is not None]
            row["detection_delay_device_min_s"] = round(min(lo), 1) if lo else None
            row["detection_delay_device_max_s"] = round(max(hi), 1) if hi else None
            summary.append(row)
    gate_rows = []
    for name in SCENARIOS:
        for cfg, h in configs:
            sel = [r for r in raw if r["scenario"] == name and r["config"] == cfg and r["h_s"] == h]
            for n in GATE_GRID["n_min"]:
                for cm in GATE_GRID["c_min"]:
                    k = f"{n}|{cm}"
                    fo = _ms(r["gate"][k]["false_open"] if k in r["gate"] else 0 for r in sel)[0]
                    fc = _ms(r["gate"][k]["false_closed"] if k in r["gate"] else 0 for r in sel)[0]
                    gate_rows.append({"scenario": name, "config": cfg,
                                      "h_s": "inf" if h == math.inf else int(h), "n_min": n, "c_min": cm,
                                      "site_cutoffs": sel[0]["site_cutoffs"],
                                      "false_open_mean": round(fo, 2), "false_closed_mean": round(fc, 2)})
    theta_rows = theta_sensitivity()
    result = {"seeds": seeds, "scenarios": meta, "summary": summary, "gate": gate_rows, "theta": theta_rows,
              "truth_window_s": TRUTH_WINDOW_S, "cutoffs_per_site": len(CUTOFFS_S)}
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        _csv(os.path.join(outdir, "configuration_comparison.csv"), summary)
        _csv(os.path.join(outdir, "gate_sensitivity.csv"), gate_rows)
        _csv(os.path.join(outdir, "theta_sensitivity.csv"), theta_rows)
        raw_flat = [{k: v for k, v in r.items() if k != "gate"} for r in raw]
        for r in raw_flat:
            r["h_s"] = "inf" if r["h_s"] == math.inf else int(r["h_s"])
        _csv(os.path.join(outdir, "runs.csv"), raw_flat)
        with open(os.path.join(outdir, "scenarios.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)
        with open(os.path.join(outdir, "REPORT.md"), "w", encoding="utf-8") as f:
            f.write(report(result))
    return result


THETA_GRID = {"theta": (0.2, 0.3, 0.4, 0.5), "m_min": (2, 3, 4)}
THETA_N = 12
THETA_BASE = GateParams(n_min=6, c_min=0.70)
THETA_CASES = {"case_A": (10, 4), "case_B": (4, 3), "case_C": (10, 1)}


def theta_sensitivity(grid: Optional[dict] = None) -> List[dict]:
    """Outcome of the Table 4 cases and flags needed for a group event over theta x m_min."""
    grid = grid or THETA_GRID
    rows = []
    for th in grid["theta"]:
        for mm in grid["m_min"]:
            p = GateParams(n_min=THETA_BASE.n_min, c_min=THETA_BASE.c_min, m_min=mm, theta=th)
            row = {"theta": th, "m_min": mm}
            for k, (n, m) in THETA_CASES.items():
                row[k] = group_outcome(n, m, THETA_N, p)
            row["flags_needed_n12"] = min_flags_required(THETA_N, p)
            rows.append(row)
    return rows


def _range(lo, hi) -> str:
    if lo is None:
        return "n/d"
    return f"{lo:.0f}" if lo == hi else f"{lo:.0f}–{hi:.0f}"


def _csv(path: str, rows: List[dict]):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def _fmt(m, sd, nd=1):
    if m is None:
        return "n/d"
    if sd:
        return f"{m:.{nd}f} ± {sd:.{nd}f}"
    return f"{m:.{nd}f}"


def report(res: dict) -> str:
    L = ["# Evidence-state rule: configuration comparison and sensitivity", "",
         f"Seeds: {', '.join(map(str, res['seeds']))}. Cutoffs: {res['cutoffs_per_site']} one-minute "
         f"receipt-time cutoffs per site. Truth: sensing within the last {res['truth_window_s']} s.", "",
         "## Configuration comparison (mean ± SD over seeds)", "",
         "| Scenario | Config | h (s) | Device-cutoffs | Stale-as-current (check) | False current | Withheld | "
         "Coverage error | Stops detected | Detection delay (s), mean | Detection delay (s), device range |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["summary"]:
        L.append(f"| {r['scenario']} | {r['config']} | {r['h_s']} | {r['device_cutoffs_mean']:.0f} | "
                 f"{_fmt(r['stale_as_current_mean'], r['stale_as_current_sd'])} | "
                 f"{_fmt(r['false_current_mean'], r['false_current_sd'])} | "
                 f"{_fmt(r['withheld_mean'], r['withheld_sd'])} | "
                 f"{_fmt(r['coverage_error_mean'], r['coverage_error_sd'], 3)} | "
                 f"{_fmt(r['stops_detected_mean'], None)}/{_fmt(r['stopped_devices_mean'], None)} | "
                 f"{_fmt(r['detection_delay_s_mean'], r['detection_delay_s_sd'])} | "
                 f"{_range(r['detection_delay_device_min_s'], r['detection_delay_device_max_s'])} |")
    L += ["", "## Evidence part of the group gate (false open / false closed site-cutoffs, mean over seeds)", "",
          "| Scenario | Config | h (s) | n_min | C_min | Site-cutoffs | False open | False closed |",
          "|---|---|---|---|---|---|---|---|"]
    for r in res["gate"]:
        L.append(f"| {r['scenario']} | {r['config']} | {r['h_s']} | {r['n_min']} | {r['c_min']} | "
                 f"{r['site_cutoffs']} | {r['false_open_mean']} | {r['false_closed_mean']} |")
    L += ["", "## Event part of the group gate: theta and m_min (constructed cases of paper Table 4)", "",
          "theta and m_min act on persistent individual flags, which are produced by the decision-support "
          "module and are not part of the stream scenarios above. Their effect is therefore shown on the "
          f"constructed cases (N = {THETA_N}, n_min = {THETA_BASE.n_min}, C_min = {THETA_BASE.c_min}): the outcome of "
          "each case and the smallest number of flags that signals a group event when all twelve devices "
          "are current.", "",
          "| theta | m_min | Case A (n=10, m=4) | Case B (n=4, m=3) | Case C (n=10, m=1) | Flags needed at n=12 |",
          "|---|---|---|---|---|---|"]
    for r in res["theta"]:
        L.append(f"| {r['theta']} | {r['m_min']} | {r['case_A']} | {r['case_B']} | {r['case_C']} | "
                 f"{r['flags_needed_n12']} |")
    L += ["", "n/d: not detected in any run (the stopped device stays shown as current). Device range: "
          "smallest and largest detection delay of an individual stopped device over all runs.", ""]
    return "\n".join(L)
