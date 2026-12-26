"""Check only the RES-001.01 JR02 revised, unstarted budget candidate."""
import argparse
import json
from pathlib import Path

ROLES = {
    "execution": 3000, "evidence": 900, "mathematics_statistics": 1200,
    "adversarial": 900, "independent_final_review": 900, "coordination_metering": 300,
}
EXPECTED = {
    "proposal": "R-JR02-001 v0.4",
    "previous_candidate_sha256": "cc3e99e0a1ebed12dac19898e1d218c4de0ebcb696d4d1e942fbd907c14a8930",
    "governance_decision": "RES-001.01",
    "governance_commit": "800ce07326e8bf82bb3ef11357e092719ac17147",
    "batch_id": "JR02-AUTO-20261226-A",
    "scope": "JR02_original_theory_recovery_recomputation_and_constructed_boundary_only",
    "ceiling_ai_seconds": 7200,
    "reserved_role_maxima_ai_seconds": ROLES,
    "human_hours_budget": 0,
    "external_procurement_cny_budget": 0,
    "historical": {"maximum_ai_seconds": 57600, "actual_ai_seconds": None,
                   "remaining_ai_seconds": None, "credits_ai_seconds": 0},
    "previous_closed_batch": {"maximum_ai_seconds": 7200,
                              "reported_conservative_upper_bound_ai_seconds": 806,
                              "transferable_ai_seconds": 0},
    "status": "candidate_not_started", "activation_record": None,
    "actual_ai_seconds": None, "actual_human_hours": None, "actual_procurement_cny": None,
}


def validate(value):
    # Canonical JSON compares both exact structure and types (no bool-as-int).
    if json.dumps(value, sort_keys=True, allow_nan=False) != json.dumps(EXPECTED, sort_keys=True):
        raise ValueError("budget candidate must preserve exact unstarted RES-001.01 allocation and history")
    if sum(ROLES.values()) != 7200:
        raise ValueError("role ceilings do not sum to fixed cap")
    return {"candidate_structure": "PASS", "activation_authorized": False, "actual_usage_verified": False}


def read_exact(path):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError("duplicate JSON key")
            out[key] = value
        return out
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", type=Path)
    args = p.parse_args()
    try:
        result = validate(read_exact(args.candidate))
    except (ValueError, TypeError, OSError) as exc:
        print("INVALID:", exc)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
