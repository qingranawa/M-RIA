"""Contract, verification and end-to-end tests for the ENG offline workbench."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering import model_contract, v003_platform, v003_workbench as app


class WorkbenchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workbench = app.SyntheticWorkbench()
        cls.report = cls.workbench.execute("rp004-replay")
        cls.corpus = cls.workbench.snapshot()

    def test_sdk_keeps_original_contract_response(self):
        self.assertEqual(self.report, v003_platform.run_fixture("rp004-replay"))
        self.assertEqual(self.report["result"]["contract_version"], model_contract.CONTRACT_VERSION)
        self.assertFalse(self.report["authorized_for_real_use"])
        self.assertEqual({r["id"] for r in self.workbench.list_fixtures()},
                         {"rp004-replay", "blind-18", "blind-72"})

    def test_explicit_core_dispatcher_port_without_module_global(self):
        seen = []
        class RecordingDispatcher:
            def __init__(self):
                self.inner = model_contract.ModelRegistry()

            def register(self, descriptor, adapter):
                self.inner.register(descriptor, adapter)

            def evaluate(self, request):
                seen.append(request.model.model_id)
                return self.inner.evaluate(request)

        self.assertEqual(app.SyntheticWorkbench(RecordingDispatcher).execute("rp004-replay"),
                         self.report)
        self.assertEqual(seen, ["ENG_REPLAY"])

    def test_unapproved_or_arbitrary_payloads_are_rejected_before_dispatch(self):
        for value in ("notes.txt", "../rp004-replay", {}, ["rp004-replay"], True, None):
            with self.subTest(value=value):
                with patch.object(v003_platform, "eng_v002") as engine:
                    with self.assertRaisesRegex(ValueError, "^unknown built-in fixture$"):
                        self.workbench.execute(value)
                    engine.dispatch.assert_not_called()

    def test_exact_descriptive_comparisons_for_all_arms(self):
        rows = self.corpus["comparisons"]
        self.assertEqual(len(rows), 16)
        one = self.workbench.compare("A", "C")
        self.assertEqual(one["lower_endpoint_delta"], "365/64")
        self.assertEqual(one["upper_endpoint_delta"], "245/64")
        self.assertEqual(one["possible_interval_enclosure"], ["-235/64", "845/64"])
        self.assertEqual(rows, [self.workbench.compare(x, y) for x in "ABCD" for y in "ABCD"])
        self.assertEqual(self.workbench.compare("D", "C")["lower_endpoint_delta"], "0")
        self.assertFalse(one["authorized_for_real_use"])
        for q in ("a", "AA", [], 1):
            with self.assertRaises(ValueError):
                self.workbench.compare("A", q)

    def test_snapshot_cannot_mutate_instance_results(self):
        first = self.workbench.snapshot()
        first["reports"][0]["result"]["output"]["results"]["A"]["bounds"][0] = "999"
        self.assertEqual(self.workbench.snapshot(), self.corpus)
        self.assertEqual(self.corpus["comparison_kind"], "descriptive_only")
        self.assertEqual([r["result"]["output"].get("accepted_events")
                          for r in self.corpus["reports"]], [None, 18, 72])

    def test_artifact_html_contains_linked_data_and_exact_csp(self):
        markup = app.render(self.corpus).decode("utf-8")
        raw = re.search(r'<script type="application/json" id="workbench-data">(.*?)</script>',
                        markup, flags=re.S).group(1)
        self.assertEqual(json.loads(raw), self.corpus)
        script = re.search(r"<script>(.*?)</script>", markup, flags=re.S).group(1)
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", markup)
        self.assertIn("default-src 'none'", markup)
        self.assertIn("connect-src 'none'", markup)
        self.assertIn("form-action 'none'", markup)
        self.assertNotIn("<form", markup)
        self.assertNotIn("<script src", markup)
        self.assertNotIn("fetch(", script)
        self.assertIn("id=\"fixture\"", markup)
        dirty = {"x": "</script><img src=x onerror=a>"}
        self.assertNotIn("</script", app.safe_script_json(dirty))
        self.assertEqual(json.loads(app.safe_script_json(dirty)), dirty)

    def test_export_reproducibility_and_strict_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            first = self.workbench.export(a)
            self.assertEqual(first, self.workbench.export(b))
            self.assertEqual({item.name for item in a.iterdir()},
                             {"index.html", "report.json", "manifest.json"})
            for name in first["files"]:
                self.assertEqual((a / name).read_bytes(), (b / name).read_bytes())
            self.assertEqual(self.workbench.verify(a), first)
            with self.assertRaises(FileExistsError):
                self.workbench.export(a)
            report = a / "report.json"
            report.write_bytes(report.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "bundle bytes"):
                self.workbench.verify(a)

    def test_verify_never_follows_unknown_manifest_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "a"
            value = self.workbench.export(output)
            value["files"]["../anything"] = "0" * 64
            (output / "manifest.json").write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bundle manifest"):
                self.workbench.verify(output)

    def test_cli_actual_entry_and_privacy_preserving_error(self):
        def run(*args):
            return subprocess.run([sys.executable, "-B", "-m", "engineering.v003_workbench", *args],
                                  check=False, capture_output=True, text=True)
        with tempfile.TemporaryDirectory() as tmp:
            dest = str(Path(tmp) / "候选")
            for options in (("catalog",), ("run", "blind-18"), ("compare", "A", "D"),
                            ("export", dest), ("verify", dest)):
                output = run(*options)
                self.assertEqual(output.returncode, 0, output.stderr)
                self.assertFalse(json.loads(output.stdout)["authorized_for_real_use"])
            out = run("run", "private-person-placeholder")
            self.assertEqual(out.returncode, 2)
            self.assertNotIn("private-person-placeholder", out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
