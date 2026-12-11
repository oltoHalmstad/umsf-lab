"""Tests for the 1.3.0 evaluation extensions (umsf_eval)."""

import os
import tempfile
import unittest

from umsf_dataset.store import Store
from umsf_dataset.summaries import physio_current_state
from umsf_dataset.synth import incident as inc
from umsf_dataset.timeutil import from_epoch, to_epoch

from umsf_eval import evidence_eval as ev
from umsf_eval.asof import physio_current_state_indexed, query_plan
from umsf_eval.gate import (GROUP_EVENT, INSUFFICIENT, NO_GROUP_EVENT, NO_ROSTER, GateParams,
                            group_outcome, min_current_required, min_flags_required)

P = GateParams(n_min=6, c_min=0.70, m_min=3, theta=0.30)


class TestGate(unittest.TestCase):
    def test_table4_cases_are_distinguished(self):
        # Table 4: A possible group event, B insufficient evidence, C adequate coverage, no group event
        self.assertEqual(group_outcome(10, 4, 12, P), GROUP_EVENT)
        self.assertEqual(group_outcome(4, 3, 12, P), INSUFFICIENT)
        self.assertEqual(group_outcome(10, 1, 12, P), NO_GROUP_EVENT)

    def test_theta_sensitivity(self):
        from umsf_eval.evidence_eval import theta_sensitivity
        rows = {(r["theta"], r["m_min"]): r for r in theta_sensitivity()}
        self.assertEqual(len(rows), 12)
        for r in rows.values():
            # coverage, not theta, decides case B; case A has 4 flags of 10
            self.assertEqual(r["case_B"], INSUFFICIENT)
            self.assertEqual(r["case_C"], NO_GROUP_EVENT if r["m_min"] > 1 else r["case_C"])
        self.assertEqual(rows[(0.3, 3)]["case_A"], GROUP_EVENT)
        self.assertEqual(rows[(0.3, 3)]["flags_needed_n12"], 4)
        self.assertEqual(rows[(0.5, 3)]["case_A"], NO_GROUP_EVENT)
        self.assertEqual(rows[(0.5, 2)]["flags_needed_n12"], 6)

    def test_no_roster(self):
        self.assertEqual(group_outcome(0, 0, 0, P), NO_ROSTER)
        self.assertEqual(group_outcome(3, 1, None, P), NO_ROSTER)

    def test_integer_reformulation(self):
        for N in range(1, 16):
            for n in range(0, N + 1):
                for m in range(0, n + 1):
                    out = group_outcome(n, m, N, P)
                    opened = n >= min_current_required(N, P)
                    self.assertEqual(out != INSUFFICIENT, opened)
                    if opened:
                        self.assertEqual(out == GROUP_EVENT, m >= min_flags_required(n, P))

    def test_invalid_counts(self):
        with self.assertRaises(ValueError):
            group_outcome(5, 6, 12, P)


class TestAsof(unittest.TestCase):
    def test_indexed_equals_release_function(self):
        g = inc.generate()
        rosters = inc.rosters()
        with tempfile.TemporaryDirectory() as d:
            st = Store(os.path.join(d, "s.sqlite"))
            for r in g["physio"]:
                st.ingest_record(r, "physio")
            st.commit()
            t0 = to_epoch(inc.T0)
            for c in range(0, inc.DURATION_S + 61, 60):
                at = from_epoch(t0 + c)
                for site, ro in rosters.items():
                    a = physio_current_state(st.records("physio"), ro, at)
                    b = physio_current_state_indexed(st, ro, at)
                    self.assertEqual(a, b, (site, c))
            self.assertIn("physio_asof", query_plan(st))
            st.close()

    def test_quarantined_identity_excluded(self):
        g = inc.generate()
        ro = inc.rosters()["SITE-A"]
        with tempfile.TemporaryDirectory() as d:
            st = Store(os.path.join(d, "s.sqlite"))
            recs = [r for r in g["physio"] if r["site_id"] == "SITE-A"]
            for r in recs:
                st.ingest_record(r, "physio")
            last = max((r for r in recs if r["device_id"] == "A01"), key=lambda r: r["measured_at"])
            bad = dict(last, hr_bpm=(last["hr_bpm"] or 0) + 1)
            self.assertEqual(st.ingest_record(bad, "physio"), "conflict")
            st.commit()
            at = from_epoch(to_epoch(inc.T0) + inc.DURATION_S + 5)
            self.assertEqual(physio_current_state(st.records("physio"), ro, at),
                             physio_current_state_indexed(st, ro, at))
            st.close()


class TestEvidenceEval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = ev.run(None, n_seeds=2)
        cls.by = {(r["scenario"], r["config"], r["h_s"]): r for r in cls.res["summary"]}

    def test_device_cutoffs(self):
        for s in ("S1", "S2", "S3"):
            self.assertEqual(self.by[(s, "C3", 60)]["device_cutoffs_mean"], 360)
        self.assertEqual(self.by[("S4", "C3", 60)]["device_cutoffs_mean"], 390)

    def test_verification_check(self):
        for s in ev.SCENARIOS:
            self.assertEqual(self.by[(s, "C3", 60)]["stale_as_current_mean"], 0)
            self.assertEqual(self.by[(s, "C3", 60)]["false_current_mean"], 0)

    def test_last_value_never_detects_stops(self):
        for s in ev.SCENARIOS:
            for c in ("C1", "C2"):
                self.assertEqual(self.by[(s, c, "inf")]["stops_detected_mean"], 0)
                self.assertEqual(self.by[(s, c, "inf")]["withheld_mean"], 0)
            self.assertEqual(self.by[(s, "C3", 60)]["stops_detected_mean"],
                             self.by[(s, "C3", 60)]["stopped_devices_mean"])

    def test_s4_superset_of_s3(self):
        for c, h in (("C1", "inf"), ("C2", "inf"), ("C3", 60)):
            self.assertEqual(self.by[("S4", c, h)]["false_current_mean"], self.by[("S3", c, h)]["false_current_mean"])
            self.assertEqual(self.by[("S4", c, h)]["withheld_mean"], self.by[("S3", c, h)]["withheld_mean"])

    def test_s1_reference_values(self):
        # values of the reference stream (identical for every seed)
        self.assertEqual(self.by[("S1", "C2", "inf")]["stale_as_current_mean"], 27)
        self.assertAlmostEqual(self.by[("S1", "C2", "inf")]["coverage_error_mean"], 0.0611, places=4)
        self.assertAlmostEqual(self.by[("S1", "C3", 60)]["coverage_error_mean"], 0.0139, places=4)
        self.assertEqual(self.by[("S1", "C3", 60)]["withheld_mean"], 5)


if __name__ == "__main__":
    unittest.main()
