"""Stage-one shadow runner contracts with real, isolated Git snapshots."""

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.lqc import shadow


class ShadowTests(unittest.TestCase):
    TEMPLATE = "综上所述，这为未来发展奠定了坚实基础。"
    ROOT_DOC = "docs/protocol-note.md"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.git("init", "-q", "-b", "main")
        self.write(self.ROOT_DOC, self.TEMPLATE + "\n")
        self.base = self.commit("base")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()

    def write(self, filename, contents):
        p = self.root / filename
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(contents.encode() if isinstance(contents, str) else contents)

    def commit(self, subject):
        self.git("add", "-A")
        self.git("-c", "user.name=LQC fixture", "-c", "user.email=lqc@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", subject)
        return self.git("rev-parse", "HEAD")

    def shadow(self, head, **kwargs):
        return shadow.observe(self.root, self.base, head, **kwargs)

    def test_old_occurrence_can_suppress_only_one_reordered_duplicate(self):
        self.write(self.ROOT_DOC, "Measured result.\n" + self.TEMPLATE + "\n\n" + self.TEMPLATE + "\n")
        report = self.shadow(self.commit("repeat"))
        self.assertEqual(report["status"], "observed")
        self.assertEqual(report["new_warnings"], {"LQC-03": 1})
        self.assertEqual(report["unchanged_warnings"], 1)
        self.assertNotIn(self.ROOT_DOC, str(report))
        self.assertNotIn(self.TEMPLATE, str(report))

    def test_exact_rename_preserves_the_document_baseline(self):
        self.git("mv", self.ROOT_DOC, "docs/renamed.md")
        report = self.shadow(self.commit("rename"))
        self.assertEqual(report["new_warnings"], {})
        self.assertEqual(report["unchanged_warnings"], 1)

    def test_nested_archive_and_science_research_are_out_of_scope(self):
        self.write("modules/IRRM/docs/technical/archives/old.md", self.TEMPLATE)
        self.write("research/real-case/notes.md", self.TEMPLATE)
        self.write("proposals/RP-123/a.md", self.TEMPLATE)
        report = self.shadow(self.commit("private research boundaries"))
        self.assertEqual(report["observed_files"], 0)
        self.assertEqual(report["new_warnings"], {})

    def test_bad_type_or_encoding_is_not_hidden_as_clean(self):
        link = self.root / "docs/linked.md"
        link.symlink_to("protocol-note.md")
        self.write("docs/incomplete.md", b"\xff\xfe")
        self.write("docs/allowed.md", self.TEMPLATE)
        report = self.shadow(self.commit("mixed inputs"))
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["skipped_files"], {"non_regular": 1, "invalid_utf8": 1})
        self.assertEqual(report["new_warnings"], {"LQC-03": 1})
        self.assertNotIn("linked", str(report))

    def test_exact_trial_merge_parents_verified_and_wrong_hash_blocked(self):
        self.git("switch", "-qc", "candidate")
        self.write("docs/new.md", self.TEMPLATE)
        candidate = self.commit("candidate")
        self.git("switch", "-q", "main")
        self.git("-c", "user.name=LQC fixture", "-c", "user.email=lqc@example.invalid",
                 "-c", "commit.gpgsign=false", "merge", "--no-ff", "--no-edit", candidate)
        report = self.shadow(self.git("rev-parse", "HEAD"), expected_pr_head=candidate)
        self.assertEqual(report["new_warnings"], {"LQC-03": 1})
        with self.assertRaises(ValueError):
            self.shadow(self.git("rev-parse", "HEAD"), expected_pr_head=self.base)
        with self.assertRaises(ValueError):
            self.shadow(candidate, expected_pr_head=candidate)

    def test_reads_committed_blobs_not_the_checkout(self):
        self.write("docs/new.md", self.TEMPLATE)
        approved_input = self.commit("add candidate doc")
        self.write("docs/new.md", "Dirty working tree is not scanned.")
        self.assertEqual(self.shadow(approved_input)["new_warnings"], {"LQC-03": 1})

    def test_actual_frozen_registry_replays_331_without_worktree_reads(self):
        path = Path(__file__).resolve().parents[2]
        base = "26b3d93c4e7e537fffc07cd3d3a5aced3987cf22"
        entries = shadow._frozen_paths(path, shadow.time.monotonic() + 15, base)
        self.assertEqual(len(entries), 331)
        self.assertEqual(shadow.observe(path, base, base, require_frozen_registry=True)["status"],
                         "no_eligible_files")

    def test_forged_frozen_registry_cannot_substitute_the_baseline(self):
        self.write(shadow.FROZEN_REGISTRY, '{"entries": []}')
        tampered = self.commit("fake freeze registry")
        with self.assertRaisesRegex(ValueError, "frozen_registry_unverified"):
            shadow.observe(self.root, tampered, tampered, require_frozen_registry=True)

    def test_missing_base_and_budget_exhaustion_are_not_clean(self):
        self.write("docs/new.md", "字" * (shadow.MAX_FILE_BYTES // 3 + 2))
        head = self.commit("large")
        report = self.shadow(head)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["skipped_files"], {"file_byte_limit": 1})
        with self.assertRaises(ValueError):
            shadow.observe(self.root, "0" * 40, head)

    def test_move_from_excluded_source_does_not_scan(self):
        self.write("research/JIRRM/stages/private-source.md", self.TEMPLATE)
        self.base = self.commit("excluded source")
        self.git("mv", "research/JIRRM/stages/private-source.md", "docs/new.md")
        report = self.shadow(self.commit("move from forbidden scope"))
        self.assertEqual(report["observed_files"], 0)
        self.assertEqual(report["new_warnings"], {})

    def test_migration_of_legacy_public_document_retains_baseline(self):
        (self.root / "governance").mkdir()
        self.git("mv", self.ROOT_DOC, "governance/README.md")
        report = self.shadow(self.commit("approved directory migration"))
        self.assertEqual(report["observed_files"], 1)
        self.assertEqual(report["new_warnings"], {})
        self.assertEqual(report["unchanged_warnings"], 1)



    def test_frozen_content_copy_in_eligible_path_is_not_scanned(self):
        old = "proposals/frozen-example.md"
        payload = (self.TEMPLATE + "\n").encode()
        self.write(old, payload)
        raw = json.dumps({"entries": [{"path": old}]}).encode()
        self.write(shadow.FROZEN_REGISTRY, raw)
        self.base = self.commit("synthetic pinned freeze")
        self.write("docs/public-looking-copy.md", payload)
        head = self.commit("copy frozen bytes")
        with patch.object(shadow, "FROZEN_DIGEST", hashlib.sha256(raw).hexdigest()):
            report = self.shadow(head, require_frozen_registry=True)
        self.assertEqual(report["observed_files"], 0)
        self.assertEqual(report["new_warnings"], {})
        self.assertEqual(report["skipped_files"], {"frozen_content": 1})


    def test_excluded_source_copy_is_not_scanned(self):
        payload = "Different synthetic excluded text.\n"
        self.write("research/IRRM/stages/excluded.md", payload)
        self.base = self.commit("excluded source")
        self.write("docs/copy.md", payload)
        report = self.shadow(self.commit("exact copy"))
        self.assertEqual(report["observed_files"], 0)
        self.assertEqual(report["bytes_read"], 0)
        self.assertEqual(report["skipped_files"], {"excluded_source_content": 1})

    def test_same_commit_excluded_source_copy_is_not_scanned(self):
        payload = "Synthetic duplicate in same target snapshot.\n"
        self.write("research/IRRM/stages/excluded.md", payload)
        self.write("docs/new-copy.md", payload)
        report = self.shadow(self.commit("simultaneous copies"))
        self.assertEqual(report["observed_files"], 0)
        self.assertEqual(report["bytes_read"], 0)
        self.assertEqual(report["skipped_files"], {"excluded_source_content": 1})

    def stage3_fixture(self):
        old = "proposals/frozen-example.md"
        new = "research/IRRM/proposals/frozen-example.md"
        payload = b"Synthetic frozen original.\n"
        digest = hashlib.sha256(payload).hexdigest()
        self.write(new, payload)
        raw = json.dumps({"entries": [{"path": old, "sha256": digest}]}).encode()
        self.write(shadow.FROZEN_REGISTRY, raw)
        self.base = self.commit("synthetic migrated source")
        oid = self.git("rev-parse", self.base + ":" + new)
        mapping = {"schema": "m-ria-frozen-path-migration-1", "entries": [
            {"old_path": old, "new_path": new, "sha256": digest, "mode": "100644", "git_blob": oid}]}
        return old, new, payload, raw, mapping

    def test_migrated_frozen_blob_is_excluded_before_read(self):
        old, new, payload, raw, mapping = self.stage3_fixture()
        mapped = json.dumps(mapping).encode()
        self.write(shadow.MIGRATION_MAP, mapped)
        self.base = self.commit("approved synthetic mapping")
        self.write("docs/public-looking-copy.md", payload)
        self.write("docs/fresh.md", "Unrelated new public prose.\n")
        with patch.object(shadow, "FROZEN_DIGEST", hashlib.sha256(raw).hexdigest()), \
             patch.object(shadow, "MIGRATION_DIGEST", hashlib.sha256(mapped).hexdigest()):
            report = self.shadow(self.commit("copy and fresh"), require_frozen_registry=True)
        self.assertEqual(report["observed_files"], 1)
        self.assertEqual(report["skipped_files"], {"frozen_content": 1})
        self.assertEqual(report["bytes_read"], len(b"Unrelated new public prose.\n"))

    def test_migration_bad_or_absent_mapping_fails_closed(self):
        old, new, payload, raw, mapping = self.stage3_fixture()
        with patch.object(shadow, "FROZEN_DIGEST", hashlib.sha256(raw).hexdigest()):
            self.write("docs/new.md", "new text")
            head = self.commit("new doc")
            with self.assertRaisesRegex(shadow.CoverageError, "frozen_registry_unverified"):
                self.shadow(head, require_frozen_registry=True)
            self.base = head
            mapping["entries"][0]["git_blob"] = "1" * 40
            mapped = json.dumps(mapping).encode()
            self.write(shadow.MIGRATION_MAP, mapped)
            self.base = self.commit("wrong source object")
            self.write("docs/another.md", "further new text")
            head = self.commit("further doc")
            with self.assertRaisesRegex(shadow.CoverageError, "frozen_registry_unverified"):
                self.shadow(head, require_frozen_registry=True)
            with patch.object(shadow, "MIGRATION_DIGEST", hashlib.sha256(mapped).hexdigest()):
                with self.assertRaisesRegex(shadow.CoverageError, "frozen_registry_unverified"):
                    self.shadow(head, require_frozen_registry=True)


if __name__ == "__main__":
    unittest.main()
