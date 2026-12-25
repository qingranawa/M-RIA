"""Administrative accounting regressions; all inputs are synthetic."""
import hashlib
import json
import subprocess
import sys
import unittest


LANES = ("luna_execution", "sol_review", "dot_execution", "dot_review")


def manifest(complete=False):
    return {
        "format": "jr02-resource-v1",
        "purpose": "synthetic",
        "as_of_utc": "2030-01-02T00:00:00Z",
        "coverage_evidence": {
            lane: "synthetic-coverage-" + lane if complete else None for lane in LANES
        },
        "activities": [],
    }


def entry(lane="luna_execution", number=1, seconds=60):
    day = "2026-12-14" if lane.startswith("dot_") else "2026-12-06"
    return {
        "id": f"synthetic-{number}", "workflow": lane, "session": f"example-{lane}",
        "task": "synthetic administrative fixture", "input_sha256": "0"*64,
        "start_utc": day + "T09:00:00Z", "end_utc": day + "T09:02:00Z",
        "charged_seconds": seconds, "method": "measured", "evidence": "synthetic-receipt",
    }


class ResourceReconciliationTest(unittest.TestCase):
    def run_tool(self, data):
        raw = data if isinstance(data, str) else json.dumps(data)
        cmd = [sys.executable, "-I", "-S", "-B"]
        if sys.flags.optimize == 2:
            cmd.append("-OO")
        cmd += ["engineering/jr02_resource_reconciliation.py"]
        return subprocess.run(cmd, input=raw, capture_output=True, encoding="utf-8")

    def output(self, data):
        result = self.run_tool(data)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        output = json.loads(result.stdout)
        self.assertFalse(output["authorizes_continuation"])
        return output

    def test_incomplete_coverage_never_becomes_zero_or_remaining(self):
        data = manifest()
        data["coverage_evidence"]["luna_execution"] = "synthetic-complete-luna"
        data["activities"] = [entry()]
        out = self.output(data)
        self.assertEqual(out["state"], "incomplete")
        self.assertEqual(out["uncovered_workflows"], list(LANES[1:]))
        self.assertEqual(out["recorded_subtotal_seconds"], 60)
        self.assertIsNone(out["claimed_total_seconds"])
        self.assertIsNone(out["balance_candidate_seconds"])
        self.assertEqual(out["manifest_sha256"], hashlib.sha256(json.dumps(data).encode()).hexdigest())

    def test_empty_uncovered_receipts_are_unknown_not_zero(self):
        data = manifest()
        out = self.output(data)
        self.assertIsNone(out["recorded_subtotal_seconds"])
        self.assertEqual(out["workflow_subtotals_seconds"], dict.fromkeys(LANES))
        data["coverage_evidence"]["dot_review"] = "synthetic-confirmed-zero"
        out = self.output(data)
        self.assertEqual(out["workflow_subtotals_seconds"]["dot_review"], 0)
        self.assertIsNone(out["claimed_total_seconds"])

    def test_four_lanes_and_parallel_time_are_summed(self):
        data = manifest(True)
        data["activities"] = [entry(lane, i, (i+1)*20) for i, lane in enumerate(LANES)]
        out = self.output(data)
        self.assertEqual(out["state"], "candidate_for_manual_review")
        self.assertEqual(out["purpose"], "synthetic")
        self.assertEqual(out["claimed_total_seconds"], 200)
        self.assertEqual(out["balance_candidate_seconds"], 16*3600 - 200)
        self.assertEqual(out["workflow_subtotals_seconds"], dict(zip(LANES, [20, 40, 60, 80])))

    def test_equal_cap_and_above_cap(self):
        for seconds, state, balance in [(57600, "at_cap", 0), (57601, "above_cap", -1)]:
            with self.subTest(seconds=seconds):
                data = manifest(True)
                item = entry(seconds=seconds)
                item["end_utc"] = "2026-12-07T09:00:00Z"
                data["activities"] = [item]
                out = self.output(data)
                self.assertEqual(out["state"], state)
                self.assertEqual(out["balance_candidate_seconds"], balance)

    def test_incomplete_above_cap_still_flags_subtotal(self):
        data = manifest()
        item = entry(seconds=57601)
        item["end_utc"] = "2026-12-07T09:00:00Z"
        data["activities"] = [item]
        out = self.output(data)
        self.assertEqual(out["state"], "above_cap")
        self.assertIsNone(out["balance_candidate_seconds"])
        self.assertEqual(out["uncovered_workflows"], list(LANES))

    def test_workflow_coverage_is_required_and_cannot_be_empty(self):
        for value in [{}, None, dict(manifest()["coverage_evidence"], sol_review=" ")]:
            with self.subTest(value=value):
                data = manifest()
                data["coverage_evidence"] = value
                self.assertEqual(self.run_tool(data).returncode, 2)

    def test_estimate_requires_full_bounded_interval(self):
        data = manifest(True)
        item = entry()
        item["method"] = "conservative_upper_bound"
        data["activities"] = [item]
        self.assertEqual(self.run_tool(data).returncode, 2)
        item["charged_seconds"] = 120
        self.assertEqual(self.output(data)["claimed_total_seconds"], 120)

    def test_deduplicates_neither_ids_nor_overlapping_work(self):
        cases = [[entry(), entry("sol_review")], [entry(), entry(number=2)]]
        cross_lane = entry("sol_review", 2)
        cross_lane["session"] = entry()["session"]
        cases += [[entry(), cross_lane]]
        for activities in cases:
            with self.subTest(activities=activities):
                data = manifest(True)
                data["activities"] = activities
                result = self.run_tool(data)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_accepts_adjacent_intervals_for_one_workflow(self):
        data = manifest(True)
        next_entry = entry(number=2)
        next_entry["start_utc"] = "2026-12-06T09:02:00Z"
        next_entry["end_utc"] = "2026-12-06T09:03:00Z"
        data["activities"] = [next_entry, entry()]
        self.assertEqual(self.output(data)["claimed_total_seconds"], 120)

    def test_malformed_rows_are_rejected_without_echoing_receipts(self):
        for key, value in [("charged_seconds", True), ("charged_seconds", 0), ("charged_seconds", 121),
                           ("workflow", "unregistered"), ("input_sha256", "bad"),
                           ("evidence", ""), ("start_utc", "2030-01-01T00:00:00+00:00"),
                           ("end_utc", "2030-01-02T00:01:00Z"), ("method", "wall-clock")]:
            with self.subTest(field=key, value=value):
                data = manifest()
                item = entry()
                item[key] = value
                data["activities"] = [item]
                result = self.run_tool(data)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("synthetic-receipt", result.stderr)

    def test_rejects_activity_outside_the_workflow_assignment(self):
        cases = (
            ("luna_execution", "2026-12-06T07:17:32Z", "2026-12-06T07:18:32Z"),
            ("luna_execution", "2026-12-14T08:22:41Z", "2026-12-14T08:23:41Z"),
            ("sol_review", "2026-12-14T08:22:00Z", "2026-12-14T08:23:00Z"),
            ("dot_execution", "2026-12-06T08:00:00Z", "2026-12-06T08:01:00Z"),
            ("dot_review", "2026-12-14T08:22:40Z", "2026-12-14T08:23:40Z"),
        )
        for lane, start, end in cases:
            with self.subTest(lane=lane, start=start, end=end):
                data = manifest(True)
                row = entry(lane)
                row.update(start_utc=start, end_utc=end)
                data["activities"] = [row]
                result = self.run_tool(data)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("example-", result.stderr)

    def test_role_cutover_allows_adjacent_activities_without_losing_their_charge(self):
        data = manifest(True)
        before, after = entry("luna_execution", 1), entry("dot_execution", 2)
        before.update(start_utc="2026-12-14T08:21:41Z", end_utc="2026-12-14T08:22:41Z")
        after.update(start_utc="2026-12-14T08:22:41Z", end_utc="2026-12-14T08:23:41Z")
        data["activities"] = [before, after]
        self.assertEqual(self.output(data)["claimed_total_seconds"], 120)

    def test_duplicate_keys_nonfinite_and_self_authorization_are_rejected(self):
        data = manifest()
        data["authorizes_continuation"] = True
        cases = [data, '{"purpose":"synthetic","purpose":"private_reconciliation"}',
                 '{"charged_seconds":NaN}']
        for invalid in cases:
            with self.subTest(case=invalid):
                self.assertEqual(self.run_tool(invalid).returncode, 2)


if __name__ == "__main__":
    unittest.main()
