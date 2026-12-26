import copy
import hashlib
import json
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path

from evidence_intake_preflight import InvalidPlan, preflight


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = {"schema": "IRRM-A1-INTAKE-1",
                     "purpose": "A1_TECHNICAL_PREPARATION",
                     "batch_id": "fixture", "cases": [
                         self.case("c1", "a", "calibration"),
                         self.case("v1", "b", "validation")]}

    def art(self, name, content):
        (self.root / name).write_bytes(content)
        return {"path": name, "sha256": hashlib.sha256(content).hexdigest()}

    def case(self, case_id, cluster_id, partition):
        return {"case_id": case_id,
                "cluster_id": cluster_id, "partition": partition,
                "kind": "synthetic_original", "target": "mathematical",
                "privacy_class": "non_personal", "permission": None,
                "source": self.art(case_id + "-input", ("fixture:" + case_id).encode()),
                "reference": {
                    "case_id": case_id,
                    "artifact": self.art(case_id + "-reference", ("reference:" + case_id).encode()),
                    "method": "deterministic_oracle",
                    "producer": "declared-oracle", "reviewer": "declared-evaluator"}}

    def evaluate(self, plan=None):
        data = json.dumps(self.plan if plan is None else plan).encode()
        return preflight(data, hashlib.sha256(data).hexdigest(), self.root)

    def test_ready_means_review_only(self):
        r = self.evaluate()
        self.assertEqual((r["planned_count"], r["ready_count"], r["blocked_count"]), (2, 2, 0))
        self.assertEqual(r["science_gate"], "NOT_ASSESSED")
        self.assertEqual(r["empirical_validation"], "NOT_ASSESSED")
        self.assertFalse(r["declarations_verified_externally"])

    def test_anchor_mismatch(self):
        with self.assertRaisesRegex(InvalidPlan, "PLAN_ANCHOR_MISMATCH"):
            preflight(json.dumps(self.plan).encode(), "0" * 64, self.root)

    def test_duplicate_json_keys(self):
        data = b'{"schema":1,"schema":2}'
        with self.assertRaisesRegex(InvalidPlan, "duplicate"):
            preflight(data, hashlib.sha256(data).hexdigest(), self.root)

    def test_duplicate_case_fails_plan(self):
        self.plan["cases"].append(copy.deepcopy(self.plan["cases"][0]))
        with self.assertRaisesRegex(InvalidPlan, "CASE_ID"):
            self.evaluate()

    def test_missing_source_retains_denominator(self):
        (self.root / "v1-input").unlink()
        r = self.evaluate()
        self.assertEqual((r["planned_count"], r["blocked_count"]), (2, 1))
        self.assertIn("SOURCE_ARTIFACT_MISSING", r["rows"][1]["issues"])

    def test_changed_bytes(self):
        (self.root / "v1-input").write_bytes(b"different")
        self.assertIn("SOURCE_ARTIFACT_SHA256", self.evaluate()["rows"][1]["issues"])

    def test_cluster_crossing(self):
        self.plan["cases"][1]["cluster_id"] = "a"
        self.assertTrue(all("CLUSTER_CROSSES_PARTITIONS" in r["issues"]
                            for r in self.evaluate()["rows"]))

    def test_source_crossing_with_renamed_cluster(self):
        self.plan["cases"][1]["source"] = self.plan["cases"][0]["source"].copy()
        self.assertTrue(all("SOURCE_CROSSES_PARTITIONS" in r["issues"]
                            for r in self.evaluate()["rows"]))

    def test_reference_crossing_rejected_even_when_role_and_method_differ(self):
        self.plan["cases"][1]["reference"]["artifact"] = self.plan["cases"][0]["reference"]["artifact"].copy()
        self.plan["cases"][1]["reference"].update(producer="alternate-oracle",
                                                   reviewer="alternate-reviewer")
        r = self.evaluate()
        self.assertEqual((r["planned_count"], r["blocked_count"]), (2, 2))
        self.assertTrue(all("REFERENCE_CROSSES_PARTITIONS" in row["issues"] for row in r["rows"]))

    def test_reference_binding_wrong_case_rejected(self):
        self.plan["cases"][1]["reference"]["case_id"] = "c1"
        self.assertIn("REFERENCE_CASE_BINDING", self.evaluate()["rows"][1]["issues"])

    def test_same_partition_reference_reuse_preserves_dependency(self):
        # The intake checks declared partition leakage, not underlying
        # statistical independence. Shared reference bytes within one
        # partition are not new evidence or proof of independent samples.
        self.plan["cases"][1]["partition"] = "calibration"
        self.plan["cases"][1]["reference"]["artifact"] = self.plan["cases"][0]["reference"]["artifact"].copy()
        r = self.evaluate()
        self.assertEqual((r["planned_count"], r["ready_count"]), (2, 2))
        self.assertEqual(r["rows"][0]["reference_sha256"], r["rows"][1]["reference_sha256"])
        self.assertFalse(r["declarations_verified_externally"])

    def test_method_shared_but_case_specific_references_distinct(self):
        self.assertEqual(self.plan["cases"][0]["reference"]["method"],
                         self.plan["cases"][1]["reference"]["method"])
        r = self.evaluate()
        self.assertEqual(r["ready_count"], 2)
        self.assertNotEqual(r["rows"][0]["reference_sha256"], r["rows"][1]["reference_sha256"])

    def test_cross_role_reference_source_leak(self):
        self.plan["cases"][1]["reference"]["artifact"] = self.plan["cases"][0]["source"].copy()
        self.assertTrue(all("REFERENCE_SOURCE_CROSSES_PARTITIONS" in row["issues"]
                            for row in self.evaluate()["rows"]))

    def test_reference_crossing_retains_missing_artifact_row(self):
        self.plan["cases"][1]["reference"]["artifact"] = self.plan["cases"][0]["reference"]["artifact"].copy()
        (self.root / "c1-reference").unlink()
        rows = self.evaluate()["rows"]
        self.assertTrue(all("REFERENCE_CROSSES_PARTITIONS" in row["issues"] for row in rows))
        self.assertTrue(all("REFERENCE_ARTIFACT_MISSING" in row["issues"] for row in rows))

    def test_traversal_rejected(self):
        self.plan["cases"][0]["source"]["path"] = "../outside"
        self.assertIn("SOURCE_ARTIFACT_PATH", self.evaluate()["rows"][0]["issues"])

    def test_symlink_rejected(self):
        try:
            link = self.root / "alias"
            link.symlink_to(self.root / "c1-input")
        except (OSError, NotImplementedError):
            self.skipTest("platform cannot make symlink")
        self.plan["cases"][0]["source"]["path"] = "alias"
        self.assertIn("SOURCE_ARTIFACT_SYMLINK", self.evaluate()["rows"][0]["issues"])

    def test_public_permission_missing(self):
        c = self.plan["cases"][1]
        c["kind"] = "public_document"
        self.assertIn("PUBLIC_PERMISSION_MISSING", self.evaluate()["rows"][1]["issues"])

    def test_public_permission_artifact_only_technical_review(self):
        c = self.plan["cases"][1]
        c["kind"] = "public_document"
        c["target"] = "observable_fact"
        c["reference"]["method"] = "external_primary_record"
        # Fabricated metadata tests the parser, not actual CC0 or real public facts.
        c["permission"] = {"basis": "CC0-1.0",
                            "source_url": "https://example.invalid/synthetic-fixture",
                            "proof": self.art("permission-fixture", b"fake proof fixture")}
        r = self.evaluate()
        self.assertEqual(r["ready_count"], 2)
        self.assertFalse(r["declarations_verified_externally"])
        self.assertEqual(r["admission"], "NOT_ASSESSED")

    def test_public_permission_proof_tampered(self):
        c = self.plan["cases"][0]
        c["kind"] = "public_document"
        c["permission"] = {"basis": "public_domain",
                            "source_url": "https://example.invalid/test",
                            "proof": self.art("proof", b"fixture")}
        (self.root / "proof").write_bytes(b"changed")
        self.assertIn("PERMISSION_ARTIFACT_SHA256", self.evaluate()["rows"][0]["issues"])

    def test_real_private_or_normative_blocked(self):
        self.plan["cases"][0].update(kind="private_record", privacy_class="personal",
                                     target="ought_to_approve")
        self.plan["cases"][0]["source"]["path"] = "../forbidden"
        errors = self.evaluate()["rows"][0]["issues"]
        self.assertIn("NON_PUBLIC_OR_PERSONAL_DATA", errors)
        self.assertIn("SOURCE_KIND", errors)
        self.assertIn("TARGET_NOT_OBJECTIVE", errors)
        self.assertNotIn("SOURCE_ARTIFACT_PATH", errors)

    def test_model_consensus_not_reference(self):
        r = self.plan["cases"][0]["reference"]
        r.update(method="same_model_vote", reviewer=r["producer"])
        issues = self.evaluate()["rows"][0]["issues"]
        self.assertIn("REFERENCE_METHOD", issues)
        self.assertIn("REFERENCE_ROLE_CONFLICT", issues)

    def test_reference_copy(self):
        c = self.plan["cases"][0]
        c["reference"]["artifact"] = c["source"].copy()
        self.assertIn("REFERENCE_IS_SOURCE_COPY", self.evaluate()["rows"][0]["issues"])

    def test_unknown_metadata_field_blocks(self):
        self.plan["cases"][1]["secret_annotation"] = "fixture"
        r = self.evaluate()
        self.assertEqual(r["planned_count"], 2)
        self.assertIn("CASE_FIELDS", r["rows"][1]["issues"])

    def test_malformed_partition_keeps_row(self):
        self.plan["cases"][1]["partition"] = ["validation"]
        r = self.evaluate()
        self.assertEqual(r["planned_count"], 2)
        self.assertIn("PARTITION", r["rows"][1]["issues"])

    def test_malformed_reference_method_keeps_row(self):
        self.plan["cases"][0]["reference"]["method"] = {"claimed": "oracle"}
        self.assertIn("REFERENCE_METHOD", self.evaluate()["rows"][0]["issues"])

    def test_malformed_permission_basis_keeps_row(self):
        c = self.plan["cases"][0]
        c["kind"] = "public_document"
        c["permission"] = {"basis": ["public_domain"],
                            "source_url": "https://example.invalid/test",
                            "proof": self.art("proof", b"fixture")}
        self.assertIn("PUBLIC_PERMISSION_UNVERIFIED", self.evaluate()["rows"][0]["issues"])

    def cli(self):
        path = self.root / "manifest.json"
        data = json.dumps(self.plan).encode()
        path.write_bytes(data)
        return subprocess.run([sys.executable, "-B",
                               str(Path(__file__).with_name("evidence_intake_preflight.py")),
                               str(path), str(self.root), "--expected-plan-sha256",
                               hashlib.sha256(data).hexdigest()],
                              check=False, text=True, capture_output=True)

    def test_cli_ready_output(self):
        p = self.cli()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["science_gate"], "NOT_ASSESSED")

    def test_cli_blocked_output_retains_case(self):
        (self.root / "c1-input").unlink()
        p = self.cli()
        self.assertEqual(p.returncode, 2, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual((r["planned_count"], r["blocked_count"]), (2, 1))

    def test_plan_cannot_authorize_actual_stage(self):
        self.plan["purpose"] = "M05_E"
        with self.assertRaisesRegex(InvalidPlan, "PLAN_STRUCTURE"):
            self.evaluate()


if __name__ == "__main__":
    unittest.main()
