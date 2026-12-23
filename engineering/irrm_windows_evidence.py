"""Capture and review only frozen constructed regressions, never real GJ-1 authority."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import stat as statlib
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "a47c16077f3a48ed6dd15b3e527d3dfd865ff296"
TREE = "88c6ba2ec61c31922ed6ca39762323e0325be822"
PREP = "research/PREP-02"
JOINT = "proposals/RP-006/v0.2"
M5 = f"{PREP}/M-RIA-RP-005_v0.4_M5_submission.zip"
JOINT_REPORT = f"{JOINT}/test_results.txt"
INPUTS = (
    f"{PREP}/preflight.py", M5, f"{JOINT}/validate_joint.py",
    f"{JOINT}/joint.py", f"{JOINT}/M-RIA_M5-E_PREP-02.zip", JOINT_REPORT,
)
RUNS = {
    "prep02-normal": (PREP, ["preflight.py", "--out", "frozen-output"], "0"),
    "prep02-inherited-oo": (PREP, ["-OO", "preflight.py", "--out", "frozen-output"], "2"),
    "rp006": (JOINT, ["validate_joint.py"], "0"),
}
CI_KEYS = ("CI", "GITHUB_ACTIONS", "GITLAB_CI", "TF_BUILD", "BUILD_BUILDID",
           "JENKINS_URL", "CIRCLECI", "APPVEYOR", "BUILDKITE", "TEAMCITY_VERSION")
SYSTEM_KEYS = frozenset(("PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC",
                         "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LANG", "LC_ALL"))
MAX_ARTIFACT_BYTES = 4 * 1024 * 1024
PROBE = {"optimization_level": "0", "returncode": 1, "assertion_triggered": True}


def require(condition, error):
    if not condition:
        raise ValueError(error)


def same(a, b):
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(
        b, sort_keys=True, allow_nan=False)


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stat(data):
    return {"bytes": len(data), "sha256": sha(data)}


def normalized(data):
    return data.replace(b"\r\n", b"\n")


def environment():
    return {k: v for k, v in os.environ.items() if k.upper() in SYSTEM_KEYS}


def pinned_inputs():
    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(ROOT), *args],
            env={**environment(), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"},
            timeout=30, stderr=subprocess.PIPE,
        )

    require(git("rev-parse", f"{COMMIT}^{{tree}}").decode("ascii").strip() == TREE,
            "frozen baseline tree mismatch")
    return {p: git("cat-file", "blob", f"{COMMIT}:{p}") for p in INPUTS}


def descriptor(name):
    package, args, opt = RUNS[name]
    return {"cwd_in_pinned_tree": package, "argv": ["python", "-B", *args],
            "PYTHONOPTIMIZE": opt}


def output_paths(name):
    paths = {f"{name}/launcher.stdout.bin", f"{name}/launcher.stderr.bin"}
    if name != "rp006":
        paths |= {f"{name}/frozen-output/{file}"
                  for file in ("stdout.bin", "stderr.bin", "result.json")}
    return paths


def plain_stat(path):
    info = path.lstat()
    require(not statlib.S_ISLNK(info.st_mode)
            and not (getattr(info, "st_file_attributes", 0) & getattr(
                statlib, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)),
            "evidence must not contain symbolic links or junctions")
    return info


def inspect_paths(bundle, expected_files):
    allowed_dirs = {
        parent.as_posix() for filename in expected_files
        for parent in Path(filename).parents if parent != Path(".")
    }
    paths = {}
    pending = [bundle]
    require(statlib.S_ISDIR(plain_stat(bundle).st_mode), "invalid bundle directory")
    while pending:
        for path in pending.pop().iterdir():
            info = plain_stat(path)
            relative = path.relative_to(bundle).as_posix()
            if statlib.S_ISDIR(info.st_mode):
                require(relative in allowed_dirs, "unexpected evidence directory")
                pending.append(path)
                continue
            require(relative in expected_files or relative == "manifest.json",
                    "unexpected evidence paths")
            require(statlib.S_ISREG(info.st_mode) and info.st_size <= MAX_ARTIFACT_BYTES,
                    "nonregular or oversized evidence file")
            paths[relative] = path
    return paths


def parse(raw):
    def pairs(items):
        result = dict(items)
        require(len(result) == len(items), "duplicate JSON key")
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def parse_utc(value, label):
    require(isinstance(value, str), f"{label}: invalid time")
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{label}: invalid time") from None
    require(dt.utcoffset() == timezone.utc.utcoffset(None), f"{label}: UTC offset required")
    return dt


def verify(bundle, inputs):
    require(statlib.S_ISDIR(plain_stat(bundle).st_mode), "invalid bundle directory")
    manifest_path = bundle / "manifest.json"
    info = plain_stat(manifest_path)
    require(statlib.S_ISREG(info.st_mode) and info.st_size <= MAX_ARTIFACT_BYTES,
            "invalid manifest file")
    manifest_bytes = manifest_path.read_bytes()
    manifest = parse(manifest_bytes)
    require(isinstance(manifest, dict) and set(manifest) == {
        "schema", "scope", "baseline", "input_digests", "mode", "runtime", "runs", "artifacts"
    }, "invalid manifest envelope")
    require(manifest["schema"] == 1 and manifest["scope"] == "CONSTRUCTED_ONLY",
            "invalid synthetic evidence schema/scope")
    require(same(manifest["baseline"], {"commit": COMMIT, "tree": TREE}),
            "evidence baseline mismatch")
    require(same(manifest["input_digests"], {p: stat(b) for p, b in inputs.items()}),
            "pinned input digest mismatch")
    mode, runtime = manifest["mode"], manifest["runtime"]
    require(mode in ("windows-local", "portable-smoke"), "invalid evidence mode")
    require(isinstance(runtime, dict) and set(runtime) == {"system", "platform", "python", "ci_markers"}
            and all(isinstance(runtime[k], str) and runtime[k] for k in ("system", "platform", "python"))
            and isinstance(runtime["ci_markers"], list)
            and all(isinstance(k, str) and k in CI_KEYS for k in runtime["ci_markers"]),
            "invalid runtime record")
    if mode == "windows-local":
        require(runtime["system"] == "Windows" and not runtime["ci_markers"],
                "not a local Windows evidence candidate")
    runs = manifest["runs"]
    require(isinstance(runs, dict) and bool(runs) and set(runs) <= set(RUNS),
            "invalid constructed check selection")
    expected = set().union(*(output_paths(name) for name in runs))
    paths = inspect_paths(bundle, expected)
    require(paths.pop("manifest.json").read_bytes() == manifest_bytes,
            "manifest changed during review")
    arts = manifest["artifacts"]
    require(isinstance(arts, dict) and set(paths) == set(arts), "artifact inventory mismatch")
    raw = {f: path.read_bytes() for f, path in paths.items()}
    require(all(same(stat(b), arts[f]) for f, b in raw.items()), "artifact digest mismatch")
    with zipfile.ZipFile(io.BytesIO(inputs[M5])) as archive:
        expected_prep = archive.read("M-RIA-RP-005_v0.4_M5_test_results.txt")
    for name, record in runs.items():
        require(isinstance(record, dict) and set(record) == {
            "command", "started_at", "finished_at", "exit_code"
        } and same(record["command"], descriptor(name)), f"{name}: command mismatch")
        started, finished = (parse_utc(record[key], name) for key in ("started_at", "finished_at"))
        require(started <= finished, f"{name}: invalid chronology")
        require(type(record["exit_code"]) is int and record["exit_code"] == 0,
                f"{name}: constructed command incomplete or failed")
        require(output_paths(name) <= set(raw), f"{name}: required original evidence missing")
        if name == "rp006":
            require(normalized(raw[f"{name}/launcher.stdout.bin"]) ==
                    normalized(inputs[JOINT_REPORT])
                    and not raw[f"{name}/launcher.stderr.bin"], "RP-006 console mismatch")
            continue
        prefix = f"{name}/frozen-output"
        result = parse(raw[f"{prefix}/result.json"])
        require(isinstance(result, dict) and same(result, parse(raw[f"{name}/launcher.stdout.bin"]))
                and not raw[f"{name}/launcher.stderr.bin"], "PREP-02 launcher result mismatch")
        require(result.get("system") == runtime["system"]
                and result.get("platform") == runtime["platform"]
                and result.get("python") == runtime["python"]
                and result.get("windows_actual_run_passed") is (runtime["system"] == "Windows"),
                "PREP-02 platform mismatch")
        checks = {
            "status": "PASS", "returncode": 0, "archive_sha256": sha(inputs[M5]),
            "stdout_sha256": sha(raw[f"{prefix}/stdout.bin"]),
            "assertions_enabled": True, "validation_PYTHONOPTIMIZE": "0",
            "normalized_stdout_matches": True, "frozen_files_unchanged": True,
            "assertion_probe": {"direct": PROBE, "descendant": PROBE},
            "launcher_optimization_level": int(RUNS[name][2]),
            "inherited_PYTHONOPTIMIZE": RUNS[name][2],
            "top_manifest_count": 45, "baseline_manifest_count": 20,
            "scope": "constructed regression only; no real trial or human data",
        }
        require(set(result) == set(checks) | {"system", "platform", "python",
                                               "windows_actual_run_passed", "utc"},
                "unexpected or missing PREP-02 original PASS fields")
        require(all(same(result[key], value) for key, value in checks.items()),
                "PREP-02 original result or direct/descendant probe mismatch")
        require(started <= parse_utc(result["utc"], "PREP-02 original") <= finished,
                "PREP-02 original timestamp outside launcher interval")
        require(normalized(raw[f"{prefix}/stdout.bin"]) == normalized(expected_prep)
                and not raw[f"{prefix}/stderr.bin"], "PREP-02 frozen validator output mismatch")
    return {
        "status": "PORTABLE_SMOKE_ONLY" if mode == "portable-smoke"
                  else "WINDOWS_CANDIDATE_PENDING_INDEPENDENT_REVIEW",
        "checks": {name: "MATCHES_FROZEN_CONSTRUCTED_REFERENCE" for name in sorted(runs)},
        "bundle_manifest_sha256": sha(manifest_bytes),
        "local_windows_verified": False, "gj1_passed": False, "real_trial_authorized": False,
    }


def capture(out, selected, smoke):
    system = platform.system()
    markers = [key for key in CI_KEYS if os.environ.get(key)]
    require(smoke or sys.platform == "win32" and system == "Windows" and not markers,
            "authorized local Windows required; use --portable-smoke only for rehearsal")
    require(not out.is_symlink() and not out.resolve().is_relative_to(ROOT),
            "choose an evidence output outside the checkout")
    require(not out.exists(), "output already exists; preserve prior originals")
    require(len(selected) == len(set(selected)), "checks must not repeat")
    inputs = pinned_inputs()
    out.mkdir(parents=True, exist_ok=False)
    runtime = {"system": system, "platform": platform.platform(), "python": sys.version,
               "ci_markers": markers}
    runs = {}
    for name in selected:
        package, args, opt = RUNS[name]
        dest = out / name
        dest.mkdir()
        started = utc()
        with tempfile.TemporaryDirectory(prefix="irrm-frozen-replay-") as tmp:
            staging = Path(tmp)
            for relative, data in inputs.items():
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            work = staging / package
            env = {**environment(), "PYTHONOPTIMIZE": opt, "PYTHONIOENCODING": "utf-8",
                   "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
            with (dest / "launcher.stdout.bin").open("xb") as stdout, (
                    dest / "launcher.stderr.bin").open("xb") as stderr:
                try:
                    cp = subprocess.run([sys.executable, "-B", *args], cwd=work, env=env,
                                        stdout=stdout, stderr=stderr, timeout=900, check=False)
                    code = cp.returncode
                except (subprocess.TimeoutExpired, OSError):
                    code = None
            # Copy original bytes unchanged, even on a failure. No report reconstruction.
            frozen = work / "frozen-output"
            for fname in ("stdout.bin", "stderr.bin", "result.json"):
                source = frozen / fname
                if source.is_file():
                    target = dest / "frozen-output" / fname
                    target.parent.mkdir(exist_ok=True)
                    target.write_bytes(source.read_bytes())
        runs[name] = {"command": descriptor(name), "started_at": started,
                      "finished_at": utc(), "exit_code": code}
    expected = set().union(*(output_paths(name) for name in selected))
    manifest = {"schema": 1, "scope": "CONSTRUCTED_ONLY",
                "baseline": {"commit": COMMIT, "tree": TREE},
                "input_digests": {p: stat(b) for p, b in inputs.items()},
                "mode": "portable-smoke" if smoke else "windows-local",
                "runtime": runtime, "runs": runs,
                "artifacts": {rel: stat(p.read_bytes()) for rel, p in inspect_paths(out, expected).items()}}
    with (out / "manifest.json").open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return verify(out, inputs)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="command", required=True)
    c = s.add_parser("capture")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--check", action="append", choices=tuple(RUNS))
    c.add_argument("--portable-smoke", action="store_true")
    v = s.add_parser("verify")
    v.add_argument("--bundle", type=Path, required=True)
    a = p.parse_args()
    try:
        if a.command == "capture":
            result = capture(a.out, a.check or tuple(RUNS), a.portable_smoke)
        else:
            result = verify(a.bundle, pinned_inputs())
    except (ValueError, OSError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
