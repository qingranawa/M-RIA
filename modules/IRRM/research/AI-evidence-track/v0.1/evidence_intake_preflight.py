"""Metadata/intake preflight for R-IRRM-001; never scores cases or signs gates.

Only synthetic or genuinely licensed, non-personal public artifacts may be
considered. A successful check binds bytes to a declared plan, not the truth
of a declaration, the independence of an evaluator, or research authorization.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA = "IRRM-A1-INTAKE-1"
HEX = re.compile(r"[0-9a-f]{64}\Z")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
PARTITIONS = {"development", "calibration", "validation"}
PLAN_KEYS = {"schema", "purpose", "batch_id", "cases"}
CASE_KEYS = {"case_id", "cluster_id", "partition", "kind", "target", "source",
             "reference", "permission", "privacy_class"}
ARTIFACT_KEYS = {"path", "sha256"}
PUBLIC_PERMISSION_KEYS = {"basis", "proof", "source_url"}
REFERENCE_KEYS = {"case_id", "artifact", "method", "producer", "reviewer"}
PUBLIC_BASES = {"public_domain", "CC0-1.0", "CC-BY-4.0",
                "explicit_research_authorization"}
MAX_ARTIFACT_SIZE = 8 * 1024 * 1024


class InvalidPlan(ValueError):
    """A manifest cannot be treated as a locked plan."""


def sha256(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def unique_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise InvalidPlan("duplicate JSON key")
        out[key] = value
    return out


def reject_nonfinite(token):
    raise InvalidPlan("nonfinite JSON number")


def exact_keys(row, keys):
    return isinstance(row, dict) and set(row) == keys


def identifier(value):
    return isinstance(value, str) and bool(IDENT.fullmatch(value))


def is_digest(value):
    return isinstance(value, str) and bool(HEX.fullmatch(value))


def artifact(root: Path, item):
    """Check immutable local bytes; paths must stay inside the evidence root."""
    if not exact_keys(item, ARTIFACT_KEYS) or not is_digest(item["sha256"]):
        raise ValueError("ARTIFACT_METADATA")
    raw = item["path"]
    if not isinstance(raw, str) or not raw or "\\" in raw or ":" in raw:
        raise ValueError("ARTIFACT_PATH")
    parts = raw.split("/")
    if any(x in {"", ".", ".."} or "\x00" in x for x in parts):
        raise ValueError("ARTIFACT_PATH")
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("ARTIFACT_SYMLINK")
    if not path.is_file():
        raise ValueError("ARTIFACT_MISSING")
    with path.open("rb") as handle:
        data = handle.read(MAX_ARTIFACT_SIZE + 1)
    if not data or len(data) > MAX_ARTIFACT_SIZE:
        raise ValueError("ARTIFACT_SIZE")
    if sha256(data) != item["sha256"]:
        raise ValueError("ARTIFACT_SHA256")
    return item["sha256"]


def public_url(value):
    if not isinstance(value, str):
        return False
    try:
        p = urlsplit(value)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        return False


def check_case(root, row):
    problems = []
    if not exact_keys(row, CASE_KEYS):
        return ["CASE_FIELDS"], None
    if not isinstance(row["partition"], str) or row["partition"] not in PARTITIONS:
        problems.append("PARTITION")
    kind, target = row["kind"], row["target"]
    if kind not in ("synthetic_original", "public_document"):
        problems.append("SOURCE_KIND")
    if target not in ("mathematical", "observable_fact"):
        problems.append("TARGET_NOT_OBJECTIVE")
    if row["privacy_class"] != "non_personal":
        problems.append("NON_PUBLIC_OR_PERSONAL_DATA")
    source_hash = None

    # Do not read files for records outside the allowed data category.
    if any(p in problems for p in ("SOURCE_KIND", "TARGET_NOT_OBJECTIVE",
                                    "NON_PUBLIC_OR_PERSONAL_DATA")):
        return problems, None

    if kind == "public_document":
        perm = row["permission"]
        if not exact_keys(perm, PUBLIC_PERMISSION_KEYS):
            problems.append("PUBLIC_PERMISSION_MISSING")
        elif (not isinstance(perm["basis"], str) or perm["basis"] not in PUBLIC_BASES
              or not public_url(perm["source_url"])):
            problems.append("PUBLIC_PERMISSION_UNVERIFIED")
        else:
            try:
                artifact(root, perm["proof"])
            except (ValueError, OSError) as exc:
                problems.append("PERMISSION_" + (str(exc) if isinstance(exc, ValueError)
                                                  else "ARTIFACT_IO"))
    elif row["permission"] is not None:
        problems.append("UNEXPECTED_SYNTHETIC_PERMISSION")
    # No source or reference read until a public permission proof is present.
    if problems:
        return problems, None
    try:
        source_hash = artifact(root, row["source"])
    except (ValueError, OSError) as exc:
        problems.append("SOURCE_" + (str(exc) if isinstance(exc, ValueError)
                                      else "ARTIFACT_IO"))

    ref = row["reference"]
    if not exact_keys(ref, REFERENCE_KEYS):
        problems.append("REFERENCE_FIELDS")
        return problems, source_hash
    if ref["case_id"] != row["case_id"]:
        problems.append("REFERENCE_CASE_BINDING")
    if kind == "synthetic_original":
        methods = {"formal_certificate", "deterministic_oracle"}
    else:
        methods = {"external_primary_record", "formal_certificate"}
    if not isinstance(ref["method"], str) or ref["method"] not in methods:
        problems.append("REFERENCE_METHOD")
    if (not identifier(ref["producer"]) or not identifier(ref["reviewer"])
            or ref["producer"] == ref["reviewer"]):
        problems.append("REFERENCE_ROLE_CONFLICT")
    try:
        ref_hash = artifact(root, ref["artifact"])
        if source_hash is not None and ref_hash == source_hash:
            problems.append("REFERENCE_IS_SOURCE_COPY")
    except (ValueError, OSError) as exc:
        problems.append("REFERENCE_" + (str(exc) if isinstance(exc, ValueError)
                                         else "ARTIFACT_IO"))
    return problems, source_hash


def preflight(plan_bytes: bytes, expected_sha256: str, root: Path) -> dict:
    """Retain every planned unit; do not convert missing rows to zero errors."""
    if not is_digest(expected_sha256) or sha256(plan_bytes) != expected_sha256:
        raise InvalidPlan("PLAN_ANCHOR_MISMATCH")
    try:
        plan = json.loads(plan_bytes, object_pairs_hook=unique_keys,
                          parse_constant=reject_nonfinite)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise InvalidPlan("PLAN_JSON_INVALID") from exc
    if (not exact_keys(plan, PLAN_KEYS) or plan["schema"] != SCHEMA
            or plan["purpose"] != "A1_TECHNICAL_PREPARATION"
            or not identifier(plan["batch_id"])
            or not isinstance(plan["cases"], list) or not plan["cases"]):
        raise InvalidPlan("PLAN_STRUCTURE")
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise InvalidPlan("EVIDENCE_ROOT")
    seen, rows = set(), []
    cluster_partitions = defaultdict(set)
    source_partitions = defaultdict(set)
    reference_partitions = defaultdict(set)
    for case in plan["cases"]:
        if not isinstance(case, dict):
            raise InvalidPlan("CASE_ID_REQUIRED")
        cid, cluster = case.get("case_id"), case.get("cluster_id")
        if not identifier(cid) or cid in seen or not identifier(cluster):
            raise InvalidPlan("CASE_ID_DUPLICATE_OR_INVALID")
        seen.add(cid)
        problems, source_hash = check_case(root, case)
        part = case.get("partition")
        if not isinstance(part, str):
            part = "invalid"
        reference_hash = None
        if part in PARTITIONS:
            cluster_partitions[cluster].add(part)
            # Declared digests bind intended partition even when files are missing.
            declared = case.get("source")
            if isinstance(declared, dict) and is_digest(declared.get("sha256")):
                source_partitions[declared["sha256"]].add(part)
                source_hash = declared["sha256"]
            # The method/implementation may be shared; this is the declared
            # case-specific reference evidence, not the method's digest.
            reference = case.get("reference")
            if isinstance(reference, dict):
                binding = reference.get("artifact")
                if isinstance(binding, dict) and is_digest(binding.get("sha256")):
                    reference_hash = binding["sha256"]
                    reference_partitions[reference_hash].add(part)
        rows.append({"case_id": cid, "cluster_id": cluster, "partition": part,
                     "source_sha256": source_hash, "reference_sha256": reference_hash,
                     "issues": problems})
    for row in rows:
        if len(cluster_partitions[row["cluster_id"]]) > 1:
            row["issues"].append("CLUSTER_CROSSES_PARTITIONS")
        if row["source_sha256"] and len(source_partitions[row["source_sha256"]]) > 1:
            row["issues"].append("SOURCE_CROSSES_PARTITIONS")
        ref = row["reference_sha256"]
        source = row["source_sha256"]
        if ref and len(reference_partitions[ref]) > 1:
            row["issues"].append("REFERENCE_CROSSES_PARTITIONS")
        # Also prevent a validation reference being exposed as calibration
        # input (or the reverse), even if each digest is unique in its role.
        cross_role = ((ref and len(reference_partitions[ref] | source_partitions[ref]) > 1
                       and bool(source_partitions[ref]))
                      or (source and len(source_partitions[source] | reference_partitions[source]) > 1
                          and bool(reference_partitions[source])))
        if cross_role:
            row["issues"].append("REFERENCE_SOURCE_CROSSES_PARTITIONS")
        row["state"] = "BLOCKED" if row["issues"] else "READY_FOR_TECHNICAL_REVIEW"
    blocked = sum(row["state"] == "BLOCKED" for row in rows)
    return {"schema": SCHEMA, "batch_id": plan["batch_id"],
            "plan_sha256": expected_sha256, "planned_count": len(rows),
            "ready_count": len(rows) - blocked, "blocked_count": blocked,
            "admission": "NOT_ASSESSED", "science_gate": "NOT_ASSESSED",
            "empirical_validation": "NOT_ASSESSED",
            "declarations_verified_externally": False, "rows": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("evidence_root", type=Path)
    parser.add_argument("--expected-plan-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        result = preflight(args.manifest.read_bytes(), args.expected_plan_sha256,
                           args.evidence_root)
    except (InvalidPlan, OSError, TypeError) as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc),
                          "science_gate": "NOT_ASSESSED"}, sort_keys=True))
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 2 if result["blocked_count"] else 0


if __name__ == "__main__":
    sys.exit(main())
