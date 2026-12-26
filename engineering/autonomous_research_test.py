"""Engineering fixtures only: test prospective shared-budget orchestration."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from engineering.autonomous_research import LedgerError, ResearchLedger

NS = 1_000_000_000
AUTHORITY = b"synthetic authority artifact; not actual authorization"
PROTOCOL = "a" * 40
INPUTS = {
    "design": b"synthetic preregistration",
    "adapter": b"synthetic adapter version",
    "input": b"synthetic input",
}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite3"
        self.ledger, self.head = ResearchLedger.create(
            self.path, batch="test-batch", budget_seconds=10, authority=AUTHORITY,
            legacy_accounting="unverified")
        self.originals = INPUTS.copy()
        for source, kind in (("design", "plan"), ("adapter", "adapter"), ("input", "synthetic-input")):
            self.head = self.ledger.register(self.head, source=source, kind=kind,
                                             content=INPUTS[source])
        self.head = self.ledger.plan(self.head, plan="study", mode="engineering-fixture",
                                     protocol_commit=PROTOCOL, design="design", adapter="adapter",
                                     inputs=["input"])

    def status(self):
        return self.ledger.status(self.head)

    def register(self, source, kind, content):
        self.head = self.ledger.register(self.head, source=source, kind=kind, content=content)
        self.originals[source] = content

    def reserve(self, run="first", lane="worker-a", seconds=4):
        self.head = self.ledger.reserve(self.head, run=run, plan="study", lane=lane,
                                        reserve_seconds=seconds)

    def action(self, run, action, *, started_ns=0):
        if action == "start":
            original, receipt = run+"-start-original", run+"-start-receipt"
            self.register(original, "start-original", ("synthetic start "+run).encode())
            self.register(receipt, "start-receipt", self.ledger.start_manifest(
                self.head, run=run, started_ns=started_ns, original=original))
            self.head = self.ledger.start(self.head, run=run, started_ns=started_ns,
                                          original=original, receipt=receipt)
        else:
            self.head = self.ledger.transition(self.head, run=run, action=action)

    def begin(self, run="first", lane="worker-a", seconds=4, *, started_ns=0):
        self.reserve(run, lane, seconds)
        self.action(run, "start", started_ns=started_ns)

    def prepare(self, run, intervals, *, outcome="settled", raw=None, finished_ns=None):
        original, meter, result, receipt = (run+"-"+suffix for suffix in
                                             ("meter-original", "meter", "result", "receipt"))
        self.register(original, "meter-original", raw if raw is not None else
                      ("synthetic meter trace for "+run).encode())
        if finished_ns is None:
            finished_ns = max(b for a, b in intervals)
        meter_bytes = self.ledger.meter_manifest(self.head, run=run, intervals=intervals,
                                                  finished_ns=finished_ns, original=original)
        self.register(meter, "meter-receipt", meter_bytes)
        if outcome == "settled":
            self.register(result, "result-artifact", ("synthetic output "+run).encode())
            receipt_bytes = self.ledger.execution_manifest(self.head, run=run, result=result)
            self.register(receipt, "execution-receipt", receipt_bytes)
        else:
            result, receipt = None, None
        return dict(run=run, outcome=outcome, finished_ns=finished_ns, intervals=intervals, meter=meter,
                    original=original, result=result, receipt=receipt)

    def settle(self, run, intervals, **kwargs):
        data = self.prepare(run, intervals, **kwargs)
        self.head = self.ledger.settle(self.head, **data)

    def test_legacy_unknown_not_zero_or_authority(self):
        result = self.status()
        self.assertEqual(result["legacy_accounting"], "unverified")
        self.assertEqual(result["available_seconds"], 10)
        self.assertFalse(result["scientific_acceptance"])
        self.assertFalse(result["authority_validated"])

    def test_complete_provenance_replay(self):
        self.begin()
        self.settle("first", [[0, NS], [5*NS, 6*NS+1]])
        status = self.status()
        self.assertEqual(status["charged_seconds"], 3)
        self.assertEqual(status["held_seconds"], 0)
        self.assertEqual(status["available_seconds"], 7)
        readback = ResearchLedger(self.path).verify_run(self.head, run="first",
            authority=AUTHORITY, sources=self.originals)
        self.assertTrue(readback["source_bytes_match"])
        self.assertFalse(readback["origin_authenticated"])
        self.assertFalse(readback["scientific_acceptance"])
        self.assertFalse(readback["measurement_validated"])

    def test_budget_lock_prevents_overcommit(self):
        self.reserve(seconds=8)
        with self.assertRaises(LedgerError):
            self.reserve("second", "worker-b", 3)
        self.assertEqual(self.status()["held_seconds"], 8)

    def test_reserved_cancel_releases_budget(self):
        self.reserve()
        self.action("first", "cancel")
        self.assertEqual(self.status()["available_seconds"], 10)

    def test_started_cannot_cancel(self):
        self.begin()
        with self.assertRaises(LedgerError):
            self.action("first", "cancel")
        self.assertEqual(self.status()["held_seconds"], 4)

    def test_unknown_consumption_stays_held(self):
        self.begin(seconds=7)
        self.action("first", "unknown")
        self.assertEqual(self.status()["held_seconds"], 7)
        self.assertEqual(self.status()["available_seconds"], 3)
        with self.assertRaises(LedgerError):
            self.reserve("second", "worker-b", 4)
        self.reserve("second", "worker-a", 2)
        with self.assertRaisesRegex(LedgerError, "lane"):
            self.action("second", "start")

    def test_unknown_can_reconcile_with_originals(self):
        self.begin(seconds=7)
        self.action("first", "unknown")
        self.settle("first", [[NS, 4*NS]])
        self.assertEqual(self.status()["charged_seconds"], 3)
        self.assertEqual(self.status()["held_seconds"], 0)

    def test_failed_attempt_still_charges(self):
        self.begin()
        self.settle("first", [[0, NS*2]], outcome="failed")
        self.assertEqual(self.status()["charged_seconds"], 2)
        self.assertEqual(self.status()["runs"]["first"], "failed")
        with self.assertRaisesRegex(LedgerError, "not successfully"):
            self.ledger.verify_run(self.head, run="first", authority=AUTHORITY, sources={})

    def test_run_overage_accounted(self):
        self.begin(seconds=3)
        self.settle("first", [[0, 12*NS]])
        state = self.status()
        self.assertEqual(state["charged_seconds"], 12)
        self.assertEqual(state["charged_overrun_seconds"], 2)
        self.assertEqual(state["available_seconds"], 0)
        with self.assertRaises(LedgerError):
            self.reserve("second", seconds=1)

    def test_reserved_encumbrance_overage_distinct(self):
        self.begin(seconds=3)
        self.reserve("second", "worker-b", 7)
        self.settle("first", [[0, 5*NS]])
        state = self.status()
        self.assertEqual(state["charged_overrun_seconds"], 0)
        self.assertEqual(state["encumbrance_overrun_seconds"], 2)
        with self.assertRaisesRegex(LedgerError, "overrun blocks"):
            self.action("second", "start")

    def test_nonoverlap_same_lane(self):
        self.begin(seconds=3)
        self.settle("first", [[0, NS]])
        self.begin("second", seconds=3, started_ns=NS)
        with self.assertRaisesRegex(LedgerError, "outside locked"):
            self.settle("second", [[NS//2, 2*NS]])

    def test_parallel_lanes_count_separately(self):
        self.begin(seconds=3)
        self.begin("second", lane="worker-b", seconds=3)
        self.settle("first", [[0, NS]])
        self.settle("second", [[0, NS]])
        self.assertEqual(self.status()["charged_seconds"], 2)

    def test_same_lane_cannot_start_twice(self):
        self.begin()
        self.reserve("second")
        with self.assertRaisesRegex(LedgerError, "lane"):
            self.action("second", "start")

    def test_aliased_meter_original_reuse_rejected(self):
        self.begin()
        self.settle("first", [[0, NS]], raw=b"same-original-meter")
        self.begin("second", "worker-b")
        with self.assertRaisesRegex(LedgerError, "already consumed"):
            self.settle("second", [[0, NS]], raw=b"same-original-meter")

    def test_meter_manifest_does_not_bind_altered_interval(self):
        self.begin()
        data = self.prepare("first", [[0, NS]], finished_ns=3*NS)
        data["intervals"] = [[0, 2*NS]]
        with self.assertRaisesRegex(LedgerError, "meter receipt"):
            self.ledger.settle(self.head, **data)

    def test_start_receipt_pins_prospective_timestamp(self):
        self.reserve()
        self.register("start-origin", "start-original", b"synthetic begin")
        self.register("start-receipt", "start-receipt", self.ledger.start_manifest(
            self.head, run="first", started_ns=NS, original="start-origin"))
        with self.assertRaisesRegex(LedgerError, "start receipt"):
            self.ledger.start(self.head, run="first", started_ns=0,
                              original="start-origin", receipt="start-receipt")

    def test_late_activity_outside_termination(self):
        self.begin()
        with self.assertRaisesRegex(LedgerError, "outside locked"):
            self.settle("first", [[0, 2*NS]], finished_ns=NS)

    def test_terminal_timestamp_change_breaks_receipt(self):
        self.begin()
        data = self.prepare("first", [[0, NS]], finished_ns=2*NS)
        data["finished_ns"] = 3*NS
        with self.assertRaisesRegex(LedgerError, "meter receipt"):
            self.ledger.settle(self.head, **data)

    def test_new_same_lane_start_cannot_predate_prior_end(self):
        self.begin()
        self.settle("first", [[0, NS]], finished_ns=2*NS)
        self.reserve("second", seconds=3)
        with self.assertRaisesRegex(LedgerError, "previous lane termination"):
            self.action("second", "start", started_ns=NS)

    def test_relabelled_execution_result_rejected(self):
        self.begin()
        data = self.prepare("first", [[0, NS]])
        self.register("other-result", "result-artifact", b"not registered in prior manifest")
        data["result"] = "other-result"
        with self.assertRaisesRegex(LedgerError, "execution receipt"):
            self.ledger.settle(self.head, **data)

    def test_invalid_or_overlapping_windows(self):
        self.begin()
        bad = ([[0, 0]], [[0, NS], [NS//2, 2*NS]], [[True, NS]])
        for invalid in bad:
            with self.subTest(intervals=invalid):
                original = f"meter-{len(self.originals)}"
                self.register(original, "meter-original", original.encode())
                meter = original+"-binding"
                self.register(meter, "meter-receipt", self.ledger.meter_manifest(
                    self.head, run="first", intervals=invalid, finished_ns=2*NS, original=original))
                with self.assertRaises(LedgerError):
                    self.ledger.settle(self.head, run="first", intervals=invalid, finished_ns=2*NS,
                        meter=meter, original=original, outcome="failed")

    def test_source_classification_is_pinned(self):
        self.register("private-observation", "restricted-data", b"dummy nonpublic placeholder")
        with self.assertRaisesRegex(LedgerError, "classification"):
            self.ledger.plan(self.head, plan="invalid", mode="simulation",
                protocol_commit=PROTOCOL, design="design", adapter="adapter",
                inputs=["private-observation"])
        with self.assertRaisesRegex(LedgerError, "duplicate identifier"):
            self.register("private-observation", "synthetic-input", b"relabeled")

    def test_immutable_plan_identifier(self):
        with self.assertRaisesRegex(LedgerError, "duplicate identifier"):
            self.ledger.plan(self.head, plan="study", mode="simulation",
                protocol_commit="b"*40, design="design", adapter="adapter", inputs=["input"])

    def test_corrupted_artifact_or_authority(self):
        self.begin()
        self.settle("first", [[0, NS]])
        modified = dict(self.originals, input=b"tampered")
        with self.assertRaisesRegex(LedgerError, "source artifact"):
            self.ledger.verify_run(self.head, run="first", authority=AUTHORITY, sources=modified)
        with self.assertRaisesRegex(LedgerError, "authority"):
            self.ledger.verify_run(self.head, run="first", authority=b"wrong", sources=self.originals)
        with self.assertRaisesRegex(LedgerError, "extraneous"):
            self.ledger.verify_run(self.head, run="first", authority=AUTHORITY, sources={})

    def test_body_hash_tamper_detected(self):
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE events SET payload=? WHERE sequence=2", (b"{}",))
        with self.assertRaises(LedgerError):
            self.status()

    def test_truncated_chain_detected_by_external_anchor(self):
        with sqlite3.connect(self.path) as db:
            db.execute("DELETE FROM events WHERE sequence=?", (self.head.sequence,))
        with self.assertRaisesRegex(LedgerError, "external receipt"):
            self.status()

    def test_other_valid_ledger_head_mismatch(self):
        foreign, anchor = ResearchLedger.create(Path(self.tmp.name)/"other.sqlite3",
            batch="foreign", budget_seconds=10, authority=AUTHORITY,
            legacy_accounting="unverified")
        with self.assertRaisesRegex(LedgerError, "external receipt"):
            foreign.status(self.head)
        self.assertEqual(foreign.status(anchor)["budget_seconds"], 10)

    def test_stale_writer_rejected(self):
        prior = self.head
        self.reserve()
        with self.assertRaisesRegex(LedgerError, "external receipt"):
            self.ledger.reserve(prior, run="second", plan="study", lane="worker-b",
                                reserve_seconds=4)

    def test_parallel_reservations_atomically_exclude_stale_head(self):
        prior = self.head
        def worker(i):
            try:
                return ResearchLedger(self.path).reserve(prior, run=f"run-{i}",
                    plan="study", lane=f"lane-{i}", reserve_seconds=8)
            except LedgerError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, [1, 2]))
        anchors = [x for x in results if x is not None]
        self.assertEqual(len(anchors), 1)
        self.head = anchors[0]
        self.assertEqual(self.status()["available_seconds"], 2)

    def test_existing_batch_never_overwritten(self):
        with self.assertRaises(FileExistsError):
            ResearchLedger.create(self.path, batch="different", budget_seconds=1000,
                                  authority=b"other", legacy_accounting="closed")
        self.assertEqual(self.status()["budget_seconds"], 10)

    def test_raw_inputs_not_in_database(self):
        self.assertNotIn(INPUTS["input"], self.path.read_bytes())

    def test_missing_plan_or_invalid_budget_not_admitted(self):
        with self.assertRaises(LedgerError):
            self.ledger.reserve(self.head, run="unknown", plan="no-plan", lane="worker-a",
                                reserve_seconds=3)
        with self.assertRaises(LedgerError):
            self.reserve(seconds=True)


if __name__ == "__main__":
    unittest.main()
