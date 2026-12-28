"""Construct, repeat, independently unpack and exercise the candidate distribution."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from engineering import release_assets as release


class ReleaseAssetsTest(unittest.TestCase):
    def test_build_repeat_extract_smoke_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            one, two = root / "one", root / "two"
            release.build("0.0.4", one)
            release.build("0.0.4", two)
            for name in ("M-RIA-v0.0.4.zip", "manifest.json", "SHA256SUMS"):
                self.assertEqual((one / name).read_bytes(), (two / name).read_bytes())
            archive = one / "M-RIA-v0.0.4.zip"
            manifest = release.verify(one)
            self.assertEqual(manifest["formal_models"], [])
            self.assertEqual(manifest["source_commit"], release.git("rev-parse", "HEAD").decode().strip())
            extracted = root / "extracted"
            for name, data in release.checked_zip(archive).items():
                path = extracted / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            output = root / "new-results"
            subprocess.run([sys.executable, "-B", str(extracted / "results/workflows/synthetic_workflow.py"),
                            str(output)], cwd=extracted, check=True, timeout=120)
            self.assertTrue((output / "engine/result.json").is_file())
            self.assertTrue((output / "workbench/index.html").is_file())
            self.assertTrue((output / "workbench/report.json").is_file())
            self.assertTrue((output / "verify.stdout.txt").read_bytes())
            archive.write_bytes(archive.read_bytes() + b"bad")
            with self.assertRaisesRegex(ValueError, "checksum"):
                release.verify(one)
            (two / "SHA256SUMS").write_bytes(b"forged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                release.verify(two)

    def test_path_escape_and_nonregular(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.zip"
            for name, mode in (("../x", 0o100644), ("C:x", 0o100644), ("link", 0o120777)):
                with zipfile.ZipFile(path, "w") as archive:
                    item = zipfile.ZipInfo(name)
                    item.create_system = 3
                    item.external_attr = mode << 16
                    archive.writestr(item, b"a")
                with self.assertRaises(ValueError):
                    release.checked_zip(path)

    def test_windows_reserved_names_and_ambiguous_components(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.zip"
            for name in ("CON", "docs/con.txt", "docs/AUX .md", "NUL/readme.md",
                         "docs/LPT9.dat", "docs/COM¹.csv", "docs/file.", "docs/folder /file",
                         "docs/name?", "docs/name|x", "docs/name\x01"):
                with self.subTest(name=name):
                    with zipfile.ZipFile(path, "w") as archive:
                        item = zipfile.ZipInfo(name)
                        item.create_system = 3
                        item.external_attr = 0o100644 << 16
                        archive.writestr(item, b"a")
                    with self.assertRaisesRegex(ValueError, "unsafe member"):
                        release.checked_zip(path)
            for name in ("docs/CONTEXT.md", "docs/COM10.txt", "engines/数据.zip"):
                release.safe_name(name)

    def test_registered_dependencies_exist_are_unique_and_acyclic(self):
        valid = [{"path": "a", "dependencies": []}, {"path": "b", "dependencies": ["a"]},
                 {"path": "c", "dependencies": ["a", "b"]}]
        release.validate_dependencies(valid)
        for deps in ([{"path": "a", "dependencies": ["missing"]}],
                     [{"path": "a", "dependencies": ["a"]}],
                     [{"path": "a", "dependencies": ["b"]}, {"path": "b", "dependencies": ["a"]}],
                     [{"path": "a", "dependencies": []}, {"path": "b", "dependencies": ["a","a"]}],
                     [{"path": "a", "dependencies": []}, {"path": "a", "dependencies": []}],
                     [{"path": "a", "dependencies": "a"}],
                     [{"path": "a"}]):
            with self.subTest(deps=deps):
                with self.assertRaises(ValueError):
                    release.validate_dependencies(deps)

    def test_duplicate_casefold(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dup.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for name in ("X", "x"):
                    item = zipfile.ZipInfo(name)
                    item.create_system = 3
                    item.external_attr = 0o100644 << 16
                    archive.writestr(item, b"x")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                release.checked_zip(path)

    def test_reject_bad_version(self):
        with self.assertRaisesRegex(ValueError, "version"):
            release.build("../../x", "wrong")


if __name__ == "__main__":
    unittest.main()
