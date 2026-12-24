"""Behavioral checks for IRRM's isolated synthetic operation interface."""
import copy
import http.client
from html.parser import HTMLParser
from http.cookies import SimpleCookie
import threading
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import unittest

from engineering import v003_irrm as irrm
from engineering import v003_irrm_review_ui as ui

ROOT = Path(__file__).resolve().parent.parent


class FrozenReplay(unittest.TestCase):
    def test_frozen_archive_replays_precisely_and_exposes_real_rule(self):
        result = irrm.irrm_adapter({"operation": "explain", "fixture": "rp004-example"})
        self.assertEqual((result["H"], result["K"], result["FS"]), (1, -1, 1))
        self.assertEqual(result["gate_trace"]["H"][0], {"id": "H01", "state": 1, "fact": "H0", "requires": []})
        self.assertEqual(result["gate_trace"]["K"][-1],
                         {"id": "K03", "state": -1, "fact": "K2", "requires": ["population", "exposure"]})
        self.assertEqual(result["arms"]["A"]["iri_bounds"], ["555/8", "615/8"])
        self.assertEqual(result["arms"]["A"]["comparison"], "STRADDLES")
        self.assertEqual(result["arms"]["A"]["G1"], "D")
        self.assertEqual(result["arms"]["A"]["rule"], "DR03")
        self.assertEqual(result["arms"]["C"]["iri_bounds"], ["4075/64", "4675/64"])
        self.assertEqual(result["arms"]["D"]["calibration"], "UNCALIBRATED_DEMO")
        self.assertIn("S01", result["arms"]["B"]["unknown_indicators"])
        self.assertEqual(result["provenance"]["archive_sha256"],
                         "1dc71e6116e1afd8d75da3b3174e3c9808072b6fb1c7b1c20cf5a53dc12fe625")
        self.assertEqual(result["provenance"]["run_sha256"],
                         "094b2eae336dfa53588037306141727c10eb6a344bae5cace31496a4f80db616")
        self.assertEqual(result["status"], "SYNTHETIC_CANDIDATE_ONLY")
        self.assertIs(result["authorized_for_real_use"], False)
        self.assertIsNone(result["operational_arm"])

    def test_exact_threshold_edges_and_missing_are_distinct(self):
        for bounds, expected in ((("70", "70"), "AT_OR_ABOVE"),
                                 (("69", "70"), "STRADDLES"),
                                 (("208/3", "209/3"), "BELOW"),
                                 (None, "UNAVAILABLE")):
            self.assertEqual(irrm.interval_comparison(bounds, "70"), expected)
        with self.assertRaises(ValueError):
            irrm.interval_comparison(("71", "70"), "70")

    def test_sensitivity_replays_control_and_changed_annotation(self):
        result = irrm.irrm_adapter({"operation": "sensitivity", "fixture": "p01-misclassified"})
        self.assertEqual(result["annotation"]["fact_id"], "p-Q3")
        self.assertEqual(result["annotation"]["source_value"], 1)
        self.assertEqual(result["annotation"]["engine_annotation_value"], 0)
        self.assertEqual(result["p01_score_delta"], -1)
        self.assertEqual(result["threshold"], "70")
        self.assertIs(result["authorized_for_real_use"], False)
        self.assertEqual(result["arms"]["A"]["delta_lower"], "0")
        self.assertEqual(result["arms"]["A"]["delta_upper"], "0")
        self.assertIs(result["arms"]["A"]["decision_changed"], False)
        for name in "BCD":
            row = result["arms"][name]
            self.assertEqual((row["before"]["G1"], row["after"]["G1"]), ("A", "E"))
            self.assertLess(Fraction(row["delta_lower"]), 0)
            self.assertLess(Fraction(row["delta_upper"]), 0)
        self.assertNotEqual(result["provenance"]["baseline"]["run_sha256"],
                            result["provenance"]["misclassified"]["run_sha256"])


class Rehearsal(unittest.TestCase):
    def setUp(self):
        self.drill = irrm.ReviewDrill()
        self.model = "synthetic-calibration-model-1"
        self.reference = "synthetic-calibration-reference-1"
        self.validation = "synthetic-validation-model-1"
        self.case = "synthetic-calibration-case-01"
        self.other_case = "synthetic-validation-case-01"

    def test_assignment_scope_and_role_views(self):
        view = self.drill.view(self.model, self.case)
        self.assertIn(view["phase"], ("A", "B"))
        ref = self.drill.view(self.reference, self.case)
        self.assertEqual(ref["phase"], "REFERENCE")
        self.assertEqual(set(ref), {"case", "phase", "evidence", "status", "authorized_for_real_use"})
        self.assertEqual({row["case"] for row in self.drill.tasks(self.model)}, {self.case})
        with self.assertRaises(PermissionError):
            self.drill.view(self.reference, self.other_case)
        with self.assertRaises(PermissionError):
            self.drill.view(self.validation, self.case)
        with self.assertRaises(PermissionError):
            self.drill.summary(self.model)
        with self.assertRaises(PermissionError):
            self.drill.tasks("unrecognized")
        self.assertEqual(self.drill.summary(irrm.CUSTODIAN)["accepted"], 0)

    def test_first_submission_is_not_revealed_and_duplicate_cannot_advance(self):
        first = self.drill.view(self.model, self.case)
        opposite = "B" if first["phase"] == "A" else "A"
        with self.assertRaises(ValueError):
            self.drill.submit(self.model, self.case, opposite, "SUPPORT")
        with self.assertRaises(ValueError):
            self.drill.submit(self.model, self.case, first["phase"], "arbitrary observation")
        self.assertEqual(self.drill.view(self.model, self.case), first)
        self.drill.submit(self.model, self.case, first["phase"], "SUPPORT")
        second = self.drill.view(self.model, self.case)
        self.assertEqual(second["phase"], opposite)
        self.assertNotIn("SUPPORT", json.dumps(second))
        with self.assertRaises(ValueError):
            self.drill.submit(self.model, self.case, first["phase"], "OPPOSE")
        self.assertEqual(self.drill.view(self.model, self.case), second)
        self.drill.submit(self.model, self.case, opposite, "INSUFFICIENT")
        self.assertIsNone(self.drill.view(self.model, self.case))
        self.assertIsNotNone(self.drill.view(self.reference, self.case))

    def test_parallel_duplicate_is_not_accepted_twice(self):
        phase = self.drill.view(self.reference, self.case)["phase"]

        def submit():
            try:
                self.drill.submit(self.reference, self.case, phase, "INSUFFICIENT")
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(lambda _: submit(), range(2))), [False, True])
        self.assertEqual(self.drill.summary(irrm.CUSTODIAN)["accepted"], 1)

    def test_custodian_needs_complete_cohorts_before_sealing_only_rehearsal(self):
        with self.assertRaises(ValueError):
            self.drill.seal(irrm.CUSTODIAN)
        with self.assertRaises(PermissionError):
            self.drill.seal(self.model)
        self.assertIs(self.drill.summary(irrm.CUSTODIAN)["sealed"], False)
        report = irrm.irrm_adapter({"operation": "rehearse", "fixture": "rp005-complete"})
        self.assertEqual((report["expected"], report["accepted"], report["real_reviewers"]), (18, 18, 0))
        self.assertEqual(report["queues"]["calibration"]["accepted"], 9)
        self.assertEqual(report["queues"]["validation"]["accepted"], 9)
        self.assertEqual(set(report["queues"]["calibration"]["model_orders"]), {"AB", "BA"})
        self.assertIs(report["sealed"], True)
        self.assertIs(report["authorized_for_real_use"], False)
        self.assertIs(report["gj1_passed"], False)
        self.assertIs(report["m05e_started"], False)
        receipt = copy.deepcopy(report)
        digest = receipt.pop("receipt_sha256")
        data = json.dumps(receipt, ensure_ascii=True, allow_nan=False, sort_keys=True,
                          separators=(",", ":")).encode("ascii")
        self.assertEqual(sha256(data).hexdigest(), digest)


class EntryPoint(unittest.TestCase):
    def test_allowlist_rejects_private_input_and_mapping_subclasses(self):
        class Mapping(dict):
            pass

        for invalid in (None, [],
                        Mapping(operation="explain", fixture="rp004-example"),
                        {"operation": "explain", "fixture": "private.csv"},
                        {"operation": "explain", "fixture": []},
                        {"operation": "sensitivity", "fixture": "rp004-example"},
                        {"operation": "explain", "fixture": "rp004-example",
                         "data_classification": "real", "path": "private.csv"}):
            with self.assertRaises(ValueError) as ctx:
                irrm.irrm_adapter(invalid)
            self.assertNotIn("private.csv", str(ctx.exception))

    def test_cli_reports_candidate_without_echoing_rejected_input(self):
        command = [sys.executable, "-B", "-m", "engineering.v003_irrm"]
        valid = subprocess.run([*command, "explain"], cwd=ROOT, capture_output=True, check=True)
        report = json.loads(valid.stdout)
        self.assertEqual(report["arms"]["A"]["rule"], "DR03")
        self.assertIs(report["authorized_for_real_use"], False)
        for extra in (["explain", "--private", "never-echo-private-detail"],
                      ["never-echo-private-detail"]):
            rejected = subprocess.run([*command, *extra], cwd=ROOT, capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertNotIn(b"never-echo-private-detail", rejected.stdout + rejected.stderr)

    def test_optimized_outer_runtime_refuses_candidate_evaluation(self):
        command = [sys.executable, "-OO", "-B", "-m", "engineering.v003_irrm", "explain"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)


class CapabilityExercise(unittest.TestCase):
    def start(self):
        service = ui.CapabilityReview()
        invites = service.issue_invites()
        return service, invites

    def test_invites_high_entropy_unique_once_only_and_roles_server_derived(self):
        service, invites = self.start()
        self.assertEqual(len(invites), 13)
        self.assertEqual(len(set(invites.values())), 13)
        for invite in invites.values():
            self.assertRegex(invite, r"^[A-Za-z0-9_-]{43}$")
        with self.assertRaises(PermissionError):
            service.issue_invites()
        label = "synthetic-calibration-reference-1"
        with self.assertRaises(PermissionError):
            service.snapshot(label)
        ticket = invites[label]
        token = service.redeem(ticket)
        self.assertRegex(token, r"^[A-Za-z0-9_-]{43}$")
        self.assertNotEqual(token, ticket)
        with self.assertRaises(PermissionError):
            service.redeem(ticket)
        snapshot = service.snapshot(token)
        self.assertEqual((snapshot["role"], snapshot["queue"]), ("reference", "calibration"))
        self.assertEqual(snapshot["tasks"][0]["phase"], "REFERENCE")
        self.assertNotIn("custody", snapshot)
        self.assertNotIn(token, json.dumps(snapshot))

    def test_submission_requires_session_nonce_and_assigned_queue_and_phase(self):
        service, invites = self.start()
        token = service.redeem(invites["synthetic-calibration-model-1"])
        snapshot = service.snapshot(token)
        csrf = snapshot["csrf"]
        task = snapshot["tasks"][0]
        case, phase = task["case"], task["phase"]
        with self.assertRaises(PermissionError):
            service.submit("made-up-token", csrf, case, phase, "SUPPORT")
        with self.assertRaises(PermissionError):
            service.submit(token, "made-up-nonce", case, phase, "SUPPORT")
        with self.assertRaises(PermissionError):
            service.submit(token, csrf, "synthetic-validation-case-01", phase, "SUPPORT")
        with self.assertRaises(ValueError):
            service.submit(token, csrf, case, "REFERENCE", "SUPPORT")
        with self.assertRaises(ValueError):
            service.submit(token, csrf, case, phase, "user-supplied-text")
        service.submit(token, csrf, case, phase, "SUPPORT")
        next_view = service.snapshot(token)
        self.assertNotEqual(next_view["csrf"], csrf)
        self.assertNotEqual(next_view["tasks"][0]["phase"], phase)
        self.assertNotIn("SUPPORT", json.dumps(next_view))
        with self.assertRaises(PermissionError):
            service.submit(token, csrf, case, phase, "SUPPORT")
        with self.assertRaises(ValueError):
            service.submit(token, next_view["csrf"], case, phase, "SUPPORT")

    def test_concurrent_invitation_and_action_replays_cannot_double_count(self):
        service, invites = self.start()
        invite = invites["synthetic-calibration-reference-1"]

        def redeem(_):
            try:
                return service.redeem(invite)
            except PermissionError:
                return None

        with ThreadPoolExecutor(4) as pool:
            issued = [token for token in pool.map(redeem, range(4)) if token]
        self.assertEqual(len(issued), 1)
        token = issued[0]
        state = service.snapshot(token)
        action = state["tasks"][0]

        def submit(_):
            try:
                service.submit(token, state["csrf"], action["case"],
                               action["phase"], "INSUFFICIENT")
                return True
            except PermissionError:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(submit, range(4))), 1)
        self.assertEqual(service.snapshot(token)["tasks"], [])
        custodian = service.redeem(invites[irrm.CUSTODIAN])
        counts = service.snapshot(custodian)
        self.assertEqual(counts["custody"]["accepted"], 1)
        self.assertEqual(counts["audit"]["submission_accepted"], 1)

    def test_custody_seal_is_role_restricted_complete_once_and_minimal(self):
        service, invites = self.start()
        custodian = service.redeem(invites[irrm.CUSTODIAN])
        tokens = {label: service.redeem(ticket) for label, ticket in invites.items()
                  if label != irrm.CUSTODIAN}
        current = service.snapshot(custodian)
        self.assertEqual(current["custody"]["accepted"], 0)
        with self.assertRaises(ValueError):
            service.seal(custodian, current["csrf"])
        ref = tokens["synthetic-calibration-reference-1"]
        with self.assertRaises(PermissionError):
            service.seal(ref, service.snapshot(ref)["csrf"])
        for t in tokens.values():
            while (view := service.snapshot(t))["tasks"]:
                task = view["tasks"][0]
                service.submit(t, view["csrf"], task["case"], task["phase"], "OPPOSE")
        view = service.snapshot(ref)
        self.assertEqual(view["tasks"], [])
        self.assertNotIn("custody", view)
        self.assertNotIn("audit", view)
        self.assertNotIn("OPPOSE", json.dumps(view))
        latest = service.snapshot(custodian)
        receipt = service.seal(custodian, latest["csrf"])
        self.assertTrue(receipt["sealed"])
        self.assertEqual((receipt["expected"], receipt["accepted"]), (18, 18))
        self.assertIs(receipt["gj1_passed"], False)
        self.assertIs(receipt["m05e_started"], False)
        self.assertIs(receipt["authorized_for_real_use"], False)
        self.assertNotIn("OPPOSE", json.dumps(service.snapshot(custodian)))
        with self.assertRaises(PermissionError):
            service.seal(custodian, latest["csrf"])
        with self.assertRaises(ValueError):
            service.seal(custodian, service.snapshot(custodian)["csrf"])
        service.logout(ref, view["csrf"])
        with self.assertRaises(PermissionError):
            service.snapshot(ref)


class _Inputs(HTMLParser):
    """Extract actual hidden form fields rather than emulate the UI."""
    def __init__(self, document):
        super().__init__()
        self.fields = {}
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "input" and data.get("type") == "hidden":
            self.fields[data["name"]] = data["value"]


class LocalReviewHttp(unittest.TestCase):
    def setUp(self):
        self.server, self.invites = ui.new_server()
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.worker.join, 10)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.host, self.port = self.server.server_address
        self.origin = f"http://{self.host}:{self.port}"
        self.path = self.server.base_path

    def request(self, method, suffix="", form=None, cookie=None,
                host=None, origin=None, headers=None, path=None):
        request_headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if cookie:
            request_headers["Cookie"] = cookie
        if method == "POST":
            request_headers["Origin"] = self.origin if origin is None else origin
            request_headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form) if form is not None else None
        request_headers.update(headers or {})
        c = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            c.request(method, path or (self.path + suffix), body=body, headers=request_headers)
            response = c.getresponse()
            return response.status, dict(response.getheaders()), response.read().decode("utf-8")
        finally:
            c.close()

    def login(self, principal):
        status, headers, body = self.request("POST", "login", {"invite": self.invites[principal]})
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], self.path)
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertIn("Path=" + self.path, headers["Set-Cookie"])
        self.assertNotIn(self.invites[principal], body)
        jar = SimpleCookie()
        jar.load(headers["Set-Cookie"])
        name, item = next(iter(jar.items()))
        return f"{name}={item.value}"

    def test_only_loopback_host_origin_and_no_external_content(self):
        self.assertEqual(self.host, "127.0.0.1")
        status, headers, body = self.request("GET")
        self.assertEqual(status, 200)
        self.assertIn('name="invite"', body)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Referrer-Policy"], "same-origin")
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.request("GET", host=f"malicious.invalid:{self.port}")[0], 403)
        label = "synthetic-calibration-model-1"
        form = {"invite": self.invites[label]}
        self.assertEqual(self.request("POST", "login", form, origin="https://malicious.invalid")[0], 403)
        self.assertEqual(self.request("POST", "login", form, origin="null")[0], 403)
        self.assertEqual(self.request("POST", "login", form,
                                      origin=self.origin, headers={"Sec-Fetch-Site":"cross-site"})[0], 403)
        self.assertEqual(self.request("GET", path=self.path+"?invite=private")[0], 404)
        # The rejected foreign-site requests did not redeem the invite.
        self.login(label)

    def test_actual_html_submit_phase_replay_and_no_model_data_for_reference(self):
        label = "synthetic-calibration-model-1"
        model = self.login(label)
        self.assertEqual(self.request("POST", "login", {"invite": self.invites[label]})[0], 403)
        status, _, page = self.request("GET", cookie=model)
        self.assertEqual(status, 200)
        action = _Inputs(page).fields
        self.assertEqual(action["case"], "synthetic-calibration-case-01")
        posted = {**action, "observation":"SUPPORT"}
        other = {**posted, "case":"synthetic-validation-case-01"}
        self.assertEqual(self.request("POST", "submit", other, cookie=model)[0], 403)
        self.assertEqual(self.request("POST", "submit", posted, cookie=None)[0], 403)
        self.assertEqual(self.request("POST", "submit", posted,
                                      cookie=model, origin="http://127.0.0.1:1")[0], 403)
        self.assertEqual(self.request("POST", "submit", posted, cookie=model)[0], 303)
        self.assertEqual(self.request("POST", "submit", posted, cookie=model)[0], 403)
        ref = self.login("synthetic-calibration-reference-1")
        _, _, ref_page = self.request("GET", cookie=ref)
        self.assertEqual(_Inputs(ref_page).fields["phase"], "REFERENCE")
        self.assertNotIn('name="observation" value="SUPPORT" checked', ref_page)
        self.assertNotIn("synthetic-calibration-model-1", ref_page)
        self.assertNotIn('id="custody-summary"', ref_page)
        self.assertEqual(self.request("POST", "seal", {"csrf": _Inputs(ref_page).fields["csrf"]},
                                      cookie=ref)[0], 403)

    def test_bad_form_field_duplicate_overlong_and_transfer_are_rejected(self):
        invite = self.invites["synthetic-calibration-model-1"]
        response = self.request("POST", "login", [("invite", invite), ("invite", invite)])
        self.assertEqual(response[0], 400)
        self.assertNotIn(invite, response[2])
        self.assertEqual(self.request("POST", "login", {"invite": invite, "role": "custodian"})[0], 400)
        self.assertEqual(self.request("POST", "login", {"invite": "x"*2500})[0], 400)
        self.assertEqual(self.request("POST", "login", {"invite": invite},
                                      headers={"Transfer-Encoding":"chunked"})[0], 400)
        self.login("synthetic-calibration-model-1")


if __name__ == "__main__":
    unittest.main()
