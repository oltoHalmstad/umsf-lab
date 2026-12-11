# Evaluation of the evidence-state rule (releases 1.3.0 and 1.3.1)

This page documents the analyses added in Incident Lab 1.3.0 for the revised SoftwareX paper
(Table 5 and the sensitivity analysis). Everything here is computed by the `umsf_eval` package,
which sits beside the unchanged `umsf_dataset` 1.0.0 core.

```bash
cd incident-lab
PYTHONPATH=src python3 -m umsf_eval evaluate --out results/evaluation   # about 20 s
PYTHONPATH=src python3 -m umsf_eval benchmark --out results/benchmark   # several minutes
PYTHONPATH=src python3 -m umsf_eval gate --N 12 --n 4 --m 3            # -> insufficient_group_evidence
PYTHONPATH=src python3 -m unittest tests.test_umsf_eval
```

## 1. What is compared

Streams are derived from the released synthetic incident scenario (two sites, 12 personnel devices
at 10 s cadence, 30 min) and replayed at 30 one-minute receipt-time cutoffs per site, with five
seeds (20261014 to 20261018). Each seed regenerates the scenario and draws the perturbations.

| Scenario | Definition | Device-cutoffs per run |
|---|---|---|
| S1 | Reference stream: device A03 falls silent at minute 8; device A02 has a buffered outage | 360 |
| S2 | S1 + 10-min outage of one randomly drawn gateway from minute 8; the newest 30 records per device are delivered at reconnection, older ones are evicted | 360 |
| S3 | S2 + two randomly drawn devices behind that gateway stop measuring at minute 9 | 360 |
| S4 | S3 + one additional rostered device, in a randomly drawn zone, that never reports | 390 (13 devices) |

Configurations, all using the newest measurement received by the cutoff:

| Config | Shown as current | Coverage denominator |
|---|---|---|
| C1 | last received value | devices that have reported |
| C2 | last received value | roster |
| C3(h) | newest received measurement at most h old (`physio_current_state`) | roster |

A display of the last value with its age (baseline B) carries the same information as C3. A reader
who discounts values older than *a* seconds reproduces C3(h = *a*), and a reader who ignores the age
reproduces C2. The sweep over h (20, 30, 60, 120, 300 s) therefore characterises baseline B for any
reader threshold; what C3 adds is that the threshold is declared, applied to every device in the
same way, and replayable.

## 2. Ground truth that does not depend on h

A device is *sensing* at cutoff t if it took a measurement in (t − 20 s, t] (two sampling
intervals), whether or not that measurement has arrived. This is taken from the scenario script,
not from the rule under test. Metrics:

* **Stale-as-current (verification check).** Shown as current although the newest received
  measurement is more than 60 s old or absent. C3(60) satisfies this by construction; the row
  verifies the implementation, it is not evidence of benefit.
* **False current.** Shown as current while the device is not sensing.
* **Withheld.** Sensing but not shown as current (the cost of conservatism during delays).
* **Coverage error.** |coverage − true sensing fraction of the roster|, mean over site-cutoffs.
* **Stops detected / detection delay.** For each device that stops (A03; in S3–S4 also the two
  stopped devices), whether and how soon after its last measurement it is no longer shown as current.
  `detection_delay_s` is the mean per run; `detection_delay_device_min_s` and `_max_s` (1.3.1) give
  the range over individual stopped devices. For C3 with h ≤ 60 s the scenario means are 30–70 s and
  the individual delays 10–70 s; for h = 300 s they are 270–310 s and 250–310 s.
* **Gate errors.** The evidence part of the group gate, n ≥ n_min and n/N ≥ C_min, evaluated per
  site-cutoff with n = devices shown as current, compared with the same gate evaluated with
  n = devices sensing. *False open*: the gate admits a group conclusion that the true coverage would
  not support. *False closed*: the reverse.

The full tables are in `results/evaluation/REPORT.md`, with per-run values in `runs.csv`.

C1 and C2 keep showing the last value of every device that has reported at least once, so a device
that stops stays "current" for the rest of the run. The extra device of S4 never reports: it is
absent from C1's denominator, counted as not current by C2 and C3, and has no detection delay.

**theta and m_min (1.3.1).** These parameters act on persistent individual flags, which the
decision-support module computes and the stream scenarios do not contain. Their effect is shown on
the constructed cases of paper Table 4 (N = 12, n_min = 6, C_min = 0.70) in
`theta_sensitivity.csv`: case B stays *insufficient evidence* for every theta and m_min, because
coverage, not the event condition, decides it; case C stays *no group event*; case A (4 flags among
10 current devices) is a possible group event for theta ≤ 0.4 and not for theta = 0.5. With all
twelve devices current, max(m_min, ceil(theta·12)) = 3, 4, 5 and 6 flags are needed for theta = 0.2,
0.3, 0.4 and 0.5 (m_min = 4 binds only at theta = 0.2).

## 3. Thresholds: rationale and adaptation

| Parameter | Default | Rationale | Where to change it |
|---|---|---|---|
| Freshness horizon h | 60 s | Six sampling intervals at 10 s cadence: up to five consecutive lost packets are tolerated before a device stops being current. Same horizon as the 60 s window of the earlier studies. | `freshness_s` argument of `physio_current_state`; Agent Lab policy `freshness_s.personnel_observation` |
| n_min | 6 (illustrative) | An absolute minimum, so that a small roster cannot open the gate with a few devices | Agent Lab policy `group_rule.n_min` |
| C_min | 0.70 | With N = 12, at least ceil(0.70 × 12) = 9 current devices are required, so C_min, not n_min, binds | `group_rule.c_min` |
| m_min | 3 | A group event is never raised from one or two persons; individual flags stay visible for individual review | `group_rule.m_min` |
| θ | 0.30 | With 9–12 current devices, 3–4 flags are required: max(m_min, ceil(θn)) | `group_rule.theta` |

The values are illustrative, not clinical or operational. A facility should choose h from its
sampling interval and the number of packet losses it is prepared to tolerate, and n_min, C_min,
m_min and θ from its roster sizes and the smallest group it wants to alarm on. The evaluation in
Section 1 and `python -m umsf_eval gate` show the effect of a choice before it is used. Note that
the Agent Lab default policy uses development values (n_min 3, C_min 0.70, m_min 2, θ 0.5) for its
demonstration scenario; the paper's illustrative values are given above.

## 4. As-of query and scalability

`physio_current_state` receives every stored record and scans it, so its time grows linearly with
history. `umsf_eval.asof.physio_current_state_indexed` adds the index
`physio_asof (site_id, device_id, measured_ts, received_ts)` and, for each rostered device, walks
back from the cutoff to the newest measurement received by then. It returns identical states
(checked by the tests and by every benchmark run). Benchmark results for streams of 2,024 to 200,000
records are in `results/benchmark/asof_benchmark.csv` with the machine description in
`asof_benchmark.json`. Further scaling options, not implemented: one store per site or per day,
periodic snapshots of the per-device latest state, and moving from SQLite to a server database for
many concurrent writers.
