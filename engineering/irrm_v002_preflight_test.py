"""Regression and negative cases for the candidate synthetic replay adapter."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from engineering import irrm_v002_preflight as audit

ROOT = Path(__file__).resolve().parent.parent


def load_tests(loader, tests, pattern):
    # The dual-platform construction suite names this module explicitly.
    from engineering import irrm_order_design_test

    tests.addTests(loader.loadTestsFromModule(irrm_order_design_test, pattern=pattern))
    ai_fixture_dir = ROOT / "modules" / "IRRM" / "research" / "AI-evidence-track" / "v0.1"
    ai_controls = unittest.TestLoader().discover(
        str(ai_fixture_dir), pattern="test_synthetic_blind_controls.py"
    )
    if not ai_controls.countTestCases():
        raise RuntimeError("missing IRRM synthetic AI-blind control tests")
    tests.addTests(ai_controls)
    return tests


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


class LockedValidationReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from engineering import irrm_m6_validation_replay as validation

        cls.validation = validation
        cls.context = audit.build_fixture_context()
        cls.addClassCleanup(cls.context.close)
        cls.bundle = cls.validation.replay(cls.context)

    def test_frozen_validation_reports_enrollment_and_matches_replay(self):
        result = self.bundle["independent"]
        self.assertEqual(result["enrolled"], 10)
        self.assertEqual(result["coverage"]["resolved"], 8)
        self.assertEqual(result["excluded"], {
            "config_blocked": 1, "return_M2_excluded": 0,
            "reference_unresolved": 1, "not_in_compliant_set": 0,
        })
        self.assertEqual(result["validation_rates"]["resolved_coverage"], "4/5")
        self.assertEqual(len(result["cluster_sensitivity"]), 10)
        complete = self.validation.check_report(self.bundle["frozen"], result)
        self.assertTrue(complete)
        self.assertEqual(result["selected"]["id"], self.bundle["selected_in_calibration"])

    def test_tampered_denominators_semantics_and_source_digests_are_rejected(self):
        for field, mutate in (
            ("coverage", lambda r: r["coverage"].update(resolved=9)),
            ("excluded", lambda r: r["excluded"].update(config_blocked=0)),
            ("validation_rates", lambda r: r["validation_rates"].update(pending_on_reject_rate="changed")),
            ("selected_metrics", lambda r: r["selected_metrics"]["cases"][0]["prediction"].update(G1="D")),
            ("baseline_C", lambda r: r["baseline_C"]["cases"][0].update(cluster_id="unbound")),
            ("selection_lock_sha256", lambda r: r.update(selection_lock_sha256="f" * 64)),
            ("release_status", lambda r: r.update(release_status="APPROVED")),
            ("numeric_criteria_met", lambda r: r.update(numeric_criteria_met=1)),
        ):
            with self.subTest(field=field):
                report = copy.deepcopy(self.bundle["frozen"])
                mutate(report)
                with self.assertRaisesRegex(ValueError, field):
                    self.validation.check_report(report, self.bundle["independent"])

    def test_independent_replay_rejects_shared_frozen_loss_classification_fault(self):
        from unittest.mock import patch

        compare = self.context.pilot.compare

        def relabel_pending(prediction, reference):
            category = compare(prediction, reference)
            if category == "uncertainty_or_investigation_difference":
                return "startup_authorization_difference"
            return category

        # No frozen bytes are edited. The production-path mutation leaves the
        # five ratios alone while changing the reasons of the existing cases.
        with patch.object(self.context.pilot, "compare", relabel_pending):
            with self.assertRaisesRegex(ValueError, "selected_metrics mismatch"):
                self.validation.replay(self.context)

    def test_all_25_ordered_decisions_keep_separate_loss_categories(self):
        from fractions import Fraction

        expected = {
            "exact": {"AA", "BB", "CC", "DD", "EE"},
            "discordant_approval": {"AE", "BE"},
            "discordant_rejection": {"EA", "EB"},
            "uncertainty_or_investigation_difference": {
                "AC", "AD", "BC", "BD", "CA", "CB", "CD", "CE",
                "DA", "DB", "DC", "DE", "EC", "ED",
            },
            "startup_authorization_difference": {"AB", "BA"},
        }
        all_codes = [p + r for p in "ABCDE" for r in "ABCDE"]
        literal_category = {code: category for category, codes in expected.items() for code in codes}
        report = getattr(self.validation, "_comparison_metrics", None)
        self.assertTrue(callable(report), "independent report comparison is unavailable")
        rows = [
            ({"case_id": code, "cluster_id": code, "group": "fixture", "reference_consensus": code[1]},
             {"bounds": [Fraction(0), Fraction(1)], "I": 0, "V08": 0, "V": 0, "G1": code[0]})
            for code in all_codes
        ]
        losses = dict(zip(expected, map(Fraction, (0, "1/3", "2/5", "3/7", "4/11"))))
        actual = report(self.context.pilot, rows, losses, lambda record: record)
        self.assertEqual(actual["n"], 25)
        self.assertEqual(actual["counts"], {category: len(codes) for category, codes in expected.items()})
        self.assertEqual(actual["decision_to_reference"], {p + ">" + r: 1 for p, r in all_codes})
        self.assertEqual([(row["case_id"], row["difference"]) for row in actual["cases"]],
                         [(code, literal_category[code]) for code in all_codes])
        self.assertEqual({p + r: self.context.pilot.compare(p, r) for p, r in all_codes},
                         literal_category)
        self.assertEqual(actual["loss_total"], "1352/165")
        self.assertEqual(actual["mean_loss"], "1352/4125")
        empty = report(self.context.pilot, [], losses, lambda record: record)
        self.assertEqual(empty, {"n": 0, "counts": {}, "decision_to_reference": {}, "cases": [],
                                 "loss_total": "0", "mean_loss": None})

    def test_exact_rates_keep_separate_denominators_and_c_d(self):
        pairs = (("A", "E"), ("B", "C"), ("E", "A"), ("E", "D"), ("C", "C"))
        metrics = self.validation.rates_from_pairs(pairs, enrolled=8)
        self.assertEqual(metrics["relative_approval_rate"], "1/2")
        self.assertEqual(metrics["relative_rejection_rate"], "1/2")
        self.assertEqual(metrics["pending_on_approve_rate"], "1/2")
        self.assertEqual(metrics["pending_on_reject_rate"], "1/2")
        self.assertEqual(metrics["resolved_coverage"], "5/8")
        only_approve = self.validation.rates_from_pairs((("A", "C"),), enrolled=2)
        self.assertIsNone(only_approve["relative_approval_rate"])
        self.assertIsNone(only_approve["pending_on_reject_rate"])

    def test_exact_boundary_pass_empty_class_fail_and_no_all_pending_escape(self):
        criteria = self.context.plan["validation_criteria"]
        metrics = self.validation.rates_from_pairs((("A", "C"), ("B", "B"), ("E", "E")), enrolled=6)
        result = self.validation.numeric_checks(metrics, "1/3", {
            **criteria, "max_pending_on_approve_rate": "1/2", "max_mean_loss": "1/3",
        }, minimum_met=True)
        self.assertTrue(all(result.values()))
        results = self.validation.numeric_checks(
            self.validation.rates_from_pairs((("E", "D"),), enrolled=1),
            "1", criteria, minimum_met=False,
        )
        self.assertFalse(results["minimum_met"])
        self.assertFalse(results["pending_on_reject_rate"])
        self.assertFalse(results["pending_on_approve_rate"])
        self.assertFalse(results["relative_rejection_rate"])

    def test_cluster_omission_counts_enrollment_not_only_resolved(self):
        sensitivity = self.validation.cluster_sensitivity(
            {"a": "cluster1", "b": "cluster1", "c": "cluster2", "x": "cluster2", "y": "cluster3"},
            {"a": ("A", "C", "A"), "b": ("B", "B", "C"), "c": ("E", "E", "E")},
        )
        dropped = {row["omitted_cluster"]: row for row in sensitivity}
        self.assertEqual(dropped["cluster1"]["remaining_enrolled"], 3)
        self.assertIsNone(dropped["cluster1"]["candidate_rates"]["relative_rejection_rate"])
        self.assertEqual(dropped["cluster2"]["remaining_enrolled"], 3)
        self.assertEqual(dropped["cluster2"]["candidate_rates"]["resolved_coverage"], "2/3")
        self.assertIsNone(dropped["cluster2"]["candidate_rates"]["pending_on_reject_rate"])
        self.assertEqual(dropped["cluster3"]["baseline_rates"]["resolved_coverage"], "3/4")

    def test_clis_are_built_in_constructed_only_and_never_authorizing(self):
        cmd = [sys.executable, "-B", "-m", "engineering.irrm_m6_validation_replay"]
        process = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, encoding="utf-8")
        output = json.loads(process.stdout)
        self.assertEqual(output["mode"], "SYNTHETIC_TOOL_TEST")
        self.assertEqual(output["release_status"], "NOT_AUTHORIZED")
        self.assertEqual(output["real_cases"], 0)
        self.assertEqual(output["real_reviewers"], 0)
        self.assertFalse(output["parameter_lock_authorized"])
        self.assertFalse(output["gj2_decided"])
        self.assertFalse(output["gj3_decided"])
        again = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(process.stdout.encode("utf-8"), again.stdout.replace(b"\r\n", b"\n"))
        no_input = subprocess.run([*cmd, "--manifest", "private.json"], cwd=ROOT, capture_output=True)
        self.assertNotEqual(no_input.returncode, 0)
