"""Offline broker/reducer fixtures; no clients, identity proof, or scientific adjudication.

Build in a trusted coordinator. Only deliver packet_for()'s return value to a
fixture reviewer, not the broker plan. Keep the returned plan digest outside the
execution directory. Claims below are routing checks, not signed attestations.
"""
from __future__ import annotations

import re

from .adapters import isolated_review_adapter
from .datasets import load_partition, load_plan
from .design import (FrameworkError, PARTITIONS, canonical, digest, fields, identifier,
                     make_unit, parse, sha_text)
from .runner import verify_fixture_rows

_FORMAT = "MRIA-BLIND-REVIEW-FIXTURE/1"
_SCOPE = "engineering-fixture"
_DECISIONS = ("left", "right", "tie")
_STATUSES = (*_DECISIONS, "abstain", "failed")
_PRIVATE_FIELDS = {"packet_id", "reviewer", "session_claim", "model_revision",
                   "input_sha256", "verdict", "evidence"}
_CANARY = re.compile(r"[a-zA-Z0-9_.:-]{12,96}", re.ASCII)


def _text(value, label, *, limit=2048, empty=False):
    if type(value) is not str or len(value) > limit or (not empty and not value.strip()):
        raise FrameworkError(f"invalid fixture {label}")
    canonical(value)
    return value


def _tag(domain, *objects):
    return digest(canonical([_FORMAT, domain, *objects]))


def fixture_case_payload(case):
    """RVC dataset payload, bound to the broker's exact case and partition."""
    return {"blind_case_sha256": _tag("registered-case", case)}


def build_plan(cases, reviewers, *, rubric, prereg_sha256, broker_nonce, forbidden_canaries=()):
    """Return a PRIVATE plan and its independently retainable fixture anchor.

    Both orders are required per case and seat, with a distinct session claim.
    The caller must actually use fresh sessions and enforce access boundaries.
    A nonce and opaque handle do not themselves provide sandbox isolation.
    """
    if (type(cases) is not list or not 2 <= len(cases) <= 64
            or type(reviewers) is not dict or not 2 <= len(reviewers) <= 8
            or not all(identifier(name) for name in reviewers)
            or not sha_text(prereg_sha256) or not sha_text(broker_nonce)):
        raise FrameworkError("invalid review fixture cases, roster or anchors")
    rubric = _text(rubric, "rubric")
    for name, row in reviewers.items():
        fields(row, {"model_revision", "dependency_cluster"}, f"declared reviewer {name}")
        if not all(identifier(value) for value in row.values()):
            raise FrameworkError("invalid fixture reviewer model or dependency claim")
    if (type(forbidden_canaries) not in (list, tuple) or len(forbidden_canaries) > 32
            or not all(type(v) is str and _CANARY.fullmatch(v) for v in forbidden_canaries)
            or len(set(forbidden_canaries)) != len(forbidden_canaries)):
        raise FrameworkError("invalid private fixture canaries")
    canaries = sorted(forbidden_canaries)
    if any(v in rubric for v in canaries):
        raise FrameworkError("private canary exposed in reviewer rubric")

    ids, pairs, cluster_owner = set(), set(), {}
    registered, assignments = {}, {}
    for row in cases:
        fields(row, {"case_id", "source_cluster", "partition", "prompt", "answers"}, "fixture case")
        case_id, group, partition = row["case_id"], row["source_cluster"], row["partition"]
        answers = row["answers"]
        if (not identifier(case_id) or case_id in ids or not identifier(group)
                or partition not in PARTITIONS or type(answers) is not list or len(answers) != 2):
            raise FrameworkError("invalid fixture case or duplicated case ID")
        prompt = _text(row["prompt"], "prompt")
        for answer in answers:
            _text(answer, "answer")
        if answers[0] == answers[1]:
            raise FrameworkError("identical fixture answers must not form a paired comparison")
        if any(v in value for v in canaries for value in [prompt, *answers]):
            raise FrameworkError("private canary exposed in reviewer data")
        pair = _tag("unordered-pair", prompt, sorted(answers))
        if pair in pairs or cluster_owner.setdefault(group, partition) != partition:
            raise FrameworkError("reused fixture comparison or cross-partition source cluster")
        ids.add(case_id)
        pairs.add(pair)
        registered[case_id] = {"source_cluster": group, "partition": partition,
                               "payload": fixture_case_payload(row)}
        for seat, provenance in reviewers.items():
            for orientation, indices in enumerate(([0, 1], [1, 0])):
                bound = [broker_nonce, prereg_sha256, case_id, seat, orientation]
                handle = _tag("packet", *bound)
                packet = {"format": _FORMAT, "packet_id": handle, "rubric": rubric, "prompt": prompt,
                          "choices": [answers[i] for i in indices]}
                assignments[handle] = {
                    "case_id": case_id, "reviewer": seat, "order": indices,
                    "session_claim": _tag("session-claim", *bound),
                    "model_revision": provenance["model_revision"],
                    "input_sha256": digest(canonical(packet)), "packet": packet,
                }
    if set(cluster_owner.values()) != set(PARTITIONS):
        raise FrameworkError("both fixture partitions are required")
    plan = {"format": _FORMAT, "scope": _SCOPE, "prereg_sha256": prereg_sha256,
            "cases": registered, "reviewers": reviewers, "canaries": canaries,
            "assignments": assignments}
    data = canonical(plan)
    return parse(data), digest(data)


def _verify_plan(plan, expected_sha256):
    if (not sha_text(expected_sha256) or digest(canonical(plan)) != expected_sha256
            or plan.get("format") != _FORMAT or plan.get("scope") != _SCOPE):
        raise FrameworkError("reviewer fixture plan does not match retained anchor")


def _assignment(plan, packet_id):
    if not sha_text(packet_id) or packet_id not in plan["assignments"]:
        raise FrameworkError("unregistered fixture packet")
    return plan["assignments"][packet_id]


def packet_for(plan, expected_sha256, packet_id):
    """Project an opaque, fresh copy containing only the allowed rubric and paired input."""
    _verify_plan(plan, expected_sha256)
    return parse(canonical(_assignment(plan, packet_id)["packet"]))


def fixture_receipt(plan, packet_id, verdict, *, evidence=""):
    """Mock receipt constructor for a local test driver, not an inference or provenance API."""
    data = _assignment(plan, packet_id)
    return {"packet_id": packet_id, "reviewer": data["reviewer"], "session_claim": data["session_claim"],
            "model_revision": data["model_revision"], "input_sha256": data["input_sha256"],
            "verdict": verdict, "evidence": evidence}


def _reduce_fixture_receipts(plan, expected_sha256, receipts):
    """Fixture-only reducer. No archive provenance; do not use as an entry point."""
    _verify_plan(plan, expected_sha256)
    assignments, cases = plan["assignments"], plan["cases"]
    if type(receipts) is not list or len(receipts) > len(assignments):
        raise FrameworkError("invalid or excessive fixture receipts")
    seen = set()
    groups = {}
    totals = dict(planned=len(assignments), decision=0, failed=0, abstain=0, contaminated=0)
    for receipt in receipts:
        fields(receipt, _PRIVATE_FIELDS, "fixture receipt")
        packet_id = receipt["packet_id"]
        data = _assignment(plan, packet_id)
        if packet_id in seen:
            raise FrameworkError("replayed fixture receipt")
        if any(receipt[key] != data[key] for key in
               ("reviewer", "session_claim", "model_revision", "input_sha256")):
            raise FrameworkError("fixture receipt does not bind the expected input and route")
        verdict = receipt["verdict"]
        if verdict not in _STATUSES:
            raise FrameworkError("unknown fixture disposition")
        evidence = _text(receipt["evidence"], "evidence", empty=True)
        seen.add(packet_id)
        if any(canary in evidence for canary in plan["canaries"]):
            verdict = "contaminated"
        totals["decision" if verdict in _DECISIONS else verdict] += 1
        groups.setdefault((data["case_id"], data["reviewer"]), []).append((verdict, data["order"]))

    totals["missing"] = len(assignments) - len(seen)
    dependencies = {}
    for meta in plan["reviewers"].values():
        cluster = meta["dependency_cluster"]
        dependencies[cluster] = dependencies.get(cluster, 0) + 1
    sources = {partition: len({c["source_cluster"] for c in cases.values()
                              if c["partition"] == partition}) for partition in PARTITIONS}
    report = {"scope": _SCOPE, "all_terminal": totals["missing"] == 0,
              "terminal_counts": totals, "pair_counts": None, "case_counts": None,
              "dependency_clusters": dependencies, "source_cluster_counts": sources,
              "independence_attested": False, "real_review": False}
    if totals["missing"]:
        # Do not expose favored sides/peer verdicts before terminal coverage.
        return report

    pairs = dict(planned=len(assignments) // 2, stable=0, position_discordant=0, unresolved=0)
    stable = {case: [] for case in cases}
    for (case_id, _), results in groups.items():
        if len(results) != 2 or any(verdict not in _DECISIONS for verdict, _ in results):
            pairs["unresolved"] += 1
            continue
        normalized = [order[_DECISIONS.index(verdict)] if verdict != "tie" else "tie"
                      for verdict, order in results]
        if normalized[0] == normalized[1]:
            pairs["stable"] += 1
            stable[case_id].append(normalized[0])
        else:
            pairs["position_discordant"] += 1
    case_counts = dict(planned=len(cases), reviewer_agreement=0, reviewer_disagreement=0, unresolved=0)
    for results in stable.values():
        if len(results) != len(plan["reviewers"]):
            case_counts["unresolved"] += 1
        elif len(set(results)) == 1:
            case_counts["reviewer_agreement"] += 1
        else:
            case_counts["reviewer_disagreement"] += 1
    report.update(pair_counts=pairs, case_counts=case_counts)
    return report


def _bind_rvc_lock(plan, expected_sha256, rvc_lock_sha256):
    _verify_plan(plan, expected_sha256)
    if not sha_text(rvc_lock_sha256) or plan["prereg_sha256"] != rvc_lock_sha256:
        raise FrameworkError("reviewer fixture plan does not bind the actual RVC lock anchor")


def _unit_packets(plan, unit, seat):
    case = plan["cases"].get(unit.case_id)
    if (unit.kind != "ai_independent_review" or unit.lane != seat
            or seat not in plan["reviewers"] or case is None
            or case["partition"] != unit.partition or case["payload"] != unit.payload):
        raise FrameworkError("RVC fixture unit does not match registered case, partition, payload or seat")
    handles = [k for k, a in plan["assignments"].items()
               if (a["case_id"], a["reviewer"]) == (unit.case_id, seat)]
    if len(handles) != 2:
        raise FrameworkError("RVC unit does not have two registered mirrors")
    return handles


def bound_review_adapter(adapter_id, revision, plan, expected_sha256, rvc_lock_sha256, reviewers,
                         *, workdir, datasets):
    """Bind RVC's actual fixture units before dispatching only public packet bytes."""
    _bind_rvc_lock(plan, expected_sha256, rvc_lock_sha256)
    if (type(reviewers) is not dict or set(reviewers) != set(plan["reviewers"])
            or not all(callable(cb) for cb in reviewers.values())
            or len({id(cb) for cb in reviewers.values()}) != len(reviewers)):
        raise FrameworkError("fixture callbacks must exactly match distinct locked seats")
    plan = parse(canonical(plan))
    fields(datasets, set(PARTITIONS), "bound fixture datasets")
    _, rvc, variations = load_plan(workdir, rvc_lock_sha256)
    cfg = rvc["config"]
    if (cfg["kind"] != "ai_independent_review" or cfg["adapter"] != {"id": adapter_id, "revision": revision}
            or set(cfg["design"]["reviewers"]) != set(plan["reviewers"])):
        raise FrameworkError("RVC mode, adapter or seats differ from the broker plan")
    pinned, seen = {}, set()
    for part in PARTITIONS:
        dataset = load_partition(datasets[part], part, rvc, variations)
        total = len(dataset.cases) * variations
        if total > len(plan["assignments"]) // 2:
            raise FrameworkError("RVC fixture partition exceeds the registered workset")
        for ordinal in range(total):
            unit = make_unit(cfg, part, dataset.cases[ordinal // variations],
                             ordinal, variations, rvc["seed_domain"])
            _unit_packets(plan, unit, unit.lane)
            seen.add((unit.case_id, unit.lane))
            pinned[(part, ordinal)] = unit.commitment()
    if seen != {(case, seat) for case in plan["cases"] for seat in plan["reviewers"]}:
        raise FrameworkError("RVC fixtures do not cover the exact planned cases and seats")

    def route(seat, callback):
        def evaluate(unit):
            if pinned.get((unit.partition, unit.ordinal)) != unit.commitment():
                raise FrameworkError("live RVC fixture unit differs from the pinned pre-dispatch workset")
            handles = _unit_packets(plan, unit, seat)
            replies = []
            for handle in handles:
                public = packet_for(plan, expected_sha256, handle)
                verdict, evidence = callback(public)
                if verdict not in _STATUSES:
                    raise FrameworkError("unknown fixture disposition")
                _text(evidence, "evidence", empty=True)
                replies.append(fixture_receipt(plan, handle, verdict, evidence=evidence))
            return {"plan_sha256": expected_sha256, "unit_sha256": unit.commitment(), "receipts": replies}
        return evaluate

    return isolated_review_adapter(adapter_id, revision,
                                   {seat: route(seat, cb) for seat, cb in reviewers.items()})


def analyze_verified_review(plan, expected_sha256, *, workdir, rvc_lock_sha256, datasets, checkpoints):
    """Unblind only from both trusted-complete RVC snapshots with exact private-plan bindings."""
    _bind_rvc_lock(plan, expected_sha256, rvc_lock_sha256)
    fields(datasets, set(PARTITIONS), "fixture archive datasets")
    fields(checkpoints, set(PARTITIONS), "fixture archive checkpoint anchors")
    observations, seen = [], set()
    for partition in PARTITIONS:
        snapshot = verify_fixture_rows(workdir, partition, datasets[partition], rvc_lock_sha256,
                                       checkpoints[partition], max_rows=len(plan["assignments"]) // 2)
        for unit, result in snapshot:
            handles = _unit_packets(plan, unit, unit.lane)
            key = (unit.case_id, unit.lane)
            if key in seen:
                raise FrameworkError("repeated fixture unit in verified review archives")
            seen.add(key)
            fields(result, {"fixture_lane", "fixture_observation", "independence_attested", "real_review"},
                   "RVC isolated review envelope")
            if (result["fixture_lane"] != unit.lane or result["independence_attested"] is not False
                    or result["real_review"] is not False):
                raise FrameworkError("invalid RVC isolated review envelope")
            observation = result["fixture_observation"]
            fields(observation, {"plan_sha256", "unit_sha256", "receipts"}, "bound fixture observation")
            receipts = observation["receipts"]
            if (observation["plan_sha256"] != expected_sha256 or observation["unit_sha256"] != unit.commitment()
                    or type(receipts) is not list or len(receipts) != 2):
                raise FrameworkError("archived review observation does not bind fixture plan and unit")
            for receipt in receipts:
                fields(receipt, _PRIVATE_FIELDS, "archived fixture receipt")
            if sorted(r["packet_id"] for r in receipts if sha_text(r["packet_id"])) != sorted(handles):
                raise FrameworkError("archived receipt does not bind both registered mirrors for its unit")
            observations.extend(receipts)
    expected = {(case, reviewer) for case in plan["cases"] for reviewer in plan["reviewers"]}
    if seen != expected:
        raise FrameworkError("verified archives do not cover every planned case and fixture seat")
    return _reduce_fixture_receipts(plan, expected_sha256, observations)
