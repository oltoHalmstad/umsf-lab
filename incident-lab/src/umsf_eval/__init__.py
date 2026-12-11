"""UMSF Incident Lab evaluation extensions (releases 1.3.0 and 1.3.1).

Additive package next to the unchanged ``umsf_dataset`` 1.0.0 core. It adds

* ``umsf_eval.evidence_eval``: the configuration comparison and sensitivity analysis of the
  evidence-state rule against ground truth that does not depend on the freshness horizon
  (``python -m umsf_eval evaluate``);
* ``umsf_eval.asof``: an indexed as-of (current-state) query over the SQLite store that returns
  the same states as ``umsf_dataset.summaries.physio_current_state`` without scanning every
  record (``python -m umsf_eval benchmark``);
* ``umsf_eval.gate``: the three-valued coverage-aware group gate used in the paper.

The core modules of ``umsf_dataset`` are not modified, so the hash-checked notebook payload and the
reference reproduction (``python -m umsf_dataset reproduce``) are unaffected.

Research software only. All inputs are synthetic.
"""

__version__ = "1.3.1"
