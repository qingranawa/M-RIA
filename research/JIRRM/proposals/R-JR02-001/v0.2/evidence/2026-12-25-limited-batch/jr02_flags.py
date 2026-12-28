"""JR02 v0.2 newly preregistered construction checker (not historical v17)."""
import hashlib
import json
from pathlib import Path
import sys

PLAN_SHA256 = "b8e76d55e3ae2f5463163f7ad246cb09f332e5f0fbd9d3ca63cac0062c1d1177"


def _invalid_endpoint(interval):
    return not (
        type(interval) is list
        and len(interval) == 2
        and type(interval[0]) is int
        and type(interval[1]) is int
        and interval[0] <= interval[1]
    )


def _has_duplicate(event_ids):
    if type(event_ids) is not list:
        # No repeated array member is witnessed. This is not a completeness
        # assertion, nor a resolution of event/evidence identity.
        return False
    seen = set()
    for value in event_ids:
        # Exact supplied JSON values, not normalized names or inferred aliases.
        # Serialization preserves distinction between e.g. true, 1, and "1".
        key = json.dumps(value, ensure_ascii=True, sort_keys=True,
                         separators=(",", ":"))
        if key in seen:
            return True
        seen.add(key)
    return False


def flags(record):
    """Return the sorted failure-flag set for one JSON object."""
    if not isinstance(record, dict):
        raise TypeError("record must be a JSON object")
    result = set()
    if record.get("observed") != "observed":
        result.add("MISSING_EVENT_NOT_ZERO")
    if record.get("authorization") != "valid":
        result.add("AUTHORIZATION_NOT_COMPARABLE")
    if record.get("identity") != "resolved":
        result.add("UNDECIDED_EVIDENCE_IDENTITY")
    if _invalid_endpoint(record.get("interval")):
        result.add("INVALID_OR_UNKNOWN_ENDPOINT")
    if _has_duplicate(record.get("event_ids")):
        result.add("DUPLICATE_EVENT")
    return sorted(result)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _print_json(value):
    print(json.dumps(value, ensure_ascii=True, sort_keys=True,
                     separators=(",", ":")))


def run_development(plan_path):
    plan_path = Path(plan_path)
    plan_data = plan_path.read_bytes()
    if _sha256(plan_data) != PLAN_SHA256:
        raise ValueError("locked input plan digest mismatch")
    plan = json.loads(plan_data)
    for name, source in plan["source_hashes"].items():
        if name not in {"canonical.md", "recovery-candidate.md", "approval.md",
                        "prior-theory.md", "frozen-registry.json"}:
            raise ValueError("unexpected source in plan")
        if _sha256((plan_path.parent / name).read_bytes()) != source["sha256"]:
            raise ValueError("locked source digest mismatch: " + name)
    cases = plan["development"]
    if not cases:
        raise ValueError("empty development denominator")
    failures = []
    for item in cases:
        record = item["case"]
        expected = item["reference"]
        case_id = record["id"]
        actual = None
        error = None
        try:
            actual = flags(record)
        except Exception as exc:
            error = type(exc).__name__ + ": " + str(exc)
        passed = error is None and actual == expected
        if not passed:
            failures.append(case_id)
        _print_json({"case": case_id, "actual": actual, "expected": expected,
                     "pass": passed, "error": error})
    _print_json({"development_cases": len(cases), "passed": len(cases)-len(failures),
                 "failed": failures})
    return 1 if failures else 0


def main(argv):
    if len(argv) != 2:
        print("usage: jr02_flags.py PLAN_JSON", file=sys.stderr)
        return 2
    try:
        return run_development(argv[1])
    except Exception as exc:
        print(type(exc).__name__ + ": " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
