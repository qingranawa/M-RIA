"""Offline JR02 receipt import. Byte consistency is not source authentication."""
import base64
import binascii
import hashlib
import json
import re
import sys
from collections import defaultdict

from engineering import jr02_resource_reconciliation as ledger


MAX_PACK_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MAX_RECEIPTS = 2048
OPENED_AT = ledger.utc("2026-12-06T07:17:33Z")
PURPOSES = ("synthetic", "private_reconciliation")
SOURCE_FIELDS = {"kind", "ref", "artifact_sha256", "record_id"}
MEASUREMENT_BY_SOURCE = {
    "activity_meter": "measured",
    "task_active_segment": "conservative_upper_bound",
}


def parse_json(raw):
    try:
        return json.loads(
            raw.decode("utf-8"), object_pairs_hook=ledger.object_without_duplicates,
            parse_constant=ledger.reject_constant,
        )
    except (UnicodeError, RecursionError, ValueError):
        raise ValueError("expected strict UTF-8 JSON") from None


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def label(value):
    return (
        ledger.nonblank(value) and len(value) <= 1024
        and all(ord(ch) >= 32 and not 0x7f <= ord(ch) <= 0x9f
                and not 0xd800 <= ord(ch) <= 0xdfff for ch in value)
    )


def unpack(envelope):
    if not ledger.exact_fields(envelope, {"sha256", "content_b64"}):
        raise ValueError("malformed receipt envelope")
    pin = envelope["sha256"]
    encoded = envelope["content_b64"]
    if (not digest(pin) or not isinstance(encoded, str)
            or not 0 < len(encoded) <= 4 * ((MAX_RECEIPT_BYTES + 2) // 3)):
        raise ValueError("invalid receipt digest or size")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("invalid receipt encoding") from None
    if (not 0 < len(raw) <= MAX_RECEIPT_BYTES
            or base64.b64encode(raw).decode("ascii") != encoded):
        raise ValueError("invalid receipt size or noncanonical encoding")
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("receipt SHA-256 mismatch")
    return pin, parse_json(raw)


def read_activity(body, source, pin):
    if not ledger.exact_fields(body, ledger.RECEIPT_FIELDS - {"evidence"}):
        raise ValueError("malformed activity receipt")
    if not all(label(body[key]) for key in ("id", "session", "task")):
        raise ValueError("invalid activity identity")
    method = MEASUREMENT_BY_SOURCE.get(source["kind"])
    if method is None or body["method"] != method:
        raise ValueError("source does not support the measurement basis")
    if body["workflow"] not in ledger.WORKFLOWS:
        raise ValueError("invalid activity workflow")
    if ledger.utc(body["start_utc"]) < OPENED_AT:
        raise ValueError("activity predates the registered opening")
    return {**body, "evidence": "receipt-sha256:" + pin}


def read_coverage(body, source, as_of):
    if (source["kind"] != "lane_audit" or not ledger.exact_fields(
            body, {"workflow", "as_of_utc", "activity_ids"})):
        raise ValueError("malformed lane audit receipt")
    ids = body["activity_ids"]
    if (body["workflow"] not in ledger.WORKFLOWS or body["as_of_utc"] != as_of
            or not isinstance(ids, list) or len(ids) > MAX_RECEIPTS
            or not all(label(item) for item in ids) or len(set(ids)) != len(ids)):
        raise ValueError("coverage receipt must bind an exact lane, cutoff and activity IDs")
    return body["workflow"], set(ids)


def reconcile_pack(raw):
    """Check byte integrity and cross-references; return administrative arithmetic only."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_PACK_BYTES:
        raise ValueError("evidence pack byte size is outside bounds")
    pack = parse_json(raw)
    if (not ledger.exact_fields(pack, {"format", "purpose", "as_of_utc", "receipts"})
            or pack["format"] != "jr02-evidence-pack-v1"
            or pack["purpose"] not in PURPOSES
            or not isinstance(pack["receipts"], list) or len(pack["receipts"]) > MAX_RECEIPTS):
        raise ValueError("malformed evidence pack")
    cutoff = pack["as_of_utc"]
    if ledger.utc(cutoff) < OPENED_AT:
        raise ValueError("cutoff predates the registered opening")

    receipt_pins = set()
    origin_records = set()
    origin_references = set()
    activities = []
    known_ids = set()
    ids_by_workflow = defaultdict(set)
    coverage = {}
    for index, envelope in enumerate(pack["receipts"], 1):
        try:
            pin, receipt = unpack(envelope)
            if pin in receipt_pins:
                raise ValueError("duplicate receipt bytes")
            receipt_pins.add(pin)
            if not isinstance(receipt, dict) or receipt.get("purpose") != pack["purpose"]:
                raise ValueError("receipt purpose does not match the pack")
            source = receipt.get("source")
            if (not ledger.exact_fields(source, SOURCE_FIELDS)
                    or not all(label(source[k]) for k in ("kind", "ref", "record_id"))
                    or not digest(source["artifact_sha256"])):
                raise ValueError("invalid source provenance fields")
            record = (source["artifact_sha256"], source["record_id"])
            reference = (source["ref"], source["record_id"])
            if record in origin_records or reference in origin_references:
                raise ValueError("source record was already imported")
            origin_records.add(record)
            origin_references.add(reference)

            receipt_format = receipt.get("format")
            if (receipt_format == "jr02-activity-receipt-v1"
                    and ledger.exact_fields(receipt, {"format", "purpose", "source", "activity"})):
                activity = read_activity(receipt["activity"], source, pin)
                if activity["id"] in known_ids:
                    raise ValueError("duplicate activity ID")
                activities.append(activity)
                known_ids.add(activity["id"])
                ids_by_workflow[activity["workflow"]].add(activity["id"])
            elif (receipt_format == "jr02-coverage-receipt-v1"
                    and ledger.exact_fields(receipt, {"format", "purpose", "source", "coverage"})):
                workflow, ids = read_coverage(receipt["coverage"], source, cutoff)
                if workflow in coverage:
                    raise ValueError("duplicate workflow coverage")
                coverage[workflow] = (pin, ids)
            else:
                raise ValueError("unknown or malformed receipt type")
        except ValueError as exc:
            raise ValueError(f"receipt {index}: {exc}") from None

    coverage_refs = dict.fromkeys(ledger.WORKFLOWS)
    for workflow, (pin, ids) in coverage.items():
        if ids != ids_by_workflow[workflow]:
            raise ValueError("coverage does not enumerate exactly the imported lane activities")
        coverage_refs[workflow] = "receipt-sha256:" + pin

    result = ledger.reconcile({
        "format": "jr02-resource-v1", "purpose": pack["purpose"], "as_of_utc": cutoff,
        "coverage_evidence": coverage_refs, "activities": activities,
    })
    return {**result, "pack_sha256": hashlib.sha256(raw).hexdigest(),
            "receipt_byte_integrity_count": len(receipt_pins), "source_origin_verified": False}


def main():
    try:
        output = reconcile_pack(sys.stdin.buffer.read(MAX_PACK_BYTES + 1))
    except ValueError as exc:
        # Only static reasons, row indexes and fixed workflow names are printed.
        print(f"invalid evidence pack: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(output, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
