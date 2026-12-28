#!/usr/bin/env python3
"""Candidate M5-E precision scenarios and independent synthetic archive audit.

Only reads the public, synthetic/diagnostic Round 2–4 artifacts. Does not
accept private study input, issue decisions, or change any frozen baseline.
"""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

ARMS = "ABCD"
INDICATORS = (
    "P01 S01 S02 S03 S04 N01 N02 C01 C02 R01 R02 E01 E02 E03 E04 F01 F02 F03 F04"
).split()
RESEARCH = Path("research/IRRM/stages/M5")
SYNTHETIC_R4 = "SYNTHETIC_M5_R4_NO_EMPIRICAL_CASES"


def step_probability(x, n, p):
    """Binomial P(X ≤ x), Decimal sum; n=0 is valid only for this CDF."""
    if type(x) is not int or type(n) is not int or not 0 <= x <= n:
        raise ValueError("0 <= x <= n and integral counts required")
    if not isinstance(p, Decimal) or not p.is_finite() or not 0 <= p <= 1:
        raise ValueError("finite decimal probability required")
    if x == n or p == 0:
        return Decimal(1)
    if p == 1:
        return Decimal(0)
    with localcontext() as ctx:
        ctx.prec = 48
        odds = p / (1 - p)
        term = (1 - p) ** n
        total = term
        for k in range(1, x + 1):
            term *= Decimal(n - k + 1) * odds / Decimal(k)
            total += term
        return min(total, Decimal(1))


def upper(x, n, alpha):
    """One-sided Clopper–Pearson upper limit; None for a zero denominator."""
    if type(x) is not int or type(n) is not int or not 0 <= x <= n:
        raise ValueError("0 <= x <= n and integral counts required")
    if not isinstance(alpha, Decimal) or not alpha.is_finite() or not 0 < alpha < 1:
        raise ValueError("0 < alpha < 1 required")
    if n == 0:
        return None
    if x == n:
        return Decimal(1)
    with localcontext() as ctx:
        ctx.prec = 48
        if x == 0:
            return 1 - (alpha.ln() / n).exp()
        lo, hi = Decimal(0), Decimal(1)
        for _ in range(120):
            mid = (lo + hi) / 2
            if step_probability(x, n, mid) > alpha:
                lo = mid
            else:
                hi = mid
        return hi


def minimum_n(errors, alpha, ceiling):
    """Minimal n such that the upper limit at errors events is < ceiling."""
    if (
        type(errors) is not int
        or errors < 0
        or not isinstance(alpha, Fraction)
        or not isinstance(ceiling, Fraction)
        or not 0 < alpha < 1
        or not 0 < ceiling < 1
    ):
        raise ValueError("nonnegative event count and fractional alpha/ceiling required")

    def passes(n):
        # Compare integer numerators directly, including strict equality.
        a, b = ceiling.numerator, ceiling.denominator
        num = sum(math.comb(n, k) * a**k * (b - a) ** (n - k)
                  for k in range(errors + 1))
        return num * alpha.denominator < b**n * alpha.numerator

    lo, hi = errors, errors + 1
    while not passes(hi):
        hi *= 2
    while hi - lo > 1:
        mid = (hi + lo) // 2
        if passes(mid):
            hi = mid
        else:
            lo = mid
    return hi


def partially_observed(n, errors, missing, alpha):
    """Sensitivity when every eligible unit's target class is already known.

    The inclusive estimand must be defined independently; do not pass
    reference-unknown cases or pending decisions here without adjudication.
    """
    if (
        any(type(k) is not int for k in (n, errors, missing))
        or min(n, errors, missing) < 0
        or errors + missing > n
    ):
        raise ValueError("incompatible inclusive denominator")
    return {
        "observed_n": n - missing,
        "observed_upper": upper(errors, n - missing, alpha),
        "best_rate": Fraction(errors, n) if n else None,
        "worst_rate": Fraction(errors + missing, n) if n else None,
        "worst_upper_if_iid": upper(errors + missing, n, alpha),
    }


def feasibility(q, alpha=Decimal("0.025"), target=Decimal("0.90")):
    """Illustrative class-wise probability of passing a 5% fixed-n gate.

    Note pass power is saw-toothed. The first eligible n found is not a claim
    that every larger n is powerful enough.
    """
    if not all(isinstance(k, Decimal) and k.is_finite() for k in (q, alpha, target)) or not (
        0 < q < Decimal("0.05") and 0 < alpha < 1 and 0 < target < 1
    ):
        raise ValueError("invalid feasibility assumptions")
    p0 = Decimal("0.05")
    limit = -1
    for n in range(1, 5001):
        while limit + 1 < n and step_probability(limit + 1, n, p0) < alpha:
            limit += 1
        if limit >= 0 and step_probability(limit, n, q) >= target:
            return {"true_rate_assumed": q, "n": n, "errors_allowed": limit,
                    "probability_passing": step_probability(limit, n, q)}
    return None


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(ok, message):
    # An audit stays active under python -O.
    if not ok:
        raise ValueError(message)


def r3_audit(root):
    r3 = root / RESEARCH / "M5-Round3"
    r21 = root / RESEARCH / "M5-Round2" / "Round2.1"
    source = load_json(r3 / "九案逐指标登记.json")
    definition = load_json(r3 / "19项可测量性与证据矩阵.json")
    diagnostic = load_json(r21 / "测量与准入诊断.json")
    check(source["mode"] == "PUBLIC_EXISTING_CANDIDATE_MATRIX_NO_SCORES"
          and definition["mode"] == "REVIEW_NO_SCORE"
          and diagnostic["mode"] == "PUBLIC_EVIDENCE_AND_ADMISSION_DIAGNOSTIC_ONLY",
          "not the approved public diagnostic format")
    rows = source["rows"]
    observed = {(x["id"], i): c for x in rows
                for i, c in x["indicator_availability"].items()}
    check(set(INDICATORS) == {x["id"] for x in definition["rows"]}, "indicator definition coverage")
    check(len(observed) == len(rows) * len(INDICATORS), "nonunique or missing cells")
    check(all(set(row["indicator_availability"]) == set(INDICATORS) for row in rows),
          "out-of-scope indicator codes")
    check(set(observed.values()) <= set("PAIN"), "unexpected availability code")
    admitted = sum(x["gates"]["four_arm_admitted"] for x in rows)
    check(admitted == 0, "a public diagnostic lead is unexpectedly marked admitted")
    check(all(diagnostic[k] == 0 for k in ("eligible_four_arm_cases", "formal_decisions",
                                          "formal_enrollments", "human_reviews")),
          "Round 2.1 status unexpectedly differs")
    return {
        "round21_diagnostic": diagnostic["retrospective"],
        "round3_public_leads": len(rows), "round3_four_arm_admitted": admitted,
        "cell_totals": dict(sorted(Counter(observed.values()).items())),
        "per_indicator": {
            k: {code: sum(i == k and c == code for (_, i), c in observed.items()) for code in "PAIN"}
            for k in INDICATORS
        },
    }


def fully_valid(state):
    return (state["status"] == "VALID" and state["G1"] in tuple("ABCDE")
            and state["lo"] is not None and state["hi"] is not None
            and Fraction(state["lo"]) == Fraction(state["hi"]))


def pair(before, after):
    if not fully_valid(before) or not fully_valid(after):
        return None
    a, b, t = (Fraction(v) for v in (before["lo"], after["lo"], before["T"]))
    check(t == Fraction(after["T"]) == 70, "synthetic candidate threshold not preserved")
    flags = {k + "_changed": before[k] != after[k] for k in ("I", "V08", "V", "G1")}
    return {"delta": b - a, "delta_rel": (b - a) / a if a else None,
            "distance": abs(a - t), "threshold_crossed": (a >= t) != (b >= t),
            "from": before["G1"], "to": after["G1"],
            "rule_from": before["rule"], "rule_to": after["rule"], **flags}


def round4_audit(root):
    folder = root / RESEARCH / "M5-Round4" / "实验归档"
    raw = load_json(folder / "results.json")
    report = load_json(folder / "analysis.json")
    check(raw["mode"] == report["mode"] == SYNTHETIC_R4, "not a Round 4 synthetic archive")
    check(raw["real_cases"] == raw["human_reviews"] == raw["formal_decisions"] == 0
          and raw["M5E_started"] is False
          and raw["candidate_weights_and_thresholds_changed"] is False,
          "formal work / candidate modification advertised")
    baselines = raw["baseline_runs"]
    slots = raw["single_factor_trials"]
    check(len(slots) == len({r["trial_id"] for r in slots}), "duplicate trial")
    slot_counts = Counter((r["kind"], r["status"]) for r in slots)
    valid = [r for r in slots if r["kind"] == "directional" and r["status"] == "VALID"]
    unknown = [r for r in slots if r["kind"] == "unknown" and r["status"] == "VALID"]
    check(len(valid) == raw["counts"]["directional_valid"]
          and len(unknown) == raw["counts"]["unknown_valid"], "raw totals mismatch")
    indicators = Counter(r["indicator"] for r in valid)
    threshold = {arm: Counter() for arm in ARMS}
    stats = defaultdict(Counter)
    saturated = []
    data = {}
    for r in valid:
        key = r["trial_id"]
        k = r["indicator"]
        b = baselines[r["baseline_key"]]
        delta_sqs = Fraction(r["after_sqs"]) - Fraction(r["before_sqs"])
        if delta_sqs == 0:
            # A valid input perturbation may saturate at the frozen ceiling.
            check(Fraction(r["before_sqs"]) == 4 and r["direction"] == "up",
                  f"{key} unexpectedly produced no SQS change")
            saturated.append(key)
        for arm in ARMS:
            d = pair(b["arms"][arm], r["after_arms"][arm])
            if d is None:
                continue
            data[key, arm] = (r, d)
            stats[arm]["n"] += 1
            stats[arm]["G1_crossed"] += d["G1_changed"]
            stats[arm]["I_crossed"] += d["I_changed"]
            stats[arm]["threshold_crossed"] += d["threshold_crossed"]
            arm_group = arm if arm in "AB" else "CD"
            if r["baseline_key"].startswith(f"thr-{arm_group}-"):
                threshold[arm]["paired"] += 1
                threshold[arm]["crossed"] += d["threshold_crossed"]
                threshold[arm]["g1_crossed"] += d["G1_changed"]
    # Every CSV row and all derived indicator denominators, not just P01/S01.
    with (folder / "指标单因素矩阵.csv").open(encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.DictReader(f))
    check(len(csv_rows) == len(data), "CSV paired row count differs")
    seen = set()
    for row in csv_rows:
        key = row["trial_id"], row["arm"]
        check(key in data and key not in seen, f"CSV missing or duplicate key {key}")
        seen.add(key)
        r, p = data[key]
        for col in ("baseline_key", "indicator", "direction"):
            check(row[col] == r[col], f"CSV {col} {key}")
        for col, expected in (("SQS_before", Fraction(r["before_sqs"])),
                              ("SQS_after", Fraction(r["after_sqs"])),
                              ("SQS_delta", Fraction(r["after_sqs"]) - Fraction(r["before_sqs"])),
                              ("IRI_lower_delta", p["delta"]), ("IRI_upper_delta", p["delta"]),
                              ("threshold_distance", p["distance"]),
                              ("IRI_lower_relative_delta", p["delta_rel"]),
                              ("IRI_upper_relative_delta", p["delta_rel"])):
            observed = Fraction(row[col]) if row[col] else None
            check(observed == expected, f"CSV {col} {key}")
        for k in "I", "V08", "V":
            col = k + "_changed"
            check(row[col] == str(p[col]), f"CSV {col} {key}")
        check(row["threshold_crossed"] == str(p["threshold_crossed"])
              and (row["G1_before"], row["G1_after"]) == (p["from"], p["to"])
              and (row["rule_before"], row["rule_after"]) == (p["rule_from"], p["rule_to"]),
              f"CSV decision/switch mismatch {key}")
    for name in INDICATORS:
        r = report["indicator_sensitivity"][name]
        check(r["valid_directional_n"] == indicators[name], f"indicator denominator {name}")
        for arm in ARMS:
            vals = [p for (t, a), (r, p) in data.items() if a == arm and r["indicator"] == name]
            v = r["by_arm"][arm]
            check(v["valid_pairs"] == len(vals) and Fraction(v["max_abs_delta"]) ==
                  max((abs(x["delta"]) for x in vals), default=Fraction(0))
                  and v["G1_flips"] == sum(x["G1_changed"] for x in vals)
                  and v["I_flips"] == sum(x["I_changed"] for x in vals), f"indicator/arm {name}/{arm}")
    for arm in ARMS:
        d, t = report["arm_metrics"][arm], report["threshold_stability"][arm]
        check((stats[arm]["n"], stats[arm]["G1_crossed"], stats[arm]["I_crossed"],
               stats[arm]["threshold_crossed"]) ==
              (d["n_valid_pairs"], d["G1_flip_n"], d["I_flip_n"], d["threshold_crossed_n"]),
              f"arm summary {arm}")
        check((threshold[arm]["paired"], threshold[arm]["crossed"], threshold[arm]["g1_crossed"]) ==
              (t["complete_numeric_pairs"], t["threshold_crossed"], t["G1_flips"]),
              f"threshold summary {arm}")

    joint = {arm: Counter() for arm in ARMS}
    joint_contrasts = {(j["experiment"], j["baseline_key"]): j for j in report["joint_contrasts"]}
    bins = Counter()
    for j in raw["joint_experiments"]:
        e = j["experiment"]
        archived = joint_contrasts[e, j["baseline_key"]]
        if "orders" in j:
            runs = j["runs"]
            check(len(runs) == 2 and runs[0]["sqs"] == runs[1]["sqs"]
                  and runs[0]["arms"] == runs[1]["arms"], f"order mismatch {e}")
            bins["order_only"] += 1
            continue
        bins["matched"] += 1
        b, a, bb, ab = (j[k] for k in ("baseline", "A", "B", "AB"))
        check(b["arms"] == baselines[j["baseline_key"]]["arms"], f"unmatched shared baseline {e}")
        unknown_case = e == "measurement error plus Unknown"
        if unknown_case:
            bins["matched_with_unknown"] += 1
            check(any(ab["sqs"][i] is None or str(ab["sqs"][i]) == "U" for i in INDICATORS),
                  f"Unknown control lacks SQS Unknown {e}")
        for arm in ARMS:
            p = pair(b["arms"][arm], ab["arms"][arm])
            qa = archived["g1_pairing"][arm]
            included = not unknown_case and p is not None
            check(qa["comparable_n"] == int(included), f"joint denominator {e}/{arm}")
            if included:
                joint[arm]["paired"] += 1
                joint[arm]["flips"] += p["G1_changed"]
                check(qa["flip_n"] == int(p["G1_changed"]), f"joint flip {e}/{arm}")
            for end in ("lo", "hi"):
                observed = archived["interaction"]["iri_endpoints"][arm][end]
                values = [run["arms"][arm][end] for run in (b, a, bb, ab)]
                if all(v is not None for v in values):
                    b0, a0, b1, ab0 = (Fraction(i) for i in values)
                    check(Fraction(observed) == ab0 - a0 - b1 + b0,
                          f"interaction {e}/{arm}/{end}")
                else:
                    check(observed is None, f"interaction incorrectly numeric {e}/{arm}/{end}")
    return {"mode": SYNTHETIC_R4, "baseline_cases": len(baselines), "variant_slot_counts": {
                f"{k}/{s}": n for (k, s), n in sorted(slot_counts.items())},
            "paired_csv_rows": len(csv_rows), "directional_n_by_indicator": dict(indicators),
            "saturated_input_perturbations": saturated,
            "directional_metrics": {k: dict(v) for k, v in stats.items()},
            "target_threshold_metrics": {k: dict(v) for k, v in threshold.items()},
            "joint_group_counts": dict(bins), "joint_pairs_by_arm": {k: dict(v) for k, v in joint.items()},
            "mislink_archive_summary": {k: v for k, v in raw["counts"].items()
                                        if k.startswith("evidence_link_")}}


def joint_class_yield(n, minimum_a, minimum_e, q_a, q_e):
    """Exact P(A/B >= minimum_a and E >= minimum_e), under iid multinomial assumptions.

    One independent enrolled unit can contribute to at most one resolved class.
    Unknown/conflicting references, exclusions and all other outcomes are the
    residual category; this is not model error power or a real enrollment target.
    """
    if not all(type(value) is int for value in (n, minimum_a, minimum_e)) or not (
        0 <= n <= 2000 and 0 <= minimum_a and 0 <= minimum_e
    ):
        raise ValueError("bounded nonnegative integral counts required")
    if not all(isinstance(p, Fraction) for p in (q_a, q_e)) or not (
        0 <= q_a and 0 <= q_e and q_a + q_e <= 1
    ):
        raise ValueError("mutually exclusive exact class probabilities required")
    if minimum_a + minimum_e > n:
        return Fraction(0)

    denominator = math.lcm(q_a.denominator, q_e.denominator)
    w_a, w_e = int(denominator * q_a), int(denominator * q_e)
    w_other = denominator - w_a - w_e

    # tails[m] counts weighted sequences of m non-A draws meeting the E quota.
    # Append either non-A result to a qualifying prefix, or append E to a prefix
    # with exactly minimum_e - 1 E outcomes. All calculations are integers.
    w_non_a = w_e + w_other
    if minimum_e == 0:
        tails = [w_non_a ** m for m in range(n + 1)]
    else:
        tails = [0] * (n + 1)
        for m in range(minimum_e, n + 1):
            tails[m] = (
                w_non_a * tails[m - 1]
                + math.comb(m - 1, minimum_e - 1) * (w_e ** minimum_e) * (w_other ** (m - minimum_e))
            )
    weight = sum(math.comb(n, a) * w_a ** a * tails[n - a]
                 for a in range(minimum_a, n - minimum_e + 1))
    return Fraction(weight, denominator ** n)


def joint_yield_scenarios():
    # 72 per class only illustrates the existing Bonferroni/zero-error scenario.
    rows = []
    for enrolled in (144, 200, 300, 360):
        for q_e in (Fraction(1, 4), Fraction(3, 20)):
            q_a = Fraction(9, 20)
            probability = joint_class_yield(enrolled, 72, 72, q_a, q_e)
            with localcontext() as ctx:
                ctx.prec = 18
                rounded = format(Decimal(probability.numerator) / Decimal(probability.denominator), ".6g")
            rows.append({
                "enrolled": enrolled, "q_approve": str(q_a), "q_reject": str(q_e),
                "joint_probability": str(probability), "joint_probability_rounded": rounded,
            })
    return {
        "mode": "ILLUSTRATED_ASSUMPTIONS_NOT_AUTHORIZED",
        "approve_class_minimum": 72, "reject_class_minimum": 72,
        "enrollment_target_approved": False, "scenarios": rows,
    }


def _ordered_cluster_sizes(sizes):
    if (not isinstance(sizes, (tuple, list)) or not 1 <= len(sizes) <= 2000
            or any(type(n) is not int or n <= 0 for n in sizes) or sum(sizes) > 100_000):
        raise ValueError("positive integral cluster sizes, at most 2000 clusters and 100000 cases")
    return sorted(sizes, reverse=True)


def _max_cluster_zero(sizes, total, risk):
    # Independent clusters; in cluster i the error count is at most m_i times
    # its nonzero indicator. Equality is attainable with all-or-none errors.
    # The concave log-product is maximized at q_i = max(0, 1 - level / m_i),
    # where q_i=P(any error), and sum(m_i * q_i) = total * risk.
    target = total * risk
    mass, weight = 0, 1
    for i, size in enumerate(sizes, 1):
        mass += size
        weight *= size
        level = (mass - target) / i
        if i == len(sizes) or level >= sizes[i]:
            return level ** i / weight


def max_zero_error_probability(cluster_sizes, risk):
    """Maximum P(no error) for expected case-weighted error rate at least risk.

    Fixed complete class counts; clusters independent, but risks and dependence
    within clusters unrestricted. This is a planning model, not a study verdict.
    """
    sizes = _ordered_cluster_sizes(cluster_sizes)
    if not isinstance(risk, Fraction) or not 0 <= risk <= 1:
        raise ValueError("risk must be an exact fraction between zero and one")
    return _max_cluster_zero(sizes, sum(sizes), risk)


def cluster_zero_error_upper(cluster_sizes, alpha):
    """Invert the zero-error test and round the upper limit up to 1e-6."""
    sizes = _ordered_cluster_sizes(cluster_sizes)
    if not isinstance(alpha, Fraction) or not 0 < alpha < 1:
        raise ValueError("alpha must be an exact fraction strictly between zero and one")
    total, scale = sum(sizes), 10**6
    lo, hi = 0, scale
    while hi - lo > 1:
        mid = (hi + lo) // 2
        if _max_cluster_zero(sizes, total, Fraction(mid, scale)) <= alpha:
            hi = mid
        else:
            lo = mid
    return Fraction(hi, scale)


def cluster_zero_error_scenarios():
    alpha = Fraction(1, 40)  # same illustrative Bonferroni allocation as above
    rows = []
    for name, sizes in (
        ("singletons", (1,) * 72),
        ("equal_groups", (4,) * 18),
        ("unequal_groups", (8,) * 5 + (2,) * 16),
    ):
        upper = cluster_zero_error_upper(sizes, alpha)
        rows.append({
            "scenario": name, "case_count": sum(sizes), "cluster_count": len(sizes),
            "size_frequencies": dict(sorted(Counter(sizes).items())),
            "precision_upper": str(upper),
        })
    return {"mode": "ILLUSTRATED_ASSUMPTIONS_NOT_AUTHORIZED", "alpha_per_class": str(alpha),
            "estimand": "fixed_denominator_expected_case_weighted_error_rate", "scenarios": rows}


def planning_scenarios():
    alpha, a2, ceiling = Decimal("0.05"), Decimal("0.025"), Fraction(1, 20)
    return {"mode": "ILLUSTRATED_ASSUMPTIONS_NOT_AUTHORIZED",
            "zero_errors_upper": [{"n": n, "one_claim": upper(0, n, alpha),
                                   "two_bonferroni_claims": upper(0, n, a2)}
                                  for n in (10, 20, 24, 58, 59, 71, 72)],
            "required_n": [{"events": x,
                            "one_claim": minimum_n(x, Fraction(1, 20), ceiling),
                            "two_bonferroni_claims": minimum_n(x, Fraction(1, 40), ceiling)}
                           for x in range(5)],
            "classwise_pass_power_fixture":
                [feasibility(Decimal(q)) for q in ("0.01", "0.02", "0.03")],
            "joint_class_yield_fixture": joint_yield_scenarios(),
            "cluster_zero_error_fixture": cluster_zero_error_scenarios(),
            "known_class_partial_example_72_observed_8_missing":
                partially_observed(80, 0, 8, a2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--planning-only", action="store_true")
    args = parser.parse_args()
    result = {"planning": planning_scenarios()}
    if not args.planning_only:
        result["round2_3"] = r3_audit(args.repo)
        result["round4"] = round4_audit(args.repo)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
