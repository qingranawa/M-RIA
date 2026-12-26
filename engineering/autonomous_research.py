"""Prospective research coordination: evidence pins, budget locks and replay.

This ledger does not execute a model, adjudicate evidence, authenticate a
reviewer, recover historical costs or confer scientific/ethical authorization.
The caller must retain independent receipts and verify authorization and source
classification. Only content digests, identifiers and meter intervals persist.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

FORMAT = "MRIA-AUTO-RESEARCH/1"
_SECOND = 1_000_000_000
_MAX_INT = (1 << 63) - 1
_MAX_BYTES = 1 << 20
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}", re.ASCII)
KINDS = {
    "public-reference", "synthetic-input", "public-data", "restricted-data",
    "plan", "adapter", "start-original", "start-receipt", "meter-original", "meter-receipt",
    "result-artifact", "execution-receipt",
}
MODES = {
    "engineering-fixture": {"synthetic-input", "public-reference"},
    "simulation": {"synthetic-input", "public-reference"},
    "public-data-analysis": {"public-reference", "public-data"},
    "restricted-data-analysis": {"public-reference", "public-data", "restricted-data"},
}


class LedgerError(ValueError):
    """Invalid transition, integrity violation or insufficient budget."""


def _fail(reason):
    raise LedgerError(reason)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _digest(raw):
    if type(raw) is not bytes:
        _fail("source bytes required")
    return sha256(raw).hexdigest()


def _natural(value, *, positive=False):
    if type(value) is not int or not int(positive) <= value <= _MAX_INT:
        _fail("invalid nonnegative integer")
    return value


def _match(pattern, value, reason):
    if type(value) is not str or not pattern.fullmatch(value):
        _fail(reason)
    return value


def _id(value):
    return _match(_ID, value, "invalid identifier")


def _pin(value):
    return _match(_SHA, value, "invalid digest")


def _category(value, allowed, reason):
    if type(value) is not str or value not in allowed:
        _fail(reason)
    return value


def _fields(event, *expected):
    if type(event) is not dict or set(event) != set(expected):
        _fail("invalid event fields")


def _lookup(mapping, key):
    if key not in mapping:
        _fail("unregistered identifier")
    return mapping[key]


def _unique(mapping, key):
    if key in mapping:
        _fail("duplicate identifier")


@dataclass(frozen=True)
class Anchor:
    sequence: int
    sha256: str

    def __post_init__(self):
        _natural(self.sequence, positive=True)
        _pin(self.sha256)

    def to_dict(self):
        return {"sequence": self.sequence, "sha256": self.sha256}


class _State:
    def __init__(self):
        self.baseline = None
        self.sources = {}
        self.plans = {}
        self.runs = {}

    def totals(self):
        charged = sum(r.get("charged_seconds", 0) for r in self.runs.values())
        held = sum(r["reserve_seconds"] for r in self.runs.values()
                   if r["status"] in {"reserved", "running", "unknown"})
        return charged, held

    def _source(self, key, kind):
        item = _lookup(self.sources, _id(key))
        if item["kind"] != kind:
            _fail("incompatible source type")
        return item["sha256"]

    def start_manifest(self, run, started_ns, original):
        item = _lookup(self.runs, _id(run))
        return _canonical({"format": "MRIA-START-BINDING/1",
                           "batch": self.baseline["batch"], "run": run, "lane": item["lane"],
                           "started_unix_ns": _natural(started_ns),
                           "start_original_sha256": self._source(original, "start-original")})

    def meter_manifest(self, run, finished_ns, intervals, original):
        item = _lookup(self.runs, _id(run))
        return _canonical({"format": "MRIA-ACTIVITY-WINDOWS/1",
                           "batch": self.baseline["batch"], "run": run, "lane": item["lane"],
                           "started_unix_ns": item["started_ns"],
                           "finished_unix_ns": _natural(finished_ns),
                           "intervals_ns": intervals,
                           "meter_original_sha256": self._source(original, "meter-original")})

    def execution_manifest(self, run, result):
        item = _lookup(self.runs, _id(run))
        plan = _lookup(self.plans, item["plan"])
        ids = [plan["design"], plan["adapter"], *plan["inputs"]]
        return _canonical({"format": "MRIA-EXECUTION-BINDING/1", "batch": self.baseline["batch"],
                           "run": run, "plan": item["plan"], "protocol_commit": plan["protocol_commit"],
                           "source_sha256": {key: self.sources[key]["sha256"] for key in ids},
                           "result_sha256": self._source(result, "result-artifact")})

    def apply(self, e):
        if type(e) is not dict or type(e.get("event")) is not str:
            _fail("invalid event")
        tag = e["event"]
        if self.baseline is None:
            _fields(e, "event", "format", "batch", "budget_seconds", "authority_sha256",
                    "legacy_accounting", "unit")
            if tag != "baseline" or e["format"] != FORMAT or e["unit"] != "AI-equivalent-second":
                _fail("invalid baseline")
            _id(e["batch"])
            _natural(e["budget_seconds"], positive=True)
            _pin(e["authority_sha256"])
            _category(e["legacy_accounting"], ("unverified", "closed", "not-applicable"),
                      "invalid historical accounting state")
            self.baseline = e
            return
        if tag == "source":
            _fields(e, "event", "source", "kind", "sha256")
            key = _id(e["source"])
            _unique(self.sources, key)
            _category(e["kind"], KINDS, "unknown source classification")
            _pin(e["sha256"])
            self.sources[key] = e
            return
        if tag == "plan":
            _fields(e, "event", "plan", "mode", "protocol_commit", "design", "adapter", "inputs")
            key = _id(e["plan"])
            _unique(self.plans, key)
            _category(e["mode"], MODES, "unsupported study mode")
            _match(_COMMIT, e["protocol_commit"], "invalid protocol commit")
            if _lookup(self.sources, _id(e["design"]))["kind"] != "plan":
                _fail("plan source is not a design")
            if _lookup(self.sources, _id(e["adapter"]))["kind"] != "adapter":
                _fail("adapter source is not executable provenance")
            inputs = e["inputs"]
            if (type(inputs) is not list or not inputs or
                    any(type(key) is not str for key in inputs) or inputs != sorted(set(inputs))):
                _fail("noncanonical input identifiers")
            for key in inputs:
                if _lookup(self.sources, _id(key))["kind"] not in MODES[e["mode"]]:
                    _fail("source classification incompatible with plan")
            self.plans[e["plan"]] = e
            return
        if tag == "reserve":
            _fields(e, "event", "run", "plan", "lane", "reserve_seconds")
            key = _id(e["run"])
            _unique(self.runs, key)
            _lookup(self.plans, _id(e["plan"]))
            _id(e["lane"])
            _natural(e["reserve_seconds"], positive=True)
            charged, held = self.totals()
            if charged + held + e["reserve_seconds"] > self.baseline["budget_seconds"]:
                _fail("insufficient unreserved prospective budget")
            self.runs[key] = {**e, "status": "reserved"}
            return
        if tag in {"start", "cancel", "unknown", "settle"}:
            expected = {
                "start": ("event", "run", "started_ns", "start_original", "start_receipt"),
                "cancel": ("event", "run"),
                "unknown": ("event", "run"),
                "settle": ("event", "run", "outcome", "finished_ns", "intervals", "meter", "original", "receipt", "result"),
            }[tag]
            _fields(e, *expected)
            run = _lookup(self.runs, _id(e["run"]))
            status = run["status"]
            if tag == "start":
                if status != "reserved":
                    _fail("only a reserved run can start")
                charged, held = self.totals()
                if charged + held > self.baseline["budget_seconds"]:
                    _fail("prospective budget overrun blocks new starts")
                if any(other is not run and other["lane"] == run["lane"] and
                       other["status"] in {"running", "unknown"} for other in self.runs.values()):
                    _fail("lane already active or unresolved")
                started_ns = _natural(e["started_ns"])
                receipt_hash = self._source(e["start_receipt"], "start-receipt")
                original_hash = self._source(e["start_original"], "start-original")
                if receipt_hash != _digest(self.start_manifest(e["run"], started_ns, e["start_original"])):
                    _fail("start receipt does not bind the prospective window")
                for other in self.runs.values():
                    if other is run:
                        continue
                    if ("start_original" in other and
                            self.sources[other["start_original"]]["sha256"] == original_hash):
                        _fail("start original already consumed")
                    if (other["lane"] == run["lane"] and other.get("finished_ns", -1) > started_ns):
                        _fail("start precedes previous lane termination")
                run.update(status="running", started_ns=started_ns,
                           start_original=e["start_original"], start_receipt=e["start_receipt"])
                return
            if tag == "cancel":
                if status != "reserved":
                    _fail("only never-started reservation can be cancelled")
                run["status"] = "cancelled"
                return
            if tag == "unknown":
                if status != "running":
                    _fail("only started run can become unresolved")
                run["status"] = "unknown"
                return
            if status not in {"running", "unknown"}:
                _fail("run cannot be settled")
            _category(e["outcome"], {"settled", "failed"}, "invalid settlement outcome")
            meter_hash = self._source(e["meter"], "meter-receipt")
            original_hash = self._source(e["original"], "meter-original")
            if e["outcome"] == "settled":
                receipt_hash = self._source(e["receipt"], "execution-receipt")
                if receipt_hash != _digest(self.execution_manifest(e["run"], e["result"])):
                    _fail("execution receipt does not bind the planned sources and output")
            elif e["receipt"] is not None or e["result"] is not None:
                _fail("failed attempt cannot claim execution receipt or successful result")
            for other in self.runs.values():
                if other is run or "meter" not in other:
                    continue
                if (self.sources[other["meter"]]["sha256"] == meter_hash or
                        self.sources[other["original"]]["sha256"] == original_hash):
                    _fail("meter artifact already consumed")
                if (e["receipt"] is not None and other.get("receipt") is not None and
                        self.sources[other["receipt"]]["sha256"] == receipt_hash):
                    _fail("execution receipt already consumed")
            finished_ns = _natural(e["finished_ns"])
            if finished_ns <= run["started_ns"]:
                _fail("termination must follow the prospective start")
            intervals = e["intervals"]
            if type(intervals) is not list or not intervals:
                _fail("meter intervals required")
            ns, previous_end = 0, -1
            for window in intervals:
                if type(window) is not list or len(window) != 2:
                    _fail("invalid interval")
                start, end = (_natural(v) for v in window)
                if start < previous_end or end <= start:
                    _fail("overlapping or unordered activity windows")
                if start < run["started_ns"] or end > finished_ns:
                    _fail("activity outside locked run window")
                previous_end = end
                for other in self.runs.values():
                    if other is not run and other["lane"] == run["lane"]:
                        if any(start < b and a < end for a, b in other.get("intervals", [])):
                            _fail("double-counted activity on the same meter lane")
                ns += end - start
            if meter_hash != _digest(self.meter_manifest(e["run"], finished_ns, intervals, e["original"])):
                _fail("meter receipt does not bind the declared activity windows")
            charge = (ns + _SECOND - 1) // _SECOND
            _natural(charge, positive=True)
            # Overruns must be recorded, not discarded to manufacture compliance.
            run.update(status=e["outcome"], intervals=intervals, finished_ns=finished_ns, meter=e["meter"],
                       original=e["original"], receipt=e["receipt"], result=e["result"],
                       charged_seconds=charge)
            return
        _fail("unknown event type")


class ResearchLedger:
    """SQLite event journal; every mutation pins the caller's prior receipt.

    The external Anchor must be separately retained by the coordinator; reading
    it from this same database is not independent verification.
    """

    def __init__(self, path):
        self.path = Path(path)

    def _connect(self):
        if self.path.is_symlink() or not self.path.is_file():
            _fail("invalid ledger path")
        return sqlite3.connect(self.path, timeout=5)

    @classmethod
    def create(cls, path, *, batch, budget_seconds, authority, legacy_accounting):
        event = {
            "event": "baseline", "format": FORMAT, "batch": batch,
            "budget_seconds": budget_seconds, "authority_sha256": _digest(authority),
            "legacy_accounting": legacy_accounting, "unit": "AI-equivalent-second",
        }
        state = _State()
        state.apply(event)
        result = cls(path)
        # Exclusive open: never recreate/overwrite an existing budget.
        with result.path.open("xb"):
            pass
        with closing(result._connect()) as db, db:
            db.execute("CREATE TABLE events(sequence INTEGER PRIMARY KEY, payload BLOB NOT NULL, chain TEXT NOT NULL)")
            anchor = cls._insert(db, None, event)
        return result, anchor

    @staticmethod
    def _insert(db, prior, event):
        seq = prior.sequence + 1 if prior else 1
        payload = _canonical(event)
        if len(payload) > _MAX_BYTES:
            _fail("event exceeds size limit")
        chain = _digest(_canonical([prior.sha256 if prior else FORMAT, seq, _digest(payload)]))
        db.execute("INSERT INTO events VALUES (?,?,?)", (seq, payload, chain))
        return Anchor(seq, chain)

    @staticmethod
    def _replay(db, expected):
        state, head = _State(), None
        for seq, payload, chain in db.execute("SELECT sequence,payload,chain FROM events ORDER BY sequence"):
            if type(payload) is not bytes or len(payload) > _MAX_BYTES:
                _fail("invalid serialized event")
            try:
                event = json.loads(payload)
                canonical = _canonical(event)
            except (ValueError, TypeError, UnicodeError, RecursionError):
                _fail("invalid serialized event")
            if canonical != payload or seq != (head.sequence + 1 if head else 1):
                _fail("invalid event sequence")
            verified = _digest(_canonical([head.sha256 if head else FORMAT, seq, _digest(payload)]))
            if verified != chain:
                _fail("event digest mismatch")
            state.apply(event)
            head = Anchor(seq, verified)
        if head is None:
            _fail("empty ledger")
        if not isinstance(expected, Anchor) or expected != head:
            _fail("external receipt does not pin current ledger")
        return state, head

    def _append(self, expected, event):
        try:
            with closing(self._connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                state, prior = self._replay(db, expected)
                state.apply(event)
                anchor = self._insert(db, prior, event)
                # Read the resulting projection before publishing the receipt.
                self._replay(db, anchor)
                return anchor
        except sqlite3.DatabaseError as exc:
            raise LedgerError("ledger unavailable or structurally invalid") from exc

    def _read(self, expected):
        try:
            with closing(self._connect()) as db, db:
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                return self._replay(db, expected)[0]
        except sqlite3.DatabaseError as exc:
            raise LedgerError("ledger unavailable or structurally invalid") from exc

    def register(self, expected, *, source, kind, content):
        """Hash source bytes, persist only digest/identifier/classification."""
        if type(content) is not bytes:
            _fail("source bytes required")
        return self._append(expected, {"event": "source", "source": source, "kind": kind,
                                       "sha256": _digest(content)})

    def plan(self, expected, *, plan, mode, protocol_commit, design, adapter, inputs):
        if type(inputs) is not list or any(type(k) is not str for k in inputs):
            _fail("invalid input identifiers")
        return self._append(expected, {"event": "plan", "plan": plan, "mode": mode,
                                       "protocol_commit": protocol_commit, "design": design,
                                       "adapter": adapter, "inputs": sorted(inputs)})

    def reserve(self, expected, *, run, plan, lane, reserve_seconds):
        return self._append(expected, {"event": "reserve", "run": run, "plan": plan,
                                       "lane": lane, "reserve_seconds": reserve_seconds})

    def transition(self, expected, *, run, action):
        if action not in {"cancel", "unknown"}:
            _fail("invalid transition")
        return self._append(expected, {"event": action, "run": run})

    def start_manifest(self, expected, *, run, started_ns, original):
        return self._read(expected).start_manifest(run, started_ns, original)

    def start(self, expected, *, run, started_ns, original, receipt):
        return self._append(expected, {"event": "start", "run": run, "started_ns": started_ns,
                                      "start_original": original, "start_receipt": receipt})

    def meter_manifest(self, expected, *, run, finished_ns, intervals, original):
        return self._read(expected).meter_manifest(run, finished_ns, intervals, original)

    def execution_manifest(self, expected, *, run, result):
        return self._read(expected).execution_manifest(run, result)

    def settle(self, expected, *, run, outcome, finished_ns, intervals, meter, original, receipt=None, result=None):
        return self._append(expected, {"event": "settle", "run": run, "outcome": outcome,
                                       "finished_ns": finished_ns, "intervals": intervals, "meter": meter, "original": original,
                                       "receipt": receipt, "result": result})

    def status(self, expected):
        state = self._read(expected)
        charged, held = state.totals()
        budget = state.baseline["budget_seconds"]
        return {
            "format": FORMAT, "batch": state.baseline["batch"],
            "budget_seconds": budget, "charged_seconds": charged, "held_seconds": held,
            "available_seconds": max(0, budget-charged-held),
            "charged_overrun_seconds": max(0, charged-budget),
            "encumbrance_overrun_seconds": max(0, charged+held-budget),
            "legacy_accounting": state.baseline["legacy_accounting"],
            "runs": {key: val["status"] for key, val in sorted(state.runs.items())},
            "scientific_acceptance": False, "authority_validated": False,
            "external_receipt_matched": True,
        }

    def verify_run(self, expected, *, run, authority, sources):
        """Replay the event journal and rehash all supplied plan/result originals.

        Requires caller-provided raw originals; the hash alone is not evidence
        that these are genuine measurements or substantively valid results.
        """
        state = self._read(expected)
        if _digest(authority) != state.baseline["authority_sha256"]:
            _fail("authority artifact digest mismatch")
        item = _lookup(state.runs, _id(run))
        if item["status"] != "settled":
            _fail("run not successfully settled")
        plan = _lookup(state.plans, item["plan"])
        source_ids = {plan["design"], plan["adapter"], *plan["inputs"],
                      item["start_original"], item["start_receipt"], item["meter"],
                      item["original"], item["receipt"], item["result"]}
        if type(sources) is not dict or set(sources) != source_ids:
            _fail("missing or extraneous originals")
        for key in source_ids:
            if _digest(sources[key]) != state.sources[key]["sha256"]:
                _fail("source artifact digest mismatch")
        if (sources[item["start_receipt"]] != state.start_manifest(run, item["started_ns"], item["start_original"]) or
                sources[item["meter"]] != state.meter_manifest(run, item["finished_ns"], item["intervals"], item["original"]) or
                sources[item["receipt"]] != state.execution_manifest(run, item["result"])):
            _fail("source binding mismatch")
        return {
            "format": FORMAT, "batch": state.baseline["batch"],
            "run": run, "plan": item["plan"], "mode": plan["mode"],
            "protocol_commit": plan["protocol_commit"],
            "charged_seconds": item["charged_seconds"],
            "started_unix_ns": item["started_ns"], "finished_unix_ns": item["finished_ns"],
            "originals_verified": sorted(source_ids), "source_bytes_match": True,
            "scientific_acceptance": False, "authority_validated": False,
            "measurement_validated": False, "origin_authenticated": False,
        }
