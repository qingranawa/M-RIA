"""Read-only JR02 administrative arithmetic. Not a research or authorization gate."""
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone


CAP_SECONDS = 16 * 3600
WORKFLOWS = ("luna_execution", "sol_review", "dot_execution", "dot_review")
RECEIPT_FIELDS = {
    "id", "workflow", "session", "task", "input_sha256", "start_utc", "end_utc",
    "charged_seconds", "method", "evidence",
}


def object_without_duplicates(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def reject_constant(_):
    raise ValueError("non-finite JSON number")


def exact_fields(obj, fields):
    return isinstance(obj, dict) and obj.keys() == set(fields)


def nonblank(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip() == value


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
    ):
        raise ValueError("expected UTC timestamp YYYY-MM-DDTHH:MM:SSZ")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError("invalid UTC timestamp") from None

# Registered opening and role change (historical records faaf4a0 and 1e70a12).
# The change in assignment did not reset the shared cap.
OPENED_AT = utc("2026-12-06T07:17:33Z")
DOT_CUTOVER_AT = utc("2026-12-14T08:22:41Z")
HISTORICAL_WORKFLOWS = frozenset(("luna_execution", "sol_review"))


def reconcile(manifest):
    if not exact_fields(manifest, {"format", "purpose", "as_of_utc", "coverage_evidence", "activities"}):
        raise ValueError("unexpected or missing manifest fields")
    if manifest["format"] != "jr02-resource-v1":
        raise ValueError("unsupported manifest format")
    if manifest["purpose"] not in ("synthetic", "private_reconciliation"):
        raise ValueError("unrecognized manifest purpose")
    as_of = utc(manifest["as_of_utc"])
    if as_of < OPENED_AT:
        raise ValueError("cutoff predates the registered opening")
    coverage = manifest["coverage_evidence"]
    if not exact_fields(coverage, WORKFLOWS) or any(
        ref is not None and not nonblank(ref) for ref in coverage.values()
    ):
        raise ValueError("coverage evidence must name each workflow explicitly")
    if not isinstance(manifest["activities"], list):
        raise ValueError("activities must be a list")

    subtotals = dict.fromkeys(WORKFLOWS, 0)
    intervals = {name: [] for name in WORKFLOWS}
    seen_ids = set()
    session_workflow = {}
    for index, item in enumerate(manifest["activities"], 1):
        if not exact_fields(item, RECEIPT_FIELDS):
            raise ValueError(f"receipt {index}: unexpected or missing fields")
        workflow = item["workflow"]
        if workflow not in WORKFLOWS or any(
            not nonblank(item[key]) for key in ("id", "session", "task", "evidence")
        ):
            raise ValueError(f"receipt {index}: invalid identity or missing source")
        if not isinstance(item["input_sha256"], str) or not re.fullmatch(
            "[0-9a-f]{64}", item["input_sha256"]
        ):
            raise ValueError(f"receipt {index}: missing input SHA-256")
        if item["id"] in seen_ids:
            raise ValueError(f"receipt {index}: duplicate activity id")
        seen_ids.add(item["id"])
        if session_workflow.setdefault(item["session"], workflow) != workflow:
            raise ValueError(f"receipt {index}: session assigned to more than one workflow")

        start, end = utc(item["start_utc"]), utc(item["end_utc"])
        if not (start < end <= as_of):
            raise ValueError(f"receipt {index}: activity interval is invalid or after the cutoff")
        if start < OPENED_AT:
            raise ValueError(f"receipt {index}: activity predates the registered opening")
        if workflow in HISTORICAL_WORKFLOWS:
            if end > DOT_CUTOVER_AT:
                raise ValueError(f"receipt {index}: historical workflow crosses its assignment end")
        elif start < DOT_CUTOVER_AT:
            raise ValueError(f"receipt {index}: Dot workflow predates its assignment")
        span = (end - start) // timedelta(seconds=1)
        charge = item["charged_seconds"]
        if type(charge) is not int or not (0 < charge <= span):
            raise ValueError(f"receipt {index}: charged seconds must be positive and within interval")
        method = item["method"]
        if method not in ("measured", "conservative_upper_bound"):
            raise ValueError(f"receipt {index}: unrecognized measurement basis")
        if method == "conservative_upper_bound" and charge != span:
            raise ValueError(f"receipt {index}: estimate must count the whole bounded interval")

        intervals[workflow].append((start, end))
        subtotals[workflow] += charge

    for workflow in WORKFLOWS:
        ordered = sorted(intervals[workflow])
        if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:])):
            raise ValueError(f"{workflow}: overlapping activity windows require reconciliation")

    uncovered = [workflow for workflow in WORKFLOWS if coverage[workflow] is None]
    subtotal = sum(subtotals.values())
    if subtotal > CAP_SECONDS:
        state = "above_cap"
    elif subtotal == CAP_SECONDS:
        state = "at_cap"
    elif uncovered:
        state = "incomplete"
    else:
        state = "candidate_for_manual_review"
    return {
        "purpose": manifest["purpose"],
        "as_of_utc": manifest["as_of_utc"],
        "state": state,
        "cap_seconds": CAP_SECONDS,
        "workflow_subtotals_seconds": {
            workflow: None if workflow in uncovered and charge == 0 else charge
            for workflow, charge in subtotals.items()
        },
        "recorded_subtotal_seconds": None if uncovered and subtotal == 0 else subtotal,
        "uncovered_workflows": uncovered,
        "claimed_total_seconds": None if uncovered else subtotal,
        "balance_candidate_seconds": None if uncovered else CAP_SECONDS - subtotal,
        "authorizes_continuation": False,
    }


def main():
    try:
        raw = sys.stdin.buffer.read()
        manifest = json.loads(
            raw.decode("utf-8"), object_pairs_hook=object_without_duplicates,
            parse_constant=reject_constant,
        )
        output = reconcile(manifest)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        print("invalid UTF-8 JSON manifest", file=sys.stderr)
        return 2
    except ValueError as exc:
        # Validation messages contain only fixed field names, lane names and row numbers.
        print(f"invalid manifest: {exc}", file=sys.stderr)
        return 2
    output["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(output, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
