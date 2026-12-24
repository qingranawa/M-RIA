"""Fixture-only dataset and preregistration boundaries."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess

from .design import (FrameworkError, MAX_ITEM_BYTES, MAX_UNITS, PARTITIONS, SCOPE,
                     canonical, digest, fields, identifier, integer, make_unit, parse, sha_text,
                     validate_config)

_LOCK_FORMAT = "MRIA-VALIDATION-LOCK/2"
_DATA_FORMAT = "MRIA-VALIDATION-FIXTURES/1"
_DATA_BYTES = 256 * 1024 * 1024
_DATA_CASES = 200_000


def _row(row):
    fields(row, {"id", "payload"}, "fixture row")
    if not identifier(row["id"]) or type(row["payload"]) is not dict:
        raise FrameworkError("invalid fixture row")
    return row["id"], canonical(row["payload"])


def write_fixture_dataset(path, rows):
    path = external_path(path)
    header = canonical({"format": _DATA_FORMAT, "scope": SCOPE}) + b"\n"
    with path.open("xb") as file:
        try:
            size = len(header)
            file.write(header)
            count = 0
            for count, row in enumerate(rows, start=1):
                _row(row)
                encoded = canonical(row) + b"\n"
                size += len(encoded)
                if count > _DATA_CASES or size > _DATA_BYTES:
                    raise FrameworkError("fixture dataset exceeds byte or case cap")
                file.write(encoded)
            if not count:
                raise FrameworkError("fixture dataset cannot be empty")
        except Exception:
            file.close()
            path.unlink()
            raise


class Dataset:
    def __init__(self, path):
        self.cases = []
        self.ids, self.payloads = set(), set()
        root = hashlib.sha256()
        size = 0
        path = Path(path)
        if not path.is_file():
            raise FrameworkError("fixture dataset must be a regular file")
        try:
            file = path.open("rb")
        except OSError:
            raise FrameworkError("cannot open fixture dataset") from None
        with file:
            while raw := file.readline(MAX_ITEM_BYTES + 2):
                size += len(raw)
                if not raw.endswith(b"\n") or len(raw) > MAX_ITEM_BYTES + 1 or size > _DATA_BYTES:
                    raise FrameworkError("fixture dataset size or line framing invalid")
                parsed = parse(raw[:-1])
                encoded = canonical(parsed) + b"\n"
                if size == len(raw):
                    if parsed != {"format": _DATA_FORMAT, "scope": SCOPE}:
                        raise FrameworkError("fixture dataset must declare engineering-fixture")
                else:
                    name, payload = _row(parsed)
                    if name in self.ids or len(self.cases) >= _DATA_CASES:
                        raise FrameworkError("duplicate case id or fixture dataset count exceeds cap")
                    self.ids.add(name)
                    self.payloads.add(digest(payload))
                    self.cases.append((name, payload))
                root.update(encoded)
        if not self.cases:
            raise FrameworkError("fixture dataset cannot be empty")
        self.sha256 = root.hexdigest()

    def commitment(self):
        return {"sha256": self.sha256, "cases": len(self.cases)}


def _inside(path, repo):
    return path == repo or repo in path.parents


def _repo_root(path):
    # Check the filesystem first: Git discovery can be altered by environment,
    # discovery ceilings, mount boundaries, permissions, and unavailable Git.
    for candidate in (path, *path.parents):
        marker = candidate / ".git"
        if marker.exists() or marker.is_symlink():
            return candidate
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env.update({"LC_ALL": "C", "LANG": "C", "GIT_DISCOVERY_ACROSS_FILESYSTEM": "1"})
    try:
        result = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                                capture_output=True, text=True, timeout=5, env=env)
    except (OSError, subprocess.TimeoutExpired):
        raise FrameworkError("cannot verify output directory is outside Git working trees") from None
    if result.returncode == 0 and result.stdout.strip():
        return Path(result.stdout.strip()).resolve()
    if result.returncode == 128 and result.stderr.startswith("fatal: not a git repository"):
        return None
    raise FrameworkError("cannot verify output directory is outside Git working trees")


def external_path(path):
    """Keep generated files outside any detected checkout, including this source tree."""
    target = Path(path).expanduser().resolve()
    parent = target if target.is_dir() else next((p for p in target.parents if p.is_dir()), None)
    package_repo = Path(__file__).resolve().parents[2]
    if _inside(target, package_repo) or parent is None or _repo_root(parent):
        raise FrameworkError("choose an output directory outside Git working trees")
    return target


def _effective(config, role, snapshot, variations, seed_domain, forbidden=frozenset()):
    """Check the actual transformed adapter payloads, not just source rows."""
    distinct = set()
    root = hashlib.sha256()
    count = len(snapshot.cases) * variations
    integer(count, 1, MAX_UNITS, "effective unit count")
    root.update(canonical(["MRIA-EFFECTIVE-PAYLOADS/1", role, count]) + b"\n")
    for index in range(count):
        unit = make_unit(config, role, snapshot.cases[index // variations], index, variations,
                         seed_domain)
        key = hashlib.sha256(canonical(unit.payload)).digest()
        if key in forbidden:
            raise FrameworkError("calibration/validation effective payload overlap after expansion")
        distinct.add(key)
        # Every leaf is exactly 32 bytes; positional ordering is significant.
        root.update(key)
    return {"sha256": root.hexdigest(), "distinct_payloads": len(distinct)}, distinct


def preregister(config, calibration, validation, out):
    variations = validate_config(config)
    out = external_path(out)
    if out.exists():
        raise FrameworkError("lock output directory already exists")
    paths = tuple(Path(p).expanduser().resolve() for p in (calibration, validation))
    for path in paths:
        external_path(path)
    left, right = map(Dataset, paths)
    if config["kind"] == "missing_evidence":
        masked_fields = {field for mask in config["design"]["masks"] for field in mask}
        if any(not masked_fields <= parse(payload).keys()
               for dataset in (left, right) for _, payload in dataset.cases):
            raise FrameworkError("evidence mask refers to absent fixture field")
    if left.ids & right.ids or left.payloads & right.payloads:
        raise FrameworkError("calibration/validation dataset overlap (case ID or canonical payload)")
    commitments = dict(zip(PARTITIONS, (left.commitment(), right.commitment())))
    for value in commitments.values():
        integer(value["cases"] * variations, 1, MAX_UNITS, "locked unit count per partition")
    # The seed domain commits to the full fixed design and source datasets.
    # Effective roots are derived from that domain, avoiding circular hashing.
    base = {"format": _LOCK_FORMAT, "config": config, "datasets": commitments}
    seed_domain = digest(canonical(base))
    cal_effective, seen = _effective(config, "calibration", left, variations, seed_domain)
    val_effective, _ = _effective(config, "validation", right, variations, seed_domain, seen)
    effective = {"calibration": cal_effective, "validation": val_effective}
    plan = {**base, "seed_domain": seed_domain, "effective_payloads": effective}
    lock_bytes = canonical(plan)
    try:
        out.mkdir(mode=0o700, parents=True, exist_ok=False)
    except FileExistsError:
        raise FrameworkError("lock output directory already exists") from None
    with (out / "lock.json").open("xb") as stream:
        stream.write(lock_bytes + b"\n")
    return {"lock_sha256": digest(lock_bytes), "datasets": commitments,
            "effective_payloads": effective, "scope": SCOPE}


def load_plan(out, expected_lock):
    out = external_path(out)
    target = out / "lock.json"
    if target.is_symlink() or not target.is_file() or not sha_text(expected_lock):
        raise FrameworkError("missing or invalid external lock anchor")
    with target.open("rb") as stream:
        raw = stream.read(MAX_ITEM_BYTES + 2)
    if not raw.endswith(b"\n") or len(raw) > MAX_ITEM_BYTES + 1 or digest(raw[:-1]) != expected_lock:
        raise FrameworkError("lock digest does not match external anchor")
    plan = parse(raw[:-1])
    fields(plan, {"format", "config", "datasets", "seed_domain", "effective_payloads"}, "lock")
    if raw != canonical(plan) + b"\n" or plan["format"] != _LOCK_FORMAT:
        raise FrameworkError("unsupported or noncanonical lock format")
    fields(plan["datasets"], set(PARTITIONS), "lock datasets")
    for item in plan["datasets"].values():
        fields(item, {"sha256", "cases"}, "dataset commitment")
        if not sha_text(item["sha256"]):
            raise FrameworkError("invalid dataset digest in lock")
        integer(item["cases"], 1, _DATA_CASES, "dataset count")
    if plan["datasets"]["calibration"]["sha256"] == plan["datasets"]["validation"]["sha256"]:
        raise FrameworkError("lock contains identical dataset commitments")
    base = {name: plan[name] for name in ("format", "config", "datasets")}
    if plan["seed_domain"] != digest(canonical(base)):
        raise FrameworkError("lock seed domain does not match the fixed design")
    variations = validate_config(plan["config"])
    fields(plan["effective_payloads"], set(PARTITIONS), "effective payload commitments")
    for role in PARTITIONS:
        item = plan["effective_payloads"][role]
        fields(item, {"sha256", "distinct_payloads"}, "effective payload commitment")
        total = integer(plan["datasets"][role]["cases"] * variations, 1, MAX_UNITS,
                        "locked unit count per partition")
        if not sha_text(item["sha256"]):
            raise FrameworkError("invalid effective payload digest")
        integer(item["distinct_payloads"], 1, total, "effective distinct payload count")
    return out, plan, variations


def load_partition(path, partition, plan, variations):
    if partition not in PARTITIONS:
        raise FrameworkError("partition must be calibration or validation")
    dataset_path = external_path(path)
    snapshot = Dataset(dataset_path)
    if snapshot.commitment() != plan["datasets"][partition]:
        raise FrameworkError("dataset does not match the locked partition commitment")
    actual, _ = _effective(plan["config"], partition, snapshot, variations, plan["seed_domain"])
    if actual != plan["effective_payloads"][partition]:
        raise FrameworkError("dataset effective payloads differ from locked expanded commitment")
    return snapshot
