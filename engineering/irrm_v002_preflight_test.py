"""Regression and negative cases for the candidate synthetic replay adapter."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from engineering import irrm_v002_preflight as audit

ROOT = Path(__file__).resolve().parent.parent


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = audit.build_fixture_context()
        cls.addClassCleanup(cls.context.close)
        cls.report = cls.context.calibrate()
        cls.expected = cls.context.expected()

    def test_frozen_replay_and_accounting(self):
        result = audit.check_calibration(self.report, self.expected)
        self.assertEqual(result["coverage"]["resolved"], 8)
        self.assertEqual(result["excluded"], {
            "config_blocked": 1, "return_M2_excluded": 0,
            "reference_unresolved": 1, "not_in_compliant_set": 0,
        })
        self.assertEqual(result["enrolled"], 10)
        self.assertTrue(result["baseline_iri5_matches_C"])
        self.assertEqual(result["candidate_ids"], ["synthetic-iri5-70", "synthetic-iri7-70"])

    def reject(self, transform, message):
        report = copy.deepcopy(self.report)
        transform(report)
        with self.assertRaisesRegex(ValueError, message):
            audit.check_calibration(report, self.expected)

    def test_reject_changed_case_and_loss(self):
        self.reject(lambda r: r["candidate_results"][0]["metrics"]["cases"][0].update(cluster_id="fake"),
                    "candidate table")
        self.reject(lambda r: r["candidate_results"][0]["metrics"].update(mean_loss="0"),
                    "candidate table")

    def test_reject_candidate_order_or_wrong_selected(self):
        self.reject(lambda r: r["candidate_results"].reverse(), "candidate table")
        self.reject(lambda r: r.update(selected=None), "selection")

    def test_reject_false_denominator_or_minimum(self):
        self.reject(lambda r: r["coverage"].update(resolved=9), "coverage")
        self.reject(lambda r: r.update(minimum_met=1), "minimum")
        self.reject(lambda r: r["excluded"].update(config_blocked=0), "exclusions")

    def test_reject_mismatched_snapshot_or_real_mode_even_with_exact_table(self):
        self.reject(lambda r: r.update(manifest_sha256="0"*64), "input")
        self.reject(lambda r: r.update(mode="REAL_PILOT"), "synthetic")
        self.reject(lambda r: r["M5_report"]["case_details"].clear(), "M5 report")

    def test_reject_changed_chronology_and_cost_binding(self):
        self.reject(lambda r: r.update(report_version=True), "report version")
        self.reject(lambda r: r.update(report_completed_at="2026-01-02T00:00:00Z"), "report completed time")
        self.reject(lambda r: r["cost_heads"].pop("cal-06"), "cost heads")

    def test_empty_eligible_pair_is_not_agreement(self):
        empty = audit._four_arm_readout(self.context.pilot, [], 2)
        for metrics in empty["pairs"].values():
            self.assertEqual(metrics, {"paired": 0, "unavailable": 2,
                                       "agreement_on_available": None, "transitions": {}})

    def test_minimum_bound_blocks_selection_and_frozen_order_breaks_ties(self):
        plan = copy.deepcopy(self.context.plan)
        plan["minimum"]["calibration"]["resolved"] = 9
        prepared = self.context.expected(plan=plan)
        result = audit.check_calibration(self.context.calibrate(plan=plan), prepared)
        self.assertIsNone(result["synthetic_selected_candidate"])
        self.assertFalse(result["minimum_met"])
        plan["minimum"]["calibration"]["resolved"] = 3
        plan["candidates"][1] = dict(plan["candidates"][0], id="synthetic-duplicate-for-tie-test")
        result = audit.check_calibration(self.context.calibrate(plan=plan), self.context.expected(plan=plan))
        self.assertEqual(result["synthetic_selected_candidate"], plan["candidates"][0]["id"])

    def test_four_arm_record_preserves_block_and_joint_denominators(self):
        details = self.expected["replay"]
        blocked = next(row for row in details if row["arms"]["C"]["status"] != "VALID")
        self.assertEqual(blocked["arms"]["A"]["status"], "VALID")
        self.assertIsNone(blocked["arms"]["C"]["G1"])
        self.assertIsNone(blocked["arms"]["D"]["bounds"])
        paired = self.expected["four_arm"]["pairs"]
        self.assertEqual(paired["CD"]["paired"], 9)
        self.assertEqual(paired["CD"]["unavailable"], 1)
        self.assertEqual(sum(paired["CD"]["transitions"].values()), 9)
        self.assertTrue(self.expected["four_arm"]["D_uncalibrated"])

    def test_cli_no_input_and_never_authorizes(self):
        cmd = [sys.executable, "-B", "-m", "engineering.irrm_v002_preflight"]
        out = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, encoding="utf-8")
        data = json.loads(out.stdout)
        self.assertEqual(data["mode"], "SYNTHETIC_TOOL_TEST")
        self.assertEqual(data["actual_authorization"], "NOT_ESTABLISHED")
        self.assertFalse(data["authorized_for_real_use"])
        self.assertEqual(data["real_cases"], 0)
        self.assertEqual(data["real_reviewers"], 0)
        self.assertEqual(data["gj1"], "NOT_STARTED")
        self.assertEqual(data["gj2"], "NOT_STARTED")
        self.assertEqual(data["gj3"], "NOT_STARTED")
        self.assertGreater(len(data["manual_gates"]), 4)
        invalid = subprocess.run([*cmd, "--manifest", "private.json"], cwd=ROOT, capture_output=True)
        self.assertNotEqual(invalid.returncode, 0)
        optimized = subprocess.run([sys.executable, "-OO", *cmd[1:]], cwd=ROOT, capture_output=True)
        self.assertNotEqual(optimized.returncode, 0)
