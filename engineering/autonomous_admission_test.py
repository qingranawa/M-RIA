import unittest
from unittest.mock import patch
from engineering.autonomous_admission import (AdmissionError, NS, PRE_DISPATCH, ROLES,
    ceiling_charge_seconds, inventory, latest_exit_ns, local_process_probe, mac_containment_probe)


class AdmissionTests(unittest.TestCase):
    def seat(self, **kwargs):
        return dict({"role": "execution", "session": "fixture-a", "lane": "fixture-a", "reserve": 5,
            "factor_numerator": 3, "factor_denominator": 2, "start_ns": 10*NS, "global_exit_ns": 100*NS}, **kwargs)

    def seats(self):
        return [self.seat(role=r, session="session-"+r, lane="lane-"+r) for r in sorted(ROLES)]

    def audit(self, seats=None, evidence=None):
        return inventory(role_caps={r: 5 for r in ROLES}, total_cap=30,
                         seats=self.seats() if seats is None else seats,
                         evidence={} if evidence is None else evidence)

    def test_deadline_truncation_not_roundup(self):
        self.assertEqual(latest_exit_ns(10*NS, 5, 3, 2, 100*NS), 13*NS)

    def test_global_deadline_earlier(self):
        self.assertEqual(latest_exit_ns(10*NS, 5, 3, 2, 12*NS), 12*NS)

    def test_fractional_factor_and_conservative_charge(self):
        self.assertEqual(ceiling_charge_seconds(2*NS+1, 3, 2), 4)
        self.assertEqual(ceiling_charge_seconds(NS+1, 1, 2), 1)

    def test_zero_factor_or_reservation_or_window_rejected(self):
        for args in ((0, 0, 1, 1, NS), (0, 1, 0, 1, NS), (0, 1, 1, 0, NS), (0, 1, 2, 1, NS), (NS, 1, 1, 1, NS)):
            with self.assertRaises(AdmissionError):
                latest_exit_ns(*args)

    def test_bool_float_reject(self):
        for val in (True, 1.0, -1):
            with self.assertRaises(AdmissionError):
                ceiling_charge_seconds(NS, val, 1)

    def test_no_unverified_factor_or_stop_claim(self):
        report = self.audit()
        self.assertEqual(report['status'], 'BLOCKED_MISSING_EVIDENCE')
        self.assertIn('factor', report['missing_pre_dispatch'])
        self.assertIn('termination-guarantee', report['missing_pre_dispatch'])
        self.assertFalse(report['dispatch_authorized'])

    def test_even_supplied_fabricated_shape_cannot_dispatch(self):
        report = self.audit(evidence={key: b'synthetic fixture' for key in PRE_DISPATCH})
        self.assertEqual(report['status'], 'AWAIT_EXTERNAL_VERIFICATION')
        self.assertFalse(report['dispatch_authorized'])
        self.assertFalse(report['atomic_reservation_performed'])
        self.assertFalse(report['factor_verified'])
        self.assertFalse(report['hard_stop_verified'])
        self.assertFalse(report['role_isolation_verified'])

    def test_exact_seat_shape_digest_changes_with_factor_and_deadline(self):
        seats = self.seats()
        a = self.audit(seats)
        seats[0]["factor_numerator"] = 2
        b = self.audit(seats)
        self.assertNotEqual(a["allocation_shape_sha256"], b["allocation_shape_sha256"])
        self.assertEqual(a["seat_deadlines_shape"][0]["latest_exit_ns"], 13*NS)

    def test_malformed_role_rejects(self):
        with self.assertRaises(AdmissionError):
            self.audit([self.seat(role=[])])

    def test_no_future_draft_as_precondition(self):
        report = self.audit(evidence={key: b'synthetic fixture' for key in PRE_DISPATCH})
        self.assertIn('sealed-drafts', report['post_execution_evidence_not_required_now'])
        with self.assertRaises(AdmissionError):
            self.audit(evidence={'sealed-drafts': b'fake future draft'})

    def test_role_limit(self):
        seats = self.seats()
        seats[0]["reserve"] = 6
        with self.assertRaises(AdmissionError):
            self.audit(seats)

    def test_same_role_rejected_even_unique_session_lane(self):
        with self.assertRaises(AdmissionError):
            self.audit([self.seat(), self.seat(session="fixture-b", lane="fixture-b")])

    def test_partial_plan_is_explicit_missing_seats(self):
        report = self.audit([self.seat()], evidence={key:b"fixture" for key in PRE_DISPATCH})
        self.assertEqual(report["status"], "BLOCKED_MISSING_SEATS")
        self.assertEqual(set(report["missing_roles"]), ROLES-{"execution"})
        self.assertFalse(report["dispatch_authorized"])

    def test_empty_plan_missing_all_seats(self):
        report = self.audit([], evidence={key:b"fixture" for key in PRE_DISPATCH})
        self.assertEqual(report["status"], "BLOCKED_MISSING_SEATS")
        self.assertEqual(set(report["missing_roles"]), ROLES)
        self.assertFalse(report["dispatch_authorized"])

    def test_six_role_plan_same_global_exit(self):
        report = self.audit(evidence={key:b"fixture" for key in PRE_DISPATCH})
        self.assertEqual(report["missing_roles"], [])
        self.assertEqual(len(report["seat_deadlines_shape"]), 6)
        self.assertEqual({s["global_exit_ns"] for s in report["seat_deadlines_shape"]}, {100*NS})
        self.assertFalse(report["dispatch_authorized"])

    def test_inconsistent_global_exit_rejected(self):
        seats = self.seats()
        seats[0]["global_exit_ns"] = 99*NS
        with self.assertRaises(AdmissionError):
            self.audit(seats)

    def test_noncanonical_identifiers_rejected(self):
        for key in ("session", "lane"):
            for bad in (" fixture", "fixture ", "a b", "猫", "", "a"*97):
                with self.subTest(key=key,bad=bad), self.assertRaises(AdmissionError):
                    self.audit([self.seat(**{key:bad})])

    def test_casefold_alias_rejected(self):
        with self.assertRaises(AdmissionError):
            self.audit([self.seat(), self.seat(role="evidence", session="FIXTURE-A", lane="fixture-b")])
        with self.assertRaises(AdmissionError):
            self.audit([self.seat(), self.seat(role="evidence", session="fixture-b", lane="FIXTURE-A")])

    def test_role_session_and_lane_reuse_reject(self):
        with self.assertRaises(AdmissionError):
            self.audit([self.seat(), self.seat(role='evidence', lane='fixture-b')])
        with self.assertRaises(AdmissionError):
            self.audit([self.seat(), self.seat(role='evidence', session='fixture-b')])

    def test_invalid_total_caps(self):
        with self.assertRaises(AdmissionError):
            inventory(role_caps={r:5 for r in ROLES}, total_cap=29, seats=[self.seat()], evidence={})

    def test_unavailable_platform_is_not_admitted(self):
        with patch("engineering.autonomous_admission.sys.platform", "not-darwin"):
            report = mac_containment_probe()
        self.assertEqual(report["status"], "UNAVAILABLE")
        self.assertFalse(report["dot_or_model_termination_verified"])

    def test_observed_process_exit_not_platform_hard_stop(self):
        report = local_process_probe()
        self.assertTrue(report['timeout_observed'])
        self.assertTrue(report['process_exit_observed'])
        self.assertFalse(report['dot_or_model_termination_verified'])
        self.assertFalse(report['absolute_hard_deadline_guaranteed'])
        self.assertFalse(report['actual_science_meter_receipt'])


if __name__ == '__main__':
    unittest.main()
