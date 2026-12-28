"""Read-only replay of RICM-1 historical evidence and mathematical identities.

This never calls a model, changes a scientific gate, or determines an available
historical balance. Private ZIPs are optional local inputs, never repository data.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

BASE = Path("research/RICM/stages/RICM-1")
REVIEWS = Path("research/RICM/reviews")
SUPP = BASE / "supplements/RICM1-SUPP-H-DOMAIN-20261225-A"
SOURCE = "a4626b54090dc1a20d3aaf46f063b6da120f7f69"
PUBLIC_RECORDS = {
    BASE / "first-batch-record.md": "e5587f20a2190f6547db695120f2efa066f3ced4230266b0ad613f790d2906c3",
    REVIEWS / "technical/ricm-1-resource-reconciliation-2026-12-25.md": "e36a8068c43bdcb836a4c1bf7ad731779103840e3e08cb39141dbd5f68866c13",
    REVIEWS / "scientific/ricm-1-first-batch-adjudication-2026-12-25.md": "dee83a5b6d643bd0914b19eb6bf8d866221863447ee5d6c12f3bd38112c53d53",
    SUPP / "record.md": "306a84b9250ad76f6e8a123fb8b2554eb3f8636fe1da46793691770d4cedc2f7",
}
HISTORICAL_GROUPS = {
    "RICM1-THEORY-001": 561,
    "RICM1-MATH-001": 84,
    "RICM1-LITERATURE-001": 521,
    "RICM1-VALIDATION-001": 908,
    "RICM1-ADVERSARIAL-001": 60,
    "RICM1-ENGINEERING-001": 734,
    "RICM1-COORDINATION": 373,
    "RICM1-REVIEW-01": 426,
}
SUPPLEMENT_ZIP_SHA = "7431ce7da42ac395ecbd55fec9f51e5d32bf571e10aac2643e48df2eaec2d6e0"
INTAKE_ZIP_SHA = "1e2edfdb54ffda6cb26b4fd91530590587b9da85034a38304898f143e5566083"
HASH_RE = r"[0-9a-f]{64}"


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_digest(data: bytes, expected: str) -> None:
    require(re.fullmatch(HASH_RE, expected) is not None, "invalid SHA-256")
    require(sha(data) == expected, "SHA-256 mismatch")


def read_pinned(root: Path, path: Path) -> str:
    raw = (root / path).read_bytes()
    verify_digest(raw, PUBLIC_RECORDS[path])
    return raw.decode("utf-8")


def verify_child_records(root: Path, base: Path, record: str, expected_count: int) -> int:
    matches = re.findall(r"\| \[[^\]]+\]\(([^)]+)\) \| `(" + HASH_RE + r")` \|", record)
    require(len(matches) == expected_count, "published file manifest count")
    require(len(set(p for p, _ in matches)) == expected_count, "duplicate manifest path")
    for path, digest in matches:
        sub = Path(path)
        require(not sub.is_absolute() and ".." not in sub.parts, "path escapes manifest")
        verify_digest((root / base / sub).read_bytes(), digest)
    return len(matches)


def clock_seconds(value: str) -> int:
    h, m, s = map(int, value.split(":"))
    require(0 <= h < 24 and 0 <= m < 60 and 0 <= s < 60, "invalid UTC clock")
    return 3600 * h + 60 * m + s


def historical_groups(first_record: str) -> tuple[int, dict[str, int]]:
    pattern = (r"^\| (RICM1-[A-Z0-9-]+) \| (\d\d:\d\d:\d\d)–"
               r"(\d\d:\d\d:\d\d) \| (\d+) \| `(" + HASH_RE + r")` \|$")
    rows = re.findall(pattern, first_record, re.M)
    require(len(rows) == 24, "public window count changed")
    sums: dict[str, int] = defaultdict(int)
    by_role: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for role, start, end, seconds, _digest in rows:
        require(role in HISTORICAL_GROUPS, "unregistered historical role")
        a, b = clock_seconds(start), clock_seconds(end)
        charged = int(seconds)
        require(a < b and 0 < charged <= b - a, "invalid charged window")
        by_role[role].append((a, b))
        sums[role] += charged
    for intervals in by_role.values():
        windows = sorted(intervals)
        require(all(a[1] <= b[0] for a, b in zip(windows, windows[1:])),
                "overlapping historical windows within same published role")
    require(dict(sums) == HISTORICAL_GROUPS, "published role charges inconsistent")
    return len(rows), dict(sums)


def public_replay(root: Path) -> dict:
    first = read_pinned(root, BASE / "first-batch-record.md")
    reconciliation = read_pinned(root, REVIEWS / "technical/ricm-1-resource-reconciliation-2026-12-25.md")
    read_pinned(root, REVIEWS / "scientific/ricm-1-first-batch-adjudication-2026-12-25.md")
    supp = read_pinned(root, SUPP / "record.md")
    files = verify_child_records(root, BASE, first, 11)
    supp_files = verify_child_records(root, SUPP, supp, 4)
    count, groups = historical_groups(first)
    ext = re.search(r"后续集成收据 (\d+)、(\d+)、(\d+)、(\d+) 秒", reconciliation)
    require(ext is not None, "missing continuation charges")
    continuations = list(map(int, ext.groups()))
    require(continuations == [128, 100, 121, 27], "continuation charge mismatch")
    subtotal = sum(groups.values())
    require(subtotal == 3667 and subtotal + sum(continuations) == 4043, "historical arithmetic")
    return {
        "pinned_commit": SOURCE,
        "public_record_digests_verified": len(PUBLIC_RECORDS),
        "first_batch_file_digests_verified": files,
        "supplement_file_digests_verified": supp_files,
        "public_windows": count,
        "reported_continuation_windows": len(continuations),
        "reported_reconciliation_windows": 29,
        "public_rows_plus_reported_continuations": count + len(continuations),
        "window_count_reconciliation_open": count + len(continuations) != 29,
        "public_window_subtotal_s": subtotal,
        "reported_continuations_s": sum(continuations),
        "historical_reported_upper_bound_s": subtotal + sum(continuations),
        "historical_full_coverage": False,
        "historical_available_ai_s": None,
        "historical_verified_human_s": None,
        "formal_stage_exit": False,
    }


def zip_names(archive: zipfile.ZipFile) -> set[str]:
    names = archive.namelist()
    require(len(names) == len(set(names)), "duplicate ZIP member")
    require(all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in names),
            "unsafe ZIP member")
    require(archive.testzip() is None, "ZIP CRC failure")
    return set(names)


def private_supplement_replay(path: Path) -> dict:
    verify_digest(path.read_bytes(), SUPPLEMENT_ZIP_SHA)
    with zipfile.ZipFile(path) as archive:
        files = zip_names(archive)
        rows = [line.split() for line in archive.read("SHA256SUMS").decode().splitlines()
                if line.strip()]
        require(all(len(row) == 2 for row in rows), "invalid private manifest")
        require(len(rows) == 12 and len({p for _, p in rows}) == len(rows)
                and {p for _, p in rows} | {"SHA256SUMS"} == files, "incomplete private manifest")
        for digest, name in rows:
            verify_digest(archive.read(name), digest)
        verify_digest(archive.read("ledger.private.json"), "9fbdb933e80b14e4c995089b5546093073fe5d4ea1f41b5d415fccef4ff97275")
        verify_digest(archive.read("input-lock.json"), "72c9cef024d14c0b20b5331eb556398f1191a648537ff1f5b23e46b374d1b83e")
        ledger = json.loads(archive.read("ledger.private.json"))
        caps = [x["reserve_s"] for x in ledger["windows"]]
        charges = [x["verified_seconds"] for x in ledger["windows"]]
        require(caps == [120, 600, 480] and charges == [96, 183, 107], "private role-accounting mismatch")
        require(sum(charges) == ledger["total_conservative_seconds"] == 386, "private charge sum")
        require(sum(caps) - sum(charges) == ledger["remaining_reserved_seconds"] == 814, "private unused sum")
        require(ledger["old_pool"]["available_seconds"] is None
                and not ledger["old_pool"]["available_budget_verified"]
                and not ledger["old_pool"]["supplement_may_transfer"]
                and ledger["human_actual_seconds"] is None, "historical/unknown resource coercion")
        return {"private_supplement_members": len(files), "manifest_digests_verified": len(rows),
                "supplement_cap_s": sum(caps), "supplement_charge_s": sum(charges),
                "closed_supplement_unused_s": 814, "transfer_to_new_pool_s": 0}


def private_intake_replay(path: Path) -> dict:
    verify_digest(path.read_bytes(), INTAKE_ZIP_SHA)
    with zipfile.ZipFile(path) as archive:
        names = zip_names(archive)
        intake = json.loads(archive.read("closure-intake.json"))
        prior = json.loads(archive.read("prior-replay.json"))
        require(prior["known_charged_upper_bounds_seconds"] == 4043
                and prior["unique_historical_windows"] == 29
                and prior["full_coverage"] is False, "historical intake changed")
        require(intake["separate_early_review"]["gross_window_seconds"]
                - intake["separate_early_review"]["verified_wait_floor_seconds"]
                == intake["separate_early_review"]["seconds_upper_bound"] == 380, "review wait accounting")
        csvs = sorted(n for n in names if n.endswith(".csv"))
        require(len(csvs) == 3, "missing intake CSV")
        require(all(len(archive.read(n).decode().splitlines()) == 1 for n in csvs), "unexpected intake evidence")
        require(intake["remaining_ai_seconds"] is None and intake["verified_human_seconds"] is None,
                "historical unknown coerced")
        return {"prior_reported_windows": 29, "separate_early_review_s": 380,
                "blank_intake_csvs": len(csvs), "new_historical_receipts_recovered": 0}


def all_subsets(items: tuple) -> list[frozenset]:
    return [frozenset(x) for size in range(len(items) + 1)
            for x in itertools.combinations(items, size)]


def mathematical_identity_fixtures() -> dict:
    """Finite arithmetic regression for existing proofs; not an experiment or estimator."""
    universe = ((0, 0), (0, 2), (2, 0), (2, 2))
    sets = all_subsets(universe)
    n_intersections = 0
    for old, new in itertools.product(sets, repeat=2):
        result = old & new
        require(result <= old, "intersection monotonicity")
        require((old & new & new) == result, "intersection idempotence")
        require({max(x) for x in result} <= {max(x) for x in old}, "image inclusion")
        n_intersections += 1
    intervals = [(a, b) for a in range(4) for b in range(a, 4)]
    n_rectangles = 0
    for rect in itertools.product(intervals, repeat=3):
        exact = {max(v) for v in itertools.product(*(range(a, b + 1) for a, b in rect))}
        expected = set(range(max(a for a, _ in rect), max(b for _, b in rect) + 1))
        require(exact == expected, "max interval endpoint identity")
        n_rectangles += 1
    coupled = {(0, 2), (2, 0)}
    require({max(v) for v in coupled} == {2}, "coupled counterexample")
    require((0 + 3) < (2 + 2) and (0 + 10) > (2 + 2), "ordinal recoding reversal")
    # Exhaustive denominator identity on constructed finite sets only.
    n_coverage = 0
    for population in range(6):
        ss = all_subsets(tuple(range(population)))
        for a, b in itertools.product(ss, repeat=2):
            require(max(len(a), len(b)) <= len(a | b) <= min(len(a) + len(b), population),
                    "union cardinality bounds")
            n_coverage += 1
    return {"intersection_pairs": n_intersections, "rectangular_interval_cases": n_rectangles,
            "coverage_set_pairs": n_coverage, "fixed_counterexamples": 2}


def self_test() -> None:
    for fn in (lambda: verify_digest(b"tamper", "0" * 64),
               lambda: clock_seconds("24:00:00"),
               lambda: historical_groups("no evidence")):
        try:
            fn()
        except ValueError:
            continue
        raise ValueError("negative fixture incorrectly passed")
    require(mathematical_identity_fixtures() == {
        "intersection_pairs": 256, "rectangular_interval_cases": 1000,
        "coverage_set_pairs": 1365, "fixed_counterexamples": 2}, "fixture denominator changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--supplement-zip", type=Path)
    parser.add_argument("--intake-zip", type=Path)
    args = parser.parse_args()
    self_test()
    result = public_replay(args.repo_root)
    result["mathematical_identity_fixtures"] = mathematical_identity_fixtures()
    result["negative_fixtures"] = 3
    if args.supplement_zip is not None:
        result["private_supplement"] = private_supplement_replay(args.supplement_zip)
    if args.intake_zip is not None:
        result["private_intake"] = private_intake_replay(args.intake_zip)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
