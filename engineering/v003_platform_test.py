"""Tests for the local, fixed-fixture integration surface."""
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from engineering import v003_platform as platform


class ReportMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.remote = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            if name == "id":
                self.ids.append(value)
            if name in {"src", "href", "action", "poster"} and value and not value.startswith("#"):
                self.remote.append(value)


class PlatformTest(unittest.TestCase):
    def test_catalog_is_fixed_and_returns_fresh_values(self):
        options = platform.catalog()
        self.assertEqual([item["id"] for item in options], ["rp004-replay", "blind-18", "blind-72"])
        options[0]["id"] = "changed"
        self.assertEqual(platform.catalog()[0]["id"], "rp004-replay")

    def test_exact_frozen_arithmetic_is_replayed_through_contract(self):
        report = platform.run_fixture("rp004-replay")
        call = report["result"]
        self.assertEqual(call["contract_version"], "1.0.0")
        self.assertEqual(call["data_classification"], "synthetic")
        self.assertEqual(call["model"]["source_commit"], "6f831493f28c5edc1998da006adc0c40f0d27e73")
        self.assertEqual(report["base_commit"], "a47c16077f3a48ed6dd15b3e527d3dfd865ff296")
        self.assertEqual(call["output"]["results"]["A"]["bounds"], ["555/8", "615/8"])
        self.assertEqual(call["output"]["results"]["D"]["bounds"], ["4075/64", "4675/64"])
        self.assertEqual(call["output"]["events"], 5)
        self.assertEqual(call["output"]["run_sha256"], "094b2eae336dfa53588037306141727c10eb6a344bae5cace31496a4f80db616")
        self.assertFalse(report["authorized_for_real_use"])
        self.assertFalse(call["authorized_for_real_use"])

    def test_blind_receipts_count_constructed_events_not_people(self):
        for sample, expected in [("blind-18", 18), ("blind-72", 72)]:
            with self.subTest(sample=sample):
                payload = platform.run_fixture(sample)["result"]["output"]
                self.assertEqual(payload["expected_submissions"], expected)
                self.assertEqual(payload["accepted_events"], expected)
                self.assertEqual(payload["real_reviewers"], 0)
                self.assertFalse(payload["authorized_for_real_use"])
                self.assertNotIn("assignments", payload)
                self.assertNotIn("audit_events", payload)
                self.assertRegex(payload["receipt_sha256"], r"^[0-9a-f]{64}$")

    def test_review_role_projections_never_add_scores_or_prior_results(self):
        views = platform.run_fixture("blind-18")["result"]["output"]["role_views"]
        self.assertEqual(set(views), {"model_first", "model_next", "reference"})
        for data in views.values():
            self.assertEqual(set(data), {"case", "phase", "evidence"})
            self.assertIn("构造材料", data["evidence"])
        self.assertEqual({views["model_first"]["phase"], views["model_next"]["phase"]}, {"A", "B"})
        self.assertEqual(views["reference"]["phase"], "REFERENCE")

    def test_fixture_selector_rejects_paths_and_real_inputs(self):
        for bad in ("../../real.json", " https://example.invalid", {"data_classification": "real"}, None, "RP004-REPLAY"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "fixture"):
                platform.run_fixture(bad)

    def test_result_digest_can_be_recomputed(self):
        report = platform.run_fixture("blind-18")
        payload = json.dumps(report["result"], ensure_ascii=True, allow_nan=False,
                             sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.assertEqual(sha256(payload).hexdigest(), report["result_sha256"])

    def test_cli_matches_sdk_and_denies_unknown_input(self):
        command = [sys.executable, "-B", "-m", "engineering.v003_platform"]
        good = subprocess.run([*command, "run", "rp004-replay"], capture_output=True, check=True, timeout=30)
        self.assertEqual(json.loads(good.stdout), platform.run_fixture("rp004-replay"))
        bad = subprocess.run([*command, "run", "real-case.json"], capture_output=True, timeout=30)
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, b"")

    def test_cli_parse_errors_do_not_echo_input(self):
        command = [sys.executable, "-B", "-X", "utf8", "-m", "engineering.v003_platform"]
        private = "PRIVATE_INPUT_MUST_NOT_BE_ECHOED"
        for arguments in ([private], ["run", private], ["catalog", f"--{private}"]):
            with self.subTest(arguments=arguments):
                result = subprocess.run([*command, *arguments], capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(private.encode("ascii"), result.stderr)
                self.assertEqual(result.stderr.decode("utf-8").strip(),
                                 "构造原型参数无效；请使用 --help 查看固定用法。")

    def test_report_bundle_is_self_contained_deterministic_and_auditable(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = (Path(temp) / "first", Path(temp) / "second")
            platform.export_bundle(first)
            platform.export_bundle(second)
            manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(set(manifest["files"]), {"index.html", "report.json"})
            self.assertFalse(manifest["authorized_for_real_use"])
            for name, digest in manifest["files"].items():
                content = (first / name).read_bytes()
                self.assertEqual(sha256(content).hexdigest(), digest)
                self.assertEqual(content, (second / name).read_bytes())
            html = (first / "index.html").read_text(encoding="utf-8")
            parsed = ReportMarkup()
            parsed.feed(html)
            self.assertEqual(parsed.remote, [])
            self.assertTrue({"details", "summary", "table", "meter"}.issubset(parsed.tags))
            self.assertTrue({"script", "form", "iframe"}.isdisjoint(parsed.tags))
            self.assertEqual(len(parsed.ids), len(set(parsed.ids)))
            self.assertIn("SYNTHETIC_CANDIDATE_ONLY", html)
            self.assertIn("555/8", html)
            self.assertIn("不存在真实身份", html)

    def test_report_bundle_refuses_existing_destination_before_any_write(self):
        with tempfile.TemporaryDirectory() as temp:
            empty = Path(temp) / "empty"
            empty.mkdir()
            with self.assertRaises(FileExistsError):
                platform.export_bundle(empty)
            self.assertEqual(list(empty.iterdir()), [])
            existing = Path(temp) / "keep"
            existing.write_bytes(b"user-owned")
            with self.assertRaises(FileExistsError):
                platform.export_bundle(existing)
            self.assertEqual(existing.read_bytes(), b"user-owned")

    def test_cli_demo_report_is_usable_from_repository_root(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "demo"
            subprocess.run([sys.executable, "-B", "-m", "engineering.v003_platform",
                            "export", str(out)], check=True, timeout=45, capture_output=True)
            reports = json.loads((out / "report.json").read_bytes())
            self.assertEqual(reports["format"], "M-RIA-SYNTHETIC-PLATFORM-BUNDLE/1")
            self.assertEqual([row["fixture"] for row in reports["reports"]],
                             ["rp004-replay", "blind-18", "blind-72"])


if __name__ == "__main__":
    unittest.main()
