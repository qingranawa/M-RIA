"""IRRM fixed-fixture replay, measurement sensitivity and synthetic review drill.

Candidate engineering only. This interface cannot enroll people, import cases,
produce an operational decision, or certify real blinding or research gates.
"""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Lock

from engineering import baseline_check

ROOT = Path(__file__).resolve().parent.parent
RP004 = ROOT / "research/IRRM/proposals/RP-004/v0.3/example"
RP005 = ROOT / "research/IRRM/proposals/RP-005/v0.4/pilot.py"
ARCHIVE_PIN = "1dc71e6116e1afd8d75da3b3174e3c9808072b6fb1c7b1c20cf5a53dc12fe625"
RUN_PIN = "094b2eae336dfa53588037306141727c10eb6a344bae5cace31496a4f80db616"
CUSTODIAN = "synthetic-custodian"
QUEUES = ("calibration", "validation")
ROLES = ("model", "reference")
ARMS = "ABCD"
OBSERVATIONS = ("SUPPORT", "OPPOSE", "INSUFFICIENT")
FIXTURES = {"explain": "rp004-example", "sensitivity": "p01-misclassified", "rehearse": "rp005-complete"}


def _banner(format_name):
    return {"format": format_name, "status": "SYNTHETIC_CANDIDATE_ONLY",
            "authorized_for_real_use": False, "data_classification": "synthetic",
            "real_reviewers": 0, "real_cases": 0, "gj1_passed": False, "m05e_started": False}


def _require_runtime():
    if sys.flags.optimize:
        raise RuntimeError("IRRM candidate tools require an unoptimized interpreter")


def _require_integrity():
    _require_runtime()
    result = baseline_check.check()
    if not result["passed"]:
        raise ValueError("frozen baseline integrity failure")
    return result["registry_sha256"]


def _encoded(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("ascii")


def interval_comparison(bounds, threshold):
    """Explain an inclusive comparison, without recomputing frozen I or G1."""
    if bounds is None:
        return "UNAVAILABLE"
    lo, hi = map(Fraction, bounds)
    t = Fraction(threshold)
    if lo > hi:
        raise ValueError("invalid interval")
    if lo >= t:
        return "AT_OR_ABOVE"
    if hi < t:
        return "BELOW"
    return "STRADDLES"


def _iri_row(arm, cut, bounds):
    outcome = {"status": arm["status"], "iri_bounds": bounds,
               "threshold": cut, "comparison": interval_comparison(bounds, cut)}
    for key in ("I", "V08", "V", "G1", "rule"):
        outcome[key] = arm.get(key)
    return outcome


def _replay():
    from engineering.engine_input import load_engine

    registry = _require_integrity()
    engine = load_engine()

    def read(name):
        return engine.parse((RP004 / name).read_text(encoding="utf-8"))

    archive, expected, trust = read("archive.json"), read("result.json"), read("trust_fixture.json")
    if (RP004 / "archive.sha256").read_text(encoding="ascii").strip() != ARCHIVE_PIN:
        raise ValueError("fixture archive pin changed")
    if engine.digest(expected) != RUN_PIN:
        raise ValueError("fixture run pin changed")
    replay = engine.restore_archive(archive, ARCHIVE_PIN, trust["roles"], trust["authorities"]).replay(RUN_PIN)
    if replay != expected or replay["operational_arm"] is not None:
        raise ValueError("candidate replay does not match the frozen run")
    arms = {}
    for name in ARMS:
        value = replay["results"][name]
        row = _iri_row(value, value.get("T"), value.get("bounds"))
        row["unknown_indicators"] = sorted(k for k, s in value.get("spread", {}).items()
                                           if s["unknown"] > 0)
        row["calibration"] = "UNCALIBRATED_DEMO" if name == "D" else "FROZEN_CANDIDATE"
        arms[name] = row
    gate_trace = {
        gate: [dict(id=f"{gate}{idx:02d}", state=state,
                    fact=entry["fact"], requires=entry["requires"])
               for idx, (state, entry) in enumerate(
                   zip(replay["gates"][gate], replay["gate_inputs"][gate], strict=True), 1)]
        for gate in ("H", "K")
    }
    return {
        **_banner("IRRM-FROZEN-EXPLANATION/1"),
        "gate_trace": gate_trace,
        "H": replay["H"], "K": replay["K"], "FS": replay["FS"],
        "V01_V07": replay["V01_V07"], "operational_arm": None, "arms": arms,
        "provenance": {
            "reference": "RP-004 v0.3", "rule_reference": "RP-001 Rev.3",
            "archive_sha256": ARCHIVE_PIN, "run_sha256": RUN_PIN,
            "engine_sha256": archive["engine_hash"], "input_sha256": replay["input_hash"],
            "plan_sha256": replay["plan_hash"], "config_sha256": replay["configs"],
            "baseline_registry_sha256": registry,
        },
    }


def _sensitivity():
    from engineering import m5_round3_measurement_error

    registry = _require_integrity()
    # The existing Round 3 tool performs the controlled mutation, unchanged
    # frozen evaluation, and archive restore. Do not duplicate its science.
    with tempfile.TemporaryDirectory(prefix="mria-irrm-perturbation-") as scratch:
        report = m5_round3_measurement_error.run(Path(scratch) / "exercise")
    if (report["mode"] != "SYNTHETIC_SINGLE_MEASUREMENT_ERROR_NO_REAL_CASES"
            or report["candidate_weights_and_threshold_changed"] is not False
            or report["threshold"] != "70"
            or any(report[k] for k in ("formal_decisions", "human_reviews", "real_enrollments"))):
        raise ValueError("unexpected measurement-error fixture")
    arms = {}
    for name in ARMS:
        pair = []
        for trial in ("baseline", "misclassified"):
            value = report[trial]["arms"][name]
            bounds = [value["lo"], value["hi"]] if value["status"] == "VALID" else None
            if bounds is not None and value["T"] != report["threshold"]:
                raise ValueError("candidate thresholds differ in paired exercise")
            pair.append(_iri_row(value, value.get("T"), bounds))
        before, after = pair
        comparable = before["iri_bounds"] is not None and after["iri_bounds"] is not None
        delta = [str(Fraction(y) - Fraction(x))
                 for x, y in zip(before["iri_bounds"], after["iri_bounds"])] if comparable else (None, None)
        arms[name] = {"before": before, "after": after,
                      "delta_lower": delta[0], "delta_upper": delta[1],
                      "decision_changed": before["G1"] != after["G1"] if comparable else None}
    annotation = report["changed_input"]
    return {
        **_banner("IRRM-SYNTHETIC-PERTURBATION/1"),
        "threshold": report["threshold"], "arms": arms,
        "annotation": {k: annotation[k] for k in ("fact_id", "source_value", "engine_annotation_value")},
        "p01_score_delta": report["p01_score_delta"], "D_calibration": "UNCALIBRATED_DEMO",
        "weights_changed": False, "threshold_changed": False,
        "provenance": {
            "reference": "RP-004 v0.3 / RP-005 v0.4 / M5 Round 3",
            "baseline_registry_sha256": registry,
            **{trial: {key: report[trial][key] for key in
                       ("run_sha256", "archive_sha256", "evidence_manifest_sha256")}
               for trial in ("baseline", "misclassified")},
        },
        "interpretation": "One constructed annotation error; not an estimate of real error frequency.",
    }


def _run_isolated(script, *arguments):
    # Some frozen code imports other versions by name. Isolate these imports
    # from other models registered in the caller's Python process.
    _require_runtime()
    result = subprocess.run([sys.executable, "-I", "-B", "-c", script, *arguments],
                            cwd=ROOT, check=True, capture_output=True, encoding="utf-8", timeout=90)
    return json.loads(result.stdout)


_WORKER = """
import json, sys
sys.path.insert(0, sys.argv[1])
from engineering import v003_irrm
job = {"explain": v003_irrm._replay, "sensitivity": v003_irrm._sensitivity}[sys.argv[2]]
print(json.dumps(job(), ensure_ascii=True, allow_nan=False))
"""
_ORDERS = """
import json, runpy, sys
assign = runpy.run_path(sys.argv[1])["assignments"]
print(json.dumps([assign(*row) for row in json.loads(sys.argv[2])]))
"""


def _people(queue, role):
    return tuple(f"synthetic-{queue}-{role}-{index}" for index in range(1, 4))


class ReviewDrill:
    """In-memory, fixed synthetic identities; an application exercise, not authentication."""

    def __init__(self):
        self._registry = _require_integrity()
        self._lock = Lock()
        self._sealed = False
        self._allocated = {}
        self._accepted = {}
        parameters = []
        for idx, queue in enumerate(QUEUES):
            cases = [f"synthetic-{queue}-case-01"]
            parameters.append([cases, _people(queue, "model"), 31 + idx])
        orders = _run_isolated(_ORDERS, str(RP005), json.dumps(parameters))
        for queue, (cases, _, _), queue_orders in zip(QUEUES, parameters, orders):
            for case in cases:
                for role in ROLES:
                    for person in _people(queue, role):
                        phases = tuple(queue_orders[case][person]) if role == "model" else ("REFERENCE",)
                        self._allocated[person, case] = (queue, role, phases)

    def _key(self, principal, case):
        if type(principal) is not str or type(case) is not str or (principal, case) not in self._allocated:
            raise PermissionError("not assigned in this synthetic exercise")
        return principal, case

    def _view(self, key):
        if self._sealed:
            return None
        _, _, phases = self._allocated[key]
        accepted = self._accepted.get(key, 0)
        if accepted >= len(phases):
            return None
        return {"case": key[1], "phase": phases[accepted],
                "evidence": "Constructed evidence card without scores or personal data.",
                "status": "SYNTHETIC_CANDIDATE_ONLY", "authorized_for_real_use": False}

    def view(self, principal, case):
        with self._lock:
            return self._view(self._key(principal, case))

    def tasks(self, principal):
        with self._lock:
            keys = [key for key in self._allocated if type(principal) is str and key[0] == principal]
            if not keys:
                raise PermissionError("not assigned in this synthetic exercise")
            return [view for key in keys if (view := self._view(key)) is not None]

    def submit(self, principal, case, phase, observation):
        with self._lock:
            key = self._key(principal, case)
            view = self._view(key)
            if view is None or type(phase) is not str or phase != view["phase"]:
                raise ValueError("out-of-order, duplicate or closed synthetic submission")
            if type(observation) is not str or observation not in OBSERVATIONS:
                raise ValueError("unsupported synthetic observation code")
            # The exercise needs only a receipt count. Deliberately retain no
            # vote, real reviewer identity or prior-phase observation payload.
            self._accepted[key] = self._accepted.get(key, 0) + 1

    def _summary(self):
        queues = {queue: {"expected": 0, "accepted": 0, "model_orders": Counter()}
                  for queue in QUEUES}
        for key, (queue, role, phases) in self._allocated.items():
            data = queues[queue]
            data["expected"] += len(phases)
            data["accepted"] += self._accepted.get(key, 0)
            if role == "model":
                data["model_orders"]["".join(phases)] += 1
        return {
            **_banner("IRRM-SYNTHETIC-EXPERIMENT-RECEIPT/1"),
            "expected": sum(row["expected"] for row in queues.values()),
            "accepted": sum(row["accepted"] for row in queues.values()),
            "queues": {q: dict(v, model_orders=dict(v["model_orders"])) for q, v in queues.items()},
            "sealed": self._sealed, "assignment_reference": "RP-005 v0.4",
            "baseline_registry_sha256": self._registry,
        }

    @staticmethod
    def _require_custodian(principal):
        if type(principal) is not str or principal != CUSTODIAN:
            raise PermissionError("custodian exercise role required")

    def summary(self, principal):
        self._require_custodian(principal)
        with self._lock:
            return self._summary()

    def seal(self, principal):
        self._require_custodian(principal)
        with self._lock:
            result = self._summary()
            if any(row["accepted"] != row["expected"] for row in result["queues"].values()):
                raise ValueError("both synthetic queues must be complete")
            self._sealed = True
            result["sealed"] = True
            return dict(result, receipt_sha256=sha256(_encoded(result)).hexdigest())


def _rehearse():
    drill = ReviewDrill()
    for queue in QUEUES:
        for role in ROLES:
            for person in _people(queue, role):
                while views := drill.tasks(person):
                    for task in views:
                        drill.submit(person, task["case"], task["phase"], "INSUFFICIENT")
    return drill.seal(CUSTODIAN)


def irrm_adapter(payload):
    """Local CORE adapter; operation and its fixed fixture are the only inputs."""
    _require_runtime()
    if (type(payload) is not dict or payload.keys() != {"operation", "fixture"}
            or type(payload["operation"]) is not str or type(payload["fixture"]) is not str
            or FIXTURES.get(payload["operation"]) != payload["fixture"]):
        raise ValueError("only a supported IRRM operation and its fixed synthetic fixture are accepted")
    operation = payload["operation"]
    if operation == "rehearse":
        return _rehearse()
    return _run_isolated(_WORKER, str(ROOT), operation)


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "Invalid synthetic IRRM arguments. See --help.\n")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in FIXTURES:
        commands.add_parser(operation, allow_abbrev=False)
    view = commands.add_parser("review-view", allow_abbrev=False,
                               help="Inspect only one fixed synthetic participant's open tasks.")
    view.add_argument("principal", choices=[p for q in QUEUES for r in ROLES for p in _people(q, r)])
    args = parser.parse_args(argv)
    try:
        if args.operation == "review-view":
            result = {**_banner("IRRM-SYNTHETIC-REVIEW-VIEW/1"),
                      "tasks": ReviewDrill().tasks(args.principal)}
        else:
            result = irrm_adapter({"operation": args.operation, "fixture": FIXTURES[args.operation]})
    except (ValueError, TypeError, KeyError, RuntimeError, OSError, subprocess.SubprocessError):
        parser.exit(2, "IRRM synthetic exercise did not complete.\n")
    print(json.dumps(result, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
