"""Offline RICM governance candidate: synthetic fixtures only, no approval side effects."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

CAP = {"execution_ai_s": 21_600, "review_ai_s": 7_200, "human_s": 43_200, "procurement_fen": 0}
BASIS = {"measured", "activity_upper", "enforced_upper", "unresolved"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keys(value, fields):
    require(type(value) is dict and set(value) == set(fields.split()), f"expected fields: {fields}")


def identity(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", value), "invalid ID")
    return value


def digest(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value), "invalid digest reference")
    return value


def instant(value):
    require(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value), "expected full UTC second")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def nonnegative(value):
    require(type(value) is int and value >= 0, "expected nonnegative integer")
    return value


def manifest_sha256(epoch, scope, entries):
    payload = {"epoch": epoch, "scope": scope, "entries": sorted(entries, key=lambda row: row["id"])}
    canonical = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evaluate(candidate):
    keys(candidate, "purpose epoch inventory rows coverage zero_human next_request")
    require(candidate["purpose"] == "synthetic_fixture", "only synthetic_fixture is supported")
    epoch = candidate["epoch"]
    keys(epoch, "start end authority_sha256")
    start, end = (instant(epoch[k]) for k in ("start", "end"))
    require(start < end, "nonpositive epoch")
    digest(candidate["epoch"]["authority_sha256"])
    inventory = {}
    windows = {}
    require(type(candidate["inventory"]) is list, "inventory is not an array")
    for entry in candidate["inventory"]:
        keys(entry, "id actor pool start end dispatch_sha256 enforced_limit")
        row_id, actor, pool = identity(entry["id"]), identity(entry["actor"]), entry["pool"]
        left, right = (instant(entry[k]) for k in ("start", "end"))
        require(row_id not in inventory and pool in CAP, "duplicate ID or unknown pool")
        require(start <= left < right <= end, "activity outside epoch or nonpositive")
        dispatch = digest(entry["dispatch_sha256"])
        if entry["enforced_limit"] is not None:
            require(pool in {"execution_ai_s", "review_ai_s"}, "hard-cap fixture limited to AI pools")
            lock = entry["enforced_limit"]
            keys(lock, "reserved_s precommit_sha256")
            require(nonnegative(lock["reserved_s"]) > 0, "hard-cap reservation must be positive")
            require(digest(lock["precommit_sha256"]) != dispatch, "need a separate precommit lock")
        inventory[row_id] = (entry, left, right)
        if pool != "procurement_fen":
            windows.setdefault(actor, []).append((left, right))

    for actor, spans in windows.items():
        spans.sort()
        require(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), f"same-actor overlap: {actor}")

    charges = {pool: {"measured": 0, "upper_charge": 0} for pool in CAP}
    processed = set()
    seen_receipts = set()
    hard_cap_events = []
    settlement = {pool: [] for pool in CAP}
    unresolved = []
    require(type(candidate["rows"]) is list, "rows is not an array")
    for row in candidate["rows"]:
        keys(row, "id basis amount evidence_sha256")
        row_id, basis = identity(row["id"]), row["basis"]
        require(row_id in inventory and row_id not in processed and basis in BASIS, "duplicate, orphan, or invalid row")
        processed.add(row_id)
        entry, left, right = inventory[row_id]
        pool = entry["pool"]
        settlement[pool].append(row)
        if basis == "unresolved":
            require(row["amount"] is None and row["evidence_sha256"] is None, "unknown must remain null")
            unresolved.append(row_id)
            continue
        amount = nonnegative(row["amount"])
        receipt = digest(row["evidence_sha256"])
        require(receipt != entry["dispatch_sha256"], "dispatch is not a metering receipt")
        require(receipt not in seen_receipts, "duplicate receipt reference; partition with distinct sealed segment references")
        seen_receipts.add(receipt)
        limit = entry["enforced_limit"]
        if basis == "measured" and limit is not None and amount > limit["reserved_s"]:
            hard_cap_events.append(row_id)
        duration = int((right - left).total_seconds())
        if pool == "procurement_fen":
            require(basis == "measured", "procurement bounds are not implemented")
        elif basis == "enforced_upper":
            lock = entry["enforced_limit"]
            require(lock is not None and amount == lock["reserved_s"], "charge the entire locked hard-cap reservation")
            require(receipt != lock["precommit_sha256"], "hard-cap lock is not a terminal receipt")
        elif basis == "activity_upper":
            require(amount == duration, "charge full evidenced activity span")
        else:
            require(amount <= duration, "charge exceeds real span")
        charges[pool]["measured" if basis == "measured" else "upper_charge"] += amount

    coverage = candidate["coverage"]
    keys(coverage, " ".join(CAP))
    unclosed = []
    for pool, proof in coverage.items():
        if proof is None:
            unclosed.append(pool)
        else:
            keys(proof, "inventory_sha256 settlement_sha256 independent_review_sha256")
            require(len({digest(value) for value in proof.values()}) == len(proof),
                    "need distinct inventory, settlement and independent review references")
            require(proof["inventory_sha256"] == manifest_sha256(
                epoch, f"inventory:{pool}", (x[0] for x in inventory.values() if x[0]["pool"] == pool)),
                f"sealed inventory content mismatch: {pool}")
            require(proof["settlement_sha256"] == manifest_sha256(epoch, f"settlement:{pool}", settlement[pool]),
                    f"sealed settlement content mismatch: {pool}")

    unresolved.extend(set(inventory) - processed)
    zero = candidate["zero_human"]
    human_seen = any(x[0]["pool"] == "human_s" for x in inventory.values())
    if zero is not None:
        keys(zero, "inventory_sha256 policy_sha256 admission_audit_sha256 independent_review_sha256")
        require(len({digest(x) for x in zero.values()}) == len(zero), "separate zero-human evidence references")
        require(not human_seen, "human work dispatched in a claimed zero-human epoch")
        require(zero["inventory_sha256"] == manifest_sha256(epoch, "zero-human-inventory", (x[0] for x in inventory.values())),
                "zero-human evidence not sealed to this inventory")
    elif not human_seen:
        # Unlisted human activity is not evidence of zero, including historical windows.
        unclosed.append("human_s")

    request = candidate["next_request"]
    keys(request, " ".join(CAP))
    for amount in request.values():
        nonnegative(amount)
    occupied = {pool: sum(items.values()) for pool, items in charges.items()}
    limited = [pool for pool in CAP if occupied[pool] > CAP[pool]]
    if hard_cap_events:
        status, space = "HARD_CAP_VIOLATION", None
    elif limited:
        status, space = "OVER_CAP", None
    elif unresolved or unclosed:
        status, space = "UNKNOWN", None
    else:
        space = {pool: CAP[pool] - occupied[pool] for pool in CAP}
        limited = [pool for pool in CAP if request[pool] > space[pool]]
        status = "REQUEST_EXCEEDS_SPACE" if limited else "SYNTHETIC_ARITHMETIC_ONLY"
    return {
        "status": status, "synthetic_only": True, "charges_by_kind": charges, "synthetic_conservative_space": space,
        "unresolved_ids": sorted(unresolved), "unclosed_pools": sorted(set(unclosed)),
        "limited_pools": limited, "hard_cap_violations": sorted(hard_cap_events),
        "actual_ledger_verified": False, "approval": False,
    }


def load_json(path):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate JSON key")
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("fixture", help="local, synthetic accounting fixture")
    args = cli.parse_args()
    try:
        result = evaluate(load_json(args.fixture))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "INVALID", "error": str(exc), "synthetic_only": True, "actual_ledger_verified": False, "approval": False}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "SYNTHETIC_ARITHMETIC_ONLY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
