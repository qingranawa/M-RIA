"""Acceptance and boundary tests for the synthetic local evidence workflow."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "engineering" / "irrm_windows_evidence.py"


def run(*args, env=None):
    return subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)],
                          cwd=ROOT, env=env, capture_output=True, timeout=240)


class CaptureGuardTests(unittest.TestCase):
    def test_hosted_candidate_has_no_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "evidence"
            cp = run("capture", "--out", out, env={**os.environ, "GITHUB_ACTIONS": "true"})
            self.assertEqual(cp.returncode, 2, cp.stderr)
            self.assertIn(b"authorized local Windows", cp.stderr)
            self.assertFalse(out.exists())

    def test_does_not_write_into_checkout(self):
        out = ROOT / "should-not-exist-irrm-windows-evidence"
        self.assertFalse(out.exists())
        cp = run("capture", "--portable-smoke", "--out", out)
        self.assertEqual(cp.returncode, 2, cp.stderr)
        self.assertIn(b"outside the checkout", cp.stderr)
        self.assertFalse(out.exists())

    def test_does_not_clobber_existing_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            retained = Path(tmp) / "retain"
            retained.write_bytes(b"older original")
            cp = run("capture", "--portable-smoke", "--out", tmp)
            self.assertEqual(cp.returncode, 2, cp.stderr)
            self.assertEqual(retained.read_bytes(), b"older original")
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"retain"})


class EvidenceRoundTripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="irrm-evidence-test-")
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.bundle = cls.root / "bundle"
        env = {key: val for key, val in os.environ.items()
               if key not in ("CI", "GITHUB_ACTIONS", "GITLAB_CI", "TF_BUILD", "BUILD_BUILDID",
                              "JENKINS_URL", "CIRCLECI", "APPVEYOR", "BUILDKITE", "TEAMCITY_VERSION")}
        cls.capture_result = run("capture", "--portable-smoke", "--out", cls.bundle,
                                 env={**env, "PYTHONOPTIMIZE": "1"})

    def checked_bundle(self):
        self.assertEqual(self.capture_result.returncode, 0, self.capture_result.stderr)

    def test_portable_replay_keeps_originals_and_never_claims_local_windows(self):
        self.checked_bundle()
        summary = json.loads(self.capture_result.stdout)
        self.assertEqual(summary["status"], "PORTABLE_SMOKE_ONLY")
        self.assertFalse(summary["real_trial_authorized"])
        self.assertFalse(summary["local_windows_verified"])
        for name, launcher in (("prep02-normal", 0), ("prep02-inherited-oo", 2)):
            source = self.bundle / name / "frozen-output"
            original = json.loads((source / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(original["launcher_optimization_level"], launcher)
            self.assertEqual(original["inherited_PYTHONOPTIMIZE"], str(launcher))
            self.assertEqual(original["validation_PYTHONOPTIMIZE"], "0")
            for probe in ("direct", "descendant"):
                self.assertEqual(original["assertion_probe"][probe],
                                 {"optimization_level": "0", "returncode": 1,
                                  "assertion_triggered": True})
            self.assertEqual(hashlib.sha256((source / "stdout.bin").read_bytes()).hexdigest(),
                             original["stdout_sha256"])
            self.assertTrue((source / "stderr.bin").is_file())
        self.assertIn(b"16/16 constructed groups PASS; real cases 0; human reviewers 0",
                      (self.bundle / "rp006" / "launcher.stdout.bin").read_bytes())
        cp = run("verify", "--bundle", self.bundle)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertEqual(json.loads(cp.stdout), summary)

    def test_rejects_extra_file_not_in_evidence_allowlist(self):
        self.checked_bundle()
        extra = self.root / self._testMethodName
        shutil.copytree(self.bundle, extra)
        (extra / "private.txt").write_text("Do not ingest unexpected inputs", encoding="utf-8")
        cp = run("verify", "--bundle", extra)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"unexpected evidence paths", cp.stderr)

    def test_detects_original_stdout_tampering(self):
        self.checked_bundle()
        altered = self.root / self._testMethodName
        shutil.copytree(self.bundle, altered)
        f = altered / "prep02-normal" / "frozen-output" / "stdout.bin"
        f.write_bytes(f.read_bytes() + b"\n")
        cp = run("verify", "--bundle", altered)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"digest mismatch", cp.stderr)

    def test_manifest_cannot_hide_missing_original(self):
        self.checked_bundle()
        altered = self.root / self._testMethodName
        shutil.copytree(self.bundle, altered)
        path = "prep02-normal/frozen-output/result.json"
        (altered / path).unlink()
        f = altered / "manifest.json"
        manifest = json.loads(f.read_text(encoding="utf-8"))
        del manifest["artifacts"][path]
        f.write_text(json.dumps(manifest), encoding="utf-8")
        cp = run("verify", "--bundle", altered)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"required original evidence missing", cp.stderr)

    def test_rejects_same_byte_symbolic_link_instead_of_original(self):
        self.checked_bundle()
        altered = self.root / self._testMethodName
        shutil.copytree(self.bundle, altered)
        path = "prep02-normal/frozen-output/stdout.bin"
        (altered / path).unlink()
        try:
            (altered / path).symlink_to(self.bundle / path)
        except (NotImplementedError, OSError):
            self.skipTest("symlink creation not permitted on this host")
        cp = run("verify", "--bundle", altered)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"symbolic links", cp.stderr)

    def test_rehashed_rp006_console_cannot_substitute_fake_pass(self):
        self.checked_bundle()
        altered = self.root / self._testMethodName
        shutil.copytree(self.bundle, altered)
        path = "rp006/launcher.stdout.bin"
        fake = b"16/16 constructed groups PASS; real cases 0; human reviewers 0\n"
        (altered / path).write_bytes(fake)
        f = altered / "manifest.json"
        manifest = json.loads(f.read_text(encoding="utf-8"))
        manifest["artifacts"][path] = {"bytes": len(fake),
                                       "sha256": hashlib.sha256(fake).hexdigest()}
        f.write_text(json.dumps(manifest), encoding="utf-8")
        cp = run("verify", "--bundle", altered)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"RP-006 console", cp.stderr)

    def test_cannot_promote_portable_bundle_by_relabeling_mode(self):
        self.checked_bundle()
        altered = self.root / self._testMethodName
        shutil.copytree(self.bundle, altered)
        f = altered / "manifest.json"
        manifest = json.loads(f.read_text(encoding="utf-8"))
        if manifest["runtime"]["system"] == "Windows":
            self.skipTest("the relabel mismatch uses non-Windows raw evidence")
        manifest["mode"] = "windows-local"
        manifest["runtime"]["system"] = "Windows"
        f.write_text(json.dumps(manifest), encoding="utf-8")
        cp = run("verify", "--bundle", altered)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"PREP-02 platform", cp.stderr)


class ChronologyAndDirectoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="irrm-evidence-chronology-")
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.bundle = cls.root / "normal-only"
        cls.capture_result = run("capture", "--portable-smoke", "--out", cls.bundle,
                                 "--check", "prep02-normal")

    def copy_bundle(self):
        self.assertEqual(self.capture_result.returncode, 0, self.capture_result.stderr)
        target = self.root / self._testMethodName
        shutil.copytree(self.bundle, target)
        return target

    def test_rehashed_prep02_timestamp_cannot_predate_launcher(self):
        altered = self.copy_bundle()
        file_a = "prep02-normal/frozen-output/result.json"
        file_b = "prep02-normal/launcher.stdout.bin"
        result = json.loads((altered / file_a).read_text(encoding="utf-8"))
        result["utc"] = "2000-01-01T00:00:00+00:00"
        raw = json.dumps(result).encode("utf-8")
        f = altered / "manifest.json"
        manifest = json.loads(f.read_text(encoding="utf-8"))
        for name in (file_a, file_b):
            (altered / name).write_bytes(raw)
            manifest["artifacts"][name] = {"bytes": len(raw),
                                          "sha256": hashlib.sha256(raw).hexdigest()}
        f.write_text(json.dumps(manifest), encoding="utf-8")
        cp = run("verify", "--bundle", altered)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"PREP-02 original timestamp outside launcher interval", cp.stderr)

    def test_empty_unexpected_directory_is_not_an_evidence_path(self):
        altered = self.copy_bundle()
        (altered / "unrelated-empty").mkdir()
        cp = run("verify", "--bundle", altered)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn(b"unexpected evidence directory", cp.stderr)


if __name__ == "__main__":
    unittest.main()
