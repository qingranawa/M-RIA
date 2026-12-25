"""R-IRRM-001 v0.1 A1: exact finite exchangeable Bernoulli tail bounds.

This is a mathematical calculation, not a fitted IRRM model or acceptance rule.
Calling bounds does not read files. The CLI reads only the locked development
plan and its four explicitly registered provenance files. No held-out values
are inputs to implementation or development tests.
"""
from fractions import Fraction
from pathlib import Path
import hashlib
import json
import sys

PLAN_SHA256 = "16ca7ddb3afeb8dd3a75a12e4adcb2da65e8fbdcf0299b9d265eabf25dc59975"
SOURCE_SHA256 = {
    "canonical.md": "ee6c1e0d3cacc28670321f58d686eb4447721ea7c523e16435f031a7f244e8f8",
    "evidence-track.md": "9b4681097e91b5e24e0ec2b22e036751d82bb9bab276ab5de871152421078d6a",
    "approval.md": "2bdd45defeaceb59287e055e9674d44572d24c686b2a375d0d78903507e25e13",
    "freeze-registry.json": "660aa3ec0d5369187a657cfaa1ea8d95a966ab3c22e9b5c317a4c68c921d9e50",
}


def _parameters(n, k, p):
    # Do not silently treat bool as an integer or a binary float as an exact
    # intended rational. Accept exact integers, Fraction and rational strings.
    if type(n) is not int or type(k) is not int:
        raise TypeError("n and k must be integers (not bool)")
    if n < 1 or not 1 <= k <= n:
        raise ValueError("require n >= 1 and 1 <= k <= n")
    if type(p) not in (int, str, Fraction):
        raise TypeError("p must be Fraction, int or an exact rational string")
    try:
        p = Fraction(p)
    except (ValueError, ZeroDivisionError) as err:
        raise ValueError("p must be a finite rational") from err
    if not 0 <= p <= 1:
        raise ValueError("require 0 <= p <= 1")
    return n, k, p


def bounds(n, k, p):
    """Return the sharp (lower, upper) Fraction pair for Pr(S >= k)."""
    n, k, p = _parameters(n, k, p)
    mu = n * p
    lower = max(Fraction(0), (mu - (k - 1)) / (n - k + 1))
    upper = min(Fraction(1), mu / k)
    return lower, upper


def _law(mu, a, b):
    """Mass function on two ordered integers a <= mu <= b."""
    if not a <= mu <= b:
        raise ValueError("mean outside witness support")
    if a == b:
        return {a: Fraction(1)}
    mass_b = (mu - a) / (b - a)
    entries = ((a, 1 - mass_b), (b, mass_b))
    return {j: mass for j, mass in entries if mass != 0}


def witnesses(n, k, p):
    """Return attainable lower/upper laws of S, not observed seat data."""
    n, k, p = _parameters(n, k, p)
    mu = n * p
    low_law = _law(mu, 0, k - 1) if mu <= k - 1 else _law(mu, k - 1, n)
    high_law = _law(mu, 0, k) if mu <= k else _law(mu, k, n)
    return low_law, high_law


def _require(condition, message):
    # Explicit rejection: never use assert, which disappears under -OO.
    if not condition:
        raise RuntimeError(message)


def _mass_json(law):
    return {str(x): str(prob) for x, prob in sorted(law.items())}


def _check_witness(law, n, k, p, q, name):
    _require(all(type(x) is int and 0 <= x <= n for x in law),
             name + ": support")
    _require(all(type(prob) is Fraction and prob >= 0 for prob in law.values()),
             name + ": probability domain")
    _require(sum(law.values()) == 1, name + ": normalization")
    _require(sum(x * prob for x, prob in law.items()) == n * p, name + ": mean")
    _require(sum(prob for x, prob in law.items() if x >= k) == q,
             name + ": tail")


def _load_plan(path):
    raw = path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == PLAN_SHA256, "plan hash mismatch")
    plan = json.loads(raw)
    _require(set(plan["source_hashes"]) == set(SOURCE_SHA256), "source set drift")
    for name, sha in SOURCE_SHA256.items():
        data = (path.parent / name).read_bytes()
        _require(hashlib.sha256(data).hexdigest() == sha, "source drift: " + name)
        _require(plan["source_hashes"][name]["sha256"] == sha,
                 "plan source mismatch: " + name)
    return plan


def _development(path):
    plan = _load_plan(path)
    rows = plan["development"]
    _require(len(rows) == 5, "development denominator drift")
    print("plan_sha256=" + PLAN_SHA256)
    print("development_sha256=" + hashlib.sha256(json.dumps(
        rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")).hexdigest())
    print("python=" + sys.version.replace("\n", " "))
    print("optimize=" + str(sys.flags.optimize))
    print("development_denominator=" + str(len(rows)))
    for i, row in enumerate(rows, 1):
        n, k, p = row["n"], row["k"], Fraction(row["p"])
        expected = tuple(Fraction(v) for v in row["reference"])
        observed = bounds(n, k, p)
        _require(all(type(x) is Fraction for x in observed), "non-Fraction bound")
        _require(observed == expected, "development reference discrepancy: " + str(i))
        low_law, high_law = witnesses(n, k, p)
        _check_witness(low_law, n, k, p, observed[0], "lower")
        _check_witness(high_law, n, k, p, observed[1], "upper")
        print(json.dumps({
            "development_row": i, "n": n, "k": k, "p": str(p),
            "reference": [str(v) for v in expected],
            "bounds": [str(v) for v in observed],
            "lower_witness": _mass_json(low_law),
            "upper_witness": _mass_json(high_law),
            "status": "PASS"
        }, sort_keys=True, separators=(",", ":")))

    # API domain/type checks are invalid-input transformations of a public
    # development row, not extra valid scientific cases or a changed denominator.
    row = rows[1]
    n, k, p = row["n"], row["k"], Fraction(row["p"])
    invalid = (
        ("n_zero", (0, k, p), ValueError),
        ("n_bool", (True, k, p), TypeError),
        ("n_float", (float(n), k, p), TypeError),
        ("n_string", (str(n), k, p), TypeError),
        ("k_zero", (n, 0, p), ValueError),
        ("k_over_n", (n, n + 1, p), ValueError),
        ("k_bool", (n, True, p), TypeError),
        ("k_float", (n, float(k), p), TypeError),
        ("p_negative", (n, k, -p), ValueError),
        ("p_above_one", (n, k, 1 + p), ValueError),
        ("p_bool", (n, k, True), TypeError),
        ("p_float", (n, k, float(p)), TypeError),
        ("p_none", (n, k, None), TypeError),
        ("p_nonfinite", (n, k, "nan"), ValueError),
        ("p_zero_denominator", (n, k, "1/0"), ValueError),
        ("p_malformed", (n, k, "not-a-rational"), ValueError),
    )
    for name, params, expected in invalid:
        try:
            bounds(*params)
        except expected:
            print(json.dumps({"invalid_api_probe": name, "args": [repr(x) for x in params],
                              "expected_exception": expected.__name__, "status": "REJECTED"},
                             sort_keys=True, separators=(",", ":")))
        else:
            raise RuntimeError("invalid input was accepted: " + name)
    print("development_result=5/5; witnesses=10/10; invalid_api_rejected=16/16")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -B a1_bounds.py plan.json")
    _development(Path(sys.argv[1]))
