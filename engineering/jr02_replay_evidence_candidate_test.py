import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering import jr02_replay_evidence_candidate as tool

class CandidateEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        lock = {
            "source_commit": "1" * 40,
            "expected_cases": 3,
            "expected_checks": 7,
            "inputs": {k: self.file(k + ".txt", ("fixture-token:" + k).encode())
                       for k in tool.INPUT_ROLES},
        }
        self.manifest = {
            "format": tool.FORMAT, "purpose": tool.PURPOSE,
            "evidence_type": "new_synthetic_fixture", "input_lock": lock,
            "input_lock_sha256": tool.sha(tool.stable_bytes(lock)), "runs": [],
        }
        for i, mode in enumerate(["normal", "-OO"]):
            self.manifest["runs"].append(self.run_files(i, mode))
        self.write_manifest()

    def file(self, name, data):
        (self.path / name).write_bytes(data)
        return {"file": name, "sha256": tool.sha(data)}

    def run_files(self, i, mode, *, changes=None, receipt_changes=None):
        lock = self.manifest["input_lock_sha256"]
        out = tool.stable_bytes({
            "mode": mode, "input_lock_sha256": lock,
            "cases": 3, "checks": 7, "failures": 0, **(changes or {}),
        })
        err = b""
        receipt = tool.stable_bytes({
            "mode": mode, "execution_id": "synthetic-run-" + str(i),
            "runtime": "synthetic-python-1",
            "input_lock_sha256": lock, "exit_code": 0,
            "stdout_sha256": tool.sha(out), "stderr_sha256": tool.sha(err),
            **(receipt_changes or {}),
        })
        return {key: self.file(f"{i}-{key}.txt", data)
                for key, data in (("stdout", out), ("stderr", err), ("receipt", receipt))}

    def write_manifest(self):
        (self.path / "bundle.json").write_bytes(tool.stable_bytes(self.manifest))

    def reject(self, reason):
        self.write_manifest()
        with self.assertRaisesRegex(tool.EvidenceError, reason):
            tool.verify(self.path)

    def test_bytes_only_success(self):
        result = tool.verify(self.path)
        self.assertIs(result["verified_local_bytes_and_structure"], True)
        for key in ("authorizes_continuation", "historical_v17_recovered",
                    "independence_or_time_verified", "scientific_acceptance"):
            self.assertIs(result[key], False)

    def test_positive_cli_under_both_python_modes(self):
        p = Path(tool.__file__).resolve()
        for opt in ([], ["-OO"]):
            cp = subprocess.run([sys.executable, "-I", "-S", "-B", *opt, str(p), str(self.path)],
                                capture_output=True, check=False)
            self.assertEqual(cp.returncode, 0, cp.stderr)
            self.assertIs(tool.parse(cp.stdout)["authorizes_continuation"], False)

    def test_negative_cli_emits_no_success_object(self):
        self.manifest["purpose"] = "live_research"
        self.write_manifest()
        cp = subprocess.run([sys.executable, "-I", "-S", "-B", str(tool.__file__), str(self.path)],
                            capture_output=True, check=False)
        self.assertEqual(cp.returncode, 2)
        self.assertEqual(cp.stdout, b"")

    def test_supplied_digests_match_without_authentication(self):
        external_lock = self.manifest["input_lock_sha256"]
        external_bundle = tool.sha((self.path / "bundle.json").read_bytes())
        result = tool.verify(self.path, expected_input_lock_sha256=external_lock,
                             expected_bundle_sha256=external_bundle)
        self.assertIs(result["supplied_input_lock_digest_matched"], True)
        self.assertIs(result["supplied_bundle_digest_matched"], True)
        self.assertIs(result["independence_or_time_verified"], False)
        self.assertIs(result["authorizes_continuation"], False)
        with self.assertRaisesRegex(tool.EvidenceError, "supplied-lock-digest-mismatch"):
            tool.verify(self.path, expected_input_lock_sha256="f" * 64)
        with self.assertRaisesRegex(tool.EvidenceError, "supplied-bundle-digest-mismatch"):
            tool.verify(self.path, expected_bundle_sha256="f" * 64)

    def test_valid_self_consistency_does_not_match_old_bundle(self):
        original = tool.sha((self.path / "bundle.json").read_bytes())
        self.manifest["runs"][1] = self.run_files(1, "-OO", receipt_changes={"execution_id": "new-run-id"})
        self.write_manifest()
        self.assertTrue(tool.verify(self.path)["verified_local_bytes_and_structure"])
        with self.assertRaisesRegex(tool.EvidenceError, "supplied-bundle-digest-mismatch"):
            tool.verify(self.path, expected_bundle_sha256=original)

    def test_historical_claim_rejected(self):
        self.manifest["evidence_type"] = "historical_recovered_v17"
        self.reject("not-new-evidence")

    def test_known_historical_fixture_rejected(self):
        with patch.object(tool, "HISTORICAL_FIXTURE_SHA256",
                          self.manifest["input_lock"]["inputs"]["fixture"]["sha256"]):
            self.reject("historical-fixture-in-new-package")

    def test_tampered_file_rejected(self):
        (self.path / "fixture.txt").write_bytes(b"different bytes")
        self.reject("file-digest-mismatch")

    def test_tampered_lock_rejected(self):
        self.manifest["input_lock"]["expected_checks"] = 8
        self.reject("lock-digest-mismatch")

    def test_wrong_output_lock_rejected_even_after_rehash(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", changes={"input_lock_sha256": "f" * 64})
        self.reject("output-binding-mismatch")

    def test_wrong_receipt_lock_rejected_even_after_rehash(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", receipt_changes={"input_lock_sha256": "f" * 64})
        self.reject("run-input-lock-mismatch")

    def test_receipt_binds_streams(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", receipt_changes={"stdout_sha256": "e" * 64})
        self.reject("receipt-stdout-mismatch")

    def test_wrong_counts_rejected_even_after_rehash(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", changes={"checks": 8})
        self.reject("check-count-mismatch")

    def test_failure_cannot_be_marked_success(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", changes={"failures": 1})
        self.reject("output-failures")

    def test_failed_exit_cannot_be_marked_success(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", receipt_changes={"exit_code": 1})
        self.reject("run-failed")

    def test_wrong_runtime_rejected(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", receipt_changes={"runtime": "another-runtime"})
        self.reject("interpreter-mismatch")

    def test_boolean_exit_is_not_zero(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", receipt_changes={"exit_code": False})
        self.reject("run-failed")

    def test_duplicate_run_id_rejected(self):
        self.manifest["runs"][1] = self.run_files(1, "-OO", receipt_changes={"execution_id": "synthetic-run-0"})
        self.reject("invalid-or-duplicate-run-id")

    def test_missing_oo_rejected(self):
        self.manifest["runs"][1] = self.run_files(1, "normal")
        self.reject("invalid-or-duplicate-mode")

    def test_duplicate_json_keys_rejected(self):
        data = (self.path / "bundle.json").read_bytes()
        data = b'{"purpose":"live_research",' + data[1:]
        (self.path / "bundle.json").write_bytes(data)
        with self.assertRaisesRegex(tool.EvidenceError, "duplicate-json-key"):
            tool.verify(self.path)

    def test_path_escape_rejected(self):
        self.manifest["runs"][1]["receipt"]["file"] = "../receipt.txt"
        self.reject("invalid-filename")

    def test_symlink_rejected(self):
        src = self.path / "1-stderr.txt"
        src.unlink()
        try:
            src.symlink_to(self.path / "0-stderr.txt")
        except OSError as exc:
            if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows runner does not grant symlink creation privilege")
            raise
        self.reject("not-regular-single-link-file")

    def test_hardlink_rejected(self):
        src = self.path / "1-stderr.txt"
        src.unlink()
        os.link(self.path / "0-stderr.txt", src)
        self.reject("not-regular-single-link-file")

    def test_aliased_role_rejected(self):
        self.manifest["runs"][1]["stderr"] = self.manifest["runs"][0]["stderr"].copy()
        self.reject("aliased-file")

if __name__ == "__main__":
    unittest.main()
