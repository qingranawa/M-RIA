"""Only replay built-in IRRM synthetic fixtures against frozen candidate tools.

No external input, authorization, real case handling or operational verdicts.
"""
import argparse
from collections import Counter
from fractions import Fraction
import importlib
import json
from pathlib import Path
import sys
import tempfile

from engineering import baseline_check

ROOT = Path(__file__).resolve().parent.parent
FROZEN = ROOT / "research" / "IRRM" / "proposals" / "RP-006" / "v0.2"
MODE = "SYNTHETIC_TOOL_TEST"
FIXTURE_REPORT_VERSION = 1
FIXTURE_REPORT_COMPLETED_AT = "2026-01-03T01:00:00Z"
ARMS = "ABCD"
COVERAGE_KEYS = ("resolved", "clusters", "approve_reference", "reject_reference")
DECISIONS = frozenset("ABCDE")
MANUAL_GATES = (
    ("organization_scope", "组织有权主体确认征集、证据使用、撤回与受控保管的许可"),
    ("independent_cohorts", "协调与独立保管人员核验两个独立队列、初筛分母、案件及关联簇"),
    ("human_panels", "真实模型组至少 3 人、另独立参照组至少 3 人；同意、培训、回避和任命"),
    ("observed_blinding", "独立保管者核验真实账号 AB/BA、首次记录、参照组和跨队列隔离"),
    ("windows_original", "负责人交实际 Windows 本机原始证据，独立核验者核验；CI 不能替代"),
    ("preregistration", "研究与统计负责人经独立核验冻结实际计划、判据、预算与失效条件"),
    ("gj1_decision", "有权主体作出实际 GJ-1 裁定；裁定前不分配真实评分"),
)


def _require(condition, error):
    if not condition:
        raise ValueError(error)


def _same(left, right):
    # Avoid bool/int equality when comparing serialized report fields.
    def canonical(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)

    return canonical(left) == canonical(right)


def _comparison_metrics(pilot, rows, loss, predict):
    decisions = Counter()
    reasons = Counter()
    details = []
    total = Fraction(0)
    for detail, original in rows:
        predicted = predict(original)
        prediction = {key: predicted[key] for key in ("bounds", "I", "V08", "V", "G1")}
        ref = detail["reference_consensus"]
        g1 = prediction["G1"]
        _require(g1 in DECISIONS and ref in DECISIONS, "invalid decision in comparable pair")
        reason = pilot.compare(g1, ref)
        decisions[f"{g1}>{ref}"] += 1
        reasons[reason] += 1
        total += loss[reason]
        details.append({
            "case_id": detail["case_id"], "cluster_id": detail["cluster_id"],
            "stratum": detail["group"], "reference": ref, "prediction": prediction,
            "difference": reason,
        })
    return pilot.out({
        "n": len(rows), "loss_total": total,
        "mean_loss": total / len(rows) if rows else None,
        "counts": dict(reasons), "decision_to_reference": dict(decisions), "cases": details,
    })


def _four_arm_readout(pilot, case_details, enrolled):
    coverage = {}
    for arm in ARMS:
        available = [record for record in case_details if record["main_eligible"][arm]]
        counts = Counter(record["joint"][arm]["G1"] for record in available)
        _require(not counts.keys() - DECISIONS, f"unexpected G1 in arm {arm}")
        reviewer_rows = [[outcome["G1"] for outcome in record["individual"][arm].values()]
                         for record in available]
        coverage[arm] = {
            "eligible": len(available), "unavailable": enrolled - len(available),
            "decisions": dict(counts),
            # Frozen descriptive statistic; reviewer pairs and arms are not independent.
            "reviewer_pair_agreement": pilot.out(pilot.pair_stats(reviewer_rows)),
        }
    paired = {}
    for pair in ("AB", "BC", "CD"):
        a, b = pair
        rows = [record for record in case_details if all(record["main_eligible"][arm] for arm in pair)]
        counts = Counter(f"{record['joint'][a]['G1']}>{record['joint'][b]['G1']}" for record in rows)
        equal = sum(record["joint"][a]["G1"] == record["joint"][b]["G1"] for record in rows)
        paired[pair] = {
            "paired": len(rows), "unavailable": enrolled - len(rows),
            "agreement_on_available": str(Fraction(equal, len(rows))) if rows else None,
            "transitions": dict(counts),
        }
    return {"enrolled": enrolled, "by_arm": coverage, "pairs": paired, "D_uncalibrated": True}


def _replay_explanation(detail, result):
    arms = {}
    for arm in ARMS:
        outcome = detail["joint"][arm]
        arms[arm] = {
            **{key: outcome.get(key) for key in ("status", "bounds", "T", "I", "V08", "V", "G1", "rule")},
            "main_eligible": detail["main_eligible"][arm],
        }
    return {
        "fixture_id": detail["case_id"], "H": result["H"], "K": result["K"],
        "FS": result["FS"], "V01_V07": result["V01_V07"],
        "cutoff_sources": "synthetic fixture only",
        "reference": detail["reference_consensus"],
        "new_directory_disposition": detail["new_directory_disposition"], "arms": arms,
    }


def check_calibration(report, expected):
    """Check report against locally replayed frozen synthetic inputs, never report alone."""
    _require(report.get("mode") == MODE and report.get("schema") == "JOINT-CALIBRATION-2",
             "only frozen synthetic calibration mode supported")
    for key in ("plan_sha256", "manifest_sha256", "registry_sha256"):
        _require(report.get(key) == expected[key], f"input {key} mismatch")
    for key, role in (
        ("M5_report", "M5 report"), ("coverage", "coverage"),
        ("report_version", "report version"), ("report_completed_at", "report completed time"),
        ("cost_heads", "cost heads"), ("latest_calibration_cost_registration", "cost chronology"),
        ("latest_calibration_unblind", "calibration chronology"),
        ("excluded", "exclusions"), ("minimum_met", "minimum"),
        ("baseline_C", "baseline C"), ("candidate_results", "candidate table"),
        ("selected", "selection"),
    ):
        _require(key in report and _same(report[key], expected[key]), f"{role} mismatch")
    selected = expected["selected"]
    return {
        "enrolled": expected["M5_report"]["enrolled_count"],
        "coverage": expected["coverage"], "excluded": expected["excluded"],
        "minimum_met": expected["minimum_met"],
        "synthetic_selected_candidate": selected["id"] if selected else None,
        "candidate_ids": [row["id"] for row in expected["candidate_results"]],
        "candidate_mean_losses": {
            row["id"]: row["metrics"]["mean_loss"] for row in expected["candidate_results"]
        },
        "baseline_iri5_matches_C": _same(expected["candidate_results"][0]["metrics"], expected["baseline_C"]),
        "matched_input_digests": {k: expected[k] for k in ("plan_sha256", "manifest_sha256", "registry_sha256")},
    }


class FixtureContext:
    def __init__(self):
        if sys.flags.optimize:
            raise RuntimeError("Frozen replay requires an unoptimized Python interpreter")
        self.tmp = tempfile.TemporaryDirectory(prefix="mria-irrm-synthetic-")
        original_path = list(sys.path)
        names = ("joint", "validate_joint", "pilot", "validate_m5", "portable_regression",
                 "validate", "irrm_engine", "frozen_m1", "frozen_m3")
        original_modules = {name: sys.modules.pop(name, None) for name in names}
        try:
            self.root = Path(self.tmp.name)
            self.calibration_root = self.root / "calibration"
            sys.path.insert(0, str(FROZEN))
            self.joint = importlib.import_module("joint")
            self.pilot = self.joint.boot(self.root / "frozen")
            factory = importlib.import_module("validate_joint")
            helpers = importlib.import_module("validate_m5")
            for name in (
                "assignments", "MODEL", "make", "config", "freeze", "T0", "T1", "export_archive",
                "write", "ROLES", "AUTH", "digest", "REF", "RECONCILE", "UNBLIND", "seal",
                "individual_seal", "submission_seal", "pin_cost", "E", "allocation_payload",
            ):
                setattr(factory, name, getattr(helpers, name))
            self.calibration, self.registry = factory.fixture_batch(self.calibration_root, "cal")
            self.validation_root = self.root / "validation"
            self.validation, self.validation_registry = factory.fixture_batch(self.validation_root, "val")
            self.m5 = self.pilot.analyze(self.calibration, self.registry, self.calibration_root)
            baseline_hash = self.m5["case_details"][0]["config_hashes"]["new"]
            self.plan = {
                "schema": "JOINT-M5-M6-2", "mode": MODE,
                "study_id": "synthetic-v002-replay", "approval_id": "synthetic-fixture-only",
                "custodian": "synthetic-not-a-person", "scope_reason": "software exercise only",
                "frozen_at": "2025-12-31T00:00:00Z", "organization_id": "org-A",
                "cohorts": {"calibration": self.calibration["enrolled"], "validation": self.validation["enrolled"]},
                "minimum": {k: dict(resolved=3, clusters=3, approve_reference=1, reject_reference=1)
                            for k in ("calibration", "validation")},
                "validation_criteria": {
                    "max_mean_loss": 4, "max_relative_approval_rate": 1,
                    "max_relative_rejection_rate": 1, "min_resolved_coverage": "0.5",
                    "max_pending_on_approve_rate": "0.9", "max_pending_on_reject_rate": "0.9",
                },
                "allowed_new_config_hashes": [baseline_hash],
                "loss": {
                    "exact": 0, "discordant_approval": 4, "discordant_rejection": 4,
                    "uncertainty_or_investigation_difference": 1, "startup_authorization_difference": 1,
                },
                "candidates": [
                    {"id": "synthetic-iri5-70", "formula": "IRI5", "threshold": 70,
                     "weights": dict(zip("PSNCR", (25, 15, 20, 10, 10)))},
                    {"id": "synthetic-iri7-70", "formula": "IRI7", "threshold": 70,
                     "weights": dict(zip("PSNCREF", (25, 15, 20, 10, 10, 15, 5)))},
                ],
            }
        except BaseException:
            self.close()
            raise
        finally:
            sys.path[:] = original_path
            for name, previous in original_modules.items():
                sys.modules.pop(name, None)
                if previous is not None:
                    sys.modules[name] = previous

    def close(self):
        self.tmp.cleanup()

    def calibrate(self, *, plan=None):
        plan = self.plan if plan is None else plan
        _require(plan["mode"] == MODE, "synthetic fixtures only")
        return self.joint.run_calibration(
            self.pilot, plan, self.joint.canonical_hash(plan), self.calibration,
            self.registry, self.calibration_root, FIXTURE_REPORT_VERSION, FIXTURE_REPORT_COMPLETED_AT,
        )

    def expected(self, *, plan=None):
        plan = self.plan if plan is None else plan
        _require(plan["mode"] == self.calibration["mode"] == MODE, "synthetic fixtures only")
        _require(all(row["kind"] == "CONSTRUCTED" for row in self.calibration["enrolled"]),
                 "non-constructed enrolled row")
        _require(_same(plan["cohorts"]["calibration"], self.calibration["enrolled"]),
                 "synthetic roster mismatch")
        pilot = self.pilot
        loss = self.joint.valid_plan(plan, pilot)
        m5 = pilot.analyze(self.calibration, self.registry, self.calibration_root)
        enrolled = m5["enrolled_count"]
        detail_by_id = {d["case_id"]: d for d in m5["case_details"]}
        exclusions = dict(config_blocked=0, return_M2_excluded=0, reference_unresolved=0,
                          not_in_compliant_set=enrolled - len(detail_by_id))
        replay, rows = [], []
        for case in self.calibration["cases"]:
            cid = case["case_id"]
            detail = detail_by_id[cid]
            original = pilot.case_record(
                case, self.calibration_root, self.calibration["assignments"][cid],
                self.calibration["model_reviewers"], self.calibration["reference_reviewers"],
                self.registry["cases"], self.registry["allocation_frozen_at"],
            )["result"]
            _require(original["organization_id"] == plan["organization_id"], "organization mismatch")
            replay.append(_replay_explanation(detail, original))
            if detail["joint"]["C"]["status"] != "VALID":
                exclusions["config_blocked"] += 1
            elif detail["new_directory_disposition"] == "DIAGNOSTIC_ONLY_RETURN_M2":
                exclusions["return_M2_excluded"] += 1
            else:
                _require(detail["main_eligible"]["C"], "unexpected eligibility state")
                _require(original["configs"]["new"] in plan["allowed_new_config_hashes"],
                         "measurement configuration unavailable")
                if detail["reference_consensus"] is None:
                    exclusions["reference_unresolved"] += 1
                else:
                    rows.append((detail, original))
        coverage = {
            "resolved": len(rows), "clusters": len({d["cluster_id"] for d, _ in rows}),
            "approve_reference": sum(d["reference_consensus"] in ("A", "B") for d, _ in rows),
            "reject_reference": sum(d["reference_consensus"] == "E" for d, _ in rows),
        }
        _require(coverage["resolved"] + sum(exclusions.values()) == enrolled, "enrollment partition mismatch")
        minimum_met = all(coverage[key] >= plan["minimum"]["calibration"][key] for key in COVERAGE_KEYS)
        table = []
        for candidate in plan["candidates"]:
            metrics = _comparison_metrics(
                pilot, rows, loss, lambda original: self.joint.predict(pilot, original, candidate),
            )
            table.append({"id": candidate["id"], "metrics": metrics})
        selected = None
        if minimum_met:
            # Choose the earliest pre-registered candidate exactly on ties.
            best = min(Fraction(row["metrics"]["mean_loss"]) for row in table)
            selected = next(c for c, row in zip(plan["candidates"], table)
                            if Fraction(row["metrics"]["mean_loss"]) == best)
        flow_times = [row["unblind_at"] for row in self.registry["cases"].values()]
        flow_times.extend(row["at"] for row in self.calibration["flow"].values())
        cost_heads = {d["case_id"]: d["cost_head"] for d in m5["case_details"]}
        return {
            "report_version": FIXTURE_REPORT_VERSION,
            "report_completed_at": FIXTURE_REPORT_COMPLETED_AT,
            "cost_heads": cost_heads,
            "latest_calibration_cost_registration": max(
                (row["at"] for row in cost_heads.values()), key=pilot.E.utc, default=None,
            ),
            "latest_calibration_unblind": max(flow_times, key=pilot.E.utc),
            "plan_sha256": self.joint.canonical_hash(plan),
            "manifest_sha256": m5["manifest_sha256"], "registry_sha256": m5["registry_sha256"],
            "M5_report": m5, "coverage": coverage, "excluded": exclusions,
            "minimum_met": minimum_met, "candidate_results": table, "selected": selected,
            "baseline_C": _comparison_metrics(pilot, rows, loss, lambda o: o["results"]["C"]),
            "replay": replay, "four_arm": _four_arm_readout(pilot, m5["case_details"], enrolled),
        }


def build_fixture_context():
    return FixtureContext()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    integrity = baseline_check.check()
    _require(integrity["passed"], "frozen baseline integrity failure")
    context = build_fixture_context()
    try:
        expected = context.expected()
        report = check_calibration(context.calibrate(), expected)
        _require(report["baseline_iri5_matches_C"], "frozen C baseline mismatch")
        result = {
            "schema": "IRRM-V002-SYNTHETIC-PREFLIGHT-1",
            "mode": MODE, "authorized_for_real_use": False,
            "actual_authorization": "NOT_ESTABLISHED",
            "real_cases": 0, "real_reviewers": 0,
            "gj1": "NOT_STARTED", "gj2": "NOT_STARTED", "gj3": "NOT_STARTED",
            "frozen_baseline_registry": integrity["registry_sha256"],
            "calibration_replay": report, "frozen_explanations": expected["replay"],
            "four_arm": expected["four_arm"], "manual_gates": dict(MANUAL_GATES),
            "limitations": [
                "Fixture-only candidate comparison; no scientific validation or selection lock.",
                "Independently recomputes coverage and table aggregation, not the frozen decision functions.",
                "Reviewers, decisions, timestamps, minima and loss settings are fictional fixtures.",
            ],
        }
    finally:
        context.close()
    # ASCII JSON prints on Windows terminals regardless of active code page.
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
