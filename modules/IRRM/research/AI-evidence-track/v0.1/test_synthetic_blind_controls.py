from dataclasses import replace
import json
import unittest

import synthetic_blind_controls as c


class BlindFixtureTest(unittest.TestCase):
    def setUp(self):
        self.jobs = c.jobs_for_fixture()
        self.gate = c.Trial(self.jobs)
        self.first = self.jobs[0]
        self.second = self.jobs[1]

    def issue(self, job):
        return self.gate.issue(job.job_id, job.actor, job.context)

    def deposit(self, job, receipt):
        self.gate.deposit(job.job_id, job.actor, job.context, receipt)

    def complete(self, job):
        raw = self.issue(job)
        self.deposit(job, c.mock_receipt(raw, job.role == c.MODEL, self.gate.binding(job.job_id)))

    def test_hidden_fields_noninterference_both_actors_both_periods(self):
        for job in self.jobs:
            table = {k: dict(v) for k, v in c.CASES.items()}
            before = c.encoded(c.view(job, table))
            table[job.case_id].update(
                previous_complete_review="CANARY_PRIOR", other_ballots=["CANARY_PEER"],
                reference_label="CANARY_REF", historical_outcome="CANARY_OUTCOME",
                holdout_label="CANARY_HOLDOUT", full_metadata={"future": "CANARY_FUTURE"})
            if job.role == c.REF:
                table[job.case_id]["irrelevant_display_tag"] = "CANARY_MODEL_ONLY"
            self.assertEqual(c.encoded(c.view(job, table)), before)
            self.assertNotIn(b"CANARY", before)
            expected = {"left", "right", "rule"} | (
                {"form", "display_tag"} if job.role == c.MODEL else set())
            self.assertEqual(set(json.loads(before)), expected)

    def test_context_reuse_rejected(self):
        updated = replace(self.second, context=self.first.context)
        with self.assertRaisesRegex(ValueError, "non-fresh context"):
            c.Trial((self.first, updated, *self.jobs[2:]))

    def test_assigned_actor_context_and_single_dispatch(self):
        with self.assertRaisesRegex(ValueError, "wrong participant"):
            self.gate.issue(self.first.job_id, self.jobs[2].actor, self.first.context)
        with self.assertRaisesRegex(ValueError, "wrong participant"):
            self.gate.issue(self.first.job_id, self.first.actor, self.second.context)
        self.issue(self.first)
        with self.assertRaisesRegex(ValueError, "rerun"):
            self.issue(self.first)

    def test_duplicate_slot_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate job"):
            c.Trial((*self.jobs, self.first))

    def test_predecessor_requires_deposit_not_issue(self):
        self.issue(self.first)
        with self.assertRaisesRegex(ValueError, "before first receipt"):
            self.issue(self.second)

    def test_withdrawal_or_missing_receipt_cannot_silently_lock(self):
        for job in (j for j in self.jobs if j.split == c.CAL):
            if job.job_id != "slot-018":
                self.complete(job)
        with self.assertRaisesRegex(ValueError, "incomplete calibration"):
            self.gate.lock_calibration()

    def test_heldout_unavailable_before_calibration_lock(self):
        val = next(j for j in self.jobs if j.split == c.VAL)
        with self.assertRaisesRegex(ValueError, "heldout before"):
            self.issue(val)

    def test_split_overlap_rejected_for_case_and_cluster(self):
        val_index = next(i for i, j in enumerate(self.jobs) if j.split == c.VAL)
        for key in ("case_id", "cluster"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f"overlap: {key}"):
                bad = replace(self.jobs[val_index], **{key: getattr(self.first, key)})
                c.Trial((*self.jobs[:val_index], bad, *self.jobs[val_index + 1:]))

    def test_role_overlap_rejects_actors_or_declared_family(self):
        r = self.jobs[6]
        for key in ("actor", "family"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f"overlap: {key}"):
                bad = replace(r, **{key: getattr(self.first, key)})
                c.Trial((*self.jobs[:6], bad, *self.jobs[7:]))

    def test_receipt_binding_negative_controls_and_duplicate(self):
        raw = self.issue(self.first)
        good = c.mock_receipt(raw, True, self.gate.binding(self.first.job_id))
        for bad in (dict(good, input_sha256="0" * 64), dict(good, decision="G1"),
                    dict(good, blinded=False)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "schema"):
                self.deposit(self.first, bad)
        with self.assertRaisesRegex(ValueError, "unexpected receipt"):
            self.deposit(self.second, good)
        self.deposit(self.first, good)
        with self.assertRaisesRegex(ValueError, "duplicate receipt"):
            self.deposit(self.first, good)

    def test_anchor_and_incomplete_heldout_failure(self):
        for job in (j for j in self.jobs if j.split == c.CAL):
            self.complete(job)
        anchor = self.gate.lock_calibration()
        with self.assertRaisesRegex(ValueError, "anchor"):
            self.gate.heldout_report("0" * 64)
        with self.assertRaisesRegex(ValueError, "incomplete heldout"):
            self.gate.heldout_report(anchor)
        with self.assertRaisesRegex(ValueError, "already locked"):
            self.gate.lock_calibration()

    def test_predeclared_denominator_cannot_be_shortened(self):
        first_val = next(j for j in self.jobs if j.split == c.VAL)
        for plan in ((self.first, first_val), self.jobs[:-1], self.jobs[::-1]):
            with self.subTest(plan_size=len(plan)), self.assertRaisesRegex(ValueError, "fixture plan"):
                c.Trial(plan)

    def test_receipt_cannot_cross_batch_slot_or_plan(self):
        raw = self.issue(self.first)
        good = c.mock_receipt(raw, True, self.gate.binding(self.first.job_id))
        another = c.Trial(self.jobs, run_id="separate-batch-fixture")
        second_raw = another.issue(self.first.job_id, self.first.actor, self.first.context)
        self.assertEqual(raw, second_raw)
        with self.assertRaisesRegex(ValueError, "wrong batch"):
            another.deposit(self.first.job_id, self.first.actor, self.first.context, good)
        for field in ("slot_id", "plan_sha256", "context", "run_id"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "wrong batch"):
                self.deposit(self.first, dict(good, **{field: "different"}))
        self.deposit(self.first, good)

    def test_heldout_released_once(self):
        for job in (j for j in self.jobs if j.split == c.CAL):
            self.complete(job)
        anchor = self.gate.lock_calibration()
        for job in (j for j in self.jobs if j.split == c.VAL):
            self.complete(job)
        self.assertEqual(len(self.gate.heldout_report(anchor)), 4)
        with self.assertRaisesRegex(ValueError, "already released"):
            self.gate.heldout_report(anchor)

    def test_common_mode_failure_visible_after_lock_not_via_voting(self):
        r = c.execute_fixture()
        self.assertEqual(r, c.execute_fixture())
        self.assertEqual(r["heldout_outcomes"], {"unanimous_wrong": 2, "unanimous_correct": 2})
        self.assertEqual(r["reference_matches_toy_rule"], 4)
        self.assertEqual(r["model_families"], 1)
        self.assertEqual(r["slots"], 54)
        self.assertEqual(r["real_cases"], 0)
        self.assertEqual(r["real_reviewers"], 0)
        self.assertFalse(r["scientific_gate_passed"])


if __name__ == "__main__":
    unittest.main()
