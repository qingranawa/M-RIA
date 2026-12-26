"""R-IRRM-001 v0.2 candidate protocol structure and exact arithmetic only.

No network, sample or real-data execution; no adjudication is performed.
"""
from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from math import comb
from pathlib import Path

ALPHA = Fraction(1, 20)
FAILURE_LIMIT = Fraction(1, 20)
COVERAGE_MIN = Fraction(19, 20)
RESERVATIONS = {"research_execution": 2400, "evidence_check": 600,
                "math_replay": 900, "adversarial_replay": 600,
                "final_review": 600, "coordination": 300}
OUTCOMES = {"CORRECT", "WRONG", "ABSTAIN", "REFERENCE_UNRESOLVED", "MISSING",
            "REJECTED", "PROTOCOL_INVALID"}


class InvalidProtocol(ValueError):
    """Candidate contract no longer preserves a required invariant."""


def require(condition, message):
    if not condition:
        raise InvalidProtocol(message)


def unique_keys(pairs):
    out = {}
    for key, val in pairs:
        require(key not in out, "DUPLICATE_JSON_KEY")
        out[key] = val
    return out


def reject_nonfinite(token):
    raise InvalidProtocol("NONFINITE_JSON")


def integer(x):
    return type(x) is int


def exact(row, expected, reason):
    # json equality distinguishes false/0 and true/1.
    require(json.dumps(row, sort_keys=True) == json.dumps(expected, sort_keys=True), reason)


def keys(row, expected, reason):
    require(isinstance(row, dict) and set(row) == set(expected), reason)


def validate(p):
    """Validate this specific pending candidate (not actual launch receipts)."""
    keys(p, ("schema", "proposal", "version", "state", "previous", "governance",
             "scope", "budget", "next_observation"), "PROTOCOL_KEYS")
    exact([p["schema"], p["proposal"], p["version"], p["state"]],
          ["IRRM-AUTONOMOUS-PROTOCOL-2", "R-IRRM-001", "v0.2",
           "CANDIDATE_PENDING_ACTIVATION"], "CANDIDATE_ID_STATE")
    exact(p["previous"],
          {"version": "v0.1", "commit": "239778e524734f366f2e7380f212b308e3a82677",
           "path": "modules/IRRM/research/proposals/R-IRRM-001/v0.1/proposal.md"},
          "PREVIOUS_VERSION")
    exact(p["governance"], {"resolution": "RES-001.01", "procedure": "GOV-001.01",
                           "state": "CANDIDATE", "effective_sha256": None,
                           "protocol_approval_sha256": None}, "GOVERNANCE_PENDING")
    exact(p["scope"], {"current_batch": "IRRM-AUTO-20261226-A",
                       "current_only": ["theory_mathematics", "validation_design",
                                        "construct_tool_independent_replay", "public_sampling_design"],
                       "public_case_collection": False, "real_scoring": False,
                       "old_gj_adjudication": False, "old_frozen_changed": False,
                       "old_gates": {"M05_E": "NOT_STARTED", "GJ_1": "NOT_PASSED",
                                     "GJ_2": "NOT_PASSED", "GJ_3": "NOT_PASSED"}},
          "SCOPE_OR_OLD_GATE_CHANGED")
    budget = p["budget"]
    pending = ("locked_plan_sha256", "permission_sha256", "ledger_sha256",
               "factor_sha256", "actual_reservations_sha256", "hard_stop_at", "started_at", "actual_ai_seconds",
               "actual_human_seconds", "actual_external_procurement")
    fields = ("state", "limit_ai_seconds", "limit_human_seconds",
              "limit_external_procurement", "reservations")
    keys(budget, fields + pending + ("reservation_rule",), "BUDGET_KEYS")
    exact(budget["reservation_rule"],
          "SUM_E_PER_ROLE_LE_CAP_ALL_E_LE_5400_VERIFIED_F_GT_0_HARD_STOP_LE_START_PLUS_FLOOR_E_DIV_F",
          "RESERVATION_HARD_STOP_RULE")
    exact([budget[x] for x in fields[:4]], ["PENDING_LOCK", 5400, 0, 0],
          "BUDGET_SCOPE")
    exact(budget["reservations"], RESERVATIONS, "RESERVATION_SPLIT")
    require(sum(budget["reservations"].values()) == budget["limit_ai_seconds"],
            "BUDGET_TOTAL")
    require(all(budget[x] is None for x in pending), "FALSE_ACTIVATION_OR_USAGE")

    nxt = p["next_observation"]
    pending_next = ("separate_authorized_batch_id", "actual_reference_sha256",
                    "actual_results_sha256", "actual_started_at", "actual_gate")
    keys(nxt, ("state", "target", "claim", "record_type", "source", "reference",
               "sampling", "statistics", "roles") + pending_next, "OBSERVATION_KEYS")
    exact([nxt["state"], nxt["target"], nxt["claim"], nxt["record_type"]],
          ["NOT_STARTED_SEPARATE_ADMISSION_REQUIRED",
           "ANNOUNCED_CONSULTATION_CLOSING_DATE_SAME_VERSION",
           "LIMITED_PUBLIC_RECORD_EXTRACTION_NOT_IRRM_VALIDITY",
           "NON_PERSONAL_LEGALLY_REUSABLE_PUBLIC_DOCUMENT"], "OBSERVATION_SCOPE")
    require(all(nxt[x] is None for x in pending_next), "FALSE_OBSERVATION_START")
    exact(nxt["source"],
          {"search_endpoint": "https://www.gov.uk/api/search.json",
           "content_base": "https://www.gov.uk/api/content",
           "archive_timeline_template": "https://webarchive.nationalarchives.gov.uk/ukgwa/timeline/<original-url>",
           "search_queries": ["open_consultation", "closed_consultation", "consultation_outcome"],
           "filter_field": "filter_content_store_document_type",
           "params": {"filter_public_timestamp": "from:2023-01-01,to:2023-12-31",
                      "count": 100, "start": 0, "order": "public_timestamp",
                      "fields": "link,title,public_timestamp,organisations"},
           "source_license": "OGL-UK-3.0", "permission_requires_item_review": True,
           "personal_data_allowed": False, "actual_source_sha256": None},
          "SOURCE_OR_PERMISSION")
    exact(nxt["reference"],
          {"target_criterion": "EXTERNAL_DISTINCT_OFFICIAL_RECORD_SAME_VERSION",
           "duplicated_rendering_allowed": False, "model_consensus_allowed": False,
           "known_outcome_as_g1_truth_allowed": False, "missing_label_counts_failure": True,
           "global_reference_mechanism_invalid_blocks_confirmation": True,
           "individual_invalid_reference_retains_denominator": True},
          "REFERENCE_OR_LOSS_CHANGED")
    exact(nxt["sampling"],
          {"unit": "ONE_PREDECLARED_REPRESENTATIVE_PER_DEPENDENCY_CLUSTER",
           "representative_rule": "CONTENT_ID_LOCALE_LEXICOGRAPHIC_FIRST",
           "previously_exposed_clusters": "EXCLUDE_FROM_CONFIRMATORY_FRAME",
           "dev_clusters": 5, "calibration_clusters": 5,
           "validation_frame_min_clusters": 20, "validation_draw_cap": 60,
           "draw": "UNBIASED_FISHER_YATES_WITHOUT_REPLACEMENT",
           "replacement": False, "frame_sha256": None, "random_receipt_sha256": None,
           "fixed_potential_outcome_contract":
               "PRELOCK_VERSION_PROMPT_DECODING_PER_UNIT_RANDOMNESS_NO_CROSS_CASE_STATE",
           "sample_sha256": None, "actual_N": None, "actual_n": None},
          "SAMPLING_OR_FRAME_CHANGED")
    stats = nxt["statistics"]
    exact(stats, {"method": "EXACT_HYPERGEOMETRIC_ONE_SIDED_UPPER",
                  "alpha": str(ALPHA), "failure_upper_limit": str(FAILURE_LIMIT),
                  "reference_coverage_min": str(COVERAGE_MIN), "success": "CORRECT",
                  "outcomes": ["CORRECT", "WRONG", "ABSTAIN", "REFERENCE_UNRESOLVED",
                               "MISSING", "REJECTED", "PROTOCOL_INVALID"],
                  "full_sample_denominator": True, "no_claim_if_frame_or_draw_invalid": True},
          "STATISTICAL_CONTRACT")
    require(set(stats["outcomes"]) == OUTCOMES, "OUTCOME_SET")
    exact(nxt["roles"],
          {"executor": 1, "independent_replayers": 2, "final_reviewer": 1,
           "final_reviewer_disjoint": True, "reference_custody_separate": True,
           "no_shared_outputs_before_seal": True, "disagreement_blocks_acceptance": True,
           "ai_consensus_is_truth": False}, "ROLE_ISOLATION")
    return {"protocol": p["proposal"], "version": p["version"],
            "structure": "CANDIDATE_CONTRACT_VERIFIED", "activation": "NOT_ASSESSED",
            "science_gate": "NOT_ASSESSED", "real_samples_read": 0}


def lower_tail(N, K, n, k):
    """Exactly P(X <= k) for a fixed finite frame with a uniform WOR sample."""
    if not all(integer(x) for x in (N, K, n, k)):
        raise ValueError("integer counts required")
    if N < 1 or not 0 <= K <= N or not 1 <= n <= N or not 0 <= k <= n:
        raise ValueError("counts outside support")
    lo = max(0, n - (N - K))
    hi = min(k, n, K)
    numerator = sum(comb(K, i) * comb(N - K, n - i) for i in range(lo, hi + 1))
    return Fraction(numerator, comb(N, n))


def upper_failure_count(N, n, k):
    """Conservative exact one-sided 95% bound, integer K, no float rounding.

    Invert P(X <= k) >= 1/20. It is nonincreasing in K by a coupling that
    labels one more population member as a failure while using the same draw.
    """
    lower_tail(N, k, n, k)  # checks integer counts and supports
    left, right = k, N
    while left < right:
        mid = (left + right + 1) // 2
        if lower_tail(N, mid, n, k) >= ALPHA:
            left = mid
        else:
            right = mid - 1
    return left


def finite_frame_numeric(N, outcomes, reference_count):
    """Numerical condition only; never verifies randomization, fixed outcomes or provenance."""
    if not integer(N) or N < 20 or not isinstance(outcomes, list):
        raise ValueError("frame below minimum or invalid")
    n = min(60, N)
    if len(outcomes) != n or any(not isinstance(x, str) or x not in OUTCOMES
                                  for x in outcomes):
        raise ValueError("all fixed sample outcomes required")
    correct = outcomes.count("CORRECT")
    # A unit specifically lacking a resolvable reference cannot count toward
    # coverage. Other failed units may or may not have a valid reference.
    if (not integer(reference_count)
            or not correct <= reference_count <= n - outcomes.count("REFERENCE_UNRESOLVED")):
        raise ValueError("reference count impossible")
    k = n - correct
    upper = Fraction(upper_failure_count(N, n, k), N)
    coverage = Fraction(reference_count, n)
    return {"N": N, "n": n, "failures": k, "upper_failure_fraction": str(upper),
            "reference_coverage": str(coverage),
            "numeric_conditions_met": upper <= FAILURE_LIMIT and coverage >= COVERAGE_MIN,
            "randomization_verified": False, "fixed_potential_outcomes_verified": False,
            "row_reference_binding_verified": False,
            "scientific_admission": "NOT_ASSESSED",
            "science_gate": "NOT_ASSESSED"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate_protocol", type=Path)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.candidate_protocol.read_bytes(),
                          object_pairs_hook=unique_keys, parse_constant=reject_nonfinite)
        result = validate(data)
    except (InvalidProtocol, OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc),
                          "science_gate": "NOT_ASSESSED"}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
