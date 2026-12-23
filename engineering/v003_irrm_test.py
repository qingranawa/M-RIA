"""Behavioral checks for IRRM's isolated synthetic operation interface."""
import copy
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import unittest

from engineering import v003_irrm as irrm

ROOT = Path(__file__).resolve().parent.parent


class FrozenReplay(unittest.TestCase):
    def test_frozen_archive_replays_precisely_and_exposes_real_rule(self):
        result = irrm.irrm_adapter({"operation": "explain", "fixture": "rp004-example"})
        self.assertEqual((result["H"], result["K"], result["FS"]), (1, -1, 1))
        self.assertEqual(result["gate_trace"]["H"][0], {"id": "H01", "state": 1, "fact": "H0", "requires": []})
        self.assertEqual(result["gate_trace"]["K"][-1],
                         {"id": "K03", "state": -1, "fact": "K2", "requires": ["population", "exposure"]})
        self.assertEqual(result["arms"]["A"]["iri_bounds"], ["555/8", "615/8"])
        self.assertEqual(result["arms"]["A"]["comparison"], "STRADDLES")
        self.assertEqual(result["arms"]["A"]["G1"], "D")
        self.assertEqual(result["arms"]["A"]["rule"], "DR03")
        self.assertEqual(result["arms"]["C"]["iri_bounds"], ["4075/64", "4675/64"])
        self.assertEqual(result["arms"]["D"]["calibration"], "UNCALIBRATED_DEMO")
        self.assertIn("S01", result["arms"]["B"]["unknown_indicators"])
        self.assertEqual(result["provenance"]["archive_sha256"],
                         "1dc71e6116e1afd8d75da3b3174e3c9808072b6fb1c7b1c20cf5a53dc12fe625")
        self.assertEqual(result["provenance"]["run_sha256"],
                         "094b2eae336dfa53588037306141727c10eb6a344bae5cace31496a4f80db616")
        self.assertEqual(result["status"], "SYNTHETIC_CANDIDATE_ONLY")
        self.assertIs(result["authorized_for_real_use"], False)
        self.assertIsNone(result["operational_arm"])

    def test_exact_threshold_edges_and_missing_are_distinct(self):
        for bounds, expected in ((("70", "70"), "AT_OR_ABOVE"),
                                 (("69", "70"), "STRADDLES"),
                                 (("208/3", "209/3"), "BELOW"),
                                 (None, "UNAVAILABLE")):
            self.assertEqual(irrm.interval_comparison(bounds, "70"), expected)
        with self.assertRaises(ValueError):
            irrm.interval_comparison(("71", "70"), "70")

    def test_sensitivity_replays_control_and_changed_annotation(self):
        result = irrm.irrm_adapter({"operation": "sensitivity", "fixture": "p01-misclassified"})
        self.assertEqual(result["annotation"]["fact_id"], "p-Q3")
        self.assertEqual(result["annotation"]["source_value"], 1)
        self.assertEqual(result["annotation"]["engine_annotation_value"], 0)
        self.assertEqual(result["p01_score_delta"], -1)
        self.assertEqual(result["threshold"], "70")
        self.assertIs(result["authorized_for_real_use"], False)
        self.assertEqual(result["arms"]["A"]["delta_lower"], "0")
        self.assertEqual(result["arms"]["A"]["delta_upper"], "0")
        self.assertIs(result["arms"]["A"]["decision_changed"], False)
        for name in "BCD":
            row = result["arms"][name]
            self.assertEqual((row["before"]["G1"], row["after"]["G1"]), ("A", "E"))
            self.assertLess(Fraction(row["delta_lower"]), 0)
            self.assertLess(Fraction(row["delta_upper"]), 0)
        self.assertNotEqual(result["provenance"]["baseline"]["run_sha256"],
                            result["provenance"]["misclassified"]["run_sha256"])


class Rehearsal(unittest.TestCase):
    def setUp(self):
        self.drill = irrm.ReviewDrill()
        self.model = "synthetic-calibration-model-1"
        self.reference = "synthetic-calibration-reference-1"
        self.validation = "synthetic-validation-model-1"
        self.case = "synthetic-calibration-case-01"
        self.other_case = "synthetic-validation-case-01"

    def test_assignment_scope_and_role_views(self):
        view = self.drill.view(self.model, self.case)
        self.assertIn(view["phase"], ("A", "B"))
        ref = self.drill.view(self.reference, self.case)
        self.assertEqual(ref["phase"], "REFERENCE")
        self.assertEqual(set(ref), {"case", "phase", "evidence", "status", "authorized_for_real_use"})
        self.assertEqual({row["case"] for row in self.drill.tasks(self.model)}, {self.case})
        with self.assertRaises(PermissionError):
            self.drill.view(self.reference, self.other_case)
        with self.assertRaises(PermissionError):
            self.drill.view(self.validation, self.case)
        with self.assertRaises(PermissionError):
            self.drill.summary(self.model)
        with self.assertRaises(PermissionError):
            self.drill.tasks("unrecognized")
        self.assertEqual(self.drill.summary(irrm.CUSTODIAN)["accepted"], 0)

    def test_first_submission_is_not_revealed_and_duplicate_cannot_advance(self):
        first = self.drill.view(self.model, self.case)
        opposite = "B" if first["phase"] == "A" else "A"
        with self.assertRaises(ValueError):
            self.drill.submit(self.model, self.case, opposite, "SUPPORT")
        with self.assertRaises(ValueError):
            self.drill.submit(self.model, self.case, first["phase"], "arbitrary observation")
        self.assertEqual(self.drill.view(self.model, self.case), first)
        self.drill.submit(self.model, self.case, first["phase"], "SUPPORT")
        second = self.drill.view(self.model, self.case)
        self.assertEqual(second["phase"], opposite)
        self.assertNotIn("SUPPORT", json.dumps(second))
        with self.assertRaises(ValueError):
            self.drill.submit(self.model, self.case, first["phase"], "OPPOSE")
        self.assertEqual(self.drill.view(self.model, self.case), second)
        self.drill.submit(self.model, self.case, opposite, "INSUFFICIENT")
        self.assertIsNone(self.drill.view(self.model, self.case))
        self.assertIsNotNone(self.drill.view(self.reference, self.case))

    def test_parallel_duplicate_is_not_accepted_twice(self):
        phase = self.drill.view(self.reference, self.case)["phase"]

        def submit():
            try:
                self.drill.submit(self.reference, self.case, phase, "INSUFFICIENT")
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(lambda _: submit(), range(2))), [False, True])
        self.assertEqual(self.drill.summary(irrm.CUSTODIAN)["accepted"], 1)

    def test_custodian_needs_complete_cohorts_before_sealing_only_rehearsal(self):
        with self.assertRaises(ValueError):
            self.drill.seal(irrm.CUSTODIAN)
        with self.assertRaises(PermissionError):
            self.drill.seal(self.model)
        self.assertIs(self.drill.summary(irrm.CUSTODIAN)["sealed"], False)
        report = irrm.irrm_adapter({"operation": "rehearse", "fixture": "rp005-complete"})
        self.assertEqual((report["expected"], report["accepted"], report["real_reviewers"]), (18, 18, 0))
        self.assertEqual(report["queues"]["calibration"]["accepted"], 9)
        self.assertEqual(report["queues"]["validation"]["accepted"], 9)
        self.assertEqual(set(report["queues"]["calibration"]["model_orders"]), {"AB", "BA"})
        self.assertIs(report["sealed"], True)
        self.assertIs(report["authorized_for_real_use"], False)
        self.assertIs(report["gj1_passed"], False)
        self.assertIs(report["m05e_started"], False)
        receipt = copy.deepcopy(report)
        digest = receipt.pop("receipt_sha256")
        data = json.dumps(receipt, ensure_ascii=True, allow_nan=False, sort_keys=True,
                          separators=(",", ":")).encode("ascii")
        self.assertEqual(sha256(data).hexdigest(), digest)


class EntryPoint(unittest.TestCase):
    def test_allowlist_rejects_private_input_and_mapping_subclasses(self):
        class Mapping(dict):
            pass

        for invalid in (None, [],
                        Mapping(operation="explain", fixture="rp004-example"),
                        {"operation": "explain", "fixture": "private.csv"},
                        {"operation": "explain", "fixture": []},
                        {"operation": "sensitivity", "fixture": "rp004-example"},
                        {"operation": "explain", "fixture": "rp004-example",
                         "data_classification": "real", "path": "private.csv"}):
            with self.assertRaises(ValueError) as ctx:
                irrm.irrm_adapter(invalid)
            self.assertNotIn("private.csv", str(ctx.exception))

    def test_cli_reports_candidate_without_echoing_rejected_input(self):
        command = [sys.executable, "-B", "-m", "engineering.v003_irrm"]
        valid = subprocess.run([*command, "explain"], cwd=ROOT, capture_output=True, check=True)
        report = json.loads(valid.stdout)
        self.assertEqual(report["arms"]["A"]["rule"], "DR03")
        self.assertIs(report["authorized_for_real_use"], False)
        for extra in (["explain", "--private", "never-echo-private-detail"],
                      ["never-echo-private-detail"]):
            rejected = subprocess.run([*command, *extra], cwd=ROOT, capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertNotIn(b"never-echo-private-detail", rejected.stdout + rejected.stderr)

    def test_optimized_outer_runtime_refuses_candidate_evaluation(self):
        command = [sys.executable, "-OO", "-B", "-m", "engineering.v003_irrm", "explain"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)


if __name__ == "__main__":
    unittest.main()
