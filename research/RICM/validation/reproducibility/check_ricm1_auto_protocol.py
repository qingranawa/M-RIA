"""Fail-closed structural check of RICM-1 v0.3 activation candidate.

It cannot verify actual human/AI approval, receipt provenance, isolation or
scheduler execution. A fully formed synthetic record is never an authorization.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction
import json
from pathlib import Path, PurePosixPath
import re
import sys
import unicodedata

CAPS = {"research": 1200, "evidence": 450, "mathematics": 600,
        "adversarial": 450, "final": 600, "coordination": 300}
FIXED = {
    "proposal": "R-RICM-001", "version": "v0.3",
    "batch_id": "RICM1-AUTO-20261226-A",
    "status": "candidate_not_started",
    "historical_baseline": "a4626b54090dc1a20d3aaf46f063b6da120f7f69",
    "scope": "ricm1_definitions_measurement_comparison_design",
    "allow_real_data": False, "allow_model_execution": False, "allow_ricm2": False,
    "allow_aggregation_or_thresholds": False, "old_pool_balance_s": None,
    "old_human_balance_s": None, "prior_closed_batch_transfer_s": 0,
    "budget_s": 3600, "human_budget_s": 0, "external_procurement_fen": 0,
}
LOCKS = {"resolution_commit": 40, "effective_protocol_commit": 40,
         "protocol_sha256": 64, "historical_disposition_digest": 64,
         "scope_lock_digest": 64, "review_lock_digest": 64,
         "scheduler_stop_proof_digest": 64}
REQUIRED_INPUTS = {
    "modules/RICM/reviews/ricm-1-first-batch-adjudication-2026-12-25.md": "dee83a5b6d643bd0914b19eb6bf8d866221863447ee5d6c12f3bd38112c53d53",
    "modules/RICM/reviews/ricm-1-resource-reconciliation-2026-12-25.md": "e36a8068c43bdcb836a4c1bf7ad731779103840e3e08cb39141dbd5f68866c13",
    "modules/RICM/research/RICM-1/first-batch-record.md": "e5587f20a2190f6547db695120f2efa066f3ced4230266b0ad613f790d2906c3",
    "modules/RICM/research/RICM-1/constructs-and-measurement.md": "c5df7ee74b0c0446609bd401e2fecf03a64cc7a2b26d878dec0ce3a78a4d39dc",
    "modules/RICM/research/RICM-1/adversarial-cases.md": "50eadbc4f5ae13f4745899185dc431f2994b8ede53d81aa9c4c69cfe6f570582",
    "modules/RICM/research/RICM-1/validation-design.md": "d16ba5ec0227838958afa532d86c581f75fafa4ec5775fd87e733743b1125195",
    "modules/RICM/research/RICM-1/literature-evidence.md": "89084ba87918755ee6b1e14a18d0b73d4c6f48511840b0faffb88ff5ac6e5368",
    "modules/RICM/research/RICM-1/engineering-contract.md": "2b7a25cc1034b4b2c1341c990334cdcd4788ebf26e0bbc07d3421d9d6359d7cf",
    "modules/RICM/research/RICM-1/engineering-fixtures/check_fixture.py": "7c337c76133251a38556b9d171602b6b118e79f66baecd02f184b55524ebb909",
    "modules/RICM/research/RICM-1/engineering-fixtures/envelope.schema.json": "0fcd95015735b1a6c85afb933d949a535d0652e811a2f733bbf75bfd3f75981f",
    "modules/RICM/research/RICM-1/engineering-fixtures/input.fixture.json": "84558eacb803514b3a6ad86db78a0f488ce3e16055df066a324265e7047f393a",
    "modules/RICM/research/RICM-1/engineering-fixtures/receipt.fixture.json": "3ac24be04b5c907b3c93acfbd922eb065a1be666f945a5e07e431c7b1f2e9435",
    "modules/RICM/research/RICM-1/engineering-fixtures/replay-evidence.json": "3211b6c0abf16b4e968fbabcf648ed67ca0e531188448759352d10d218a96d8f",
    "modules/RICM/research/proposals/R-RICM-001/v0.1/proposal.md": "28a447727c1a7c9fc2e86eb422c16860e4ddc753585fcae998f5d949e2133f09",
    "modules/RICM/research/proposals/R-RICM-001/v0.1/baseline-audit.md": "e79934b494a10af6cb697449eacb9252fd8c385eb6667b8647416dd0c65539a2",
    "modules/RICM/research/proposals/R-RICM-001/v0.1/review-brief.md": "3eed6880c6fcaa7826e13a9f167554a5f3ea1158b79010642fa61e43a133c4c2",
    "modules/RICM/research/proposals/R-RICM-001/v0.2/proposal.md": "466b4691a830466651e38123e0e9fdc27b0c24cde6465891ca40701c930e96f6",
    "modules/RICM/research/RICM-1/supplements/RICM1-SUPP-H-DOMAIN-20261225-A/record.md": "306a84b9250ad76f6e8a123fb8b2554eb3f8636fe1da46793691770d4cedc2f7",
    "modules/RICM/research/RICM-1/supplements/RICM1-SUPP-H-DOMAIN-20261225-A/writer-draft.md": "07a0309dd4690468e6cfba096b8d52199a77a003f7f3173f937b9b1efddfbd8d",
    "modules/RICM/research/RICM-1/supplements/RICM1-SUPP-H-DOMAIN-20261225-A/review.md": "fb3e5657b1c8fceac6720dbe4aadfe6dff4dd91343dafc15312d7cf8b5c7f7c1",
    "modules/RICM/research/RICM-1/supplements/RICM1-SUPP-H-DOMAIN-20261225-A/review-r2.md": "e1683f0f054e5bedb86377b19d47c546bc75bff72da49478a725854502df6c04",
    "modules/RICM/research/RICM-1/mathematical-formalization.md": "c5bb786333210f6b9a82f576492941abaf02f1a40258fb69b60db9da869aed1f",
    "modules/RICM/research/RICM-1/supplements/RICM1-SUPP-H-DOMAIN-20261225-A/writer-draft-r2.md": "b0b2b698a9cf4819daa3854c1de51c264ae4a030c2d4d323461188ee7f6aa63c",
}
ROLE_FIELDS = {"cap_s", "reserved_s", "session_id", "factor", "start_utc",
               "deadline_utc", "role_receipt_digest"}


def same(actual, expected):
    return type(actual) is type(expected) and actual == expected


def digest(value, n):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{%s}" % n, value) is not None


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise ValueError("UTC timestamp must be exact seconds")
    return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)


def valid_path(path):
    if not isinstance(path, str) or not path or path.startswith("/") or unicodedata.normalize("NFC", path) != path:
        return False
    forbidden = set('<>:"\\|?*')
    if any(ord(ch) < 32 or ord(ch) == 127 or ch in forbidden for ch in path):
        return False
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {prefix + n for prefix in ("COM", "LPT") for n in "123456789¹²³"}
    parts = path.split("/")
    return (all(part not in {"", ".", ".."} and not part.endswith((" ", "."))
                and part.split(".", 1)[0].upper() not in reserved for part in parts)
            and str(PurePosixPath(path)) == path)


def check(record):
    errors = []
    pending = []
    if not isinstance(record, dict) or set(record) != set(FIXED) | set(LOCKS) | {"inputs", "roles", "exit_criteria"}:
        return {"status": "INVALID", "errors": ["top-level shape"], "pending": []}
    for key, expected in FIXED.items():
        if not same(record.get(key), expected):
            errors.append("fixed:" + key)
    if sum(CAPS.values()) != 3600:
        errors.append("fixed-role-arithmetic")
    for key, n in LOCKS.items():
        value = record[key]
        if value is None:
            pending.append("lock:" + key)
        elif not digest(value, n):
            errors.append("lock:" + key)
    if record["resolution_commit"] is not None and record["resolution_commit"] == record["effective_protocol_commit"]:
        errors.append("resolution-and-protocol-cannot-be-self-authorization")
    # Paths and digests identify intended inputs, not actual permission or provenance.
    inputs = record["inputs"]
    found = {}
    path_keys = set()
    if not isinstance(inputs, list):
        errors.append("inputs-shape")
    else:
        for item in inputs:
            if not isinstance(item, dict) or set(item) != {"path", "sha256"} or not valid_path(item.get("path")) or not digest(item.get("sha256"), 64):
                errors.append("input-path-or-digest")
                continue
            path = item["path"]
            key = path.casefold()
            if key in path_keys:
                errors.append("duplicate-or-aliased-input")
            path_keys.add(key)
            found[path] = item["sha256"]
        for path, expected in REQUIRED_INPUTS.items():
            if path not in found:
                pending.append("input:" + path)
            elif found[path] != expected:
                errors.append("pinned-input:" + path)
    roles = record["roles"]
    session_ids = set()
    role_receipt_digests = set()
    total_reservation = 0
    if not isinstance(roles, dict) or set(roles) != set(CAPS):
        errors.append("roles-shape")
    else:
        for name, cap in CAPS.items():
            r = roles[name]
            if not isinstance(r, dict) or set(r) != ROLE_FIELDS:
                errors.append("role-shape:" + name)
                continue
            if not same(r["cap_s"], cap):
                errors.append("role-cap:" + name)
            reserved = r["reserved_s"]
            if reserved is None:
                pending.append("role-reserved:" + name)
            elif type(reserved) is not int or not 0 < reserved <= cap:
                errors.append("role-reservation:" + name)
            else:
                total_reservation += reserved
            sid = r["session_id"]
            if sid is None:
                pending.append("role-session:" + name)
            elif not isinstance(sid, str) or not sid.strip() or sid != sid.strip() or sid in session_ids:
                errors.append("role-overlap-or-empty:" + name)
            else:
                session_ids.add(sid)
            receipt = r["role_receipt_digest"]
            if receipt is None:
                pending.append("role-receipt:" + name)
            elif not digest(receipt, 64) or receipt in role_receipt_digests:
                errors.append("role-receipt-duplicate-or-invalid:" + name)
            else:
                role_receipt_digests.add(receipt)
            values = [r[key] for key in ("factor", "start_utc", "deadline_utc")]
            if all(v is None for v in values):
                pending.append("role-time-lock:" + name)
                continue
            if reserved is None:
                errors.append("time-lock-without-reservation:" + name)
                continue
            if any(v is None for v in values):
                errors.append("incomplete-role-time-lock:" + name)
                continue
            try:
                if not isinstance(values[0], str) or not re.fullmatch(r"[1-9]\d{0,8}(?:/[1-9]\d{0,8})?", values[0]):
                    raise ValueError("positive rational factor")
                f = Fraction(values[0])
                start, deadline = utc(values[1]), utc(values[2])
                wall = int((deadline - start).total_seconds())
                if type(reserved) is not int or wall <= 0 or wall > reserved / f:
                    errors.append("unsafe-deadline:" + name)
            except (ValueError, OverflowError):
                errors.append("invalid-role-time-lock:" + name)
    if total_reservation > FIXED["budget_s"]:
        errors.append("total-reservation-exceeds-pool")
    criteria = record["exit_criteria"]
    if not isinstance(criteria, dict) or set(criteria) != set("ABCDEF"):
        errors.append("criteria-shape")
    else:
        for key, value in sorted(criteria.items()):
            if value is None:
                pending.append("criterion:" + key)
            elif not isinstance(value, dict) or set(value) != {"path", "sha256", "status"} or not valid_path(value.get("path")) or not digest(value.get("sha256"), 64) or value.get("status") != "pre_registered_not_evaluated":
                errors.append("criterion-not-pre-registered:" + key)
    return {"status": "INVALID" if errors else "PENDING_EVIDENCE" if pending else "STRUCTURE_COMPLETE_REVIEW_REQUIRED",
            "errors": errors, "pending": pending,
            "actual_approval_verified": False, "started": False, "formal_stage_exit": False}


def read_json(path):
    def unique_pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError("duplicate JSON key")
            out[key] = value
        return out
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)


def test(template):
    if check(template)["status"] != "PENDING_EVIDENCE":
        raise ValueError("blank template must remain pending")
    filled = deepcopy(template)
    for i, (key, n) in enumerate(LOCKS.items(), 1):
        filled[key] = str(i) * n
    filled["inputs"] = [{"path": k, "sha256": v} for k, v in REQUIRED_INPUTS.items()]
    for i, (name, cap) in enumerate(CAPS.items(), 1):
        # Purely synthetic fabricated test records; never write them to repository.
        filled["roles"][name].update(reserved_s=cap, session_id="SYNTHETIC-" + name, factor="1",
           start_utc="2026-12-31T00:00:00Z",
           deadline_utc=f"2026-12-31T00:{cap//60:02d}:{cap%60:02d}Z",
           role_receipt_digest=str(i) * 64)
    for key in "ABCDEF":
        filled["exit_criteria"][key] = {"path": "SYNTHETIC/" + key, "sha256": "a"*64, "status": "pre_registered_not_evaluated"}
    result = check(filled)
    if result["status"] != "STRUCTURE_COMPLETE_REVIEW_REQUIRED" or result["actual_approval_verified"] or result["started"]:
        raise ValueError("synthetic complete record must require real review")
    mutations = [
        lambda r: r.update(old_pool_balance_s=0),
        lambda r: r.update(prior_closed_batch_transfer_s=814),
        lambda r: r.update(allow_real_data=True),
        lambda r: r.update(allow_ricm2=True),
        lambda r: r.update(budget_s=7200),
        lambda r: r.update(status="started"),
        lambda r: r.update(allow_aggregation_or_thresholds=True),
        lambda r: r["roles"]["evidence"].update(session_id=r["roles"]["research"]["session_id"]),
        lambda r: r["roles"]["final"].update(cap_s=601),
        lambda r: r["roles"]["final"].update(deadline_utc="2026-12-31T00:10:01Z"),
        lambda r: r["roles"]["final"].update(factor="2"),
        lambda r: r["roles"]["final"].update(factor="0"),
        lambda r: r["roles"]["final"].update(factor=None),
        lambda r: r["roles"]["final"].update(deadline_utc="2026-12-31T00:10:00+08:00"),
        lambda r: r["inputs"].append(dict(r["inputs"][0])),
        lambda r: r["inputs"][0].update(sha256="0"*64),
        lambda r: r["inputs"][0].update(path="../private"),
        lambda r: r["exit_criteria"]["A"].update(status="PASS"),
        lambda r: r.update(effective_protocol_commit=r["resolution_commit"]),
        lambda r: r.update(hidden_authorization=True),
        lambda r: r["inputs"].append({"path": "evil" + chr(0) + ".md", "sha256": "a"*64}),
        lambda r: r["inputs"].append({"path": "C:/private", "sha256": "a"*64}),
        lambda r: r["exit_criteria"]["A"].update(path="C:/private"),
        lambda r: r["roles"]["final"].update(role_receipt_digest=r["roles"]["research"]["role_receipt_digest"]),
        lambda r: r["inputs"].append({"path": "SRC/name.", "sha256": "a"*64}),
        lambda r: r["inputs"].append({"path": r["inputs"][0]["path"].upper(), "sha256": "a"*64}),
        lambda r: r["inputs"].append({"path": "src/CON.txt", "sha256": "a"*64}),
        lambda r: r["roles"]["final"].update(reserved_s=599),
        lambda r: r["roles"]["final"].update(reserved_s=601),
        lambda r: r["roles"]["final"].update(reserved_s=None),
        lambda r: r["roles"]["final"].update(reserved_s=True),
        lambda r: r["roles"]["final"].update(reserved_s=0),
    ]
    for i, mut in enumerate(mutations):
        candidate = deepcopy(filled)
        mut(candidate)
        if check(candidate)["status"] != "INVALID":
            raise ValueError("negative test accepted:" + str(i))
    smaller = deepcopy(filled)
    smaller["roles"]["final"].update(reserved_s=300, deadline_utc="2026-12-31T00:05:00Z")
    if check(smaller)["status"] != "STRUCTURE_COMPLETE_REVIEW_REQUIRED":
        raise ValueError("valid smaller reservation rejected")
    # Dropping a lock is not invalid data, but is never ready for dispatch.
    pending = deepcopy(filled)
    pending["scope_lock_digest"] = None
    if check(pending)["status"] != "PENDING_EVIDENCE":
        raise ValueError("missing lock must prevent dispatch")
    missing = deepcopy(filled)
    missing["inputs"] = [x for x in missing["inputs"] if not x["path"].endswith("constructs-and-measurement.md")]
    if check(missing)["status"] != "PENDING_EVIDENCE":
        raise ValueError("missing constructs source must prevent dispatch")
    print(json.dumps({"valid_smaller_reservation_never_authorizes": True, "missing_construct_source_pending": True, "required_input_count": len(REQUIRED_INPUTS), "blank_pending": True, "complete_synthetic_never_authorizes": True,
                      "negative_cases_rejected": len(mutations), "missing_lock_pending": True}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    template = read_json(args.template)
    result = check(template)
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
    if result["status"] == "INVALID":
        return 2
    if args.self_test:
        test(template)
        return 0
    return 3 if result["status"] == "PENDING_EVIDENCE" else 0


if __name__ == "__main__":
    sys.exit(main())
