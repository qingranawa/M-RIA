"""Offline engineering-fixture tests, not LLM judgments."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.research_validation import checkpoint_anchor, preregister, run, verify, write_fixture_dataset
from engineering.research_validation.adapters import isolated_review_adapter
from engineering.research_validation.design import FrameworkError
from engineering.research_validation.blind_review_fixture import (
    _reduce_fixture_receipts as analyze, analyze_verified_review, bound_review_adapter,
    build_plan, fixture_case_payload, fixture_receipt, packet_for,
)


def case(case_id, group, partition):
    return {
        "case_id": case_id, "source_cluster": group, "partition": partition,
        "prompt": f"Fixture prompt for {case_id}",
        "answers": [f"Response A for {case_id}", f"Response B for {case_id}"],
    }


def roster():
    return {
        "reviewer-1": {"model_revision": "fixture-build-1", "dependency_cluster": "shared"},
        "reviewer-2": {"model_revision": "fixture-build-1", "dependency_cluster": "shared"},
    }


class BlindReviewTests(unittest.TestCase):
    def setUp(self):
        self.records = [case("cal-7", "group-1", "calibration"),
                        case("test-9", "group-2", "validation")]
        self.plan, self.anchor = build_plan(
            self.records, roster(), rubric="Compare evidence coverage.",
            prereg_sha256="0" * 64, broker_nonce="7" * 64,
            forbidden_canaries=["PEER-ONLY-hxQ3"],
        )

    def keys(self):
        return sorted(self.plan["assignments"])

    def all_responses(self):
        return [fixture_receipt(self.plan, k, "left", evidence="fixture")
                for k in self.keys()]

    def test_packets_project_only_whitelist_and_swap(self):
        for record in self.records:
            for reviewer in roster():
                assignments = [k for k, meta in self.plan["assignments"].items()
                               if meta["case_id"] == record["case_id"] and meta["reviewer"] == reviewer]
                self.assertEqual(len(assignments), 2)
                a, b = [packet_for(self.plan, self.anchor, k) for k in assignments]
                self.assertEqual(set(a), {"format", "packet_id", "rubric", "prompt", "choices"})
                self.assertEqual(a["choices"], list(reversed(b["choices"])))
                self.assertNotEqual(a["packet_id"], b["packet_id"])
                self.assertNotIn("PEER-ONLY", repr(a))
        self.assertEqual(len({a["session_claim"] for a in self.plan["assignments"].values()}), 8)

    def test_reordering_receipts_preserves_report(self):
        left = self.all_responses()
        self.assertEqual(analyze(self.plan, self.anchor, left), analyze(self.plan, self.anchor, left[::-1]))

    def test_position_flip_accounted_and_same_family_not_independent(self):
        r = analyze(self.plan, self.anchor, self.all_responses())
        self.assertEqual(r["pair_counts"]["position_discordant"], 4)
        self.assertEqual(r["pair_counts"]["planned"], 4)
        self.assertEqual(r["dependency_clusters"], {"shared": 2})
        self.assertEqual(r["source_cluster_counts"], {"calibration": 1, "validation": 1})
        self.assertFalse(r["independence_attested"])
        self.assertFalse(r["real_review"])

    def test_correct_remapping_is_stable_and_disagreement_separate(self):
        rows = []
        for k, meta in self.plan["assignments"].items():
            first = meta["order"].index(0 if meta["reviewer"] == "reviewer-1" else 1)
            rows.append(fixture_receipt(self.plan, k, ("left", "right")[first]))
        r = analyze(self.plan, self.anchor, rows)
        self.assertEqual(r["pair_counts"]["stable"], 4)
        self.assertEqual(r["case_counts"]["reviewer_disagreement"], 2)
        self.assertEqual(r["case_counts"]["planned"], 2)

    def test_no_unblinding_before_terminal_coverage(self):
        r = analyze(self.plan, self.anchor, self.all_responses()[:-1])
        self.assertFalse(r["all_terminal"])
        self.assertEqual(r["terminal_counts"]["missing"], 1)
        self.assertIsNone(r["pair_counts"])
        self.assertIsNone(r["case_counts"])

    def test_explicit_fail_abstention_and_canary_kept_in_denominator(self):
        rows = self.all_responses()
        ids = self.keys()
        rows[0] = fixture_receipt(self.plan, ids[0], "failed", evidence="timeout-fixture")
        rows[1] = fixture_receipt(self.plan, ids[1], "abstain", evidence="insufficient-fixture")
        rows[2] = fixture_receipt(self.plan, ids[2], "left", evidence="prefix PEER-ONLY-hxQ3 suffix")
        r = analyze(self.plan, self.anchor, rows)
        self.assertTrue(r["all_terminal"])
        self.assertEqual(r["terminal_counts"], {"planned": 8, "decision": 5, "failed": 1,
                                                "abstain": 1, "contaminated": 1, "missing": 0})
        self.assertEqual(r["pair_counts"]["planned"], 4)
        self.assertGreater(r["pair_counts"]["unresolved"], 0)

    def test_wrong_session_wrong_identity_and_replay_rejected(self):
        rows = self.all_responses()
        last = deepcopy(rows[-1])
        for field in ("session_claim", "reviewer", "model_revision", "input_sha256"):
            with self.subTest(field=field):
                altered = {**last, field: "unexpected"}
                with self.assertRaises(FrameworkError):
                    analyze(self.plan, self.anchor, [*rows[:-1], altered])
        with self.assertRaises(FrameworkError):
            analyze(self.plan, self.anchor, [*rows, last])

    def test_unilateral_change_to_plan_or_packet_rejected(self):
        plan = deepcopy(self.plan)
        k = self.keys()[0]
        plan["assignments"][k]["packet"]["choices"][0] += "changed"
        with self.assertRaises(FrameworkError):
            packet_for(plan, self.anchor, k)
        with self.assertRaises(FrameworkError):
            analyze(plan, self.anchor, self.all_responses())

    def test_partition_group_reuse_and_mirrored_content_rejected(self):
        rows = deepcopy(self.records)
        rows[1]["source_cluster"] = rows[0]["source_cluster"]
        with self.assertRaises(FrameworkError):
            self.build(rows)
        rows = deepcopy(self.records)
        rows[1]["answers"] = rows[0]["answers"][::-1]
        rows[1]["prompt"] = rows[0]["prompt"]
        with self.assertRaises(FrameworkError):
            self.build(rows)

    def test_canary_must_be_private(self):
        rows = deepcopy(self.records)
        rows[0]["prompt"] += "PEER-ONLY-hxQ3"
        with self.assertRaises(FrameworkError):
            self.build(rows)

    def test_nonfixture_and_unregistered_fields_rejected(self):
        for item in ({**self.records[0], "real": True},
                     {**self.records[0], "partition": "production"},
                     {**self.records[0], "answers": ["identical", "identical"]}):
            with self.subTest(item=item):
                with self.assertRaises(FrameworkError):
                    self.build([item, self.records[1]])

    def test_packet_is_mutable_copy_only(self):
        k = self.keys()[0]
        first = packet_for(self.plan, self.anchor, k)
        first["choices"].clear()
        self.assertEqual(len(packet_for(self.plan, self.anchor, k)["choices"]), 2)

    def _archive(self, adversary=None):
        cfg = {"format": "MRIA-VALIDATION-CONFIG/1", "scope": "engineering-fixture",
               "experiment_id": "blind-review-fixture", "kind": "ai_independent_review",
               "seed": 718, "adapter": {"id": "blind", "revision": "fixture-v1"},
               "design": {"reviewers": list(roster())}}
        tmp = TemporaryDirectory(prefix="mria-blind-fixture-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        datasets = {}
        for i, row in enumerate(self.records):
            name = row["partition"]
            entry = self.records[1-i] if adversary == "partition" else row
            payload = fixture_case_payload(entry)
            if adversary == "payload":
                payload = {"blind_case_sha256": "a" * 64, "irrelevant": i}
            path = root / f"{name}.jsonl"
            write_fixture_dataset(path, [{"id": entry["case_id"], "payload": payload}])
            datasets[name] = path
        workdir = root / "plan"
        pre = preregister(cfg, datasets["calibration"], datasets["validation"], workdir)["lock_sha256"]
        private, anchor = build_plan(self.records, roster(), rubric="Pinned rubric fixture.",
                                     prereg_sha256=pre, broker_nonce="b" * 64)
        return private, anchor, workdir, pre, datasets

    def _stubs(self):
        def stub(_fixture_id):
            def observe(packet):
                # Simulates always-left position preference, never calls a model.
                self.assertEqual(set(packet), {"format", "packet_id", "rubric", "prompt", "choices"})
                return "left", "stub"
            return observe
        return {seat: stub(seat) for seat in roster()}

    def _run_archive(self, archive, *, max_units=None, adapter=None):
        private, anchor, workdir, pre, datasets = archive
        if adapter is None:
            adapter = bound_review_adapter("blind", "fixture-v1", private, anchor, pre, self._stubs(),
                                           workdir=workdir, datasets=datasets)
        checkpoints = {}
        for name, dataset in datasets.items():
            result = run(workdir, name, dataset, pre, adapter, max_units=max_units)
            checkpoints[name] = checkpoint_anchor(result)
            self.assertEqual(verify(workdir, name, dataset, pre,
                                    result["result_sha256"], result["ledger_sha256"]), result)
        return checkpoints

    def _analyze_archive(self, archive, checkpoints):
        private, anchor, workdir, pre, datasets = archive
        return analyze_verified_review(private, anchor, workdir=workdir, rvc_lock_sha256=pre,
                                       datasets=datasets, checkpoints=checkpoints)

    def test_existing_rvc_run_and_archive_integration(self):
        archive = self._archive()
        out = self._analyze_archive(archive, self._run_archive(archive))
        self.assertTrue(out["all_terminal"])
        self.assertEqual(out["terminal_counts"]["decision"], 8)
        self.assertEqual(out["pair_counts"]["position_discordant"], 4)
        self.assertFalse(out["real_review"])
        self.assertFalse(out["independence_attested"])

    def test_bound_adapter_and_analyzer_reject_another_prelock(self):
        archive = self._archive()
        checkpoint = self._run_archive(archive)
        changed, anchor = build_plan(self.records, roster(), rubric="Alt lock fixture.",
                                     prereg_sha256="f" * 64, broker_nonce="b" * 64)
        with self.assertRaisesRegex(FrameworkError, "RVC lock"):
            bound_review_adapter("blind", "fixture-v1", changed, anchor, archive[3], self._stubs(),
                                 workdir=archive[2], datasets=archive[-1])
        with self.assertRaisesRegex(FrameworkError, "RVC lock"):
            self._analyze_archive((changed, anchor, *archive[2:]), checkpoint)

    def test_archive_wrong_partition_or_payload_rejected_even_after_rvc_verify(self):
        for adversary in ("partition", "payload"):
            with self.subTest(adversary=adversary):
                archive = self._archive(adversary)
                private, anchor, workdir, pre, datasets = archive

                def fake_route(seat):
                    def callback(unit):
                        replies = []
                        for handle, entry in private["assignments"].items():
                            if (entry["case_id"], entry["reviewer"]) == (unit.case_id, seat):
                                replies.append(fixture_receipt(private, handle, "left", evidence="fixture"))
                        return {"plan_sha256": anchor, "unit_sha256": unit.commitment(), "receipts": replies}
                    return callback

                # Prove that the normal RVC runner accepts this *trusted but wrong* fixture
                # callback; composition validation must still reject its complete export.
                wrong = isolated_review_adapter("blind", "fixture-v1",
                                                {seat: fake_route(seat) for seat in roster()})
                checkpoints = self._run_archive(archive, adapter=wrong)
                for name, dataset in datasets.items():
                    self.assertTrue(verify(workdir, name, dataset, pre, checkpoints[name]["result_sha256"],
                                           checkpoints[name]["ledger_sha256"])["trusted_complete"])
                with self.assertRaisesRegex(FrameworkError, "case, partition, payload or seat"):
                    self._analyze_archive(archive, checkpoints)

    def test_bound_adapter_refuses_wrong_runtime_units(self):
        for adversary in ("partition", "payload"):
            with self.subTest(adversary=adversary):
                archive = self._archive(adversary)
                with self.assertRaisesRegex(FrameworkError, "case, partition, payload or seat"):
                    self._run_archive(archive)

    def test_mixed_lock_runtime_does_not_dispatch_any_packet(self):
        plan, anchor, workdir, pre, datasets = self._archive()
        called = []
        callbacks = {seat: (lambda token: (lambda packet: (called.append(token), "must not run")))(
            seat) for seat in roster()}
        adapter = bound_review_adapter("blind", "fixture-v1", plan, anchor, pre, callbacks,
                                       workdir=workdir, datasets=datasets)
        # Same case/partition/payload/roster but another seed and lock.
        cfg = {"format": "MRIA-VALIDATION-CONFIG/1", "scope": "engineering-fixture",
               "experiment_id": "blind-review-fixture", "kind": "ai_independent_review",
               "seed": 719, "adapter": {"id": "blind", "revision": "fixture-v1"},
               "design": {"reviewers": list(roster())}}
        other = workdir.parent / "different-lock"
        digest = preregister(cfg, datasets["calibration"], datasets["validation"], other)["lock_sha256"]
        self.assertNotEqual(digest, pre)
        out = run(other, "validation", datasets["validation"], digest, adapter)
        self.assertEqual((out["completed"], called), (0, []))

    def test_incomplete_or_overwritten_checkpoint_cannot_unblind(self):
        archive = self._archive()
        checkpoints = self._run_archive(archive, max_units=1)
        with self.assertRaisesRegex(FrameworkError, "incomplete"):
            self._analyze_archive(archive, checkpoints)
        corrupted = deepcopy(checkpoints)
        corrupted["calibration"]["result_sha256"] = "e" * 64
        with self.assertRaisesRegex(FrameworkError, "result digest"):
            self._analyze_archive(archive, corrupted)

    def test_other_plan_with_matching_rvc_lock_cannot_unblind(self):
        archive = self._archive()
        checkpoints = self._run_archive(archive)
        changed, anchor = build_plan(self.records, roster(), rubric="Different rubric fixture.",
                                     prereg_sha256=archive[3], broker_nonce="b" * 64)
        with self.assertRaisesRegex(FrameworkError, "bind fixture plan and unit"):
            self._analyze_archive((changed, anchor, *archive[2:]), checkpoints)

    def build(self, rows):
        return build_plan(rows, roster(), rubric="Fixture rubric.", prereg_sha256="0" * 64,
                          broker_nonce="7" * 64, forbidden_canaries=["PEER-ONLY-hxQ3"])
