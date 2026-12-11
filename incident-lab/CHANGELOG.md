# Changelog

## 1.3.1 — 2026-12-11 (sensitivity over theta; detection-delay ranges)

- `umsf_eval evaluate` also writes `theta_sensitivity.csv`: outcome of the constructed cases of
  paper Table 4 and the number of flags needed for a group event over theta in {0.2, 0.3, 0.4, 0.5}
  and m_min in {2, 3, 4}. theta and m_min act on persistent individual flags, which the stream
  scenarios S1–S4 do not contain, so their effect is shown on these cases.
- `configuration_comparison.csv` and `runs.csv` add the smallest and largest detection delay of an
  individual stopped device (`detection_delay_device_min_s`, `detection_delay_device_max_s`); the
  existing columns and all values are unchanged.
- One new test; 70 tests in total.

## 1.3.0 — 2026-12-10 (evaluation extensions)

Additions for the revised SoftwareX paper. The analytical core `umsf_dataset` 1.0.0, the notebook,
its embedded payload and all 66 retained original files are unchanged, so every 1.2.0 result and
the reference reproduction (25/25 rows) are unaffected.

- New package `umsf_eval` 1.3.0 (`PYTHONPATH=src python -m umsf_eval ...`):
  - `evaluate`: configuration comparison (C1 last value, C2 last value with roster denominator,
    C3 evidence-state rule) on scenarios S1–S4 with five seeds, against ground truth that does not
    depend on the freshness horizon; sweep over h = 20–300 s and over the gate parameters n_min and
    C_min. Results in `results/evaluation/`. This replaces the unreleased script behind Table 5 of
    the submitted paper; S4 now counts 390 device-cutoffs for its 13 rostered devices.
  - `benchmark`: ingestion and as-of query timing, full scan versus indexed query, with an
    identical-states check. Results in `results/benchmark/`.
  - `gate`: the three-valued group gate (insufficient evidence / possible group event / no group
    event under adequate coverage).
  - `umsf_eval.asof.physio_current_state_indexed`: as-of query with the index
    `physio_asof (site_id, device_id, measured_ts, received_ts)`; same output as
    `physio_current_state`, independent of the length of the history.
- 11 new tests (`tests/test_umsf_eval.py`); 69 tests in total.
- New documentation: `docs/EVALUATION.md` (design, metrics, threshold rationale and adaptation,
  scalability).

## 1.2.0 — 2026-10-14 (optimized, self-sufficient cells)

- Every analysis cell is self-sufficient: after the three setup cells it can be run alone, in any
  order, or after **Restart session**. Each cell starts with `from umsf_lab import *`; shared states
  (incident data, Study A/B, as-of replay, semantic/protocol/crypto checks, verification) are computed
  on first use and cached. Figures and the figure catalog persist on disk, so the export cell works
  whenever it is run and reports sections not yet executed.
- New readable runtime module `notebook/umsf_lab.py` (written by the notebook with `%%writefile`).
  The verified project is extracted once to `umsf_notebook_runs/project/` and reused while its
  payload and all 66 original hashes verify; re-running setup reloads the runtime and clears caches.
- Faster: full Run all ≈ 60 s instead of ≈ 92 s on the same machine. The as-of replay passes the core
  state functions only the per-device candidate they would select (18 s → 2 s, guarded by an
  equivalence check against unfiltered calls); the original test suite now runs concurrently with the
  reference reproduction and checks (30 s → 16 s); record validation runs once per record; the
  reference seed is reused in the seed study; repeated set/loop work is vectorized.
- Smaller: payload is an LZMA ZIP in Base85 (380 kB instead of 501 kB; notebook 616 kB instead of
  741 kB); the offline dashboard stores data column-wise (0.35 MB instead of 1.2 MB) with identical
  records, snapshots and events.
- Execution evidence now includes a per-cell isolation run (`results/VALIDATION_REPORT.json`).
- All result tables are byte-identical to release 1.1.0; the analytical core v1.0.0 is unchanged.

## 1.1.0 — 2026-10-14 (notebook edition)

- Add a standalone English Colab notebook with an embedded, hash-checked source/data payload.
- Add extensive visual analysis, explicit scientific interpretation and parameter experiments.
- Add a dependency-free interactive HTML incident explorer and PNG/SVG figure exports.
- Add isolated full-cell execution evidence, original test-suite execution and integrity inventories.
- Preserve the original v1.0.0 analytical core, example data, tests, licenses and author metadata.
- The notebook release version is 1.1.0; `umsf_dataset.__version__` remains 1.0.0.
