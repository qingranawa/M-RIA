"""P1a Candidate Reference Module: State-Preserving Cross-Model Interface Contract Phi.

Scientific Status:
    Candidate theoretical/methodological & computational research
    (理论证明 / 计算验证 / 模拟验证 / 构造案例验证).
    Does NOT modify frozen M1-M4 baselines, does NOT claim formal scientific acceptance,
    and does NOT merge IRRM, JIRRM, and RICM into a single model.

Exact Rational Arithmetic:
    All IRRM IRI5/IRI7 weights, bounds, and within-group NA renormalizations use
    fractions.Fraction so interval endpoints and G1 threshold comparisons are exact.
"""
from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

SEED = 20270102

RicmState = Literal["KNOWN", "BOUNDED", "UNKNOWN", "CONFLICT", "NA", "OUT_OF_SCOPE"]
VALID_RICM_STATES = frozenset({"KNOWN", "BOUNDED", "UNKNOWN", "CONFLICT", "NA", "OUT_OF_SCOPE"})

# Frozen M1-M4 indicator groups & group weights (read-only reference, never mutated)
IRI5_GROUPS: dict[str, tuple[Fraction, tuple[str, ...]]] = {
    "P": (Fraction(25, 80), ("P01",)),
    "S": (Fraction(15, 80), ("S01", "S02", "S03", "S04")),
    "N": (Fraction(20, 80), ("N01", "N02")),
    "C": (Fraction(10, 80), ("C01", "C02")),
    "R": (Fraction(10, 80), ("R01", "R02")),
}

IRI7_GROUPS: dict[str, tuple[Fraction, tuple[str, ...]]] = {
    "P": (Fraction(25, 100), ("P01",)),
    "S": (Fraction(15, 100), ("S01", "S02", "S03", "S04")),
    "N": (Fraction(20, 100), ("N01", "N02")),
    "C": (Fraction(10, 100), ("C01", "C02")),
    "R": (Fraction(10, 100), ("R01", "R02")),
    "E": (Fraction(15, 100), ("E01", "E02", "E03", "E04")),
    "F": (Fraction(5, 100), ("F01", "F02", "F03", "F04")),
}

IRI5_INDICATORS: tuple[str, ...] = tuple(
    ind for _, inds in IRI5_GROUPS.values() for ind in inds
)
IRI7_INDICATORS: tuple[str, ...] = tuple(
    ind for _, inds in IRI7_GROUPS.values() for ind in inds
)

DEFAULT_THRESHOLD = Fraction(70, 1)
SCORE_MIN = Fraction(0, 1)
SCORE_MAX = Fraction(4, 1)
SCALE_FACTOR = Fraction(100, 4)  # 0..4 -> 0..100


@dataclass(frozen=True)
class ContractRecord:
    """Single indicator record crossing the RICM -> IRRM/JIRRM boundary via Phi."""

    indicator: str
    ricm_state: RicmState
    point_value: Fraction | None = None
    bounds: tuple[Fraction, Fraction] | None = None
    fact_ids: tuple[str, ...] = ()
    conflict_sources: tuple[str, ...] = ()
    na_reason: str | None = None
    out_of_scope_reason: str | None = None
    non_duplication_waiver: str | None = None

    def validate(self) -> None:
        if self.ricm_state not in VALID_RICM_STATES:
            raise ValueError(f"Invalid ricm_state {self.ricm_state!r} for {self.indicator}")
        if self.ricm_state == "KNOWN":
            if self.point_value is None:
                raise ValueError(f"KNOWN record {self.indicator} requires point_value")
            if not (SCORE_MIN <= self.point_value <= SCORE_MAX):
                raise ValueError(f"KNOWN point_value {self.point_value} out of [0, 4]")
        elif self.ricm_state == "BOUNDED":
            if self.bounds is None:
                raise ValueError(f"BOUNDED record {self.indicator} requires bounds=(lo, hi)")
            lo, hi = self.bounds
            if not (SCORE_MIN <= lo <= hi <= SCORE_MAX):
                raise ValueError(f"BOUNDED bounds {self.bounds} invalid for [0, 4]")
        elif self.ricm_state == "CONFLICT":
            if self.bounds is not None:
                lo, hi = self.bounds
                if not (SCORE_MIN <= lo <= hi <= SCORE_MAX):
                    raise ValueError(f"CONFLICT bounds {self.bounds} invalid for [0, 4]")
        elif self.ricm_state == "NA":
            if not self.na_reason:
                raise ValueError(f"NA record {self.indicator} requires na_reason")
        elif self.ricm_state == "OUT_OF_SCOPE":
            if not self.out_of_scope_reason:
                raise ValueError(f"OUT_OF_SCOPE record {self.indicator} requires out_of_scope_reason")


@dataclass(frozen=True)
class GateInputs:
    """Upstream IRRM/JIRRM hard gate inputs prior to Phi conflict binding."""

    h: int = 1   # 1=pass, 0=fail, -1=unknown
    k01: int = 1
    k02: int = 1
    k03: int = 1
    fs: int = 1  # 1=pass, 0/-1=non-pass
    v: int = 0   # 1=veto/special escalation, 0=normal


@dataclass
class PhiEvaluationResult:
    """Full auditable output of the state-preserving interface contract Phi."""

    model: Literal["IRI5", "IRI7"]
    lo: Fraction | None
    hi: Fraction | None
    width: Fraction | None
    i_gate: int  # 1 (lo>=T), 0 (hi<T), -1 (straddles T or vacuous)
    k03_effective: int
    k_effective: int
    g1: str
    conflict_indicators: list[str]
    na_indicators: list[str]
    out_of_scope_indicators: list[str]
    vacuous_groups: list[str]
    group_denominators: dict[str, dict[str, Any]]
    shared_fact_violations: list[dict[str, Any]]
    effective_weights: dict[str, Fraction]
    provenance_blocked: bool
    notes: list[str] = field(default_factory=list)


def decide_g1(h: int, k: int, i: int, fs: int, v: int) -> str:
    """Frozen IRRM G1 adjudication logic (read-only reference)."""
    if h == 0 or k == 0:
        return "E"
    if h == -1:
        return "C"
    if i == 0:
        return "E"
    if k == -1 and v == 1:
        return "D"
    if k == -1:
        return "C"
    if i == -1:
        return "C"
    if fs != 1:
        return "B"
    return "A"


def combine_k_gates(k01: int, k02: int, k03: int) -> int:
    if 0 in (k01, k02, k03):
        return 0
    if -1 in (k01, k02, k03):
        return -1
    return 1


def detect_shared_fact_double_counting(
    records: dict[str, ContractRecord],
    groups: dict[str, tuple[Fraction, tuple[str, ...]]],
) -> list[dict[str, Any]]:
    """Detect shared fact_ids across distinct indicators without valid non-duplication waiver.

    Also flags cross-group severity duplication (e.g., S01-S04 and R02 sharing the
    same underlying severity fact_id), which silently inflates effective weight by +33.33%
    in IRI5 if unguarded.
    """
    ind_to_group = {
        ind: grp for grp, (_, inds) in groups.items() for ind in inds
    }
    fact_map: dict[str, list[str]] = {}
    for ind, rec in records.items():
        if rec.ricm_state in ("NA", "OUT_OF_SCOPE"):
            continue
        for fid in rec.fact_ids:
            fact_map.setdefault(fid, []).append(ind)

    violations: list[dict[str, Any]] = []
    for fid, inds in sorted(fact_map.items()):
        if len(inds) <= 1:
            continue
        grps = sorted({ind_to_group.get(i, "?") for i in inds})
        waivers = {i: records[i].non_duplication_waiver for i in inds}
        all_waived = all(w is not None and len(w.strip()) > 0 for w in waivers.values())
        # Cross-group S<->R duplication is never silently waived without weight adjustment
        is_sr_duplication = ("S" in grps and "R" in grps)
        if (not all_waived) or is_sr_duplication:
            violations.append(
                {
                    "fact_id": fid,
                    "indicators": sorted(inds),
                    "groups": grps,
                    "cross_group_sr_duplication": is_sr_duplication,
                    "waivers_present": all_waived,
                    "reason": (
                        "Cross-group S/R shared severity fact causes implicit weight inflation"
                        if is_sr_duplication
                        else "Shared fact_id across distinct indicators without non_duplication_waiver"
                    ),
                }
            )
    return violations


def evaluate_contract_phi(
    records_list: list[ContractRecord],
    model: Literal["IRI5", "IRI7"] = "IRI5",
    gates: GateInputs | None = None,
    threshold: Fraction = DEFAULT_THRESHOLD,
    block_on_double_counting: bool = True,
) -> PhiEvaluationResult:
    """Apply the state-preserving morphism Phi from RICM 6-state records to IRRM/JIRRM.

    Properties guaranteed by construction:
      1. BOUNDED([a, b]) is preserved as [a, b] (tighter than naive [0, 4]).
      2. Any CONFLICT record strictly forces k03_effective = -1 (100% interception; G1 != A).
      3. NA / OUT_OF_SCOPE are never mapped to fake zero; NA triggers within-group
         renormalization with explicit denominator metadata; vacuous groups fail closed (I=-1).
      4. Shared-fact double-counting across indicators is detected via fact_id provenance
         and blocks approval (k03_effective = -1) when block_on_double_counting=True.
    """
    gates = gates or GateInputs()
    groups = IRI5_GROUPS if model == "IRI5" else IRI7_GROUPS
    expected_inds = IRI5_INDICATORS if model == "IRI5" else IRI7_INDICATORS

    records: dict[str, ContractRecord] = {}
    for rec in records_list:
        rec.validate()
        if rec.indicator in records:
            raise ValueError(f"Duplicate indicator record: {rec.indicator}")
        records[rec.indicator] = rec

    missing = [ind for ind in expected_inds if ind not in records]
    if missing:
        raise ValueError(f"Missing required {model} indicators: {missing}")

    conflict_indicators: list[str] = []
    na_indicators: list[str] = []
    oos_indicators: list[str] = []
    vacuous_groups: list[str] = []
    group_denominators: dict[str, dict[str, Any]] = {}
    effective_weights: dict[str, Fraction] = {}
    notes: list[str] = []

    shared_violations = detect_shared_fact_double_counting(records, groups)
    provenance_blocked = bool(shared_violations) and block_on_double_counting

    # Compute exact within-group renormalized weights & indicator intervals
    total_lo = Fraction(0, 1)
    total_hi = Fraction(0, 1)

    for grp, (grp_weight, grp_inds) in groups.items():
        active_inds: list[str] = []
        grp_na: list[str] = []
        grp_oos: list[str] = []
        for ind in grp_inds:
            st = records[ind].ricm_state
            if st == "NA":
                na_indicators.append(ind)
                grp_na.append(ind)
            elif st == "OUT_OF_SCOPE":
                oos_indicators.append(ind)
                grp_oos.append(ind)
            else:
                active_inds.append(ind)
                if st == "CONFLICT":
                    conflict_indicators.append(ind)

        orig_denom = len(grp_inds)
        active_denom = len(active_inds)
        group_denominators[grp] = {
            "group_weight": str(grp_weight),
            "original_denominator": orig_denom,
            "active_denominator": active_denom,
            "na_indicators": grp_na,
            "out_of_scope_indicators": grp_oos,
            "renormalized": active_denom != orig_denom and active_denom > 0,
            "vacuous": active_denom == 0,
        }

        if active_denom == 0:
            vacuous_groups.append(grp)
            notes.append(f"Group {grp} has 0 active indicators (fail-closed: I=-1).")
            continue

        w_ind = grp_weight / Fraction(active_denom, 1)
        for ind in active_inds:
            effective_weights[ind] = w_ind
            rec = records[ind]
            if rec.ricm_state == "KNOWN":
                assert rec.point_value is not None
                a = b = rec.point_value
            elif rec.ricm_state == "BOUNDED":
                assert rec.bounds is not None
                a, b = rec.bounds
            elif rec.ricm_state == "UNKNOWN":
                a, b = SCORE_MIN, SCORE_MAX
            elif rec.ricm_state == "CONFLICT":
                if rec.bounds is not None:
                    a, b = rec.bounds
                else:
                    a, b = SCORE_MIN, SCORE_MAX
            else:
                raise AssertionError(f"Unreachable state {rec.ricm_state}")

            total_lo += w_ind * SCALE_FACTOR * a
            total_hi += w_ind * SCALE_FACTOR * b

    # Conflict and provenance hard-gate binding
    k03_eff = gates.k03
    if conflict_indicators:
        if k03_eff != 0:
            k03_eff = -1
        notes.append(
            f"CONFLICT on {conflict_indicators} strictly bound to K03=-1 (blocks silent approval)."
        )
    if provenance_blocked:
        if k03_eff != 0:
            k03_eff = -1
        notes.append(
            f"Shared-fact double-counting detected ({len(shared_violations)} violation(s)); K03=-1."
        )

    k_eff = combine_k_gates(gates.k01, gates.k02, k03_eff)

    if vacuous_groups:
        lo_out: Fraction | None = None
        hi_out: Fraction | None = None
        width_out: Fraction | None = None
        i_gate = -1
    else:
        lo_out = total_lo
        hi_out = total_hi
        width_out = total_hi - total_lo
        if total_lo >= threshold:
            i_gate = 1
        elif total_hi < threshold:
            i_gate = 0
        else:
            i_gate = -1

    g1 = decide_g1(gates.h, k_eff, i_gate, gates.fs, gates.v)

    return PhiEvaluationResult(
        model=model,
        lo=lo_out,
        hi=hi_out,
        width=width_out,
        i_gate=i_gate,
        k03_effective=k03_eff,
        k_effective=k_eff,
        g1=g1,
        conflict_indicators=conflict_indicators,
        na_indicators=na_indicators,
        out_of_scope_indicators=oos_indicators,
        vacuous_groups=vacuous_groups,
        group_denominators=group_denominators,
        shared_fact_violations=shared_violations,
        effective_weights=effective_weights,
        provenance_blocked=provenance_blocked,
        notes=notes,
    )


def evaluate_naive_baseline(
    records_list: list[ContractRecord],
    model: Literal["IRI5", "IRI7"] = "IRI5",
    gates: GateInputs | None = None,
    threshold: Fraction = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    """Naive baseline mapping (for counterexample & ablation comparison only):
      - BOUNDED -> U ([0, 4])
      - CONFLICT -> U ([0, 4]) WITHOUT binding K03=-1
      - NA / OUT_OF_SCOPE -> fake zero (0)
      - No shared-fact double-counting check.
    """
    gates = gates or GateInputs()
    groups = IRI5_GROUPS if model == "IRI5" else IRI7_GROUPS
    records = {r.indicator: r for r in records_list}

    total_lo = Fraction(0, 1)
    total_hi = Fraction(0, 1)
    for grp, (grp_weight, grp_inds) in groups.items():
        w_ind = grp_weight / Fraction(len(grp_inds), 1)
        for ind in grp_inds:
            rec = records[ind]
            if rec.ricm_state == "KNOWN":
                assert rec.point_value is not None
                a = b = rec.point_value
            elif rec.ricm_state in ("BOUNDED", "UNKNOWN", "CONFLICT"):
                a, b = SCORE_MIN, SCORE_MAX
            else:  # NA or OUT_OF_SCOPE -> fake zero
                a = b = Fraction(0, 1)
            total_lo += w_ind * SCALE_FACTOR * a
            total_hi += w_ind * SCALE_FACTOR * b

    if total_lo >= threshold:
        i_gate = 1
    elif total_hi < threshold:
        i_gate = 0
    else:
        i_gate = -1
    k_eff = combine_k_gates(gates.k01, gates.k02, gates.k03)
    g1 = decide_g1(gates.h, k_eff, i_gate, gates.fs, gates.v)
    return {
        "lo": total_lo,
        "hi": total_hi,
        "width": total_hi - total_lo,
        "i_gate": i_gate,
        "g1": g1,
    }


def build_counterexamples() -> dict[str, Any]:
    """Construct and evaluate the three exact rational counterexamples CE-XMOD-01..03."""
    def base_records() -> dict[str, ContractRecord]:
        recs = {
            ind: ContractRecord(ind, "KNOWN", point_value=Fraction(3), fact_ids=(f"F-{ind}",))
            for ind in IRI5_INDICATORS
        }
        recs["P01"] = ContractRecord("P01", "KNOWN", point_value=Fraction(4), fact_ids=("F-P01",))
        return recs

    # CE-XMOD-01: CONFLICT on S01 (source 1 says 1, source 2 says 4)
    r1 = base_records()
    r1["S01"] = ContractRecord(
        "S01",
        "CONFLICT",
        bounds=(Fraction(1), Fraction(4)),
        fact_ids=("F-S01",),
        conflict_sources=("SRC-A:score=1", "SRC-B:score=4"),
    )
    naive1 = evaluate_naive_baseline(list(r1.values()))
    phi1 = evaluate_contract_phi(list(r1.values()))

    # CE-XMOD-02: NA on N02 (single-group non-applicable indicator)
    r2 = base_records()
    r2["N02"] = ContractRecord("N02", "NA", na_reason="No external third-party delegation in scope")
    naive2 = evaluate_naive_baseline(list(r2.values()))
    phi2 = evaluate_contract_phi(list(r2.values()))

    # CE-XMOD-03: Shared severity fact across S03 and R02 (implicit +33.33% S-group inflation)
    r3 = base_records()
    r3["S03"] = ContractRecord("S03", "KNOWN", point_value=Fraction(3), fact_ids=("F-SHARED-SEV-01",))
    r3["R02"] = ContractRecord("R02", "KNOWN", point_value=Fraction(3), fact_ids=("F-SHARED-SEV-01",))
    naive3 = evaluate_naive_baseline(list(r3.values()))
    phi3 = evaluate_contract_phi(list(r3.values()))

    return {
        "CE-XMOD-01_conflict_interception": {
            "naive_lo": str(naive1["lo"]),
            "naive_hi": str(naive1["hi"]),
            "naive_g1": naive1["g1"],
            "phi_lo": str(phi1.lo),
            "phi_hi": str(phi1.hi),
            "phi_k03": phi1.k03_effective,
            "phi_g1": phi1.g1,
        },
        "CE-XMOD-02_na_renormalization": {
            "naive_lo": str(naive2["lo"]),
            "naive_hi": str(naive2["hi"]),
            "naive_g1": naive2["g1"],
            "phi_lo": str(phi2.lo),
            "phi_hi": str(phi2.hi),
            "phi_g1": phi2.g1,
            "phi_N_denominator": phi2.group_denominators["N"],
        },
        "CE-XMOD-03_shared_fact_double_counting": {
            "naive_g1": naive3["g1"],
            "phi_g1": phi3.g1,
            "phi_provenance_blocked": phi3.provenance_blocked,
            "violations": phi3.shared_fact_violations,
        },
    }


def run_monte_carlo_verification(n_trials: int = 10000, seed: int = SEED) -> dict[str, Any]:
    """Deterministic Monte Carlo verification comparing Naive vs Phi over mixed 6-state payloads."""
    rng = random.Random(seed)
    naive_widths: list[float] = []
    phi_widths: list[float] = []
    naive_undecided = 0
    phi_undecided = 0
    conflict_cases = 0
    naive_conflict_silent_approve = 0
    phi_conflict_intercepted = 0

    for _ in range(n_trials):
        recs: list[ContractRecord] = []
        has_conflict = False
        for ind in IRI5_INDICATORS:
            u = rng.random()
            if u < 0.50:
                val = Fraction(rng.randint(1, 4))
                recs.append(ContractRecord(ind, "KNOWN", point_value=val, fact_ids=(f"F-{ind}",)))
            elif u < 0.80:
                a = rng.randint(0, 3)
                b = min(4, a + rng.randint(1, 2))
                recs.append(ContractRecord(ind, "BOUNDED", bounds=(Fraction(a), Fraction(b)), fact_ids=(f"F-{ind}",)))
            elif u < 0.90:
                recs.append(ContractRecord(ind, "UNKNOWN", fact_ids=(f"F-{ind}",)))
            elif u < 0.95:
                has_conflict = True
                a = rng.randint(0, 2)
                b = rng.randint(a + 1, 4)
                recs.append(
                    ContractRecord(
                        ind,
                        "CONFLICT",
                        bounds=(Fraction(a), Fraction(b)),
                        fact_ids=(f"F-{ind}",),
                        conflict_sources=("S1", "S2"),
                    )
                )
            else:
                # Avoid making single-indicator P group vacuous so widths are comparable
                if ind == "P01":
                    recs.append(ContractRecord(ind, "KNOWN", point_value=Fraction(rng.randint(2, 4)), fact_ids=(f"F-{ind}",)))
                else:
                    recs.append(ContractRecord(ind, "NA", na_reason="Synthetic NA draw"))

        naive = evaluate_naive_baseline(recs)
        phi = evaluate_contract_phi(recs)
        naive_widths.append(float(naive["width"]))
        if phi.width is not None:
            phi_widths.append(float(phi.width))
        if naive["i_gate"] == -1:
            naive_undecided += 1
        if phi.i_gate == -1:
            phi_undecided += 1
        if has_conflict:
            conflict_cases += 1
            if naive["g1"] == "A":
                naive_conflict_silent_approve += 1
            if phi.g1 != "A" and phi.k03_effective == -1:
                phi_conflict_intercepted += 1

    mean_naive_w = sum(naive_widths) / len(naive_widths)
    mean_phi_w = sum(phi_widths) / len(phi_widths)
    width_reduction_pct = (1.0 - mean_phi_w / mean_naive_w) * 100.0

    return {
        "verification_type": "模拟验证 (Monte Carlo)",
        "seed": seed,
        "n_trials": n_trials,
        "mean_naive_width": round(mean_naive_w, 4),
        "mean_phi_width": round(mean_phi_w, 4),
        "width_reduction_pct": round(width_reduction_pct, 2),
        "naive_undecided_rate_pct": round(100.0 * naive_undecided / n_trials, 2),
        "phi_undecided_rate_pct": round(100.0 * phi_undecided / n_trials, 2),
        "conflict_cases": conflict_cases,
        "naive_conflict_silent_approvals": naive_conflict_silent_approve,
        "phi_conflict_intercepted": phi_conflict_intercepted,
        "phi_conflict_interception_rate_pct": (
            round(100.0 * phi_conflict_intercepted / conflict_cases, 2) if conflict_cases else 100.0
        ),
    }


def write_outputs(out_dir: Path | None = None) -> dict[str, Any]:
    out = out_dir or (Path(__file__).resolve().parent / "outputs")
    out.mkdir(parents=True, exist_ok=True)
    summary = {
        "module": "p1a_contract_phi",
        "status": "candidate_research_only",
        "counterexamples": build_counterexamples(),
        "monte_carlo": run_monte_carlo_verification(),
    }
    (out / "p1a_contract_phi_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    mc = summary["monte_carlo"]
    with (out / "p1a_contract_phi_comparison.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method", "mean_interval_width", "undecided_rate_pct", "conflict_cases", "conflict_silent_approvals"])
        w.writerow(["naive_mapping", mc["mean_naive_width"], mc["naive_undecided_rate_pct"], mc["conflict_cases"], mc["naive_conflict_silent_approvals"]])
        w.writerow(["contract_phi", mc["mean_phi_width"], mc["phi_undecided_rate_pct"], mc["conflict_cases"], mc["conflict_cases"] - mc["phi_conflict_intercepted"]])
    return summary


if __name__ == "__main__":
    print(json.dumps(write_outputs(), ensure_ascii=False, indent=2))
