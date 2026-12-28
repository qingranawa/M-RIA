import ast
from contextlib import closing
import json
import os
import re
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from textwrap import dedent
from unittest.mock import patch

from engineering.model_contract import CONTRACT_VERSION, ModelDescriptor, ModelPin
from engineering.v003_registry import PLAN_VERSION, ModelDispatcher, PlanRequest
from engineering.research_validation.adapters import core_adapter, cross_model_adapter, isolated_review_adapter
from engineering.research_validation import (
    Adapter, FrameworkError, checkpoint_anchor, preregister, report, run, verify, write_fixture_dataset,
)


def fixture_config(kind="monte_carlo", design=None):
    return {"format": "MRIA-VALIDATION-CONFIG/1", "scope": "engineering-fixture",
            "experiment_id": "fixture-test", "kind": kind, "seed": 718,
            "adapter": {"id": "dummy", "revision": "fixtures-v1"},
            "design": design or {"draws": 4, "levels": {"x": [-2, 0, 3], "y": [False, True]}}}


def fixture_adapter(unit):
    return {"y": unit.payload.get("x", -1), "index": unit.ordinal}


class InfrastructureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(prefix="mria-vtest-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.calibration = self.root / "calibration.jsonl"
        self.validation = self.root / "validation.jsonl"
        write_fixture_dataset(self.calibration, [{"id": "train-1", "payload": {"x": 80, "y": "a", "case_tag": "A"}}])
        write_fixture_dataset(self.validation, [{"id": "held-1", "payload": {"x": 91, "y": "b", "case_tag": "B"}},
                                                 {"id": "held-2", "payload": {"x": 33, "y": "c", "case_tag": "C"}}])
        self.adapter = Adapter("dummy", "fixtures-v1", fixture_adapter)

    def lock(self, name="run", cfg=None):
        path = self.root / name
        result = preregister(cfg or fixture_config(), self.calibration, self.validation, path)
        return path, result["lock_sha256"]

    def test_parallel_replay_resume_and_partition_are_independent(self):
        a, da = self.lock("sequential")
        b, db = self.lock("parallel")
        self.assertEqual(da, db)
        one = run(a, "validation", self.validation, da, self.adapter, workers=1, batch_size=2)
        partial = run(b, "validation", self.validation, db, self.adapter, workers=4, batch_size=3,
                      max_units=3)
        self.assertEqual((partial["completed"], partial["expected"]), (3, 8))
        two = run(b, "validation", self.validation, db, self.adapter, workers=3, batch_size=5,
                  previous_checkpoint=checkpoint_anchor(partial))
        self.assertEqual(one["result_sha256"], two["result_sha256"])
        self.assertEqual(two["completed"], 8)
        self.assertEqual(verify(b, "validation", self.validation, db, one["result_sha256"], two["ledger_sha256"]), two)
        self.assertFalse((b / "calibration").exists())
        self.assertEqual(run(b, "validation", self.validation, db, self.adapter, previous_checkpoint=checkpoint_anchor(two))["completed"], 8)

    def test_reject_cross_partition_alias_by_id_and_payload(self):
        for number, record in enumerate((
                {"id": "train-1", "payload": {"x": 81, "y": "a"}},
                {"id": "masked-new", "payload": {"y": "a", "x": 80, "case_tag": "A"}})):
            path = self.root / f"aliased-{number}.jsonl"
            write_fixture_dataset(path, [record])
            with self.assertRaisesRegex(FrameworkError, "overlap"):
                preregister(fixture_config(), self.calibration, path, self.root / "bad")

    def test_reject_wrong_partition_changed_dataset_and_wrong_lock(self):
        path, digest = self.lock()
        for wrong in (self.calibration,):
            with self.assertRaisesRegex(FrameworkError, "dataset"):
                run(path, "validation", wrong, digest, self.adapter)
        with self.assertRaisesRegex(FrameworkError, "lock"):
            run(path, "validation", self.validation, "f" * 64, self.adapter)
        raw = self.validation.read_bytes()
        self.validation.write_bytes(raw.replace(b"91", b"99"))
        with self.assertRaisesRegex(FrameworkError, "dataset"):
            run(path, "validation", self.validation, digest, self.adapter)

    def test_reject_wrong_adapter_and_nonengineering_data(self):
        cfg = fixture_config()
        cfg["scope"] = "real-study"
        with self.assertRaises(FrameworkError):
            self.lock(cfg=cfg)
        path, digest = self.lock()
        with self.assertRaisesRegex(FrameworkError, "adapter"):
            run(path, "validation", self.validation, digest, Adapter("dummy", "fixtures-v2", fixture_adapter))
        with self.assertRaisesRegex(FrameworkError, "lock"):
            preregister(fixture_config(), self.calibration, self.validation, path)
        with self.assertRaisesRegex(FrameworkError, "outside"):
            preregister(fixture_config(), self.calibration, self.validation, Path.cwd() / "leak")

    def test_failed_unit_can_resume_without_repeating_success_and_logs_safe(self):
        path, digest = self.lock()
        failed = True
        calls = []
        def flaky(unit):
            calls.append(unit.ordinal)
            if failed and unit.ordinal == 2:
                raise ValueError("PRIVATE-TEST-EXCEPTION")
            return fixture_adapter(unit)
        impl = Adapter("dummy", "fixtures-v1", flaky)
        first = run(path, "validation", self.validation, digest, impl, batch_size=4)
        self.assertEqual(first["completed"], 7)
        self.assertEqual(first["status"], "incomplete")
        failed = False
        calls.clear()
        second = run(path, "validation", self.validation, digest, impl, previous_checkpoint=checkpoint_anchor(first))
        self.assertEqual(calls, [2])
        self.assertEqual(second["status"], "complete")
        resource = json.loads((path / "validation" / "logs" / "resources.json").read_bytes())
        self.assertEqual((resource["attempts"], resource["failed_attempts"]), (9, 1))
        self.assertNotIn("PRIVATE-TEST-EXCEPTION", str(resource))

    def test_tampered_checkpoint_and_anchor_detected(self):
        path, digest = self.lock()
        completed = run(path, "validation", self.validation, digest, self.adapter)
        with self.assertRaisesRegex(FrameworkError, "result"):
            verify(path, "validation", self.validation, digest, "f" * 64, completed["ledger_sha256"])
        with self.assertRaisesRegex(FrameworkError, "ledger"):
            verify(path, "validation", self.validation, digest, completed["result_sha256"], "f" * 64)
        database = path / "validation" / "raw" / "units.sqlite3"
        conn = sqlite3.connect(database)
        try:
            conn.execute("UPDATE results SET payload=? WHERE ordinal=0", (b'{}',))
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(FrameworkError, "corrupt"):
            run(path, "validation", self.validation, digest, self.adapter)
        with self.assertRaisesRegex(FrameworkError, "corrupt"):
            report(path, "validation", self.validation, digest)

    def test_eight_designs_deliver_fixture_units(self):
        dimensions = {"x": [0, 2, 9], "y": [False, True]}
        designs = {
            "monte_carlo": ({"draws": 3, "levels": dimensions}, 3),
            "boundary": ({"levels": dimensions}, 4),
            "global_sensitivity": ({"levels": dimensions}, 6),
            "ai_independent_review": ({"reviewers": ["dummy-a", "dummy-b"]}, 2),
            "adversarial_counterexample": ({"variants": [{"x": 0}, {"x": -9}]}, 2),
            "missing_evidence": ({"masks": [["x"], ["x", "y"]]}, 2),
            "parameter_search": ({"levels": dimensions}, 6),
            "cross_model": ({"scenarios": ["pair-a", "pair-b"]}, 2),
        }
        for kind, (design, expected) in designs.items():
            with self.subTest(kind=kind):
                path, digest = self.lock(kind, fixture_config(kind, design))
                units = []
                def observe(unit):
                    units.append(unit)
                    unit.payload["leak"] = "cannot escape this evaluator"
                    return {"metric": 2}
                ret = run(path, "calibration", self.calibration, digest,
                          Adapter("dummy", "fixtures-v1", observe))
                self.assertEqual(ret["completed"], expected)
                self.assertEqual(len({u.ordinal for u in units}), expected)
                if kind == "ai_independent_review":
                    self.assertEqual([u.lane for u in units], ["dummy-a", "dummy-b"])
                    self.assertTrue(all(u.payload.get("x") == 80 for u in units))
                if kind == "missing_evidence":
                    self.assertTrue(all("x" not in u.payload for u in units))
                if kind == "cross_model":
                    self.assertEqual([u.lane for u in units], ["pair-a", "pair-b"])
                self.assertEqual(ret["scope"], "engineering-fixture")
                self.assertFalse(ret["scientific_result"])

    def test_abrupt_process_exit_preserves_history_and_marks_unknown(self):
        path, digest = self.lock()
        program = """import os,sys
from engineering.research_validation import Adapter, run
def invoke(unit):
    if unit.ordinal == 1:
        os._exit(77)
    return {"y": unit.payload.get("x", -1), "index": unit.ordinal}
run(sys.argv[1], "validation", sys.argv[2], sys.argv[3],
    Adapter("dummy", "fixtures-v1", invoke), workers=1, batch_size=1)
"""
        child = subprocess.run([sys.executable, "-c", program, str(path), str(self.validation), digest],
                               timeout=20, check=False)
        self.assertEqual(child.returncode, 77)
        old = report(path, "validation", self.validation, digest)
        self.assertEqual((old["completed"], old["status"]), (1, "incomplete"))
        with self.assertRaisesRegex(FrameworkError, "independently retained"):
            run(path, "validation", self.validation, digest, self.adapter)
        final = run(path, "validation", self.validation, digest, self.adapter,
                    allow_unanchored_recovery=True)
        self.assertEqual((final["completed"], final["status"]), (8, "complete-unanchored"))
        self.assertFalse(final["trusted_complete"])
        again = run(path, "validation", self.validation, digest, self.adapter,
                    previous_checkpoint=checkpoint_anchor(final))
        self.assertFalse(again["trusted_complete"])
        log = json.loads((path / "validation/logs/resources.json").read_bytes())
        self.assertEqual(log["unknown_or_interrupted_attempts"], 1)
        self.assertEqual(log["attempts"], 9)
        control, root = self.lock("control")
        self.assertEqual(run(control, "validation", self.validation, root, self.adapter)["result_sha256"],
                         final["result_sha256"])

    def test_exclusive_partition_writer_and_export_integrity(self):
        path, digest = self.lock()
        first = run(path, "validation", self.validation, digest, self.adapter, max_units=1)
        guard = sqlite3.connect(path / "validation/raw/writer.sqlite3", timeout=0)
        try:
            guard.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(FrameworkError, "already in use"):
                run(path, "validation", self.validation, digest, self.adapter)
        finally:
            guard.close()
        self.assertEqual(verify(path, "validation", self.validation, digest, first["result_sha256"], first["ledger_sha256"]), first)
        (path / "validation/reports/report.json").write_bytes(b"{}\n")
        with self.assertRaisesRegex(FrameworkError, "export differs"):
            verify(path, "validation", self.validation, digest, first["result_sha256"], first["ledger_sha256"])
        self.assertFalse(report(path, "validation", self.validation, digest)["trusted_complete"])
        with self.assertRaisesRegex(FrameworkError, "export"):
            run(path, "validation", self.validation, digest, self.adapter,
                previous_checkpoint=checkpoint_anchor(first))

    def test_deterministic_seeds_do_not_reuse_one_unit_stream_across_partitions(self):
        path, digest = self.lock()
        seeds = {}
        def observe(unit):
            seeds.setdefault(unit.partition, {})[unit.ordinal] = unit.seed_sha256
            return fixture_adapter(unit)
        adapter = Adapter("dummy", "fixtures-v1", observe)
        run(path, "validation", self.validation, digest, adapter, workers=3)
        run(path, "calibration", self.calibration, digest, adapter, workers=1)
        validation = seeds["validation"].copy()
        self.assertEqual(len(set(validation.values())), 8)
        self.assertFalse(set(validation.values()) & set(seeds["calibration"].values()))
        other, root = self.lock("other")
        seeds.clear()
        run(other, "validation", self.validation, root, adapter, max_units=4, workers=4)
        self.assertEqual(seeds["validation"], {i: validation[i] for i in range(4)})

    def test_invalid_limits_values_fields_and_paths_fail_closed(self):
        for design in ({"draws": 0, "levels": {"x": [0, 1]}},
                       {"draws": 1_000_001, "levels": {"x": [0, 1]}},
                       {"draws": 2, "levels": {"x": [0, float("nan")]}},
                       {"draws": 2, "levels": {"x": [1, 1]}},
                       {"draws": True, "levels": {"x": [0, 1]}}):
            with self.subTest(design=design), self.assertRaises(FrameworkError):
                self.lock(cfg=fixture_config(design=design))
        with self.assertRaisesRegex(FrameworkError, "absent"):
            self.lock(cfg=fixture_config("missing_evidence", {"masks": [["not_present"]]}))
        path, digest = self.lock()
        with self.assertRaisesRegex(FrameworkError, "workers"):
            run(path, "validation", self.validation, digest, self.adapter, workers=33)
        with self.assertRaisesRegex(FrameworkError, "batch size"):
            run(path, "validation", self.validation, digest, self.adapter, batch_size=257)
        bad = self.root / "duplicate.jsonl"
        header = self.validation.read_bytes().splitlines()[0]
        bad.write_bytes(header + b'\n{"id":"val","id":"invalid","payload":{"x":0}}\n')
        with self.assertRaisesRegex(FrameworkError, "duplicate JSON key"):
            preregister(fixture_config(), self.calibration, bad, self.root / "duplicate")
        bad.write_bytes(header + b'\n' + b'x' * 1_048_577 + b'\n')
        with self.assertRaisesRegex(FrameworkError, "size"):
            preregister(fixture_config(), self.calibration, bad, self.root / "oversize")

    def test_core_single_and_composition_reuse_exact_pins(self):
        pin_a = ModelPin("FIX_A", "v1.0.0", "a" * 40)
        pin_b = ModelPin("FIX_B", "v1.0.0", "b" * 40)
        descriptor_a = ModelDescriptor(pin_a)
        descriptor_b = ModelDescriptor(pin_b, (pin_a,))
        def dispatcher():
            result = ModelDispatcher()
            result.register(descriptor_a, lambda payload: {"x": payload["x"]})
            result.register(descriptor_b, lambda payload: {"connected": payload["from_a"]})
            return result
        local, digest = self.lock("core")
        result = run(local, "validation", self.validation, digest,
                     core_adapter("dummy", "fixtures-v1", descriptor_a, dispatcher))
        self.assertEqual(result["completed"], 8)
        def request(pin, dependencies, payload):
            return {"contract_version": CONTRACT_VERSION, "data_classification": "synthetic",
                    "model": pin.to_dict(), "dependencies": [p.to_dict() for p in dependencies],
                    "payload": payload}
        def compose(unit):
            return PlanRequest.from_dict({"plan_version": PLAN_VERSION, "data_classification": "synthetic",
                "stages": [
                    {"id": "a", "request": request(pin_a, [], unit.payload), "bindings": {}},
                    {"id": "b", "request": request(pin_b, [pin_a], {}),
                     "bindings": {"from_a": {"stage": "a", "path": ["x"]}}},
                ]})
        linked, ld = self.lock("core-linked", fixture_config("cross_model", {"scenarios": ["toy-chain"]}))
        built = run(linked, "validation", self.validation, ld,
                    cross_model_adapter("dummy", "fixtures-v1", dispatcher, compose))
        self.assertEqual(built["completed"], 2)
        with closing(sqlite3.connect(linked / "validation/raw/units.sqlite3")) as db:
            raw = db.execute("SELECT payload FROM results ORDER BY ordinal LIMIT 1").fetchone()[0]
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        payload = json.loads(raw)
        self.assertEqual(payload["results"][1]["result"]["output"], {"connected": 91})
        self.assertFalse(payload["authorized_for_real_use"])

    def test_review_lanes_do_not_feed_each_others_output(self):
        cfg = fixture_config("ai_independent_review", {"reviewers": ["fixture-a", "fixture-b"]})
        path, digest = self.lock(cfg=cfg)
        seen = []
        def a(unit):
            unit.payload["opinion"] = "first"
            return {"fixture": "first"}
        def b(unit):
            seen.append(dict(unit.payload))
            return {"fixture": "second"}
        with self.assertRaisesRegex(FrameworkError, "distinct"):
            isolated_review_adapter("dummy", "fixtures-v1", {"fixture-a": a, "fixture-b": a})
        result = run(path, "calibration", self.calibration, digest,
                     isolated_review_adapter("dummy", "fixtures-v1", {"fixture-a": a, "fixture-b": b}))
        self.assertEqual(result["completed"], 2)
        self.assertEqual(seen, [{"x": 80, "y": "a", "case_tag": "A"}])
        with closing(sqlite3.connect(path / "calibration/raw/units.sqlite3")) as db:
            values = [json.loads(payload) for (payload,) in db.execute("SELECT payload FROM results")]
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        self.assertTrue(all(not item["real_review"] and not item["independence_attested"] for item in values))

    def test_effective_partition_overlap_after_transform_is_rejected(self):
        a, b = self.root / "overlap-cal.jsonl", self.root / "overlap-val.jsonl"
        write_fixture_dataset(a, [{"id": "train", "payload": {"x": 12, "y": 1}}])
        write_fixture_dataset(b, [{"id": "held", "payload": {"x": 55, "y": 1}}])
        designs = (
            ("parameter_search", {"levels": {"x": [0, 1], "y": [0, 1]}}),
            ("global_sensitivity", {"levels": {"x": [0, 1], "y": [0, 1]}}),
            ("boundary", {"levels": {"x": [0, 1], "y": [0, 1]}}),
            ("adversarial_counterexample", {"variants": [{"x": 0}]}),
            ("missing_evidence", {"masks": [["x"]]}),
        )
        for kind, design in designs:
            with self.subTest(kind=kind):
                destination = self.root / kind
                with self.assertRaisesRegex(FrameworkError, "effective payload overlap"):
                    preregister(fixture_config(kind, design), a, b, destination)
                self.assertFalse(destination.exists())
        path, digest = self.lock("disjoint")
        lock = json.loads((path / "lock.json").read_bytes())
        self.assertEqual(set(lock["effective_payloads"]), {"calibration", "validation"})
        self.assertTrue(all(len(item["sha256"]) == 64 for item in lock["effective_payloads"].values()))
        self.assertTrue(run(path, "validation", self.validation, digest, self.adapter)["trusted_complete"])

    def test_resource_history_corruption_never_overwritten_by_resume(self):
        mutations = (
            "DELETE FROM attempts",
            "INSERT INTO attempts(ordinal,status,elapsed_ns) VALUES (1000000,'success',0)",
            "INSERT INTO attempts(ordinal,status,elapsed_ns) VALUES (0,'success',0)",
            "UPDATE attempts SET elapsed_ns=elapsed_ns+1 WHERE id=1",
            "DELETE FROM events WHERE id=1",
        )
        for index, sql in enumerate(mutations):
            with self.subTest(sql=sql):
                path, lock = self.lock(f"ledger-{index}")
                before = run(path, "validation", self.validation, lock, self.adapter)
                resources = path / "validation/logs/resources.json"
                original = resources.read_bytes()
                db = sqlite3.connect(path / "validation/raw/units.sqlite3")
                try:
                    db.execute(sql)
                    db.commit()
                finally:
                    db.close()
                for allow in (False, True):
                    with self.assertRaisesRegex(FrameworkError, "corrupt"):
                        run(path, "validation", self.validation, lock, self.adapter,
                            previous_checkpoint=checkpoint_anchor(before),
                            allow_unanchored_recovery=allow)
                with self.assertRaisesRegex(FrameworkError, "corrupt"):
                    verify(path, "validation", self.validation, lock,
                           before["result_sha256"], before["ledger_sha256"])
                self.assertEqual(resources.read_bytes(), original)

    def test_coherent_local_rehash_cannot_replace_prior_independent_anchor(self):
        # A synthetic test mutates only our temporary fixture database and exports.
        # It updates every local checksum to emulate coherent state substitution.
        from engineering.research_validation import ledger, runner
        from engineering.research_validation.design import canonical, digest
        from engineering.research_validation.datasets import load_plan, load_partition
        path, lock = self.lock("coherent")
        before = run(path, "validation", self.validation, lock, self.adapter, max_units=1)
        anchor = checkpoint_anchor(before)
        _, plan, variations = load_plan(path, lock)
        snapshot = load_partition(self.validation, "validation", plan, variations)
        db = sqlite3.connect(path / "validation/raw/units.sqlite3")
        try:
            replacement = canonical({"metrics": {"injected": 999}})
            result_hash = digest(replacement)
            with db:
                db.execute("UPDATE results SET payload=?,result_sha256=? WHERE ordinal=0",
                           (replacement, result_hash))
                db.execute("UPDATE events SET result_sha256=? WHERE status='success' AND ordinal=0",
                           (result_hash,))
                head = ledger.genesis(lock, "validation", 8)
                for row in db.execute("""SELECT id,attempt_id,ordinal,status,elapsed_ns,reason,result_sha256
                                         FROM events ORDER BY id""").fetchall():
                    head = digest(canonical([head, list(row)]))
                    db.execute("UPDATE events SET chain_sha256=? WHERE id=?", (head, row[0]))
                db.execute("UPDATE metadata SET value=? WHERE name='ledger_sha256'", (head,))
            meta = {"format": runner._CHECKPOINT_FORMAT, "lock": lock,
                    "partition": "validation", "expected_units": "8"}
            state = ledger.audit(db, meta, ledger.genesis(lock, "validation", 8), 8)
            fabricated = runner._summary(db, plan, "validation", snapshot, variations, lock, state)
            runner._artifacts(path / "validation", db, fabricated)
        finally:
            db.close()
        self.assertNotEqual(fabricated["result_sha256"], before["result_sha256"])
        self.assertEqual(report(path, "validation", self.validation, lock)["result_sha256"],
                         fabricated["result_sha256"])
        with self.assertRaisesRegex(FrameworkError, "external anchor"):
            verify(path, "validation", self.validation, lock, anchor["result_sha256"],
                   anchor["ledger_sha256"])
        # Even self-consistent local artifacts cannot be substituted for the retained receipt.
        with self.assertRaisesRegex(FrameworkError, "independently retained"):
            run(path, "validation", self.validation, lock, self.adapter)
        for allow in (False, True):
            with self.assertRaisesRegex(FrameworkError, "prior anchor"):
                run(path, "validation", self.validation, lock, self.adapter,
                    previous_checkpoint=anchor, allow_unanchored_recovery=allow)
        self.assertEqual(report(path, "validation", self.validation, lock)["result_sha256"],
                         fabricated["result_sha256"])

    def test_interrupt_ahead_of_saved_anchor_cannot_be_promoted_to_trusted(self):
        path, lock = self.lock("prefix")
        first = run(path, "validation", self.validation, lock, self.adapter, max_units=1)
        anchor = checkpoint_anchor(first)
        program = """import os,sys,json
from engineering.research_validation import Adapter, run
def invoke(unit):
    if unit.ordinal == 2:
        os._exit(78)
    return {"y": unit.payload.get("x", -1), "index": unit.ordinal}
run(sys.argv[1], "validation", sys.argv[2], sys.argv[3],
    Adapter("dummy", "fixtures-v1", invoke), workers=1, batch_size=1,
    previous_checkpoint=json.loads(sys.argv[4]))
"""
        child = subprocess.run([sys.executable, "-c", program, str(path), str(self.validation),
                                lock, json.dumps(anchor)], timeout=20)
        self.assertEqual(child.returncode, 78)
        observed = report(path, "validation", self.validation, lock)
        self.assertEqual(observed["completed"], 2)
        self.assertFalse(observed["trusted_complete"])
        with self.assertRaisesRegex(FrameworkError, "not a prior execution receipt"):
            checkpoint_anchor(observed)
        with self.assertRaisesRegex(FrameworkError, "restricted recovery"):
            run(path, "validation", self.validation, lock, self.adapter, previous_checkpoint=anchor)
        recovered = run(path, "validation", self.validation, lock, self.adapter,
                        previous_checkpoint=anchor, allow_unanchored_recovery=True)
        self.assertEqual(recovered["status"], "complete-unanchored")
        self.assertFalse(recovered["trusted_complete"])
        self.assertEqual(verify(path, "validation", self.validation, lock,
                                recovered["result_sha256"], recovered["ledger_sha256"]), recovered)
        again = run(path, "validation", self.validation, lock, self.adapter,
                    previous_checkpoint=checkpoint_anchor(recovered))
        self.assertFalse(again["trusted_complete"])

    def test_git_discovery_fails_closed_when_unavailable(self):
        from engineering.research_validation.datasets import external_path
        nested = self.root / "nested-git"
        nested.mkdir()
        subprocess.run(["git", "init", "-q", str(nested)], check=True)
        with patch.dict(os.environ, {"PATH": str(self.root / "no-bin")}):
            with self.assertRaisesRegex(FrameworkError, "outside"):
                external_path(nested / "data")
            with self.assertRaisesRegex(FrameworkError, "cannot verify"):
                external_path(self.root / "unverified")
            with self.assertRaisesRegex(FrameworkError, "outside"):
                write_fixture_dataset(nested / "data", [{"id": "test", "payload": {}}])
        self.assertFalse((nested / "data").exists())

    def test_zero_byte_recovery_and_interrupted_initialization(self):
        path, lock = self.lock("empty")
        raw = path / "validation/raw"
        raw.mkdir(parents=True)
        (raw / "units.sqlite3").touch()
        with self.assertRaisesRegex(FrameworkError, "empty checkpoint"):
            run(path, "validation", self.validation, lock, self.adapter)
        recovered = run(path, "validation", self.validation, lock, self.adapter,
                        allow_unanchored_recovery=True)
        self.assertEqual(recovered["status"], "complete-unanchored")
        self.assertFalse(recovered["trusted_complete"])
        path, lock = self.lock("atomic")
        program = """import os,sys
from pathlib import Path
from engineering.research_validation import Adapter, run
from engineering.research_validation import runner
original=runner.os.replace
def interrupt(src,dst):
    if Path(dst).name=="units.sqlite3":
        os._exit(79)
    return original(src,dst)
runner.os.replace=interrupt
run(sys.argv[1], "validation", sys.argv[2], sys.argv[3],
    Adapter("dummy", "fixtures-v1", lambda unit: {"index":unit.ordinal}))
"""
        child = subprocess.run([sys.executable, "-c", program, str(path), str(self.validation),
                                lock], timeout=20)
        self.assertEqual(child.returncode, 79)
        self.assertFalse((path / "validation/raw/units.sqlite3").exists())
        finished = run(path, "validation", self.validation, lock, self.adapter)
        self.assertEqual(finished["status"], "complete")
        self.assertTrue(finished["trusted_complete"])

    def test_cli_through_entry_point(self):
        scratch = self.root / "demo"
        proc = subprocess.run([sys.executable, "-m", "engineering.research_validation", "demo",
                               "--out", str(scratch)], capture_output=True, text=True, check=True)
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["completed"], 4)
        proof = report(scratch / "plan", "validation", scratch / "datasets/validation.jsonl",
                       result["lock_sha256"])
        self.assertEqual(proof["status"], "complete-unverified")
        self.assertFalse(proof["trusted_complete"])
        with self.assertRaisesRegex(FrameworkError, "not a prior execution receipt"):
            checkpoint_anchor(proof)
        self.assertEqual(result["scope"], "engineering-fixture")


class WorkflowContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[3]
        cls.workflow = (root / ".github/workflows/mqg-rvc.yml").read_text(encoding="utf-8")

    @staticmethod
    def _evaluate(expression, values):
        # Interpret only the small boolean subset used by our workflow conditions.
        # No arbitrary expression evaluation or execution of a candidate workflow.
        for name, value in values.items():
            expression = expression.replace(name, repr(value))
        expression = (expression.replace("always()", "True").replace("&&", " and ")
                      .replace("||", " or ").replace("!", " not "))
        node = ast.parse(expression.strip(), mode="eval").body

        def walk(item):
            if isinstance(item, ast.Constant):
                return item.value
            if isinstance(item, ast.BoolOp):
                values = [walk(value) for value in item.values]
                if isinstance(item.op, ast.And):
                    return all(values)
                if isinstance(item.op, ast.Or):
                    return any(values)
            if isinstance(item, ast.UnaryOp) and isinstance(item.op, ast.Not):
                return not walk(item.operand)
            if isinstance(item, ast.Compare) and len(item.ops) == len(item.comparators) == 1:
                if isinstance(item.ops[0], ast.Eq):
                    return walk(item.left) == walk(item.comparators[0])
            raise AssertionError(f"unrecognized workflow condition: {ast.dump(item)}")
        return walk(node)

    def _condition(self, job, values):
        block = self.workflow.split(f"  {job}:\n", 1)[1]
        expression = re.search(r"if: >-\s*\$\{\{(.*?)\}\}", block, re.S).group(1)
        return self._evaluate(" ".join(expression.split()), values)

    def test_actual_workflow_conditions_require_dev_and_fail_closed(self):
        trigger = self.workflow.split("  pull_request:\n", 1)[1].split("  push:\n", 1)[0]
        self.assertNotIn("paths:", trigger)
        self.assertIn("'research-validation/dev'", trigger)
        self.assertIn("'release/**'", trigger)
        self.assertIn("edited", trigger)
        push = self.workflow.split("  push:\n", 1)[1].split("\npermissions:", 1)[0]
        for path in (".github/workflows/mqg-rvc.yml", ".github/workflows/research-validation.yml"):
            self.assertIn(f"      - '{path}'", push)
        self.assertIn('test "$FIXTURE_RESULT" = success', self.workflow)

        def route(event, target, source, scope, relevant):
            values = {"github.event_name": event, "github.base_ref": target,
                      "github.head_ref": source, "needs.release-scope.result": scope,
                      "needs.release-scope.outputs.relevant": relevant}
            return (self._condition("engineering-fixtures", values),
                    self._condition("research-validation-gate", values))
        # All dev PRs including pure main sync and direct release integration.
        self.assertEqual(route("pull_request", "research-validation/dev", "main", "skipped", ""),
                         (True, True))
        self.assertEqual(route("pull_request", "research-validation/dev", "task", "skipped", ""),
                         (True, True))
        self.assertEqual(route("pull_request", "release/v0.0.4", "research-validation/dev", "skipped", ""),
                         (True, True))
        self.assertEqual(route("push", "", "", "skipped", ""), (True, True))
        self.assertEqual(route("pull_request", "release/v0.0.4", "CORE/dev", "success", "1"),
                         (True, True))
        self.assertEqual(route("pull_request", "release/v0.0.4", "CORE/dev", "success", "0"),
                         (False, False))
        # Missing, malformed or ambiguous output is never a silently skipped gate.
        for invalid in ("", "true", "false", "TRUE", "FALSE", "00", "01", "unknown"):
            with self.subTest(output=invalid):
                self.assertEqual(route("pull_request", "release/v0.0.4", "CORE/dev", "success", invalid),
                                 (False, True))
        for status in ("failure", "cancelled", "skipped"):
            self.assertEqual(route("pull_request", "release/v0.0.4", "CORE/dev", status, ""),
                             (False, True))

    def test_actual_scope_script_with_relevant_dependency_and_unrelated_git_diffs(self):
        body = self.workflow.split("  release-scope:\n", 1)[1].split("  engineering-fixtures:\n", 1)[0]
        script = dedent(body.split("        run: |\n", 1)[1])
        # Positive and negative cases use a real local Git graph, including the
        # dynamic frozen fixture and baseline dependencies of ENG replay.
        cases = (
            ("docs/unrelated.md", "modify", False),
            ("engineering/model_contract.py", "modify", True),
            ("engineering/research_validation/fixture.py", "modify", True),
            ("engineering/research_validation/fixture.py", "rename", True),
            (".github/workflows/research-validation.yml", "modify", True),
            (".github/workflows/mqg-rvc.yml", "modify", True),
            (".github/workflows/research-validation.yml", "rename", True),
            (".github/workflows/mqg-rvc.yml", "rename", True),
            ("docs/research-validation-infrastructure.md", "modify", True),
            ("engineering/__init__.py", "modify", True),
            ("engineering/eng_v002.py", "modify", True),
            ("engineering/engine_input.py", "modify", True),
            ("engineering/model_contract_test.py", "modify", True),
            ("engineering/v003_registry_test.py", "modify", True),
            ("engineering/v003_platform_test.py", "modify", True),
            ("research/IRRM/proposals/RP-004/v0.3/irrm_engine.py", "modify", True),
            ("research/IRRM/proposals/RP-004/v0.3/baseline/fixed.md", "modify", True),
            ("research/IRRM/proposals/RP-004/v0.3/example/archive.json", "modify", True),
            ("research/IRRM/proposals/RP-004/v0.3/example/archive.sha256", "modify", True),
            ("research/IRRM/proposals/RP-004/v0.3/example/result.json", "modify", True),
            ("research/IRRM/proposals/RP-004/v0.3/example/trust_fixture.json", "modify", True),
            ("research/IRRM/proposals/RP-005/v0.4/pilot.py", "modify", True),
            ("research/IRRM/proposals/RP-005/v0.4/baseline/irrm_engine.py", "modify", True),
            ("research/IRRM/proposals/RP-005/v0.4/baseline/baseline/M1_validation.py", "modify", True),
            ("research/IRRM/proposals/RP-004/v0.3/example/case.json", "modify", False),
            ("research/IRRM/proposals/RP-005/v0.4/baseline/unused.md", "modify", False),
            ("research/IRRM/proposals/RP-005/v0.4/baseline/baseline/unused.md", "modify", False),
            ("proposals/RP-004/v0.3/irrm_engine.py", "modify", True),
            ("proposals/RP-004/v0.3/baseline/fixed.md", "modify", True),
            ("proposals/RP-004/v0.3/example/archive.json", "modify", True),
            ("proposals/RP-004/v0.3/example/archive.sha256", "modify", True),
            ("proposals/RP-004/v0.3/example/result.json", "modify", True),
            ("proposals/RP-004/v0.3/example/trust_fixture.json", "modify", True),
            ("proposals/RP-005/v0.4/pilot.py", "modify", True),
            ("proposals/RP-005/v0.4/baseline/irrm_engine.py", "modify", True),
            ("proposals/RP-005/v0.4/baseline/baseline/M1_validation.py", "modify", True),
            ("proposals/RP-004/v0.3/example/case.json", "modify", False),
            ("proposals/RP-005/v0.4/baseline/unused.md", "modify", False),
            ("proposals/RP-005/v0.4/baseline/baseline/unused.md", "modify", False),
            ("engineering/research_validation_lookalike.py", "modify", False),
        )
        with TemporaryDirectory(prefix="mria-scope-graph-") as temp:
            location = Path(temp)
            repo = location / "repo"
            repo.mkdir()
            def git(*args):
                return subprocess.check_output(
                    ["git", "-c", "user.name=清然", "-c", "user.email=github@qingran.vip",
                     "-c", "commit.gpgsign=false", *args], cwd=repo, encoding="utf-8").strip()
            git("init", "-q")
            for file, _, _ in cases:
                path = repo / file
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("local fixture", encoding="utf-8")
            git("add", ".")
            git("commit", "-qm", "local routing fixture base")
            base = git("rev-parse", "HEAD")
            for index, (file, mode, expected) in enumerate(cases):
                with self.subTest(file=file, mode=mode):
                    git("switch", "-q", "--detach", base)
                    if mode == "rename":
                        git("mv", file, "docs/moved-other.md")
                    else:
                        (repo / file).write_text(f"local change {index}", encoding="utf-8")
                    git("add", "-A")
                    git("commit", "-qm", "local routing fixture delta")
                    head = git("rev-parse", "HEAD")
                    tree = git("rev-parse", "HEAD^{tree}")
                    merge = git("commit-tree", tree, "-p", base, "-p", head,
                                "-m", "LOCAL TEST ONLY synthetic trial")
                    git("switch", "-q", "--detach", merge)
                    event = location / "event.json"
                    event.write_text(json.dumps({"pull_request": {"base": {"sha": base},
                                                                   "head": {"sha": head}}}),
                                     encoding="utf-8")
                    output = location / "output"
                    output.unlink(missing_ok=True)
                    env = {**os.environ, "GITHUB_EVENT_PATH": str(event), "GITHUB_SHA": merge,
                           "GITHUB_OUTPUT": str(output)}
                    subprocess.run([sys.executable, "-c", script], cwd=repo, env=env,
                                   check=True, timeout=40)
                    self.assertEqual(output.read_text(encoding="utf-8").strip(), f"relevant={int(expected)}")
                    if not index:
                        rejected = subprocess.run([sys.executable, "-c", script], cwd=repo,
                                                  env={**env, "GITHUB_SHA": head},
                                                  capture_output=True, timeout=40)
                        self.assertNotEqual(rejected.returncode, 0)
                        self.assertIn(b"cannot establish exact", rejected.stderr)


if __name__ == "__main__":
    unittest.main()
