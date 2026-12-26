"""Negative and positive tests for the offline five-role review fixture."""
from copy import deepcopy
import unittest

from engineering.research_validation.ai_review import (
    build_plan, packet_for, commitment_for, lock_commitments, unblind,
)
from engineering.research_validation.ai_review.fixture import ROLES
from engineering.research_validation.design import FrameworkError, canonical, digest


def ratio(n, d=1):
    return {"numerator": n, "denominator": d}


def inputs(*, claimed=7):
    raw = '{"values":[2,5,14]}'
    data = {"artifact_id": "raw-numbers", "source_cluster": "fixture-generator-A",
            "kind": "synthetic-fixture", "original_utf8": raw,
            "sha256": digest(raw.encode("utf-8"))}
    claim = {"claim_id": "mean-check", "text": "The recorded mean is the candidate value.",
             "evidence_ids": ["raw-numbers"], "calculation": {
                 "artifact_id": "raw-numbers", "operation": "mean", "claimed": ratio(claimed)}}
    roster = {role: {"actor": "actor-" + role, "session": "session-" + role,
                     "provider": "one-provider", "model_family": "one-family",
                     "revision": "fixture-1", "lineage": "one-lineage",
                     "dependency_cluster": "one-cluster", "conflict_declared": False}
              for role in ROLES}
    return {"question": "Check the candidate claim against the original fixture.",
            "artifacts": [data], "claims": [claim], "roster": roster,
            "prereg_sha256": "7" * 64, "broker_nonce": "8" * 64,
            "canaries": ["PEER-PRIVATE-47X"]}


def response(packet, verdict, *, status="completed", reason="Direct original-source check."):
    result = {"packet_id": packet["packet_id"], "disposition": status, "findings": []}
    if status == "completed":
        result["findings"] = [{"claim_id": "mean-check", "verdict": verdict,
                               "evidence_ids": ["raw-numbers"], "reason": reason,
                               "recomputed": ratio(7) if packet["role"] == "mathematics" else None}]
    return result


def sealed_run(*, claimed=7, verdicts=None, statuses=None, reasons=None):
    plan, anchor = build_plan(**inputs(claimed=claimed))
    commitments, reveals = [], []
    for i, role in enumerate(ROLES):
        packet = packet_for(plan, anchor, role)
        verdict = (verdicts or {}).get(role, "supports" if claimed == 7 else "refutes")
        output = response(packet, verdict, status=(statuses or {}).get(role, "completed"),
                          reason=(reasons or {}).get(role, "Direct original-source check."))
        salt = f"{i + 1:064x}"
        commitments.append(commitment_for(packet, output, salt))
        reveals.append({"packet_id": packet["packet_id"], "response": output, "salt": salt})
    lock, lock_sha = lock_commitments(plan, anchor, commitments)
    return plan, anchor, commitments, lock, lock_sha, reveals


class TestEvidenceReview(unittest.TestCase):
    def check_reveal(self, run):
        plan, anchor, _, lock, lock_sha, reveals = run
        return unblind(plan, anchor, lock, lock_sha, reveals)

    def test_unanimity_is_observed_not_scientific(self):
        report = self.check_reveal(sealed_run())
        self.assertEqual(report["claim_results"]["mean-check"]["observed_state"],
                         "unanimous_support_observed")
        self.assertEqual(report["seat_results"]["mathematics"]["findings"][0]["recomputed"], ratio(7))
        for field in ("scientific_result", "formal_adjudication", "independence_attested", "identity_attested"):
            self.assertIs(report[field], False)
        self.assertEqual(len(report["declared_related_groups"]), 1)
        self.assertEqual(report["source_cluster_count"], 1)

    def test_distinct_shared_metadata_forms_transitive_dependence(self):
        cfg = inputs()
        for role, record in cfg["roster"].items():
            for key in ("provider", "model_family", "lineage", "dependency_cluster"):
                record[key] = role + "-" + key
        cfg["roster"]["evidence"]["provider"] = cfg["roster"]["execution"]["provider"]
        cfg["roster"]["mathematics"]["lineage"] = cfg["roster"]["evidence"]["lineage"]
        p, a = build_plan(**cfg)
        commitments, reveals = [], []
        for i, role in enumerate(ROLES):
            packet = packet_for(p, a, role)
            out, salt = response(packet, "supports"), f"{i + 1:064x}"
            commitments.append(commitment_for(packet, out, salt))
            reveals.append({"packet_id": packet["packet_id"], "response": out, "salt": salt})
        lock, sha = lock_commitments(p, a, commitments)
        result = unblind(p, a, lock, sha, reveals)
        self.assertIn(["evidence", "execution", "mathematics"], result["declared_related_groups"])
        self.assertEqual(len(result["declared_related_groups"]), 3)
        self.assertIs(result["independence_attested"], False)

    def test_disagreement_not_overridden_by_majority_or_final(self):
        report = self.check_reveal(sealed_run(verdicts={"adversarial": "refutes"}))
        c = report["claim_results"]["mean-check"]
        self.assertEqual(c["observed_state"], "disagreement")
        self.assertEqual(c["reviewer_verdicts"]["final"], "supports")
        self.assertEqual(c["reviewer_verdicts"]["adversarial"], "refutes")
        self.assertEqual(report["next_action"], "independent_cross_check_or_new_locked_round")

    def test_execution_role_not_counted_as_independent_review(self):
        report = self.check_reveal(sealed_run(verdicts={"execution": "refutes"}))
        self.assertNotIn("execution", report["claim_results"]["mean-check"]["reviewer_verdicts"])
        self.assertEqual(report["seat_results"]["execution"]["findings"][0]["verdict"], "refutes")

    def test_failed_or_abstaining_review_never_becomes_support(self):
        for status in ("failed", "abstain"):
            with self.subTest(status=status):
                report = self.check_reveal(sealed_run(statuses={"evidence": status}))
                self.assertEqual(report["claim_results"]["mean-check"]["observed_state"], "unresolved")
                self.assertEqual(report["seat_results"]["evidence"]["status"], status)

    def test_canary_detected_not_shared_with_other_reviewers(self):
        report = self.check_reveal(sealed_run(reasons={"adversarial": "Found PEER-PRIVATE-47X."}))
        self.assertEqual(report["seat_results"]["adversarial"]["status"], "contaminated")
        self.assertEqual(report["claim_results"]["mean-check"]["observed_state"], "unresolved")
        self.assertNotIn("PEER-PRIVATE-47X", canonical(report).decode("ascii"))

    def test_packet_contains_original_bytes_but_not_routing_or_peer_metadata(self):
        plan, sha = build_plan(**inputs())
        packet = packet_for(plan, sha, "final")
        self.assertEqual(set(packet), {"format", "scope", "packet_id", "role", "question",
                                       "claims", "artifacts"})
        raw = canonical(packet).decode("ascii")
        self.assertNotIn("actor-", raw)
        self.assertNotIn("session-", raw)
        self.assertNotIn("lineage", raw)
        self.assertNotIn("PEER-PRIVATE-47X", raw)
        self.assertEqual(packet["artifacts"][0]["sha256"],
                         digest(packet["artifacts"][0]["original_utf8"].encode()))
        packet["artifacts"][0]["original_utf8"] = "tampered"
        self.assertNotEqual(packet, packet_for(plan, sha, "final"))

    def test_transit_plan_tampering(self):
        p, a = build_plan(**inputs())
        p["roster"]["final"]["revision"] = "altered"
        with self.assertRaisesRegex(FrameworkError, "retained digest"):
            packet_for(p, a, "final")

    def test_invalid_evidence_or_permissions_scope(self):
        for change in ("digest", "real-data", "canary", "unregistered"):
            c = inputs()
            with self.subTest(change=change):
                if change == "digest":
                    c["artifacts"][0]["original_utf8"] = "altered"
                elif change == "real-data":
                    c["artifacts"][0]["kind"] = "real-empirical"
                elif change == "canary":
                    c["question"] = "PEER-PRIVATE-47X"
                elif change == "unregistered":
                    c["claims"][0]["evidence_ids"] = ["other"]
                with self.assertRaises(FrameworkError):
                    build_plan(**c)

    def test_roster_rejects_reused_identity_or_conflict(self):
        for key in ("actor", "session", "conflict_declared"):
            c = inputs()
            c["roster"]["final"][key] = (True if key == "conflict_declared"
                                         else c["roster"]["execution"][key])
            with self.subTest(key=key), self.assertRaises(FrameworkError):
                build_plan(**c)

    def test_partial_replayed_or_foreign_commitments_rejected(self):
        p, a, commits, _, _, _ = sealed_run()
        foreign = deepcopy(commits)
        foreign[0]["packet_sha256"] = "f" * 64
        for malformed in (commits[:-1], [commits[0], *commits[:-1]], foreign):
            with self.assertRaises(FrameworkError):
                lock_commitments(p, a, malformed)

    def test_missing_or_duplicate_reveals_rejected(self):
        p, a, _, lock, sha, reveals = sealed_run()
        for alter in (reveals[:-1], [reveals[0], *reveals[:-1]]):
            with self.assertRaises(FrameworkError):
                unblind(p, a, lock, sha, alter)

    def test_pre_reveal_lock_required_and_post_seal_tamper_rejected(self):
        p, a, _, lock, sha, reveals = sealed_run()
        edited = deepcopy(reveals)
        edited[1]["response"]["findings"][0]["reason"] = "A new post-reveal conclusion."
        with self.assertRaisesRegex(FrameworkError, "sealed commitment"):
            unblind(p, a, lock, sha, edited)
        lock["commitments"][reveals[1]["packet_id"]] = commitment_for(
            packet_for(p, a, "evidence"), edited[1]["response"], edited[1]["salt"])
        with self.assertRaisesRegex(FrameworkError, "retained digest"):
            unblind(p, a, lock, sha, edited)

    def test_reveal_order_does_not_change_report(self):
        p, a, _, lock, sha, reveals = sealed_run()
        normal = unblind(p, a, lock, sha, reveals)
        reverse = unblind(p, a, lock, sha, list(reversed(reveals)))
        self.assertEqual(canonical(normal), canonical(reverse))

    def test_report_is_snapshot_of_validated_reveals(self):
        p, a, _, lock, sha, reveals = sealed_run()
        report = unblind(p, a, lock, sha, reveals)
        snapshot = canonical(report)
        report_digest = digest(snapshot)
        evidence_reveal = reveals[ROLES.index("evidence")]["response"]
        mathematics_reveal = reveals[ROLES.index("mathematics")]["response"]
        self.assertEqual(report["seat_results"]["evidence"]["response_sha256"],
                         digest(canonical(evidence_reveal)))
        self.assertEqual(report["seat_results"]["mathematics"]["response_sha256"],
                         digest(canonical(mathematics_reveal)))
        # Mutate the original response at every container depth after validation.
        evidence_reveal["findings"][0]["verdict"] = "refutes"
        evidence_reveal["findings"][0]["evidence_ids"].append("other")
        evidence_reveal["findings"].append({"reason": "unvalidated extra finding"})
        mathematics_reveal["findings"][0]["recomputed"]["numerator"] = 99
        mathematics_reveal["disposition"] = "failed"
        p["roster"]["final"]["provider"] = "changed"
        lock["commitments"].clear()
        self.assertEqual(canonical(report), snapshot)
        self.assertEqual(digest(canonical(report)), report_digest)
        self.assertEqual(report["claim_results"]["mean-check"]["observed_state"],
                         "unanimous_support_observed")

    def test_editing_report_does_not_modify_original_reveal(self):
        p, a, _, lock, sha, reveals = sealed_run()
        original = canonical(reveals)
        report = unblind(p, a, lock, sha, reveals)
        report["seat_results"]["mathematics"]["findings"][0]["recomputed"]["numerator"] = 99
        report["seat_results"]["evidence"]["findings"][0]["evidence_ids"].clear()
        self.assertEqual(canonical(reveals), original)

    def test_cross_plan_replay_rejected_even_with_own_seal(self):
        p, a, _, lock, sha, reveals = sealed_run()
        c = inputs()
        c["broker_nonce"] = "0" * 64
        p2, a2 = build_plan(**c)
        with self.assertRaisesRegex(FrameworkError, "expected review plan"):
            unblind(p2, a2, lock, sha, reveals)

    def test_wrong_math_value_or_verdict_cannot_be_committed(self):
        p, a = build_plan(**inputs())
        packet = packet_for(p, a, "mathematics")
        for fail in ("wrong-value", "wrong-verdict", "no-recomputation", "unknown"):
            out = response(packet, "supports")
            row = out["findings"][0]
            if fail == "wrong-value":
                row["recomputed"] = ratio(6)
            elif fail == "wrong-verdict":
                row["verdict"] = "refutes"
            elif fail == "no-recomputation":
                row["recomputed"] = None
            elif fail == "unknown":
                row["verdict"] = "undetermined"
            with self.subTest(fail=fail), self.assertRaises(FrameworkError):
                commitment_for(packet, out, "1" * 64)

    def test_wrong_candidate_value_is_refuted_by_exact_replay(self):
        report = self.check_reveal(sealed_run(claimed=6))
        self.assertEqual(report["seat_results"]["mathematics"]["findings"][0]["verdict"], "refutes")
        self.assertEqual(report["claim_results"]["mean-check"]["observed_state"], "unanimous_refutation_observed")

    def test_unregistered_source_or_missing_claim_or_foreign_packet_rejected(self):
        p, a = build_plan(**inputs())
        packet = packet_for(p, a, "evidence")
        for failure in ("missing-claim", "foreign-source", "foreign-packet"):
            out = response(packet, "supports")
            if failure == "missing-claim":
                out["findings"] = []
            elif failure == "foreign-source":
                out["findings"][0]["evidence_ids"] = ["other"]
            else:
                out["packet_id"] = "0" * 64
            with self.subTest(failure=failure), self.assertRaises(FrameworkError):
                commitment_for(packet, out, "1" * 64)

    def test_reused_salt_rejected_despite_valid_commitment(self):
        p, a, commits, _, _, reveals = sealed_run()
        reveals[1]["salt"] = reveals[0]["salt"]
        commits[1] = commitment_for(packet_for(p, a, "evidence"),
                                    reveals[1]["response"], reveals[1]["salt"])
        lock, sha = lock_commitments(p, a, commits)
        with self.assertRaisesRegex(FrameworkError, "reused response salt"):
            unblind(p, a, lock, sha, reveals)


if __name__ == "__main__":
    unittest.main()
