import itertools
import json
from pathlib import Path
import subprocess
import sys
import unittest
from fractions import Fraction

from engineering import irrm_order_design_audit as audit


ROOT = Path(__file__).resolve().parents[1]


def oracle_order_matrices(n, m):
    result = set()
    for cases in itertools.permutations(range(n)):
        for reviewers in itertools.permutations(range(m)):
            result.add(tuple(
                tuple("AB" if (cases[i] + reviewers[j]) % 2 == 0 else "BA" for j in range(m))
                for i in range(n)
            ))
    return result


class OrderDesignTest(unittest.TestCase):
    def test_closed_form_support_and_membership_match_permutation_oracle(self):
        for n, m in itertools.product(range(1, 5), repeat=2):
            with self.subTest(cases=n, reviewers=m):
                support = oracle_order_matrices(n, m)
                self.assertEqual(len(support), audit.ideal_support_size(n, m))
                for matrix in support:
                    self.assertTrue(audit.is_frozen_order_shape(matrix))
                if n * m <= 12:
                    for orders in itertools.product(("AB", "BA"), repeat=n * m):
                        matrix = tuple(orders[i * m:(i + 1) * m] for i in range(n))
                        self.assertEqual(audit.is_frozen_order_shape(matrix), matrix in support)

    def test_fixed_fraction_and_marginal_for_ideal_permutations(self):
        for n, m in itertools.product(range(1, 5), repeat=2):
            with self.subTest(cases=n, reviewers=m):
                support = oracle_order_matrices(n, m)
                p = audit.ideal_ab_marginal(n, m)
                self.assertEqual(p, Fraction(n * m + n % 2 * (m % 2), 2 * n * m))
                for matrix in support:
                    self.assertEqual(sum(row.count("AB") for row in matrix), p * n * m)
                for i, j in itertools.product(range(n), range(m)):
                    self.assertEqual(Fraction(sum(a[i][j] == "AB" for a in support), len(support)), p)

    def test_first_period_expectation_uses_marginals_not_independent_cells(self):
        # Odd dimensions deliberately make the two first-period probabilities unequal.
        n, m = 3, 3
        support = oracle_order_matrices(n, m)
        p = audit.ideal_ab_marginal(n, m)
        a = ((1, 3, 5), (7, 2, 9), (9, 3, 7))
        b = ((2, 3, 6), (5, 8, 4), (2, 9, 8))
        total_difference = sum(b[i][j] - a[i][j] for i in range(n) for j in range(m))
        estimator_sum = 0
        for order in support:
            estimate = sum(
                b[i][j] / (1 - p) if z == "BA" else -a[i][j] / p
                for i, row in enumerate(order) for j, z in enumerate(row)
            )
            estimator_sum += estimate
        self.assertEqual(estimator_sum / len(support), total_difference)

    def test_rectangle_and_parity_counts_both_matter(self):
        self.assertFalse(audit.is_frozen_order_shape((("AB", "AB"), ("AB", "BA"))))
        self.assertFalse(audit.is_frozen_order_shape((("AB", "BA"), ("AB", "BA"))))
        # Balanced row/column margins do not imply checkerboard support.
        self.assertFalse(audit.is_frozen_order_shape((
            ("AB", "AB", "BA", "BA"), ("AB", "BA", "AB", "BA"),
            ("BA", "AB", "BA", "AB"), ("BA", "BA", "AB", "AB"),
        )))
        # Flipping every sign preserves rectangles, but not the odd-by-odd AB total.
        odd_matrix = (("AB", "BA", "AB"), ("BA", "AB", "BA"), ("AB", "BA", "AB"))
        self.assertTrue(audit.is_frozen_order_shape(odd_matrix))
        self.assertFalse(audit.is_frozen_order_shape(tuple(
            tuple("BA" if z == "AB" else "AB" for z in row) for row in odd_matrix)))

    def test_frozen_assignment_function_generates_supported_matrices(self):
        raw = subprocess.check_output([sys.executable, "-B", "-c", """
import json, runpy

assign = runpy.run_path('research/IRRM/proposals/RP-005/v0.4/pilot.py')['assignments']
out = []
for n in (1, 2, 3, 10, 11):
    for m in (3, 4, 5, 6):
        cs = [f'C{i}' for i in range(n)]
        rs = [f'R{j}' for j in range(m)]
        for seed in (0, 1, 2, 7, 42, -17, 2**67):
            values = assign(list(reversed(cs)), list(reversed(rs)), seed)
            out.append([[values[c][r] for r in rs] for c in cs])
print(json.dumps(out))
"""], cwd=ROOT, text=True)
        matrices = json.loads(raw)
        self.assertEqual(len(matrices), 140)
        for matrix in matrices:
            self.assertTrue(audit.is_frozen_order_shape(matrix))

    def test_same_observations_with_opposite_direct_effects(self):
        report = audit.constructed_report()
        self.assertEqual(report["mode"], "CONSTRUCTED_DESIGN_DIAGNOSTIC_NOT_AUTHORIZED")
        no_carry, with_carry = report["carryover_counterexample"]
        self.assertEqual(no_carry["observations_ab_ba"], ((50, 56), (54, 52)))
        self.assertEqual(with_carry["observations_ab_ba"], no_carry["observations_ab_ba"])
        self.assertEqual((no_carry["direct_effect"], with_carry["direct_effect"]), (4, -4))
        self.assertEqual(audit.ideal_support_size(10, 3), 756)
        self.assertEqual(audit.ideal_support_size(11, 3), 1386)

    def test_invalid_inputs_are_rejected(self):
        for dims in ((0, 3), (-1, 4), (True, 3), (3, 2001), (2, None)):
            with self.subTest(dims=dims), self.assertRaises(ValueError):
                audit.ideal_support_size(*dims)
        for matrix in ((), "AB", ("AB", "BA"), ((),),
                       (("AB", "BA"), ("BA",)), (("A",),)):
            with self.subTest(matrix=matrix), self.assertRaises(ValueError):
                audit.is_frozen_order_shape(matrix)


if __name__ == "__main__":
    unittest.main()
