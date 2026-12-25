"""Constructed diagnostics for the frozen RP-005 order design, not a scoring tool."""
from dataclasses import dataclass
from fractions import Fraction
import json
from math import comb


def _dimensions(cases, reviewers):
    if any(type(n) is not int or not 1 <= n <= 2000 for n in (cases, reviewers)):
        raise ValueError("positive integer dimensions no larger than 2000")


def ideal_support_size(cases, reviewers):
    """Count parity matrices under all row/column permutations, not actual seed support."""
    _dimensions(cases, reviewers)
    choices = comb(cases, (cases + 1) // 2) * comb(reviewers, (reviewers + 1) // 2)
    return choices // 2 if cases % 2 == reviewers % 2 == 0 else choices


def ideal_ab_marginal(cases, reviewers):
    """Fixed AB fraction; also each cell's probability for independent uniform shuffles."""
    _dimensions(cases, reviewers)
    even_cases, even_reviewers = (cases + 1) // 2, (reviewers + 1) // 2
    ab = even_cases * even_reviewers + (cases - even_cases) * (reviewers - even_reviewers)
    return Fraction(ab, cases * reviewers)


def is_frozen_order_shape(matrix):
    """Check mathematical shape only, not seed adherence, actual order, or eligibility."""
    if (not isinstance(matrix, (tuple, list)) or not matrix
            or not isinstance(matrix[0], (tuple, list))):
        raise ValueError("rectangular matrix of AB or BA orders required")
    cases, reviewers = len(matrix), len(matrix[0])
    _dimensions(cases, reviewers)
    if any(not isinstance(row, (tuple, list)) or len(row) != reviewers
           or any(z not in ("AB", "BA") for z in row) for row in matrix):
        raise ValueError("rectangular matrix of AB or BA orders required")

    signs = tuple(tuple(1 if z == "AB" else -1 for z in row) for row in matrix)
    rows = tuple(row[0] for row in signs)
    cols = tuple(z * rows[0] for z in signs[0])
    if any(z != rows[i] * cols[j] for i, row in enumerate(signs) for j, z in enumerate(row)):
        return False
    counts = rows.count(1), cols.count(1)
    targets = (cases + 1) // 2, (reviewers + 1) // 2
    return counts == targets or (cases - counts[0], reviewers - counts[1]) == targets


@dataclass(frozen=True)
class AdditiveExample:
    ab_baseline: int
    ba_baseline: int
    directory_effect: int
    period_effect: int
    carry_after_a: int
    carry_after_b: int

    def observations(self):
        return (
            (self.ab_baseline, self.ab_baseline + self.directory_effect
             + self.period_effect + self.carry_after_a),
            (self.ba_baseline + self.directory_effect,
             self.ba_baseline + self.period_effect + self.carry_after_b),
        )


def constructed_report():
    no_carry = AdditiveExample(50, 50, 4, 2, 0, 0)
    with_carry = AdditiveExample(50, 58, -4, 2, 8, -8)
    return {
        "mode": "CONSTRUCTED_DESIGN_DIAGNOSTIC_NOT_AUTHORIZED",
        "allocation": [
            {"cases": n, "reviewers": m, "ideal_support": ideal_support_size(n, m),
             "ab_fraction": str(ideal_ab_marginal(n, m))}
            for n, m in ((2, 2), (3, 3), (10, 3), (11, 3))
        ],
        "carryover_counterexample": [
            {"direct_effect": world.directory_effect, "observations_ab_ba": world.observations()}
            for world in (no_carry, with_carry)
        ],
    }


if __name__ == "__main__":
    import argparse

    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(constructed_report(), indent=2))
