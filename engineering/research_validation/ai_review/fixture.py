"""Evidence-first, five-role review with an externally anchored reveal barrier.

This module implements application-layer routing and commitments only. It
never establishes identity, process isolation, actual review independence,
data rights, empirical validity or a scientific approval.
"""
from __future__ import annotations

from fractions import Fraction
import re

from ..design import FrameworkError, canonical, digest, fields, identifier, parse, sha_text

FORMAT = "MRIA-EVIDENCE-REVIEW-FIXTURE/1"
SCOPE = "engineering-fixture"
ROLES = ("execution", "evidence", "mathematics", "adversarial", "final")
REVIEW_ROLES = ROLES[1:]
VERDICTS = ("supports", "refutes", "undetermined", "not_applicable")
CANARY = re.compile(r"[a-zA-Z0-9_.:-]{12,96}", re.ASCII)


def _text(value, label, *, limit=2048):
    if type(value) is not str or not value.strip() or len(value) > limit:
        raise FrameworkError("invalid " + label)
    canonical(value)
    return value


def _tag(purpose, *objects):
    return digest(canonical([FORMAT, purpose, *objects]))


def _copy(value):
    return parse(canonical(value))


def _anchor(value, expected, label):
    if not sha_text(expected) or digest(canonical(value)) != expected:
        raise FrameworkError(label + " differs from separately retained digest")


def _ids(values, label, *, maximum=64):
    if (type(values) is not list or not 1 <= len(values) <= maximum
            or not all(identifier(x) for x in values) or len(set(values)) != len(values)):
        raise FrameworkError("invalid " + label)


def _ratio(value):
    fields(value, {"numerator", "denominator"}, "exact fraction")
    n, d = value["numerator"], value["denominator"]
    if type(n) is not int or type(d) is not int or not -10**9 <= n <= 10**9 or not 1 <= d <= 10**9:
        raise FrameworkError("invalid exact fraction range")
    f = Fraction(n, d)
    if (f.numerator, f.denominator) != (n, d):
        raise FrameworkError("fraction must use canonical reduced form")
    return f


def _as_ratio(value):
    return {"numerator": value.numerator, "denominator": value.denominator}


def _recompute(calc, artifacts):
    fields(calc, {"artifact_id", "operation", "claimed"}, "calculation")
    if (not identifier(calc["artifact_id"]) or calc["artifact_id"] not in artifacts
            or calc["operation"] not in ("sum", "mean")):
        raise FrameworkError("unregistered calculation")
    _ratio(calc["claimed"])
    values = parse(artifacts[calc["artifact_id"]]["original_utf8"].encode("utf-8"))
    fields(values, {"values"}, "arithmetic source")
    nums = values["values"]
    if (type(nums) is not list or not 1 <= len(nums) <= 128
            or not all(type(x) is int and abs(x) <= 10**6 for x in nums)):
        raise FrameworkError("invalid original arithmetic values")
    return _as_ratio(Fraction(sum(nums), 1 if calc["operation"] == "sum" else len(nums)))


def build_plan(*, question, artifacts, claims, roster, prereg_sha256, broker_nonce, canaries=()):
    """Register original synthetic bytes, candidate claims and five separate seats.

    Keep the private plan and returned anchor with the coordinator. Each seat
    receives only its own packet and independently holds its response/salt.
    The caller must arrange real session isolation and protected storage.
    """
    _text(question, "question")
    if not sha_text(prereg_sha256) or not sha_text(broker_nonce):
        raise FrameworkError("invalid external preregistration anchor or broker nonce")
    if (type(canaries) not in (list, tuple) or len(canaries) > 32
            or not all(type(v) is str and CANARY.fullmatch(v) for v in canaries)
            or len(set(canaries)) != len(canaries)):
        raise FrameworkError("invalid private canaries")
    fields(roster, set(ROLES), "five-role roster")
    for role, record in roster.items():
        fields(record, {"actor", "session", "provider", "model_family", "revision",
                        "lineage", "dependency_cluster", "conflict_declared"}, role + " route")
        if (not all(identifier(value) for key, value in record.items() if key != "conflict_declared")
                or record["conflict_declared"] is not False):
            raise FrameworkError("invalid or conflicted seat")
    for key in ("actor", "session"):
        if len({r[key] for r in roster.values()}) != len(ROLES):
            raise FrameworkError("reused actor or session claim; roles must be separate")

    if type(artifacts) is not list or not 1 <= len(artifacts) <= 64:
        raise FrameworkError("invalid evidence workset")
    sources = {}
    for artifact in artifacts:
        fields(artifact, {"artifact_id", "source_cluster", "kind", "original_utf8", "sha256"},
               "artifact")
        aid = artifact["artifact_id"]
        if (not identifier(aid) or aid in sources or not identifier(artifact["source_cluster"])
                or artifact["kind"] != "synthetic-fixture"):
            raise FrameworkError("duplicate or unsupported fixture evidence")
        content = _text(artifact["original_utf8"], "original evidence", limit=16384)
        if not sha_text(artifact["sha256"]) or digest(content.encode("utf-8")) != artifact["sha256"]:
            raise FrameworkError("original evidence does not match registered bytes")
        sources[aid] = artifact

    if type(claims) is not list or not 1 <= len(claims) <= 16:
        raise FrameworkError("invalid claim workset")
    registered = {}
    for claim in claims:
        fields(claim, {"claim_id", "text", "evidence_ids", "calculation"}, "claim")
        cid, ids, calc = claim["claim_id"], claim["evidence_ids"], claim["calculation"]
        _ids(ids, "claim evidence")
        if (not identifier(cid) or cid in registered or not set(ids) <= set(sources)):
            raise FrameworkError("invalid or duplicate claim or unregistered evidence")
        _text(claim["text"], "candidate claim")
        if calc is not None:
            _recompute(calc, sources)
            if calc["artifact_id"] not in ids:
                raise FrameworkError("calculation source not part of this claim")
        registered[cid] = claim

    assignments = {}
    for role, route in roster.items():
        handle = _tag("opaque-packet", broker_nonce, prereg_sha256, role, route["session"])
        packet = {"format": FORMAT, "scope": SCOPE, "packet_id": handle, "role": role,
                  "question": question, "claims": claims, "artifacts": artifacts}
        if any(token in canonical(packet).decode("ascii") for token in canaries):
            raise FrameworkError("private canary visible in evidence packet")
        assignments[role] = {"packet": packet, "packet_sha256": digest(canonical(packet))}
    plan = {"format": FORMAT, "scope": SCOPE, "prereg_sha256": prereg_sha256,
            "roster": roster, "assignments": assignments, "canaries": sorted(canaries)}
    return _copy(plan), digest(canonical(plan))


def _plan(plan, expected):
    _anchor(plan, expected, "review plan")
    fields(plan, {"format", "scope", "prereg_sha256", "roster", "assignments", "canaries"}, "plan")
    if plan["format"] != FORMAT or plan["scope"] != SCOPE:
        raise FrameworkError("unsupported review scope")


def packet_for(plan, expected_sha256, role):
    """Return a fresh blind packet without peer identity, claims of independence or outputs."""
    _plan(plan, expected_sha256)
    if role not in ROLES:
        raise FrameworkError("unknown review role")
    return _copy(plan["assignments"][role]["packet"])


def _validate_response(packet, response):
    fields(response, {"packet_id", "disposition", "findings"}, "response")
    if response["packet_id"] != packet["packet_id"]:
        raise FrameworkError("response does not bind routed packet")
    status, findings = response["disposition"], response["findings"]
    if status not in ("completed", "abstain", "failed"):
        raise FrameworkError("invalid terminal disposition")
    if status != "completed":
        if findings != []:
            raise FrameworkError("failed or abstaining seat cannot supply findings")
        return
    if type(findings) is not list or len(findings) != len(packet["claims"]):
        raise FrameworkError("completed seat must cover every claim")
    claims = {c["claim_id"]: c for c in packet["claims"]}
    sources = {a["artifact_id"]: a for a in packet["artifacts"]}
    seen = set()
    for finding in findings:
        fields(finding, {"claim_id", "verdict", "evidence_ids", "reason", "recomputed"}, "finding")
        cid, verdict, refs = finding["claim_id"], finding["verdict"], finding["evidence_ids"]
        if not identifier(cid) or cid not in claims or cid in seen or verdict not in VERDICTS:
            raise FrameworkError("invalid claim coverage or verdict")
        seen.add(cid)
        claim = claims[cid]
        _ids(refs, "finding evidence")
        if not set(refs) <= set(claim["evidence_ids"]):
            raise FrameworkError("finding cites evidence outside locked claim")
        _text(finding["reason"], "finding reason")
        calc, computed = claim["calculation"], finding["recomputed"]
        if computed is not None:
            if calc is None or calc["artifact_id"] not in refs:
                raise FrameworkError("recomputation lacks original source")
            _ratio(computed)
            if computed != _recompute(calc, sources):
                raise FrameworkError("recomputed value differs from original source")
        if packet["role"] == "mathematics" and calc is not None:
            if verdict not in ("supports", "refutes") or computed is None:
                raise FrameworkError("mathematical fixture claim requires independent exact replay")
            if (verdict == "supports") != (computed == calc["claimed"]):
                raise FrameworkError("mathematics verdict contradicts exact replay")
        elif verdict == "not_applicable" and packet["role"] != "mathematics":
            raise FrameworkError("only mathematical seat may mark non-calculation not applicable")


def commitment_for(packet, response, salt):
    """Reviewer-side helper; return only digest (never salt or response before seal)."""
    fields(packet, {"format", "scope", "packet_id", "role", "question", "claims", "artifacts"},
           "blind packet")
    if packet["format"] != FORMAT or packet["scope"] != SCOPE or not sha_text(salt):
        raise FrameworkError("invalid packet, scope or reviewer salt")
    _validate_response(packet, response)
    return {"packet_id": packet["packet_id"],
            "packet_sha256": digest(canonical(packet)),
            "commitment_sha256": _tag("response", packet, response, salt)}


def lock_commitments(plan, expected_sha256, commitments):
    """Require one commitment per seat; retain returned digest BEFORE obtaining reveals."""
    _plan(plan, expected_sha256)
    assigned = {v["packet"]["packet_id"]: v for v in plan["assignments"].values()}
    if type(commitments) is not list or len(commitments) != len(ROLES):
        raise FrameworkError("reveal barrier requires every registered seat")
    registered = {}
    for c in commitments:
        fields(c, {"packet_id", "packet_sha256", "commitment_sha256"}, "commitment")
        pid = c["packet_id"]
        if (not sha_text(pid) or pid not in assigned or pid in registered
                or c["packet_sha256"] != assigned[pid]["packet_sha256"]
                or not sha_text(c["commitment_sha256"])):
            raise FrameworkError("foreign, duplicate or mismatched commitment")
        registered[pid] = c
    lock = {"format": FORMAT, "scope": SCOPE, "plan_sha256": expected_sha256,
            "commitments": registered}
    return _copy(lock), digest(canonical(lock))


def _dependencies(roster):
    """Conservative connected components by shared provider/family/lineage/declaration.

    Counts are descriptions of claimed dependency, not independent sample sizes.
    """
    remaining = set(roster)
    groups = []
    while remaining:
        component = {min(remaining)}
        while True:
            additions = {r for r in remaining - component for s in component
                         if any(roster[r][k] == roster[s][k] for k in
                                ("provider", "model_family", "lineage", "dependency_cluster"))}
            if not additions:
                break
            component |= additions
        remaining -= component
        groups.append(sorted(component))
    return sorted(groups)


def unblind(plan, expected_sha256, lock, lock_sha256, reveals):
    """Check all reveals against an independent lock and retain disagreement.

    There is intentionally no auto-approval, majority vote, reclassification
    of missing evidence, or scientific_result flag that may become true.
    """
    _plan(plan, expected_sha256)
    _anchor(lock, lock_sha256, "sealed commitments")
    fields(lock, {"format", "scope", "plan_sha256", "commitments"}, "commit lock")
    if lock["format"] != FORMAT or lock["scope"] != SCOPE or lock["plan_sha256"] != expected_sha256:
        raise FrameworkError("commit lock does not bind the expected review plan")
    rebuilt, rebuilt_sha = lock_commitments(plan, expected_sha256, list(lock["commitments"].values()))
    if rebuilt_sha != lock_sha256 or rebuilt != lock:
        raise FrameworkError("invalid sealed commitment set")
    if type(reveals) is not list or len(reveals) != len(ROLES):
        raise FrameworkError("unblinding requires all registered responses")
    assigned = {v["packet"]["packet_id"]: role for role, v in plan["assignments"].items()}
    results, salts = {}, set()
    for reveal in reveals:
        fields(reveal, {"packet_id", "response", "salt"}, "reveal")
        pid = reveal["packet_id"]
        if not sha_text(pid) or pid not in assigned or assigned[pid] in results:
            raise FrameworkError("foreign or duplicate reveal")
        role, salt, response = assigned[pid], reveal["salt"], reveal["response"]
        if not sha_text(salt) or salt in salts:
            raise FrameworkError("invalid or reused response salt")
        salts.add(salt)
        packet = packet_for(plan, expected_sha256, role)
        if commitment_for(packet, response, salt) != lock["commitments"][pid]:
            raise FrameworkError("response differs from sealed commitment")
        contaminated = any(token in canonical(response).decode("ascii") for token in plan["canaries"])
        results[role] = {"status": "contaminated" if contaminated else response["disposition"],
                         # Retain validated findings independently of the caller's reveal.
                         "findings": [] if contaminated else _copy(response["findings"]),
                         "response_sha256": digest(canonical(response))}
    # The original output remains in caller's restricted archive; contaminated
    # output content is not echoed to an aggregate that may be widely shared.
    source_packet = packet_for(plan, expected_sha256, "mathematics")
    summaries = {}
    for claim in source_packet["claims"]:
        cid = claim["claim_id"]
        votes = {}
        for role in REVIEW_ROLES:
            record = results[role]
            votes[role] = (next(f["verdict"] for f in record["findings"] if f["claim_id"] == cid)
                           if record["status"] == "completed" else record["status"])
        # A missing/not-applicable role is visible and cannot turn into support.
        vals = set(votes.values())
        state = ("unanimous_support_observed" if vals == {"supports"}
                 else "unanimous_refutation_observed" if vals == {"refutes"}
                 else "disagreement" if {"supports", "refutes"} <= vals else "unresolved")
        summaries[cid] = {"reviewer_verdicts": votes, "observed_state": state}
    return {"format": FORMAT, "scope": SCOPE, "plan_sha256": expected_sha256,
            "lock_sha256": lock_sha256, "seat_results": results, "claim_results": summaries,
            "declared_related_groups": _dependencies(plan["roster"]),
            "source_cluster_count": len({a["source_cluster"] for a in source_packet["artifacts"]}),
            "independence_attested": False, "identity_attested": False,
            "scientific_result": False, "formal_adjudication": False,
            "next_action": "independent_cross_check_or_new_locked_round"}
