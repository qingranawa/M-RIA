#!/usr/bin/env python3
"""JR02 candidate administrative packet preflight; no grant or science decision."""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "mria-jr02-legacy-disposition-candidate-v1"
LEGACY_ID = "JR02-V01-LEGACY-2026-12-06"
PRIOR_ID = "JR02-V02-NEW-EVIDENCE-2026-12-25"
V17_SHA = "913963b6f31f1475007a0b9cafdb3765162992de0fb1933ee908385f6535c0ef"
ROLES = {"preregistration", "implementation_and_replay", "independent_review_and_replay", "coordination_and_archive"}
WORKFLOWS = {"luna_execution", "sol_review", "dot_execution", "dot_review"}
LEGACY_EVIDENCE = {
    "v17_fixture": "missing", "v17_validator": "missing",
    "v17_preregistration": "missing", "v17_full_run_records": "missing",
    "v17_fourth_sol_review": "missing", "prior_sol_rounds_1_3": "partially_recovered_verified",
    "v17_terminal_summary": "observed_not_reproduced", "legacy_active_time_receipts": "incomplete",
}
ACT = {"effective_governance_commit", "effective_budget_decision_commit",
       "preregistered_input_sha256", "independent_review_route_sha256",
       "resource_lock_sha256", "new_baseline_opened_utc"}

class PacketError(ValueError):
    """A candidate packet violates a fixed boundary."""

def need(condition, message):
    if not condition:
        raise PacketError(message)

def keys(obj, expected, label):
    need(isinstance(obj, dict) and set(obj) == expected, label + ": invalid schema keys")

def exact_int(value, expected, label):
    need(type(value) is int and value == expected, label + ": unexpected integer")

def digest(value, length, label):
    need(isinstance(value, str) and re.fullmatch("[0-9a-f]{" + str(length) + "}", value) is not None,
         label + ": invalid hex digest")

def reject_duplicate_pairs(pairs):
    obj = {}
    for key, value in pairs:
        need(key not in obj, "duplicate JSON key: " + key)
        obj[key] = value
    return obj

def validate_packet(raw, expected_sha256=None):
    """Validate bytes and report candidate readiness, never grant launch authority."""
    need(type(raw) is bytes and len(raw) <= 65536, "packet must be bounded bytes")
    actual_sha256 = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        digest(expected_sha256, 64, "external packet lock")
        need(actual_sha256 == expected_sha256, "external packet lock mismatch")
    try:
        obj = json.loads(raw, object_pairs_hook=reject_duplicate_pairs,
                         parse_constant=lambda c: (_ for _ in ()).throw(PacketError("invalid JSON constant")))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PacketError("invalid JSON") from exc
    keys(obj, {"schema", "legacy", "prior_limited_batch", "proposed_new_batch", "activation"}, "root")
    need(obj["schema"] == SCHEMA, "incorrect schema")
    old = obj["legacy"]
    keys(old, {"batch_id", "proposal", "ceiling_ai_seconds", "verified_total_ai_seconds",
               "verified_remaining_ai_seconds", "current_status", "proposed_disposition",
               "credited_to_new_batch_ai_seconds", "workflows", "evidence", "known_v17_fixture_sha256"}, "legacy")
    need(old["batch_id"] == LEGACY_ID and old["proposal"] == "R-JR02-001 v0.1", "legacy identity changed")
    exact_int(old["ceiling_ai_seconds"], 57600, "legacy cap")
    need(old["verified_total_ai_seconds"] is None and old["verified_remaining_ai_seconds"] is None,
         "historical total and balance must remain null")
    need(old["current_status"] == "open_unreconciled" and old["proposed_disposition"] == "retired_unreconciled",
         "candidate must not claim disposition is effective")
    exact_int(old["credited_to_new_batch_ai_seconds"], 0, "legacy roll-over")
    keys(old["workflows"], WORKFLOWS, "legacy workflow coverage")
    need(all(x == "coverage_incomplete" for x in old["workflows"].values()), "unsupported coverage claim")
    need(old["evidence"] == LEGACY_EVIDENCE, "missing/recovered evidence boundary changed")
    need(old["known_v17_fixture_sha256"] == V17_SHA, "historical fixture target changed")
    prior = obj["prior_limited_batch"]
    keys(prior, {"batch_id", "ceiling_ai_seconds", "accounted_upper_bound_ai_seconds", "bound_kind",
                 "transferable_ai_seconds", "status"}, "prior")
    need(prior["batch_id"] == PRIOR_ID, "prior identity changed")
    exact_int(prior["ceiling_ai_seconds"], 7200, "prior cap")
    exact_int(prior["accounted_upper_bound_ai_seconds"], 806, "prior conservative subtotal")
    exact_int(prior["transferable_ai_seconds"], 0, "prior roll-over")
    need(prior["bound_kind"] == "reported_conservative_upper_bound" and prior["status"] == "candidate_evidence_archived",
         "prior evidence/measurement overclaim")
    new = obj["proposed_new_batch"]
    keys(new, {"batch_id", "scope", "ceiling_ai_seconds", "reserved_roles_ai_seconds",
               "legacy_credits_ai_seconds", "prior_batch_credits_ai_seconds", "external_purchases_cny",
               "participant_human_research", "reuse_consumed_holdout_as_independent_sample", "status"}, "new")
    need(isinstance(new["batch_id"], str) and re.fullmatch(r"JR02-V03-PROSPECTIVE-[0-9]{4}-[0-9]{2}-[0-9]{2}-[A-Z0-9]+", new["batch_id"]),
         "new batch identity invalid or reused")
    need(new["scope"] == "theory_and_synthetic_only" and new["status"] == "proposed_not_started",
         "new batch must remain unstarted, pure theory and synthetic")
    exact_int(new["ceiling_ai_seconds"], 7200, "proposed cap")
    roles = new["reserved_roles_ai_seconds"]
    keys(roles, ROLES, "new route allocation")
    need(all(type(n) is int and n > 0 for n in roles.values()), "invalid role reservation")
    need(sum(roles.values()) == new["ceiling_ai_seconds"], "role reserves do not sum to proposed cap")
    need(roles["independent_review_and_replay"] >= 2400, "review reserve below proposed floor")
    for item in ("legacy_credits_ai_seconds", "prior_batch_credits_ai_seconds", "external_purchases_cny"):
        exact_int(new[item], 0, item)
    need(new["participant_human_research"] is False and new["reuse_consumed_holdout_as_independent_sample"] is False,
         "participant work or holdout leakage")
    act = obj["activation"]
    keys(act, ACT, "activation references")
    present = [k for k,v in act.items() if v is not None]
    need(not present or len(present) == len(ACT), "partial activation bundle")
    if present:
        for k in ("effective_governance_commit", "effective_budget_decision_commit"):
            digest(act[k], 40, k)
        for k in ("preregistered_input_sha256", "independent_review_route_sha256", "resource_lock_sha256"):
            digest(act[k], 64, k)
        value = act["new_baseline_opened_utc"]
        need(isinstance(value, str) and value.endswith("Z"), "opened time must be UTC Z")
        try:
            opened = datetime.fromisoformat(value[:-1] + "+00:00")
            need(opened >= datetime(2026, 12, 26, tzinfo=timezone.utc), "retroactive opening prohibited")
        except ValueError as exc:
            raise PacketError("invalid opened UTC") from exc
    return {"packet_sha256": actual_sha256, "external_packet_lock_matched": expected_sha256 is not None,
            "structurally_valid": True, "candidate_references_complete": bool(present),
            "legacy_status": "open_unreconciled", "legacy_balance_ai_seconds": None,
            "new_research_authorized": False,
            "reason": "references and hashes do not establish effective approval, signer, provenance, or review independence"}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("--expected-sha256", help="Digest from separately authorized storage, not from this packet")
    args = p.parse_args(argv)
    try:
        with args.packet.open("rb") as stream:
            data = stream.read(65537)
        result = validate_packet(data, args.expected_sha256)
    except (OSError, PacketError) as exc:
        print(json.dumps({"structurally_valid": False, "new_research_authorized": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0

if __name__ == "__main__":
    sys.exit(main())
