"""Check local JR02 proposal evidence structure and bytes; never execute a suite."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

FORMAT = "jr02-new-evidence-v0.2-candidate"
PURPOSE = "synthetic_engineering_only"
HISTORICAL_FIXTURE_SHA256 = "913963b6f31f1475007a0b9cafdb3765162992de0fb1933ee908385f6535c0ef"
SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)
OID = re.compile(r"[0-9a-f]{40}", re.ASCII)
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", re.ASCII)
FILENAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", re.ASCII)
INPUT_ROLES = {"sources", "fixture", "validator", "expected", "protocol"}
RUN_ROLES = {"stdout", "stderr", "receipt"}

class EvidenceError(ValueError):
    """Malformed evidence or mismatching bytes."""

def require(condition, error):
    if not condition:
        raise EvidenceError(error)

def keys(value, wanted, error):
    require(isinstance(value, dict) and set(value) == wanted, error)

def matches(regex, value):
    return isinstance(value, str) and regex.fullmatch(value) is not None

def no_dup(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "duplicate-json-key")
        result[k] = v
    return result

def no_float(_):
    raise EvidenceError("non-integer-json-number")

def parse(data):
    try:
        return json.loads(
            data.decode("utf-8"), object_pairs_hook=no_dup,
            parse_float=no_float, parse_constant=no_float,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise EvidenceError("invalid-json") from exc

def stable_bytes(obj):
    return json.dumps(
        obj, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode("ascii")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read_regular(directory, name, limit):
    require(matches(FILENAME, name) and name not in {".", ".."}, "invalid-filename")
    path = directory / name
    try:
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "not-regular-single-link-file")
        require(st.st_size <= limit, "file-too-large")
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as f:
            opened = os.fstat(f.fileno())
            require(stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1, "not-regular-single-link-file")
            require((st.st_dev, st.st_ino) == (opened.st_dev, opened.st_ino), "file-changed")
            data = f.read(limit + 1)
    except OSError as exc:
        raise EvidenceError("read-failed") from exc
    require(len(data) == st.st_size and len(data) <= limit, "file-size-changed")
    return data

def verify(directory, expected_input_lock_sha256=None, expected_bundle_sha256=None):
    """Verify bytes, and optionally match independently supplied digests.

    Digest equality does not certify the provenance or timestamp of the anchor.
    """
    directory = Path(directory)
    require(not directory.is_symlink() and directory.is_dir(), "not-bundle-directory")
    manifest = read_regular(directory, "bundle.json", 1 << 20)
    bundle_sha = sha(manifest)
    if expected_bundle_sha256 is not None:
        require(matches(SHA, expected_bundle_sha256) and bundle_sha == expected_bundle_sha256,
                "supplied-bundle-digest-mismatch")
    obj = parse(manifest)
    keys(obj, {"format", "purpose", "evidence_type", "input_lock", "input_lock_sha256", "runs"}, "manifest-fields")
    require(obj["format"] == FORMAT and obj["purpose"] == PURPOSE, "unapproved-purpose")
    require(obj["evidence_type"] == "new_synthetic_fixture", "not-new-evidence")
    lock = obj["input_lock"]
    keys(lock, {"source_commit", "inputs", "expected_cases", "expected_checks"}, "lock-fields")
    require(matches(OID, lock["source_commit"]), "invalid-source-oid")
    lock_sha = sha(stable_bytes(lock))
    require(obj["input_lock_sha256"] == lock_sha, "lock-digest-mismatch")
    if expected_input_lock_sha256 is not None:
        require(matches(SHA, expected_input_lock_sha256) and lock_sha == expected_input_lock_sha256,
                "supplied-lock-digest-mismatch")
    for count in (lock["expected_cases"], lock["expected_checks"]):
        require(type(count) is int and 0 < count <= 1_000_000, "invalid-expected-count")
    used_names = {"bundle.json"}
    def blob(role):
        keys(role, {"file", "sha256"}, "file-bind-fields")
        name = role["file"]
        require(matches(FILENAME, name), "invalid-filename")
        require(name.casefold() not in used_names, "aliased-file")
        used_names.add(name.casefold())
        require(matches(SHA, role["sha256"]), "invalid-file-digest")
        data = read_regular(directory, name, 16 << 20)
        require(sha(data) == role["sha256"], "file-digest-mismatch")
        return data
    keys(lock["inputs"], INPUT_ROLES, "input-roles")
    for role in sorted(INPUT_ROLES):
        data = blob(lock["inputs"][role])
        if role == "fixture":
            require(sha(data) != HISTORICAL_FIXTURE_SHA256, "historical-fixture-in-new-package")
    runs = obj["runs"]
    require(isinstance(runs, list) and len(runs) == 2, "expected-exactly-two-runs")
    modes, execution_ids, runtimes = set(), set(), set()
    for run in runs:
        keys(run, RUN_ROLES, "run-roles")
        artifacts = {role: blob(run[role]) for role in sorted(RUN_ROLES)}
        receipt = parse(artifacts["receipt"])
        keys(receipt, {"mode", "execution_id", "runtime", "input_lock_sha256", "exit_code", "stdout_sha256", "stderr_sha256"}, "receipt-fields")
        mode = receipt["mode"]
        require(isinstance(mode, str) and mode in {"normal", "-OO"} and mode not in modes, "invalid-or-duplicate-mode")
        modes.add(mode)
        token = receipt["execution_id"]
        require(matches(IDENT, token) and token not in execution_ids, "invalid-or-duplicate-run-id")
        execution_ids.add(token)
        require(matches(IDENT, receipt["runtime"]), "runtime-missing")
        runtimes.add(receipt["runtime"])
        require(receipt["input_lock_sha256"] == lock_sha, "run-input-lock-mismatch")
        require(type(receipt["exit_code"]) is int and receipt["exit_code"] == 0, "run-failed")
        require(receipt["stdout_sha256"] == sha(artifacts["stdout"]), "receipt-stdout-mismatch")
        require(receipt["stderr_sha256"] == sha(artifacts["stderr"]), "receipt-stderr-mismatch")
        out = parse(artifacts["stdout"])
        keys(out, {"mode", "input_lock_sha256", "cases", "checks", "failures"}, "output-fields")
        require(out["mode"] == mode and out["input_lock_sha256"] == lock_sha, "output-binding-mismatch")
        require(type(out["cases"]) is int and out["cases"] == lock["expected_cases"], "case-count-mismatch")
        require(type(out["checks"]) is int and out["checks"] == lock["expected_checks"], "check-count-mismatch")
        require(type(out["failures"]) is int and out["failures"] == 0, "output-failures")
    require(len(runtimes) == 1, "interpreter-mismatch")
    return {
        "bundle_sha256": bundle_sha,
        "supplied_bundle_digest_matched": expected_bundle_sha256 is not None,
        "supplied_input_lock_digest_matched": expected_input_lock_sha256 is not None,
        "input_lock_sha256": lock_sha,
        "verified_local_bytes_and_structure": True,
        "historical_v17_recovered": False,
        "independence_or_time_verified": False,
        "scientific_acceptance": False,
        "authorizes_continuation": False,
    }

def main(argv):
    parser = argparse.ArgumentParser(description="Check local synthetic evidence structure and bytes; no authorization.")
    parser.add_argument("bundle_directory")
    parser.add_argument("--expected-input-lock-sha256")
    parser.add_argument("--expected-bundle-sha256")
    args = parser.parse_args(argv[1:])
    try:
        result = verify(args.bundle_directory, args.expected_input_lock_sha256, args.expected_bundle_sha256)
    except EvidenceError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 2
    sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
