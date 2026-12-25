"""JR02 v0.2 r2 engineering fixture contract; r1 evidence remains unchanged."""
import hashlib
import json
from pathlib import Path
import sys

PLAN_R2_SHA = "35ea528d7f285a03fa83939d736a6a656674cf91adceefbf9a54f171fa0cb7e9"
PLAN_R1_SHA = "b8e76d55e3ae2f5463163f7ad246cb09f332e5f0fbd9d3ca63cac0062c1d1177"
CODE_R1_SHA = "eb34231eb8915518ca16c383c4018bcea0c37655541917cfed41e4b85cd0c51c"
FIXTURE_CHECK = "FIXTURE_CHECK"
REJECT = "REJECT_INVALID_EVENT_ID_INPUT"


def _invalid_endpoint(interval):
    return not (
        type(interval) is list
        and len(interval) == 2
        and type(interval[0]) is int
        and type(interval[1]) is int
        and interval[0] <= interval[1]
    )


def _other_four_flags(record):
    result = set()
    if record.get("observed") != "observed":
        result.add("MISSING_EVENT_NOT_ZERO")
    if record.get("authorization") != "valid":
        result.add("AUTHORIZATION_NOT_COMPARABLE")
    if record.get("identity") != "resolved":
        result.add("UNDECIDED_EVIDENCE_IDENTITY")
    if _invalid_endpoint(record.get("interval")):
        result.add("INVALID_OR_UNKNOWN_ENDPOINT")
    return result


def assess(record):
    """Classify fixture input; invalid event IDs cannot certify eligibility."""
    if not isinstance(record, dict):
        raise TypeError("record must be a JSON object")
    result = _other_four_flags(record)
    event_ids = record.get("event_ids")
    valid_input = (
        type(event_ids) is list
        and all(type(value) is str and len(value) > 0 for value in event_ids)
    )
    if not valid_input:
        # No duplicate or uniqueness judgment is made for invalid event input.
        return {"status": REJECT, "flags": sorted(result),
                "structurally_eligible": False}
    if len(event_ids) != len(set(event_ids)):
        result.add("DUPLICATE_EVENT")
    return {"status": FIXTURE_CHECK, "flags": sorted(result),
            "structurally_eligible": not result}


def flags(record):
    """Original flag contract on valid string-array input only.

    For invalid event inputs, use assess to obtain the reject status together
    with independently computable flags. A legacy flags-only call must fail
    rather than give an ambiguous empty result.
    """
    assessment = assess(record)
    if assessment["status"] != FIXTURE_CHECK:
        raise ValueError(REJECT)
    return assessment["flags"]


def _read_locked(path, expected_sha):
    contents = Path(path).read_bytes()
    if hashlib.sha256(contents).hexdigest() != expected_sha:
        raise ValueError("locked digest mismatch: " + str(path))
    return contents


def _print_json(value):
    print(json.dumps(value, ensure_ascii=True, sort_keys=True,
                     separators=(",", ":")))


def run_development(plan_r2_path):
    p2 = Path(plan_r2_path)
    plan2 = json.loads(_read_locked(p2, PLAN_R2_SHA))
    if (plan2["original_plan_sha256"] != PLAN_R1_SHA
            or plan2["original_code_sha256"] != CODE_R1_SHA):
        raise ValueError("r1 anchor mismatch")
    plan1 = json.loads(_read_locked(p2.parent / "plan.json", PLAN_R1_SHA))
    _read_locked(p2.parent / "jr02_flags.py", CODE_R1_SHA)
    groups = (
        ("r2_development", [(item["case"], item["expected"])
                            for item in plan2["development"]]),
        ("r1_development_regression_only", [
            (item["case"], {"status": FIXTURE_CHECK,
                            "flags": item["reference"],
                            "structurally_eligible": not item["reference"]})
            for item in plan1["development"]
        ]),
    )
    summary = {}
    for group, cases in groups:
        if not cases:
            raise ValueError("empty denominator: " + group)
        failures = []
        for record, expected in cases:
            case_id = record["id"]
            actual = None
            legacy = None
            error = None
            try:
                actual = assess(record)
                # Ensure the public flags-only entry point cannot downgrade
                # invalid inputs to an ambiguous no-flag result.
                if expected["status"] == FIXTURE_CHECK:
                    legacy = {"status": "RETURNED", "flags": flags(record)}
                else:
                    try:
                        legacy = {"status": "RETURNED", "flags": flags(record)}
                    except ValueError as exc:
                        legacy = {"status": "REJECTED", "error": str(exc)}
            except Exception as exc:
                error = type(exc).__name__ + ": " + str(exc)
            legacy_expected = (
                {"status": "RETURNED", "flags": expected["flags"]}
                if expected["status"] == FIXTURE_CHECK
                else {"status": "REJECTED", "error": REJECT}
            )
            passed = (error is None and actual == expected
                      and legacy == legacy_expected)
            if not passed:
                failures.append(case_id)
            _print_json({"group": group, "case": case_id,
                         "actual": actual, "expected": expected,
                         "flags_only_actual": legacy,
                         "flags_only_expected": legacy_expected,
                         "pass": passed, "error": error})
        summary[group] = {"cases": len(cases), "passed": len(cases)-len(failures),
                          "failed": failures}
    _print_json({"summary": summary})
    return 1 if any(v["failed"] for v in summary.values()) else 0


def main(argv):
    if len(argv) != 2:
        print("usage: jr02_flags_r2.py PLAN_R2_JSON", file=sys.stderr)
        return 2
    try:
        return run_development(argv[1])
    except Exception as exc:
        print(type(exc).__name__ + ": " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
