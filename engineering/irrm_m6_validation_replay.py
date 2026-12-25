"""Recompute frozen RP-006 validation accounting on built-in constructed cases only.

The frozen engine still computes decisions. This independent readout checks
cohorts, denominators, loss, rates and the locked-selection report; it does not
authorize a parameter lock, admit cases, assess real isolation or decide GJ-2/GJ-3.
"""
import argparse
import json
from collections import Counter
from copy import deepcopy
from fractions import Fraction

from engineering import baseline_check
from engineering import irrm_v002_preflight as preflight

DECISIONS = frozenset("ABCDE")
APPROVE = frozenset("AB")
PENDING = frozenset("CD")
LOCKED_AT = "2026-01-04T00:00:00Z"
VALIDATION_AT = "2026-01-05T00:00:00Z"

# RP-005 v0.4 §6.2. Rows are predictions; columns are reference A/B/C/D/E.
# Keep this audit table independent of the frozen pilot.compare under review.
_EXACT, _APPROVAL, _REJECTION, _PENDING, _STARTUP = (
    "exact", "discordant_approval", "discordant_rejection",
    "uncertainty_or_investigation_difference", "startup_authorization_difference",
)
_REFERENCE_ORDER = "ABCDE"
_LOSS_BY_PREDICTION = {
    "A": (_EXACT, _STARTUP, _PENDING, _PENDING, _APPROVAL),
    "B": (_STARTUP, _EXACT, _PENDING, _PENDING, _APPROVAL),
    "C": (_PENDING, _PENDING, _EXACT, _PENDING, _PENDING),
    "D": (_PENDING, _PENDING, _PENDING, _EXACT, _PENDING),
    "E": (_REJECTION, _REJECTION, _PENDING, _PENDING, _EXACT),
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _ratio(numerator, denominator):
    return str(Fraction(numerator, denominator)) if denominator else None


def rates_from_pairs(pairs, enrolled):
    """Pairs are (independently resolved reference, frozen prediction)."""
    pairs = tuple(pairs)
    _require(type(enrolled) is int and 0 <= len(pairs) <= enrolled, "invalid enrollment")
    _require(all(ref in DECISIONS and pred in DECISIONS for ref, pred in pairs), "invalid decision")
    approve = tuple(pred for ref, pred in pairs if ref in APPROVE)
    reject = tuple(pred for ref, pred in pairs if ref == "E")
    return {
        "relative_approval_rate": _ratio(sum(pred in APPROVE for pred in reject), len(reject)),
        "relative_rejection_rate": _ratio(approve.count("E"), len(approve)),
        "pending_on_approve_rate": _ratio(sum(pred in PENDING for pred in approve), len(approve)),
        "pending_on_reject_rate": _ratio(sum(pred in PENDING for pred in reject), len(reject)),
        "resolved_coverage": _ratio(len(pairs), enrolled),
    }


def numeric_checks(rates, mean_loss, criteria, minimum_met):
    """Compare using exact rational arithmetic. Missing denominators fail closed."""
    checks = {
        "minimum_met": minimum_met is True,
        "mean_loss": mean_loss is not None and Fraction(mean_loss) <= Fraction(criteria["max_mean_loss"]),
    }
    for key, rate in rates.items():
        if key == "resolved_coverage":
            checks[key] = rate is not None and Fraction(rate) >= Fraction(criteria["min_resolved_coverage"])
        else:
            checks[key] = rate is not None and Fraction(rate) <= Fraction(criteria["max_" + key])
    return checks


def cluster_sensitivity(roster, comparable):
    """Delete each whole enrolled cluster in turn, without changing the candidate."""
    _require(comparable.keys() <= roster.keys(), "comparable cases outside enrolled roster")
    result = []
    for omitted in sorted(set(roster.values())):
        kept_ids = {case for case, cluster in roster.items() if cluster != omitted}
        rows = [triple for case, triple in comparable.items() if case in kept_ids]
        result.append({
            "omitted_cluster": omitted,
            "remaining_enrolled": len(kept_ids),
            "remaining_comparable": len(rows),
            "candidate_rates": rates_from_pairs(((ref, candidate) for ref, candidate, _ in rows), len(kept_ids)),
            "baseline_rates": rates_from_pairs(((ref, baseline) for ref, _, baseline in rows), len(kept_ids)),
        })
    return result


def _comparison_metrics(pilot, rows, loss, predict):
    """Reproduce the frozen report's losses without its difference classifier."""
    counts, transitions = Counter(), Counter()
    cases = []
    total = Fraction(0)
    for detail, original in rows:
        predicted = predict(original)
        reference, decision = detail["reference_consensus"], predicted["G1"]
        _require(type(reference) is str and reference in DECISIONS
                 and type(decision) is str and decision in DECISIONS, "invalid validation decision")
        reason = _LOSS_BY_PREDICTION[decision][_REFERENCE_ORDER.index(reference)]
        counts[reason] += 1
        transitions[decision + ">" + reference] += 1
        total += loss[reason]
        cases.append({
            "case_id": detail["case_id"], "cluster_id": detail["cluster_id"],
            "stratum": detail["group"], "reference": reference,
            "prediction": {key: predicted[key] for key in ("bounds", "I", "V08", "V", "G1")},
            "difference": reason,
        })
    n = len(cases)
    return {
        "n": n, "loss_total": str(total), "mean_loss": str(total / n) if n else None,
        "counts": dict(counts), "decision_to_reference": dict(transitions),
        "cases": pilot.out(cases),
    }


def _recompute(context, manifest, registry, calibration, lock):
    plan, pilot, joint = context.plan, context.pilot, context.joint
    _require(plan["mode"] == manifest["mode"] == preflight.MODE
             and all(row["kind"] == "CONSTRUCTED" for row in manifest["enrolled"]),
             "constructed fixtures only")
    loss = joint.valid_plan(plan, pilot)
    ref_roster = {row["case_id"]: row["cluster_id"] for row in plan["cohorts"]["calibration"]}
    val_roster = {row["case_id"]: row["cluster_id"] for row in manifest["enrolled"]}
    _require(not (ref_roster.keys() & val_roster.keys()) and not (
        set(ref_roster.values()) & set(val_roster.values())
    ), "cohort overlap")
    _require(lock["selected"] == calibration["selected"] and
             all(pilot.E.utc(row["unblind_at"]) > pilot.E.utc(lock["locked_at"])
                 for row in registry["cases"].values()), "candidate lock must precede fixture unblinding")
    report = pilot.analyze(manifest, registry, context.validation_root)
    detail_by_id = {row["case_id"]: row for row in report["case_details"]}
    _require(len(detail_by_id) == len(report["case_details"])
             and detail_by_id.keys() <= val_roster.keys()
             and report["enrolled_count"] == len(val_roster), "validation enrollment mismatch")
    excluded = {
        "config_blocked": 0, "return_M2_excluded": 0, "reference_unresolved": 0,
        "not_in_compliant_set": len(val_roster) - len(detail_by_id),
    }
    rows = []
    for case in manifest["cases"]:
        case_id = case["case_id"]
        detail = detail_by_id[case_id]
        _require(detail["cluster_id"] == val_roster[case_id], "validation cluster mismatch")
        original = pilot.case_record(
            case, context.validation_root, manifest["assignments"][case_id],
            manifest["model_reviewers"], manifest["reference_reviewers"],
            registry["cases"], registry["allocation_frozen_at"],
        )["result"]
        _require(original["organization_id"] == plan["organization_id"], "validation organization mismatch")
        if detail["joint"]["C"]["status"] != "VALID":
            excluded["config_blocked"] += 1
            continue
        if detail["new_directory_disposition"] == "DIAGNOSTIC_ONLY_RETURN_M2":
            excluded["return_M2_excluded"] += 1
            continue
        _require(detail["main_eligible"]["C"], "unknown reason for C ineligibility")
        _require(original["configs"]["new"] in plan["allowed_new_config_hashes"],
                 "validation configuration mismatch")
        if detail["reference_consensus"] is None:
            excluded["reference_unresolved"] += 1
            continue
        rows.append((detail, original))
    _require(len(rows) + sum(excluded.values()) == len(val_roster), "validation partition mismatch")

    selected = lock["selected"]
    candidate = _comparison_metrics(pilot, rows, loss, lambda record: joint.predict(pilot, record, selected))
    baseline = _comparison_metrics(pilot, rows, loss, lambda record: record["results"]["C"])
    choices = {
        incoming["case_id"]: (incoming["reference"], incoming["prediction"]["G1"], standing["prediction"]["G1"])
        for incoming, standing in zip(candidate["cases"], baseline["cases"])
    }
    coverage = {
        "resolved": len(rows),
        "clusters": len({row["cluster_id"] for row, _ in rows}),
        "approve_reference": sum(ref in APPROVE for ref, _, _ in choices.values()),
        "reject_reference": sum(ref == "E" for ref, _, _ in choices.values()),
    }
    minimum_met = all(coverage[key] >= value for key, value in plan["minimum"]["validation"].items())
    metrics = rates_from_pairs(((ref, chosen) for ref, chosen, _ in choices.values()), len(val_roster))
    checks = numeric_checks(metrics, candidate["mean_loss"], plan["validation_criteria"], minimum_met)
    return {
        "schema": "JOINT-VALIDATION-2",
        "mode": preflight.MODE,
        "plan_sha256": joint.canonical_hash(plan),
        "calibration_sha256": joint.canonical_hash(calibration),
        "selection_lock_sha256": joint.canonical_hash(lock),
        "selected": selected,
        "enrolled": len(val_roster),
        "coverage": coverage,
        "excluded": excluded,
        "minimum_met": minimum_met,
        "selected_metrics": candidate,
        "baseline_C": baseline,
        "validation_rates": metrics,
        "preregistered_checks": checks,
        "numeric_criteria_met": all(checks.values()),
        "release_status": "NOT_AUTHORIZED",
        "M5_report": report,
        "cluster_sensitivity": cluster_sensitivity(val_roster, choices),
    }


def check_report(report, expected):
    # Canonical equality matters: 1 must not pass a check intended for True.
    for key, value in expected.items():
        if key not in ("enrolled", "cluster_sensitivity"):
            _require(key in report and preflight._same(report[key], value), f"{key} mismatch")
    return True


def replay(context):
    """Compare an actual frozen validation run with the independent readout."""
    joint = context.joint
    calibration = context.calibrate()
    reviewed = preflight.check_calibration(calibration, context.expected())
    selected = calibration["selected"]
    _require(selected is not None and reviewed["synthetic_selected_candidate"] == selected["id"],
             "no independently reproduced fixture selection")
    _require(reviewed["baseline_iri5_matches_C"], "frozen calibration baseline mismatch")
    plan_hash, cal_hash = (joint.canonical_hash(item) for item in (context.plan, calibration))
    lock = {
        "plan_sha256": plan_hash,
        "calibration_sha256": cal_hash,
        "selected": selected,
        "custodian": context.plan["custodian"],
        "approval_id": "synthetic-lock-only",
        "m5_review_id": "synthetic-review-only",
        "m5_review": {
            "id": "synthetic-review-only",
            "report_version": calibration["report_version"],
            "calibration_sha256": cal_hash,
            "reviewed_at": "2026-01-03T02:00:00Z",
            "reviewer": "synthetic-reviewer",
        },
        "validation_access_confirmed": True,
        "locked_at": LOCKED_AT,
    }
    manifest = deepcopy(context.validation)
    registry = deepcopy(context.validation_registry)
    for item in registry["cases"].values():
        item["unblind_at"] = VALIDATION_AT
    for flow in manifest["flow"].values():
        flow["at"] = VALIDATION_AT
    registry["flow_hash"] = context.pilot.E.digest(manifest["flow"])
    frozen = joint.run_validation(
        context.pilot, context.plan, plan_hash, calibration, cal_hash, lock,
        joint.canonical_hash(lock), manifest, registry, context.validation_root,
    )
    independent = _recompute(context, manifest, registry, calibration, lock)
    check_report(frozen, independent)
    return {"frozen": frozen, "independent": independent, "selected_in_calibration": selected["id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    integrity = baseline_check.check()
    _require(integrity["passed"], "frozen baseline integrity failure")
    context = preflight.build_fixture_context()
    try:
        result = replay(context)
        expected = result["independent"]
        output = {
            key: expected[key] for key in (
                "mode", "enrolled", "coverage", "excluded", "selected", "minimum_met", "validation_rates",
                "preregistered_checks", "numeric_criteria_met", "release_status", "cluster_sensitivity",
            )
        }
        output.update(
            schema="IRRM-M6-SYNTHETIC-VALIDATION-REPLAY-1",
            frozen_outputs_match=True,
            frozen_validation_sha256=context.joint.canonical_hash(result["frozen"]),
            input_digests={key: expected[key] for key in (
                "plan_sha256", "calibration_sha256", "selection_lock_sha256",
            )},
            frozen_baseline_registry=integrity["registry_sha256"],
            real_cases=0, real_reviewers=0, parameter_lock_authorized=False,
            gj2_decided=False, gj3_decided=False,
            sensitivity_interpretation="descriptive whole-cluster omission; no selection, confidence interval or gate",
        )
    finally:
        context.close()
    print(json.dumps(output, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
