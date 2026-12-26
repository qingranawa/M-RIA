"""RICM 启动证据投影的回归用例。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from engineering import v003_ricm_readiness as gate


class ReadinessTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name) / "repo"
        self.registry = self.root / "engineering" / "governance_registry.json"
        self.registry.parent.mkdir(parents=True)
        self.relative_decision = "modules/RICM/reviews/SYNTH-启动裁定.md"
        self.decision = self.root / self.relative_decision
        self.decision.parent.mkdir(parents=True)

    def _write(self, control):
        self.registry.write_text(json.dumps({"series_controls": {"RICM": control}}), encoding="utf-8")
        return gate.model_availability(self.root)

    def _approved(self, **changes):
        self.decision.write_text("仅用于测试；不是真实裁定。\n", encoding="utf-8")
        return {
            "state": "approved",
            "decision": {
                "id": "SYNTH-RICM-TEST", "status": "approved", "path": self.relative_decision,
                "actor": "不应出现在接口的合成人名",
                "date": "2026-12-23", "scope": "不应出现在接口的合成范围",
                **changes,
            },
        }

    def _assert_blocked(self, report):
        self.assertEqual(report["model_id"], "RICM")
        self.assertEqual(report["status"], "NOT_AUTHORIZED")
        self.assertIs(report["executable"], False)
        self.assertIs(report["authorized_for_real_use"], False)
        self.assertIs(report["authorized_for_research_execution"], False)

    def test_historical_module_is_not_an_activation(self):
        report = self._write({"state": "existing", "evidence": "historical-source"})
        self._assert_blocked(report)
        self.assertEqual(report["registry_state"], "existing")
        self.assertEqual(report["activation_record"], "MISSING")
        self.assertIn("PROJECT_LEAD_DECISION_REQUIRED", report["remaining_checks"])

    def test_reserve_is_distinguished_from_historical(self):
        report = self._write({"state": "reserve", "evidence": None})
        self._assert_blocked(report)
        self.assertEqual(report["registry_state"], "reserve")
        self.assertEqual(report["activation_record"], "MISSING")

    def test_structurally_complete_record_still_requires_independent_confirmation(self):
        report = self._write(self._approved())
        self._assert_blocked(report)
        self.assertEqual(report["registry_state"], "approved")
        self.assertEqual(report["activation_record"], "RECORDED_UNVERIFIED")
        self.assertNotIn("PROJECT_LEAD_DECISION_REQUIRED", report["remaining_checks"])
        self.assertIn("DECISION_AUTHORITY_REVIEW_REQUIRED", report["remaining_checks"])
        self.assertIn("RESOURCE_LIMIT_AND_SCOPE_REVIEW_REQUIRED", report["remaining_checks"])
        self.assertIn("INDEPENDENT_REVIEWER_CONFIRMATION_REQUIRED", report["remaining_checks"])

    def test_external_authorization_fields_cannot_turn_status_green(self):
        control = self._approved(verified=True, authorized_for_real_use=True, resource_hours=6)
        control["executable"] = True
        report = self._write(control)
        self._assert_blocked(report)
        self.assertEqual(report["activation_record"], "RECORDED_UNVERIFIED")

    def test_metadata_and_decision_content_are_never_echoed(self):
        control = self._approved()
        encoded = json.dumps(self._write(control), ensure_ascii=False)
        self.assertNotIn("不应出现在接口", encoded)
        self.assertNotIn("SYNTH-RICM-TEST", encoded)
        self.assertNotIn(self.relative_decision, encoded)
        self.assertNotIn("不是真实裁定", encoded)

    def test_missing_or_empty_decision_link_is_invalid(self):
        control = self._approved()
        self.decision.unlink()
        for content in (None, ""):
            if content is not None:
                self.decision.write_text(content, encoding="utf-8")
            report = self._write(control)
            self._assert_blocked(report)
            self.assertEqual(report["activation_record"], "INVALID")

    def test_decision_rejects_invalid_date_blank_scope_or_pending_status(self):
        for changes in ({"date": "2026-02-30"}, {"date": "20261223"}, {"scope": " \n "},
                        {"actor": True}, {"status": "pending"}):
            with self.subTest(changes=changes):
                report = self._write(self._approved(**changes))
                self._assert_blocked(report)
                self.assertEqual(report["activation_record"], "INVALID")

    def test_nonapproved_state_cannot_smuggle_approval(self):
        control = self._approved()
        control["state"] = "existing"
        control["evidence"] = "historical-source"
        report = self._write(control)
        self._assert_blocked(report)
        self.assertEqual(report["activation_record"], "INVALID")

    def test_rejects_outside_review_paths_and_index(self):
        index = self.decision.parent / "README.md"
        index.write_text("不是裁定。\n", encoding="utf-8")
        for path in (str(self.decision), "../outside.md", "modules/RICM/reviews/../../outside.md",
                     "modules/ENG/reviews/approval.md", "modules/RICM/reviews/README.md",
                     "modules\\RICM\\reviews\\approval.md"):
            with self.subTest(path=path):
                report = self._write(self._approved(path=path))
                self._assert_blocked(report)
                self.assertEqual(report["activation_record"], "INVALID")

    def test_canonical_research_review_path(self):
        canonical = "research/RICM/reviews/acceptance/SYNTH-启动裁定.md"
        target = self.root / canonical
        target.parent.mkdir(parents=True)
        target.write_text("仅用于测试", encoding="utf-8")
        report = self._write(self._approved(path=canonical))
        self._assert_blocked(report)
        self.assertEqual(report["activation_record"], "RECORDED_UNVERIFIED")
        for invalid in ("research/ENG/reviews/SYNTH.md", "research/RICM/reviews/README.md",
                        "research/RICM/reviews/../SYNTH.md"):
            self.assertEqual(self._write(self._approved(path=invalid))["activation_record"], "INVALID")

    def test_symlink_cannot_link_an_external_approval(self):
        control = self._approved()
        external = Path(self.scratch.name) / "external.md"
        external.write_text("伪造裁定测试。\n", encoding="utf-8")
        self.decision.unlink()
        try:
            self.decision.symlink_to(external)
        except (OSError, NotImplementedError):
            self.skipTest("当前测试环境不允许创建符号链接")
        report = self._write(control)
        self._assert_blocked(report)
        self.assertEqual(report["activation_record"], "INVALID")

    def test_broken_registry_fails_closed(self):
        for payload in ('{"series_controls":{"RICM":{"state":"existing","state":"approved"}}}',
                        '{"series_controls":{"RICM":{"state":NaN}}}', '{"series_controls":[]}',
                        '{"series_controls":{"RICM":{"state":"invented"}}}', '{', '[]',
                        '{"series_controls":{"RICM":{"state":"existing","evidence":null}}}'):
            with self.subTest(payload=payload):
                self.registry.write_text(payload, encoding="utf-8")
                report = gate.model_availability(self.root)
                self._assert_blocked(report)
                self.assertEqual(report["registry_state"], "INVALID")
                self.assertEqual(report["activation_record"], "NOT_CHECKED")
                self.assertIn("REGISTRY_REPAIR_REQUIRED", report["remaining_checks"])

    def test_moved_registry_is_authoritative(self):
        self._write({"state": "reserve", "evidence": None})
        new = self.root / "governance" / "governance_registry.json"
        new.parent.mkdir()
        self.registry.rename(new)
        report = gate.model_availability(self.root)
        self._assert_blocked(report)
        self.assertEqual(report["registry_state"], "reserve")

    def test_duplicate_registry_fails_closed(self):
        self._write({"state": "reserve", "evidence": None})
        new = self.root / "governance" / "governance_registry.json"
        new.parent.mkdir()
        new.write_bytes(self.registry.read_bytes())
        report = gate.model_availability(self.root)
        self._assert_blocked(report)
        self.assertEqual(report["registry_state"], "INVALID")

    def test_missing_registry_fails_closed(self):
        report = gate.model_availability(self.root)
        self._assert_blocked(report)
        self.assertEqual(report["registry_state"], "UNAVAILABLE")
        self.assertEqual(report["activation_record"], "NOT_CHECKED")

    def test_oversized_registry_fails_closed(self):
        self.registry.write_bytes(b" " * (1024 * 1024 + 1))
        report = gate.model_availability(self.root)
        self._assert_blocked(report)
        self.assertEqual(report["registry_state"], "INVALID")

    def test_cli_reports_blocked_without_accepting_runtime_input(self):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        command = [sys.executable, "-B", "-m", "engineering.v003_ricm_readiness"]
        result = subprocess.run(command, cwd=gate.ROOT, env=env, capture_output=True,
                                encoding="utf-8", check=False)
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(result.stderr, "")
        self._assert_blocked(json.loads(result.stdout))
        for argument in ("--activate", "--bogus=DO_NOT_ECHO_SYNTHETIC", "DO_NOT_ECHO_SYNTHETIC"):
            with self.subTest(argument=argument):
                invalid = subprocess.run(command + [argument], cwd=gate.ROOT, env=env,
                                         capture_output=True, check=False)
                self.assertEqual(invalid.returncode, 2)
                self.assertEqual(invalid.stdout, b"")
                self.assertNotIn(argument.encode("ascii"), invalid.stderr)
                self.assertEqual(invalid.stderr.decode("ascii").splitlines(),
                                 ["Invalid RICM status arguments. See --help."])
        help_result = subprocess.run(command + ["--help"], cwd=gate.ROOT, env=env,
                                     capture_output=True, check=False)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn(b"usage:", help_result.stdout)
        self.assertEqual(help_result.stderr, b"")


def load_tests(_loader, tests, _pattern):
    """Collect the fixed candidate's synthetic checks alongside readiness regressions."""
    fixtures = Path(__file__).resolve().parents[1] / (
        "modules/RICM/research/RICM-1/drafts/R-RICM-001-v0.2/engineering-fixtures"
    )
    fixture_modules = ("check_coverage", "test_coverage")
    if any(name in sys.modules for name in fixture_modules):
        raise RuntimeError("RICM synthetic fixture module names already in use")
    previous_path = sys.path[:]
    try:
        candidate = unittest.TestLoader().discover(
            str(fixtures), pattern="test_coverage.py", top_level_dir=str(fixtures)
        )
    finally:
        sys.path[:] = previous_path
        for name in fixture_modules:
            sys.modules.pop(name, None)
    if candidate.countTestCases() != 27:
        raise RuntimeError("expected all 27 RICM synthetic coverage tests")
    tests.addTests(candidate)
    return tests
