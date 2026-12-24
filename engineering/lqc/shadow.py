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
HISTORICAL_DIRS = {"archives", "archive", "evidence", "history", "historical", "originals", "frozen"}
BLOB_MODE = {b"100644", b"100755"}
MAX_DIFF_BYTES = 512 * 1024
MAX_SECONDS = 15.0
FROZEN_REGISTRY = "engineering/baseline_registry.json"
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
    p = PurePosixPath(path)
    if (not path or path != p.as_posix() or p.is_absolute() or ".." in p.parts
            or "\\" in path or any(ord(c) < 32 for c in path)
            or p.suffix.lower() not in FORMATS):
        return False
    parts = p.parts
    if any(d.casefold() in HISTORICAL_DIRS for d in parts[:-1]):
        return False
    if len(parts) == 1:
        return ROOT_DOC.fullmatch(path) is not None
    return (parts[0] == "docs"
            or (len(parts) >= 5 and parts[0] == "modules" and parts[2] == "docs"
                and parts[3] in {"technical", "governance", "roadmap"}))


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
        if _scope(new):
            yield (old if op != b"A" and _scope(old) else None, new)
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


def _frozen_paths(root, deadline, base):
    oid, size = _object(root, deadline, base, FROZEN_REGISTRY)
    if size > MAX_FILE_BYTES:
        raise CoverageError("frozen_registry_unverified")
    frozen = _git(root, deadline, "cat-file", "blob", oid, max_bytes=size)
    if hashlib.sha256(frozen).hexdigest() != FROZEN_DIGEST:
        raise CoverageError("frozen_registry_unverified")
    return frozenset(entry["path"] for entry in json.loads(frozen)["entries"])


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
    protected = _frozen_paths(root, deadline, base) if require_frozen_registry else frozenset()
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
