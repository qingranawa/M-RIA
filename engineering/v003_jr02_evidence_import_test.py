"""Synthetic-only tests for JR02 portable receipt import."""
import base64
import copy
import hashlib
import json
import subprocess
import sys
import unittest

from engineering import jr02_resource_reconciliation as ledger
from engineering import v003_jr02_evidence_import as importer


AS_OF = "2026-12-24T23:59:59Z"


def envelope(document):
    raw = json.dumps(document, ensure_ascii=False, sort_keys=True).encode()
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "content_b64": base64.b64encode(raw).decode("ascii"),
    }


def source(kind, record):
    return {
        "kind": kind, "ref": "SYNTHETIC-SOURCE-NOT-A-REAL-RECEIPT",
        "artifact_sha256": hashlib.sha256(kind.encode()).hexdigest(),
        "record_id": record,
    }


def activity(identifier, workflow="luna_execution", seconds=60,
             start="2026-12-06T08:00:00Z", end="2026-12-06T08:02:00Z",
             method="measured", kind="activity_meter", purpose="synthetic"):
    return {"format": "jr02-activity-receipt-v1", "purpose": purpose,
            "source": source(kind, identifier),
            "activity": {"id": identifier, "workflow": workflow,
                         "session": "SYNTHETIC-ONLY-" + workflow,
                         "task": "DO-NOT-ECHO-TEST-DATA",
                         "input_sha256": "a" * 64, "start_utc": start,
                         "end_utc": end, "charged_seconds": seconds,
                         "method": method}}


def coverage(workflow, ids, as_of=AS_OF):
    return {"format": "jr02-coverage-receipt-v1", "purpose": "synthetic",
            "source": source("lane_audit", workflow),
            "coverage": {"workflow": workflow, "as_of_utc": as_of,
                         "activity_ids": ids}}


def pack(*documents):
    return {"format": "jr02-evidence-pack-v1", "purpose": "synthetic",
            "as_of_utc": AS_OF, "receipts": [envelope(doc) for doc in documents]}


def encode(bundle):
    return json.dumps(bundle, sort_keys=True).encode()


class EvidenceImportTest(unittest.TestCase):
    def run_pack(self, *docs):
        return importer.reconcile_pack(encode(pack(*docs)))

    def test_fully_closed_pack_reuses_ledger_and_never_authorizes(self):
        docs = [activity("one"), activity("two", "sol_review", seconds=120,
                                        method="conservative_upper_bound", kind="task_active_segment")]
        docs += [coverage(w, {"luna_execution": ["one"], "sol_review": ["two"]}.get(w, []))
                 for w in ledger.WORKFLOWS]
        a = self.run_pack(*docs)
        b = self.run_pack(*reversed(docs))
        self.assertEqual(a["state"], "candidate_for_manual_review")
        self.assertEqual(a["claimed_total_seconds"], 180)
        self.assertEqual(a["balance_candidate_seconds"], ledger.CAP_SECONDS - 180)
        self.assertEqual(a["receipt_byte_integrity_count"], 6)
        self.assertEqual(a["source_origin_verified"], False)
        self.assertEqual(a["authorizes_continuation"], False)
        self.assertNotEqual(a["pack_sha256"], b.pop("pack_sha256"))
        a.pop("pack_sha256")
        self.assertEqual(a, b)

    def test_partial_and_unknown_balances_are_not_zero(self):
        unknown = self.run_pack()
        self.assertIsNone(unknown["recorded_subtotal_seconds"])
        self.assertEqual(unknown["uncovered_workflows"], list(ledger.WORKFLOWS))
        partial = self.run_pack(activity("one"), coverage("luna_execution", ["one"]))
        self.assertEqual(partial["recorded_subtotal_seconds"], 60)
        self.assertIsNone(partial["claimed_total_seconds"])
        self.assertIsNone(partial["balance_candidate_seconds"])
        self.assertIsNone(partial["workflow_subtotals_seconds"]["sol_review"])

    def test_source_and_measurement_basis_are_bound(self):
        for method, kind, seconds in [
            ("measured", "conversation_wall_clock", 60),
            ("measured", "task_active_segment", 60),
            ("conservative_upper_bound", "activity_meter", 120),
            ("conservative_upper_bound", "task_active_segment", 119),
            ("measured", "git_commit_timestamp", 60),
            ("measured", "tool_wait", 60),
        ]:
            with self.subTest(kind=kind, method=method, seconds=seconds):
                with self.assertRaises(ValueError):
                    self.run_pack(activity("one", seconds=seconds, method=method, kind=kind))

    def test_digest_mismatch_and_malformed_base64_fail_closed(self):
        for field, value in [("sha256", "0" * 64), ("content_b64", "AA==="),
                             ("content_b64", "bad data")]:
            b = pack(activity("one"))
            b["receipts"][0][field] = value
            with self.assertRaises(ValueError):
                importer.reconcile_pack(encode(b))

    def test_duplicate_activity_and_same_source_record_cannot_be_billed_twice(self):
        first = activity("one")
        second = activity("two", "sol_review")
        second["source"]["record_id"] = first["source"]["record_id"]
        second["source"]["ref"] = "same original, renamed export"
        different_digest = copy.deepcopy(second)
        different_digest["source"]["ref"] = first["source"]["ref"]
        different_digest["source"]["artifact_sha256"] = "1" * 64
        duplicate_id = activity("one", "sol_review")
        duplicate_id["source"]["record_id"] = "another-record"
        for duplicate in (first, second, different_digest, duplicate_id):
            with self.subTest(duplicate=duplicate["source"]["ref"]):
                with self.assertRaises(ValueError):
                    self.run_pack(first, duplicate)

    def test_coverage_must_close_exact_lane_at_exact_cutoff(self):
        first = activity("one")
        for invalid in (
            coverage("luna_execution", []),
            coverage("luna_execution", ["one", "one"]),
            coverage("luna_execution", ["one", "not-imported"]),
            coverage("sol_review", ["one"]),
            coverage("luna_execution", ["one"], "2026-12-23T23:59:59Z"),
        ):
            with self.subTest(coverage=invalid["coverage"]):
                with self.assertRaises(ValueError):
                    self.run_pack(first, invalid)
        second = coverage("luna_execution", ["one"])
        third = copy.deepcopy(second)
        third["source"]["record_id"] = "other-coverage-claim"
        with self.assertRaises(ValueError):
            self.run_pack(first, second, third)

    def test_purposes_must_match_and_private_does_not_verify_origin(self):
        with self.assertRaises(ValueError):
            self.run_pack(activity("one", purpose="private_reconciliation"))
        b = pack()
        b["purpose"] = "private_reconciliation"
        b["receipts"] = [envelope(activity("one", purpose="private_reconciliation"))]
        result = importer.reconcile_pack(encode(b))
        self.assertFalse(result["source_origin_verified"])
        self.assertFalse(result["authorizes_continuation"])

    def test_interval_must_be_after_opening_bounded_and_non_overlapping(self):
        for item in (
            activity("one", start="2026-12-06T07:17:32Z", end="2026-12-06T07:19:00Z"),
            activity("one", end="2026-12-25T00:00:00Z"),
            activity("one", seconds=True),
            activity("one", seconds=121),
        ):
            with self.assertRaises(ValueError):
                self.run_pack(item)
        with self.assertRaises(ValueError):
            self.run_pack(activity("one"), activity("two"))

    def test_role_mismatch_invalidates_even_complete_coverage(self):
        for row in (
            activity("misdated", "dot_execution"),
            activity("misdated", "luna_execution",
                     start="2026-12-14T08:21:41Z", end="2026-12-14T08:22:42Z"),
        ):
            lane = row["activity"]["workflow"]
            proofs = [coverage(w, ["misdated"] if w == lane else []) for w in ledger.WORKFLOWS]
            with self.subTest(lane=lane):
                with self.assertRaises(ValueError):
                    self.run_pack(row, *proofs)

    def test_at_and_above_shared_cap_reported_without_candidate_balance(self):
        args = {"start": "2026-12-06T08:00:00Z", "end": "2026-12-07T08:00:00Z"}
        for charge, state in ((ledger.CAP_SECONDS, "at_cap"), (ledger.CAP_SECONDS + 1, "above_cap")):
            result = self.run_pack(activity("cap", seconds=charge, **args))
            self.assertEqual(result["state"], state)
            self.assertIsNone(result["balance_candidate_seconds"])
            self.assertFalse(result["authorizes_continuation"])

    def test_invalid_json_resource_bounds_and_unexpected_fields(self):
        extra = pack()
        extra["authorizes_continuation"] = True
        duplicate_inner = b'{"format":"hidden","format":"jr02-activity-receipt-v1"}'
        inner = pack()
        inner["receipts"] = [{"sha256": hashlib.sha256(duplicate_inner).hexdigest(),
                              "content_b64": base64.b64encode(duplicate_inner).decode()}]
        for raw in (encode(extra), b'{"a":NaN}', b'{"a":1,"a":1}', b"\xff",
                    b"[" * 1600 + b"]" * 1600, b" " * (importer.MAX_PACK_BYTES + 1),
                    encode(inner)):
            with self.assertRaises(ValueError):
                importer.reconcile_pack(raw)

    def test_cli_has_stdout_candidate_and_no_private_echo_on_error(self):
        def run(data):
            return subprocess.run([sys.executable, "-B", "-m", "engineering.v003_jr02_evidence_import"],
                                  input=data, capture_output=True, check=False)
        ok = run(encode(pack(activity("one"))))
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(ok.stderr, b"")
        self.assertEqual(json.loads(ok.stdout)["state"], "incomplete")
        self.assertNotIn(b"DO-NOT-ECHO", ok.stdout)
        bad = run(encode(pack(activity("one", workflow="DO-NOT-ECHO-private"))))
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(bad.stdout, b"")
        self.assertNotIn(b"DO-NOT-ECHO", bad.stderr)


def load_tests(loader, standard_tests, pattern):
    # Include the non-operational replay evidence checker in the existing
    # JR02_EVIDENCE regression lane, without changing its scope or thresholds.
    from engineering import jr02_replay_evidence_candidate_test
    standard_tests.addTests(loader.loadTestsFromModule(jr02_replay_evidence_candidate_test))
    return standard_tests


if __name__ == "__main__":
    unittest.main()
