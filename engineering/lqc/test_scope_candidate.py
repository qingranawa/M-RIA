"""Offline v0.1.2 path policy acceptance; fixtures only, no real case data."""
import re
import subprocess
import unittest
from pathlib import Path

from engineering.lqc import shadow

POSITIVE = (
    "README.md", "README.en.md", "CHANGELOG.md", "CONTRIBUTING.md",
    "docs/README.md", "docs/strategy/roadmap.md", "docs/site-notes.MD",
    "modules/ENG/docs/technical/lqc/rules.md", "modules/ENG/docs/technical/lqc/validation.md",
    "modules/IRRM/docs/governance/notes.md", "modules/RICM/docs/roadmap/plan.txt",
    "governance/README.md", "governance/research-validation.md", "governance/proposals.md",
    "research/CORE/docs/technical/core-model-contract.md",
    "research/ENG/docs/overview/README.md", "research/IRRM/docs/references/reviews.md",
    "research/JIRRM/docs/issues/README.markdown", "research/RICM/docs/roadmap/plan.txt",
)
NEGATIVE = (
    "governance/governance_registry.json", "governance/unregistered.md", "governance/private/secret.md",
    "research/UNKNOWN/docs/technical/notes.md", "research/PREP-02/docs/technical/notes.md",
    "research/IRRM/stages/test.md", "research/ENG/validation/fixture.md",
    "research/RICM/docs/experiments/results.md", "research/JIRRM/docs/technical/archives/a.md",
    "research/CORE/docs/technical/FROZEN/a.md", "research/RICM/docs/technical/private/a.md",
    "research/IRRM/docs/references/real-data/a.md", "research/ENG/docs/technical/notes.py",
    "research/ENG/docs/other/a.md", "modules/UNKNOWN/docs/technical/a.md",
    "docs/archives/a.md", "docs/experiments/a.md", "docs/Private/a.md", "docs/real-data/a.md",
    "docs/fixture/a.md", "docs/technical/real-cases.md", "docs/technical/a.json",
    "archives/old.md", "proposals/RP-001/Rev.3/proposal.md", ".github/workflows/mqg-lqc.yml",
)


def trigger_match(path, patterns):
    # Local evaluator of the generated subset of GitHub Actions path glob
    # syntax: ordered negation, *, **, **/, ASCII [] and backslash escapes.
    included = False
    for raw in patterns:
        deny = raw.startswith("!")
        pattern = raw[1:] if deny else raw
        out, i = "", 0
        while i < len(pattern):
            if pattern.startswith("**/", i):
                out += "(?:.*/)?"; i += 3
            elif pattern.startswith("**", i):
                out += ".*"; i += 2
            elif pattern[i] == "*":
                out += "[^/]*"; i += 1
            elif pattern[i] == "[":
                end = pattern.index("]", i)
                out += pattern[i:end + 1]; i = end + 1
            elif pattern[i] == "\\":
                out += re.escape(pattern[i + 1]); i += 2
            else:
                out += re.escape(pattern[i]); i += 1
        if re.fullmatch(out, path):
            included = not deny
    return included


class PathScopeTests(unittest.TestCase):
    def test_positive_current_and_legacy_paths(self):
        for name in POSITIVE:
            with self.subTest(name=name):
                self.assertTrue(shadow._scope(name))

    def test_negative_documents_and_sensitive_paths(self):
        for name in NEGATIVE:
            with self.subTest(name=name):
                self.assertFalse(shadow._scope(name))

    def test_unsafe_paths(self):
        for name in ("/docs/a.md", "docs/../a.md", "docs//a.md", "docs/./a.md",
                     "docs/a\\b.md", "docs/a\x00.md", "docs/a\x7f.md"):
            with self.subTest(name=name):
                self.assertFalse(shadow._scope(name))


    def test_trigger_coverage_matches_positive_and_negative_fixtures(self):
        patterns = shadow.candidate_trigger_paths()
        for path in POSITIVE:
            with self.subTest(path=path):
                self.assertTrue(trigger_match(path, patterns))
        for path in NEGATIVE:
            with self.subTest(path=path):
                self.assertEqual(trigger_match(path, patterns), path == shadow.CONTROL_PATH)
        self.assertFalse(shadow._scope(shadow.CONTROL_PATH))

    def test_protected_document_is_excluded_from_trigger_plan(self):
        path = "docs/approved-frozen.md"
        self.assertTrue(trigger_match(path, shadow.candidate_trigger_paths()))
        self.assertFalse(trigger_match(path, shadow.candidate_trigger_paths([path])))
        self.assertTrue(shadow._scope(path))  # runtime registry is authoritative

    def test_real_public_tree_path_inventory_alignment(self):
        root = Path(__file__).resolve().parents[2]
        sha = "90acef19b164b5b09861ff86b975c3589e5fade7"
        proc = subprocess.run(["git","-C",str(root),"cat-file","-e",sha+"^{commit}"],
                              capture_output=True)
        if proc.returncode:
            self.skipTest("fixed historical public fixture not locally available")
        frozen = shadow._frozen_paths(root, shadow.time.monotonic()+15, sha)
        self.assertEqual(len(frozen), 331)
        raw = subprocess.check_output(["git","-C",str(root),"ls-tree","-r","--name-only","-z",sha])
        paths = raw.decode().rstrip("\0").split("\0")
        patterns = shadow.candidate_trigger_paths(frozen)
        for path in paths:
            expected = (shadow._scope(path) and path not in frozen) or path == shadow.CONTROL_PATH
            if trigger_match(path, patterns) != expected:
                self.fail("path filter disagreement: " + path)


    def test_fixed_stage3_public_snapshots_verify_all_frozen_object_metadata(self):
        root = Path(__file__).resolve().parents[2]
        for sha, expected in (("afc97eab565932a62b968c79013584c8349e8aef", 79),
                              ("fc1c6e6cc68625f0ae7f9e29de25a17e8fa29b57", 88)):
            with self.subTest(sha=sha):
                proc = subprocess.run(["git", "-C", str(root), "cat-file", "-e", sha + "^{commit}"],
                                      capture_output=True)
                if proc.returncode:
                    self.skipTest("fixed public stage-three snapshot not locally available")
                deadline = shadow.time.monotonic() + 15
                tree = shadow._metadata_tree(root, deadline, sha)
                entries = shadow._frozen_entries(root, deadline, sha)
                paths, objects = shadow._frozen_objects(root, deadline, sha, entries, tree)
                self.assertEqual((len(entries), len(paths), len(objects)), (331, 623, 149))
                self.assertEqual(sum(shadow._scope(path) and path not in paths and oid not in objects
                                     for path, (mode, kind, oid) in tree.items()
                                     if mode in {"100644", "100755"} and kind == "blob"), expected)



if __name__ == "__main__":
    unittest.main()
