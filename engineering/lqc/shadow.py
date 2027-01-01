"""Aggregate-only MQG/LQC observation over validated, immutable Git blobs."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from threading import Timer
from collections import Counter
from pathlib import Path, PurePosixPath

from .lqc import CHECK_NAME, COMMIT, FORMATS, MAX_FILE_BYTES, MAX_FILES, MAX_TOTAL_BYTES, RULE_VERSION, scan

ROOT_DOC = re.compile(r"README(?:\.[a-zA-Z-]+)?\.md|CHANGELOG\.md|CONTRIBUTING\.md")
# Candidate path policy only; the v0.1.2 language rules are unchanged.
HISTORICAL_DIRS = {"archives", "archive", "evidence", "history", "historical", "originals", "frozen"}
EXCLUDED_DIRS = HISTORICAL_DIRS | {
    "experiment", "experiments", "validation", "fixture", "fixtures", "sample", "samples",
    "private", "restricted", "confidential", "sensitive", "real-case", "real-cases",
    "real-data", "raw-data", "data", "dataset", "datasets", "raw", "logs",
    "participants", "participant", "consent", "inputs", "outputs", "results", "worktrees",
}
# File names identical to raw-data/private categories are also fail-closed.
EXCLUDED_STEMS = {
    "private", "restricted", "confidential", "sensitive", "real-case", "real-cases",
    "real-data", "raw-data", "dataset", "datasets", "participants", "participant", "consent",
    "archives", "archive", "evidence", "history", "historical", "originals", "frozen",
}
MODULES = ("CORE", "ENG", "IRRM", "JIRRM", "RICM")
LEGACY_DOC_CATEGORIES = ("technical", "governance", "roadmap")
RESEARCH_DOC_CATEGORIES = ("overview", "references", "issues", "roadmap", "technical", "governance")
GOVERNANCE_DOCS = frozenset("governance/" + name + ".md" for name in (
    "README", "branch-inventory", "branch-management", "development", "mae",
    "proposal-management", "proposals", "quality-gates", "research-validation",
    "review-management", "series",
))
DOC_PREFIXES = (("docs",),) + tuple(
    (root, module, "docs", category)
    for root, categories in (("modules", LEGACY_DOC_CATEGORIES), ("research", RESEARCH_DOC_CATEGORIES))
    for module in MODULES for category in categories
)
CONTROL_PATH = ".github/workflows/mqg-lqc.yml"
BLOB_MODE = {b"100644", b"100755"}
MAX_DIFF_BYTES = 512 * 1024
MAX_SECONDS = 15.0
FROZEN_REGISTRY = "engineering/baseline_registry.json"
MIGRATION_MAP = "governance/frozen-assets-stage3.json"
MIGRATION_DIGEST = "de6bc121defe6d08c7b3311f4a1f2a54b6129137fa334ea54a5edfc0b4a20c89"
FROZEN_DIGEST = "660aa3ec0d5369187a657cfaa1ea8d95a966ab3c22e9b5c317a4c68c921d9e50"


class CoverageError(ValueError):
    """Fixed category only; never include repository filenames or source text."""


def _git(root, deadline, *args, max_bytes=MAX_DIFF_BYTES):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise CoverageError("time_limit")
    env = {**os.environ, "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
           "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}
    with subprocess.Popen(
        ["git", "--literal-pathspecs", "-C", str(root), *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
    ) as process:
        def terminate():
            if process.poll() is None:
                process.kill()

        watchdog = Timer(remaining, terminate)
        watchdog.daemon = True
        watchdog.start()
        try:
            output = process.stdout.read(max_bytes + 1)
            if len(output) > max_bytes:
                terminate()
                raise CoverageError("git_output_limit")
            process.wait()
            if time.monotonic() >= deadline:
                raise CoverageError("time_limit")
            if process.returncode:
                raise CoverageError("git_resolution")
            return output
        finally:
            watchdog.cancel()
            terminate()



def _resolve_commit(root, deadline, sha):
    if not COMMIT.fullmatch(sha):
        raise CoverageError("invalid_commit")
    result = _git(root, deadline, "rev-parse", "--verify", sha + "^{commit}", max_bytes=41)
    if result.strip() != sha.encode("ascii"):
        raise CoverageError("invalid_commit")


def _scope(path):
    if not isinstance(path, str):
        return False
    p = PurePosixPath(path)
    if (not path or path != p.as_posix() or p.is_absolute() or ".." in p.parts
            or "\\" in path or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in path)
            or p.suffix.lower() not in FORMATS):
        return False
    parts = p.parts
    if (any(d.casefold() in EXCLUDED_DIRS for d in parts[:-1])
            or p.stem.casefold() in EXCLUDED_STEMS):
        return False
    if len(parts) == 1:
        return ROOT_DOC.fullmatch(path) is not None
    if path in GOVERNANCE_DOCS:
        return True
    return any(len(parts) > len(prefix) and parts[:len(prefix)] == prefix for prefix in DOC_PREFIXES)


def _case_glob(value):
    # GitHub path filters support ASCII character classes.
    return "".join("[" + c.lower() + c.upper() + "]" if c.isascii() and c.isalpha() else c
                   for c in value)


def candidate_trigger_paths(protected=()):
    """Offline candidate path list for *both* push and pull_request.

    This does not edit or deploy a workflow. It is intentionally a safe
    trigger superset: malformed paths, multilingual README suffixes outside
    ROOT_DOC, GitHub's rename/delete and 300-file semantics, and the one
    control-plane workflow path can trigger a job without permitting a scan.
    The immutable-blob _scope + frozen registry remain the actual read gate.
    """
    patterns = ["README.md", "README.*.md", "CHANGELOG.md", "CONTRIBUTING.md"]
    patterns.extend(sorted(GOVERNANCE_DOCS))
    extensions = tuple(_case_glob(ext) for ext in sorted(FORMATS))
    patterns.extend("/".join(prefix) + "/**" + ext for prefix in DOC_PREFIXES for ext in extensions)
    for name in sorted(EXCLUDED_DIRS):
        token = _case_glob(name)
        patterns.append("!**/" + token + "/**")
    for name in sorted(EXCLUDED_STEMS):
        token = _case_glob(name)
        patterns.extend("!**/" + token + ext for ext in extensions)
    # The candidate path filter is prepared from the verified frozen registry;
    # runtime exclusion independently verifies the exact registry hash.
    for path in sorted(set(protected)):
        if _scope(path):
            literal = "".join("\\" + c if c in "\\*?[]+!" else c for c in path)
            patterns.append("!" + literal)
    patterns.append(CONTROL_PATH)
    return patterns


def _paths(root, deadline, before, after):
    rows = _git(root, deadline, "diff", "--no-ext-diff", "--no-textconv", "--find-renames=100%",
                "--diff-filter=ACMRT", "--name-status", "-z", before, after, "--").split(b"\0")
    pos = 0
    while pos + 1 < len(rows):
        op = rows[pos]
        old = rows[pos + 1].decode("utf-8", errors="surrogateescape")
        pos += 2
        if op.startswith((b"R", b"C")):
            new = rows[pos].decode("utf-8", errors="surrogateescape")
            pos += 1
        else:
            new = old
        # A rename/copy into a public-looking pathname cannot grant access
        # to a previously excluded source. Legitimate old public documents
        # migrating into the new whitelist retain their old baseline.
        if op.startswith((b"R", b"C")) and not _scope(old):
            continue
        if _scope(new):
            yield (old if op != b"A" else None, new)
    if pos != len(rows) - 1 or rows[-1:] != [b""]:
        raise CoverageError("invalid_diff")


def _object(root, deadline, revision, path):
    row = _git(root, deadline, "ls-tree", "-l", "-z", revision, "--", path, max_bytes=8192)
    try:
        fields, name = row.removesuffix(b"\0").split(b"\t", 1)
        mode, kind, oid, size = fields.split()
        if name != os.fsencode(path) or b"\0" in name:
            raise ValueError
        if mode not in BLOB_MODE or kind != b"blob":
            raise CoverageError("non_regular")
        num_bytes = int(size)
        if num_bytes < 0 or not COMMIT.fullmatch(oid.decode("ascii")):
            raise ValueError
    except CoverageError:
        raise
    except (ValueError, UnicodeError) as error:
        raise CoverageError("invalid_tree") from error
    return oid.decode("ascii"), num_bytes


def _signatures(path, data):
    try:
        text = data.decode("utf-8")
    except UnicodeError as error:
        raise CoverageError("invalid_utf8") from error
    try:
        hits = scan(path, text)
    except ValueError as error:
        raise CoverageError("parser_limit") from error
    lines = text.splitlines()
    signals = Counter()
    for h in hits:
        span = lines[h.line - 1][h.column - 1:h.end_column - 1]
        fingerprint = hashlib.sha256(" ".join(span.split()).encode("utf-8")).hexdigest()
        signals[(h.rule, fingerprint)] += 1
    return signals


def _pinned_json(root, deadline, base, path, digest):
    oid, size = _object(root, deadline, base, path)
    if size > MAX_FILE_BYTES:
        raise CoverageError("frozen_registry_unverified")
    raw = _git(root, deadline, "cat-file", "blob", oid, max_bytes=size)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise CoverageError("frozen_registry_unverified")
    return json.loads(raw)


def _frozen_entries(root, deadline, base):
    rows = _pinned_json(root, deadline, base, FROZEN_REGISTRY, FROZEN_DIGEST)["entries"]
    entries = {row["path"]: row.get("sha256") for row in rows}
    if len(entries) != len(rows):
        raise CoverageError("frozen_registry_unverified")
    return entries


def _frozen_paths(root, deadline, base):
    return frozenset(_frozen_entries(root, deadline, base))


def _metadata_tree(root, deadline, revision):
    rows = _git(root, deadline, "ls-tree", "-r", "-z", "--full-tree", revision).split(b"\0")
    if rows[-1:] != [b""]:
        raise CoverageError("frozen_registry_unverified")
    tree = {}
    for row in rows[:-1]:
        fields, name = row.split(b"\t", 1)
        path = os.fsdecode(name)
        mode, kind, oid = fields.decode("ascii").split()
        if path in tree or not COMMIT.fullmatch(oid):
            raise CoverageError("frozen_registry_unverified")
        tree[path] = (mode, kind, oid)
    return tree


def _frozen_objects(root, deadline, base, entries, tree):
    """Resolve pinned identities using only immutable tree metadata."""
    protected = set(entries)
    found = set()
    if MIGRATION_MAP in tree:
        try:
            data = _pinned_json(root, deadline, base, MIGRATION_MAP, MIGRATION_DIGEST)
            rows = data["entries"]
            original = {row["old_path"]: row["sha256"] for row in rows}
            if (data["schema"] != "m-ria-frozen-path-migration-1"
                    or len(rows) != len(original) or original != entries
                    or len({row["new_path"] for row in rows}) != len(rows)):
                raise CoverageError("frozen_registry_unverified")
            for row in rows:
                old, new = row["old_path"], row["new_path"]
                mode, oid = row["mode"], row["git_blob"]
                if (mode.encode("ascii") not in BLOB_MODE or not COMMIT.fullmatch(oid)
                        or tree.get(new) != (mode, "blob", oid)
                        or (new != old and old in tree)):
                    raise CoverageError("frozen_registry_unverified")
                protected.add(new)
                found.add(oid)
        except (KeyError, TypeError, UnicodeError) as error:
            raise CoverageError("frozen_registry_unverified") from error
    else:
        # Historical baselines before the approved migration still have every
        # registered source path. Missing map + missing original fails closed.
        for path in protected:
            mode, kind, oid = tree.get(path, ("", "", ""))
            if mode.encode("ascii") not in BLOB_MODE or kind != "blob":
                raise CoverageError("frozen_registry_unverified")
            found.add(oid)
    return frozenset(protected), frozenset(found)


def observe(root, base, target, *, expected_pr_head=None, max_seconds=MAX_SECONDS,
            require_frozen_registry=False):
    started, cpu_started = time.monotonic(), time.process_time()
    deadline = started + max_seconds
    for sha in (base, target):
        _resolve_commit(root, deadline, sha)
    if expected_pr_head is not None:
        _resolve_commit(root, deadline, expected_pr_head)
        parents = _git(root, deadline, "rev-list", "--parents", "-1", target, max_bytes=124).decode("ascii").split()
        if parents != [target, base, expected_pr_head]:
            raise CoverageError("trial_parents")
    else:
        try:
            _git(root, deadline, "merge-base", "--is-ancestor", base, target, max_bytes=0)
        except CoverageError as error:
            if str(error) != "git_resolution":
                raise
            raise CoverageError("non_ancestor_baseline") from error
    protected = protected_objects = frozenset()
    # Exact duplicate source identities from excluded Markdown/text paths must
    # not be re-admitted as copies into an eligible name. No content is read.
    tree = _metadata_tree(root, deadline, base)
    target_tree = _metadata_tree(root, deadline, target)
    excluded_objects = {oid for snapshot in (tree, target_tree)
                        for path, (mode, kind, oid) in snapshot.items()
                        if kind == "blob" and PurePosixPath(path).suffix.lower() in FORMATS
                        and not _scope(path)}
    if require_frozen_registry:
        entries = _frozen_entries(root, deadline, base)
        protected, protected_objects = _frozen_objects(root, deadline, base, entries, tree)
    files = [(old, new) for old, new in _paths(root, deadline, base, target)
             if old not in protected and new not in protected]
    observed = read_bytes = unchanged = 0
    skips, new_warnings = Counter(), Counter()
    for index, (old_path, new_path) in enumerate(files):
        if index >= MAX_FILES:
            skips["file_count_limit"] += len(files) - index
            break
        if time.monotonic() >= deadline:
            skips["time_limit"] += len(files) - index
            break
        try:
            new_object = _object(root, deadline, target, new_path)
            old_object = _object(root, deadline, base, old_path) if old_path is not None else None
            objects = list(dict.fromkeys(x for x in (new_object, old_object) if x is not None))
            if any(oid in protected_objects for oid, _ in objects):
                raise CoverageError("frozen_content")
            if any(oid in excluded_objects for oid, _ in objects):
                raise CoverageError("excluded_source_content")
            if any(size > MAX_FILE_BYTES for _, size in objects):
                raise CoverageError("file_byte_limit")
            if read_bytes + sum(size for _, size in objects) > MAX_TOTAL_BYTES:
                raise CoverageError("total_byte_limit")
            payloads = {}
            for oid, size in objects:
                data = _git(root, deadline, "cat-file", "blob", oid, max_bytes=size)
                if len(data) != size:
                    raise CoverageError("blob_size")
                read_bytes += len(data)
                payloads[oid] = data
            after = _signatures(new_path, payloads[new_object[0]])
            before = _signatures(old_path, payloads[old_object[0]]) if old_object is not None else Counter()
            observed += 1
            unchanged += sum((after & before).values())
            for (rule, _), count in (after - before).items():
                new_warnings[rule] += count
        except CoverageError as error:
            skips[str(error)] += 1
    return {
        "check": CHECK_NAME, "rules_version": RULE_VERSION,
        "status": "partial" if skips else ("observed" if observed else "no_eligible_files"),
        "eligible_files": len(files), "observed_files": observed,
        "skipped_files": dict(skips), "bytes_read": read_bytes,
        "new_warnings": dict(new_warnings), "unchanged_warnings": unchanged,
        "wall_ms": round((time.monotonic() - started) * 1000),
        "python_cpu_ms": round((time.process_time() - cpu_started) * 1000),
        "external_requests": 0, "human_labels_collected": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--base", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--expected-pr-head")
    parser.add_argument("--require-frozen-registry", action="store_true")
    args = parser.parse_args()
    try:
        report = observe(args.root, args.base, args.target, expected_pr_head=args.expected_pr_head,
                         require_frozen_registry=args.require_frozen_registry)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        category = str(error) if isinstance(error, CoverageError) else "unavailable"
        report = {"check": CHECK_NAME, "rules_version": RULE_VERSION, "status": "unavailable",
                  "reason": category, "human_labels_collected": 0, "external_requests": 0}
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    # No process result is used to signal language quality. Scope/tool faults are
    # visible as structured observations, and no workflow relies on this status.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
