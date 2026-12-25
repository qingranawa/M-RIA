"""Fixed, fictitious GJ candidate controls. No external data or IRRM scoring."""
import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from uuid import uuid4

MODE = "CONSTRUCTED_AI_BLIND_CONTROL_ONLY"
CAL, VAL = "calibration", "heldout"
MODEL, REF = "model", "reference"


def encoded(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(payload):
    return sha256(encoded(payload)).hexdigest()


@dataclass(frozen=True)
class Job:
    job_id: str
    case_id: str
    cluster: str
    split: str
    role: str
    actor: str
    family: str
    context: str
    period: int
    directory: str


# Literal invented quantities; toy target is whether left exceeds right.
ROSTER = (
    ("s001", "cal-1", CAL, 3, 2, "T"),
    ("s002", "cal-2", CAL, 2, 3, "F"),
    ("s003", "hold-1", VAL, 4, 2, "F"),
    ("s004", "hold-2", VAL, 2, 3, "T"),
    ("s005", "hold-3", VAL, 5, 3, "T"),
    ("s006", "hold-4", VAL, 4, 4, "F"),
)
CASES = {row[0]: {"left": row[3], "right": row[4], "irrelevant_display_tag": row[5]}
         for row in ROSTER}


def jobs_for_fixture():
    jobs = []
    for i, (case, cluster, split, *_facts) in enumerate(ROSTER):
        for j in range(3):
            # This is synthetic execution-order coverage, not RP-005 assignment.
            dirs = "AB" if (i + j) % 2 == 0 else "BA"
            for period, directory in enumerate(dirs, 1):
                job_id = f"slot-{len(jobs) + 1:03d}"
                jobs.append(Job(job_id, case, cluster, split, MODEL, f"m{j}",
                                "shared-model-family", "fresh-" + job_id, period, directory))
        for j in range(3):
            job_id = f"slot-{len(jobs) + 1:03d}"
            jobs.append(Job(job_id, case, cluster, split, REF, f"r{j}",
                            "fixture-reference-stub", "fresh-" + job_id, 1, "principle"))
    return tuple(jobs)


def view(job, all_facts):
    """Project an allowlisted view. A receipt proves this function's output only."""
    row = all_facts[job.case_id]
    payload = {"left": row["left"], "right": row["right"],
               "rule": "STRICTLY_GREATER"}
    if job.role == MODEL:
        payload.update({"form": job.directory, "display_tag": row["irrelevant_display_tag"]})
    elif job.role != REF:
        raise ValueError("unregistered role")
    return payload


class Trial:
    """In-memory reference model of gate order, not a production ACL/attestation."""
    def __init__(self, jobs, *, run_id=None):
        self.jobs = tuple(jobs)
        if not self.jobs or set(j.split for j in self.jobs) != {CAL, VAL}:
            raise ValueError("explicit separate splits required")
        if len({j.job_id for j in self.jobs}) != len(self.jobs):
            raise ValueError("duplicate job")
        if len({j.context for j in self.jobs}) != len(self.jobs):
            raise ValueError("non-fresh context")
        if any(j.role not in (MODEL, REF) for j in self.jobs):
            raise ValueError("unregistered role")
        for field in ("case_id", "cluster"):
            if ({getattr(j, field) for j in self.jobs if j.split == CAL}
                    & {getattr(j, field) for j in self.jobs if j.split == VAL}):
                raise ValueError(f"split overlap: {field}")
        for field in ("actor", "family"):
            if ({getattr(j, field) for j in self.jobs if j.role == MODEL}
                    & {getattr(j, field) for j in self.jobs if j.role == REF}):
                raise ValueError(f"role overlap: {field}")
        # Match the full predeclared ledger, not the caller's supplied denominator.
        if self.jobs != jobs_for_fixture():
            raise ValueError("different or incomplete fixture plan")
        self.run_id = uuid4().hex if run_id is None else run_id
        if type(self.run_id) is not str or not self.run_id:
            raise ValueError("invalid batch identifier")
        self.plan_sha = digest([asdict(j) for j in self.jobs])
        self._payloads = {j.job_id: encoded(view(j, CASES)) for j in self.jobs}
        self._issued = set()
        self._completed = {}
        self._cal_lock = None
        self._heldout_released = False

    def _find(self, job_id):
        job = next((j for j in self.jobs if j.job_id == job_id), None)
        if job is None:
            raise ValueError("out of plan")
        return job

    def issue(self, job_id, actor, context):
        job = self._find(job_id)
        if (job.actor, job.context) != (actor, context):
            raise ValueError("wrong participant or context")
        if job.split == VAL and self._cal_lock is None:
            raise ValueError("heldout before calibration lock")
        if job_id in self._issued:
            raise ValueError("unplanned rerun")
        if job.period == 2 and not any(
            old.case_id == job.case_id and old.actor == job.actor and old.role == job.role
            and old.period == 1 and old.job_id in self._completed for old in self.jobs
        ):
            raise ValueError("second period before first receipt")
        self._issued.add(job_id)
        return self._payloads[job_id]

    def binding(self, job_id):
        # Trusted adapter metadata. Not part of the blinded worker payload.
        job = self._find(job_id)
        return {"run_id": self.run_id, "plan_sha256": self.plan_sha,
                "slot_id": job.job_id, "context": job.context}

    def deposit(self, job_id, actor, context, receipt):
        job = self._find(job_id)
        if job_id not in self._issued or (job.actor, job.context) != (actor, context):
            raise ValueError("unexpected receipt")
        if job_id in self._completed:
            raise ValueError("duplicate receipt")
        expected = sha256(self._payloads[job_id]).hexdigest()
        binding = self.binding(job_id)
        if not isinstance(receipt, dict) or set(receipt) != {*binding, "input_sha256", "decision"}:
            raise ValueError("wrong schema")
        if any(receipt[k] != value for k, value in binding.items()):
            raise ValueError("wrong batch, plan, slot, or context")
        if (receipt["input_sha256"] != expected
                or receipt["decision"] not in ("T", "F", "UNRESOLVED")):
            raise ValueError("wrong schema, input or decision")
        self._completed[job_id] = encoded(receipt)

    def lock_calibration(self):
        if self._cal_lock is not None:
            raise ValueError("calibration already locked")
        ids = {j.job_id for j in self.jobs if j.split == CAL}
        if ids != self._completed.keys():
            raise ValueError("incomplete calibration")
        self._cal_lock = digest({k: json.loads(self._completed[k]) for k in sorted(ids)})
        return self._cal_lock

    def heldout_report(self, external_anchor):
        if self._heldout_released:
            raise ValueError("heldout already released")
        if self._cal_lock is None or self._cal_lock != external_anchor:
            raise ValueError("independent calibration anchor missing or unequal")
        if len(self.jobs) != len(self._completed):
            raise ValueError("incomplete heldout ledger")
        output = []
        for case_id, *_ in [r for r in ROSTER if r[2] == VAL]:
            eligible = [j for j in self.jobs if j.case_id == case_id]
            scores = {"model": [], "reference": []}
            for j in eligible:
                scores[j.role].append(json.loads(self._completed[j.job_id])["decision"])
            # Known only to the post-lock audit; not derived from panel votes.
            expected = "T" if CASES[case_id]["left"] > CASES[case_id]["right"] else "F"
            output.append({"case": case_id, "expected_toy_rule": expected, **scores})
        self._heldout_released = True
        return output


def mock_receipt(payload, same_family, binding):
    item = json.loads(payload)
    result = item["display_tag"] if same_family else (
        "F" if item["right"] >= item["left"] else "T")
    return {**binding, "input_sha256": sha256(payload).hexdigest(), "decision": result}


def execute_fixture():
    jobs = jobs_for_fixture()
    # A fixed, expressly synthetic ID makes ordinary and -OO fixture reports byte-identical.
    trial = Trial(jobs, run_id="deterministic-fixture-v2")
    anchor = None
    for split in (CAL, VAL):
        if split == VAL:
            anchor = trial.lock_calibration()
        for j in (x for x in jobs if x.split == split):
            payload = trial.issue(j.job_id, j.actor, j.context)
            trial.deposit(j.job_id, j.actor, j.context, mock_receipt(payload, j.role == MODEL, trial.binding(j.job_id)))
    rows = trial.heldout_report(anchor)
    return {"mode": MODE, "slots": len(jobs), "heldout_cases": len(rows),
            "calibration_anchor": anchor,
            "model_families": len({j.family for j in jobs if j.role == MODEL}),
            "heldout_outcomes": dict(Counter(
                "unanimous_correct" if set(r[MODEL]) == {r["expected_toy_rule"]}
                else "unanimous_wrong" if len(set(r[MODEL])) == 1 else "disagreement"
                for r in rows)),
            "reference_matches_toy_rule": sum(set(r[REF]) == {r["expected_toy_rule"]} for r in rows),
            "heldout_rows": rows, "real_cases": 0, "real_reviewers": 0,
            "platform_isolation_proven": False, "scientific_gate_passed": False}


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(execute_fixture(), sort_keys=True, indent=2))
