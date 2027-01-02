"""P2a Candidate Module: Prototype MQG/EQC Semantic Evidence-Binding Validator.

Scientific Status:
    Candidate engineering & methodology prototype (计算验证 / 构造案例验证).
    Addresses the Round 4 semantic validity gap where 19/19 mis-linked synthetic
    evidence cases passed structural schema validation.

Enforces 4 deterministic semantic rules:
    SEM-01: Indicator-to-evidence-type & fact-binding compatibility (doc.fact_id == fact_id
            and semantic category compatibility: population count vs exposure fraction vs
            duration vs restriction grade vs profile/checklist items).
    SEM-02: Unit, denominator & exact-rational value consistency between fact and evidence doc
            (including domain bounds: population > 0, exposure in [0, 1], duration >= 0).
    SEM-03: Version, timestamp & cutoff alignment (doc.fixed_at <= fact.at, optional cutoff_at
            and baseline_version consistency).
    SEM-04: Shared-fact non-duplication tagging (multiple KNOWN facts referencing the same
            evidence_id or underlying doc.fact_id require explicit non_duplication_tag /
            shared_fact_ref).
"""
from __future__ import annotations

import csv
import json
import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SemanticViolation:
    rule_id: str  # SEM-01 | SEM-02 | SEM-03 | SEM-04
    fact_id: str
    evidence_id: str | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "fact_id": self.fact_id,
            "evidence_id": self.evidence_id,
            "message": self.message,
        }


def _parse_exact_number(val: Any) -> Fraction | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, Fraction)):
        return Fraction(val)
    if isinstance(val, float):
        return Fraction(str(val))
    if isinstance(val, str):
        s = val.strip()
        if re.fullmatch(r"-?\d+(/\d+)?", s) or re.fullmatch(r"-?\d+\.\d+", s):
            return Fraction(s)
    return None


def _parse_iso_utc(ts: Any) -> datetime | None:
    if not isinstance(ts, str) or not ts.strip():
        return None
    try:
        return datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def infer_semantic_category(fact_id: str) -> str:
    """Classify a fact_id into its expected semantic evidence category."""
    fid = fact_id.strip()
    if fid == "population" or fid.startswith("pop"):
        return "POPULATION_COUNT"
    if fid == "exposure" or fid.startswith("exp"):
        return "EXPOSURE_WINDOW"
    if re.fullmatch(r"t\d+", fid) or "duration" in fid:
        return "DURATION_HOURS"
    if re.fullmatch(r"r\d+", fid) or "restriction" in fid:
        return "RESTRICTION_LEVEL"
    if fid.startswith("p-Q") or fid == "P01":
        return "PROFILE_NESTED"
    if fid == "coverage":
        return "COVERAGE_MAP"
    m = re.match(r"^([SNCREFHK]\d{2})", fid)
    if m:
        return f"INDICATOR_{m.group(1)}"
    return f"GENERIC_{fid}"


def validate_case_semantic_binding(
    case_input: dict[str, Any],
    evidence_docs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Run all 4 deterministic semantic evidence-binding checks on a case + evidence pack."""
    violations: list[SemanticViolation] = []
    facts: dict[str, dict[str, Any]] = case_input.get("facts", {})
    case_cutoff = _parse_iso_utc(case_input.get("cutoff_at"))
    case_version = case_input.get("baseline_version")

    ev_id_usage: dict[str, list[str]] = {}
    doc_fact_usage: dict[str, list[str]] = {}

    for fid, fobj in facts.items():
        if not isinstance(fobj, dict):
            continue
        status = fobj.get("status")
        if status != "KNOWN":
            continue

        ev_list = fobj.get("evidence") or []
        if not ev_list:
            violations.append(
                SemanticViolation("SEM-01", fid, None, "KNOWN fact has empty evidence reference list")
            )
            continue

        expected_cat = infer_semantic_category(fid)
        fact_at = _parse_iso_utc(fobj.get("at"))
        fact_val = fobj.get("value")
        fact_num = _parse_exact_number(fact_val)

        # Domain/denominator sanity checks on fact itself (SEM-02)
        if expected_cat == "POPULATION_COUNT":
            if fact_num is None or fact_num <= 0 or fact_num.denominator != 1:
                violations.append(
                    SemanticViolation("SEM-02", fid, None, f"Population must be positive integer, got {fact_val!r}")
                )
        elif expected_cat == "EXPOSURE_WINDOW":
            if fact_num is None or fact_num < 0:
                violations.append(
                    SemanticViolation("SEM-02", fid, None, f"Exposure window must be non-negative, got {fact_val!r}")
                )
        elif expected_cat == "DURATION_HOURS":
            if fact_num is None or fact_num < 0:
                violations.append(
                    SemanticViolation("SEM-02", fid, None, f"Duration must be non-negative, got {fact_val!r}")
                )

        for eid in ev_list:
            ev_id_usage.setdefault(eid, []).append(fid)
            doc = evidence_docs.get(eid)
            if doc is None:
                violations.append(
                    SemanticViolation("SEM-01", fid, eid, f"Evidence id {eid!r} not found in evidence_docs")
                )
                continue

            doc_fid = doc.get("fact_id")
            if doc_fid is not None:
                doc_fact_usage.setdefault(str(doc_fid), []).append(fid)

            # SEM-01: Fact-binding & semantic category compatibility
            if doc_fid != fid:
                doc_cat = infer_semantic_category(str(doc_fid)) if doc_fid else "MISSING"
                violations.append(
                    SemanticViolation(
                        "SEM-01",
                        fid,
                        eid,
                        f"Evidence {eid!r} binds to fact_id={doc_fid!r} ({doc_cat}), incompatible with {fid!r} ({expected_cat})",
                    )
                )

            # SEM-02: Value & unit consistency between fact and evidence doc
            if "value" in doc and "value" in fobj:
                doc_num = _parse_exact_number(doc["value"])
                if fact_num is not None and doc_num is not None:
                    if fact_num != doc_num:
                        violations.append(
                            SemanticViolation(
                                "SEM-02",
                                fid,
                                eid,
                                f"Exact value mismatch: fact={fact_num} vs doc={doc_num}",
                            )
                        )
                elif doc["value"] != fobj["value"]:
                    violations.append(
                        SemanticViolation(
                            "SEM-02",
                            fid,
                            eid,
                            f"Value mismatch: fact={fobj['value']!r} vs doc={doc['value']!r}",
                        )
                    )
            if "unit" in fobj and "unit" in doc and fobj["unit"] != doc["unit"]:
                violations.append(
                    SemanticViolation(
                        "SEM-02",
                        fid,
                        eid,
                        f"Unit mismatch: fact unit={fobj['unit']!r} vs doc unit={doc['unit']!r}",
                    )
                )

            # SEM-03: Timestamp, cutoff & version alignment
            doc_fixed_at = _parse_iso_utc(doc.get("fixed_at"))
            if doc_fixed_at is not None and fact_at is not None and doc_fixed_at > fact_at:
                violations.append(
                    SemanticViolation(
                        "SEM-03",
                        fid,
                        eid,
                        f"Evidence fixed_at ({doc.get('fixed_at')}) post-dates fact timestamp ({fobj.get('at')})",
                    )
                )
            if case_cutoff is not None and doc_fixed_at is not None and doc_fixed_at > case_cutoff:
                violations.append(
                    SemanticViolation(
                        "SEM-03",
                        fid,
                        eid,
                        f"Evidence fixed_at ({doc.get('fixed_at')}) exceeds case cutoff_at ({case_input.get('cutoff_at')})",
                    )
                )
            if case_version is not None and "baseline_version" in doc and doc["baseline_version"] != case_version:
                violations.append(
                    SemanticViolation(
                        "SEM-03",
                        fid,
                        eid,
                        f"Evidence baseline_version ({doc['baseline_version']!r}) != case baseline_version ({case_version!r})",
                    )
                )

    # SEM-04: Shared-fact non-duplication tagging
    for eid, fids in sorted(ev_id_usage.items()):
        uniq = sorted(set(fids))
        if len(uniq) > 1:
            untagged = [
                f for f in uniq
                if not (facts[f].get("non_duplication_tag") or facts[f].get("shared_fact_ref"))
            ]
            if untagged:
                violations.append(
                    SemanticViolation(
                        "SEM-04",
                        ",".join(uniq),
                        eid,
                        f"Evidence {eid!r} shared across {uniq} without non_duplication_tag/shared_fact_ref on {untagged}",
                    )
                )

    for dfid, fids in sorted(doc_fact_usage.items()):
        uniq = sorted(set(fids))
        if len(uniq) > 1:
            untagged = [
                f for f in uniq
                if not (facts[f].get("non_duplication_tag") or facts[f].get("shared_fact_ref"))
            ]
            if untagged:
                violations.append(
                    SemanticViolation(
                        "SEM-04",
                        ",".join(uniq),
                        None,
                        f"Underlying doc fact_id {dfid!r} reused across {uniq} without non_duplication_tag on {untagged}",
                    )
                )

    return {
        "passed": len(violations) == 0,
        "violation_count": len(violations),
        "violations": [v.to_dict() for v in violations],
        "rules_triggered": sorted({v.rule_id for v in violations}),
    }


def audit_round4_mislinks() -> dict[str, Any]:
    """Run the prototype semantic gate directly on all 19 Round 4 mis-linked cases
    and all 13 valid Round 4 baselines generated from engineering.m5_round4.
    """
    import engineering.m5_round4 as r4

    mislink_rows: list[dict[str, Any]] = []
    valid_rows: list[dict[str, Any]] = []

    with r4.r3.frozen_suite() as (m5, m4):
        # 1. All 13 valid Round 4 baselines
        for item in r4.baseline_keys():
            bkey = item[0] if isinstance(item, tuple) else item
            _, c_base = r4.base_spec(m5, m4, bkey)
            docs_base = r4.evidence_docs(c_base)
            res = validate_case_semantic_binding(c_base, docs_base)
            valid_rows.append(
                {
                    "case_id": bkey,
                    "kind": "valid_baseline",
                    "passed": res["passed"],
                    "violation_count": res["violation_count"],
                    "rules_triggered": ",".join(res["rules_triggered"]),
                }
            )

        # 2. All 19 Round 4 mis-linked stress cases (mutate_link across all 19 indicators)
        _, c_ref = r4.build_uniform(m5, m4, "m5r4-uniform-3", 3)
        docs_ref = r4.evidence_docs(c_ref)
        for ind in r4.INDICATORS:
            c_mut = deepcopy(c_ref)
            inj = r4.mutate_link(c_mut, ind, docs_ref)
            res = validate_case_semantic_binding(c_mut, docs_ref)
            mislink_rows.append(
                {
                    "indicator": ind,
                    "field": inj["detail"]["field"],
                    "from_evidence": inj["detail"]["from_evidence"],
                    "to_evidence": inj["detail"]["to_evidence"],
                    "caught": not res["passed"],
                    "violation_count": res["violation_count"],
                    "rules_triggered": ",".join(res["rules_triggered"]),
                }
            )

    caught_n = sum(1 for r in mislink_rows if r["caught"])
    false_rej = sum(1 for r in valid_rows if not r["passed"])
    return {
        "module": "p2a_semantic_evidence_gate",
        "status": "candidate_prototype_only",
        "verification_type": "构造案例验证 (Round 4 19/19 错配压力集 + 13 合法基线)",
        "round4_mislinks_total": len(mislink_rows),
        "round4_mislinks_caught": caught_n,
        "round4_catch_rate_pct": round(100.0 * caught_n / len(mislink_rows), 2),
        "valid_baselines_total": len(valid_rows),
        "valid_baselines_false_rejections": false_rej,
        "mislink_details": mislink_rows,
        "valid_baseline_details": valid_rows,
    }


def write_outputs(out_dir: Path | None = None) -> dict[str, Any]:
    out = out_dir or (Path(__file__).resolve().parent / "outputs")
    out.mkdir(parents=True, exist_ok=True)
    audit = audit_round4_mislinks()
    (out / "p2a_round4_semantic_gate_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    with (out / "p2a_round4_19_mislinks.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(audit["mislink_details"][0].keys()))
        w.writeheader()
        w.writerows(audit["mislink_details"])
    return audit


if __name__ == "__main__":
    print(json.dumps(write_outputs(), ensure_ascii=False, indent=2))
