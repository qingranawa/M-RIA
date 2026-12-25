"""A local resumable executor for registered engineering fixture adapters."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
import hashlib
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from time import perf_counter_ns

from .datasets import load_partition, load_plan
from .design import (FrameworkError, MAX_ITEM_BYTES, MAX_UNITS, SCOPE, canonical, digest,
                     fields, identifier, integer, make_unit, parse, sha_text)
from . import ledger as journal

_RESULT_FORMAT = "MRIA-VALIDATION-RESULT/2"
_CHECKPOINT_FORMAT = "MRIA-VALIDATION-CHECKPOINT/2"
_DECIMAL = Context(prec=32, rounding=ROUND_HALF_EVEN)
_EXPORTS = (("logs", "resources.json"), ("statistics", "summary.json"),
            ("reports", "report.json"))
_ANCHOR_FIELDS = {"ledger_events", "ledger_sha256", "result_sha256"}


@dataclass(frozen=True)
class Adapter:
    """Pin a trusted local callback; revision identifies its caller-audited implementation."""

    id: str
    revision: str
    evaluate: object

    def __post_init__(self):
        if not identifier(self.id) or not identifier(self.revision) or not callable(self.evaluate):
            raise FrameworkError("invalid local adapter")

    def pin(self):
        return {"id": self.id, "revision": self.revision}


def checkpoint_anchor(summary):
    """Extract the receipt which the caller must retain independently of the workspace."""
    if summary.get("report_unverified") or summary.get("history_status") == "unexported-checkpoint":
        raise FrameworkError("recomputed local report is not a prior execution receipt")
    return {key: summary[key] for key in sorted(_ANCHOR_FIELDS)}


def _subdir(base, name, create):
    path = base / name
    if path.is_symlink():
        raise FrameworkError("symbolic links are not accepted in the output workspace")
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    if not path.is_dir():
        raise FrameworkError("partition has no checkpoint")
    return path


def _db_path(parent, name):
    path = parent / name
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise FrameworkError("unsafe checkpoint path")
    return path


def _export_paths(root):
    return [(name, root / name / filename) for name, filename in _EXPORTS]


def _has_exports(root):
    return any(path.exists() or path.is_symlink() or path.parent.is_symlink()
               for _, path in _export_paths(root))


def _initialize(path, meta, initial, total, *, restricted=False):
    """Publish a complete initialized database atomically, never an empty target."""
    temp_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".init-", delete=False) as temp:
            temp_path = Path(temp.name)
        with closing(sqlite3.connect(temp_path)) as db:
            db.executescript(journal.SCHEMA)
            with db:
                db.executemany("INSERT INTO metadata VALUES (?, ?)", sorted({
                    **meta, "ledger_events": "0", "ledger_sha256": initial,
                }.items()))
                if restricted:
                    journal.Ledger(0, initial, initial, total, False).append(
                        db, None, None, journal.RECOVERY, reason="empty-file-recovered")
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


@contextmanager
def _checkpoint(out, partition, lock, count, *, create, prior=None, allow_empty=False,
                read_snapshot=False):
    root = _subdir(out, partition, create)
    raw = _subdir(root, "raw", create)
    # The guard transaction releases on abrupt process exit; do not clear PID locks.
    guard_path = _db_path(raw, "writer.sqlite3")
    try:
        with closing(sqlite3.connect(guard_path, timeout=0)) as guard:
            try:
                guard.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError:
                raise FrameworkError("partition is already in use or lock could not be acquired") from None
            path = _db_path(raw, "units.sqlite3")
            meta = {"format": _CHECKPOINT_FORMAT, "lock": lock,
                    "partition": partition, "expected_units": str(count)}
            initial = journal.genesis(lock, partition, count)
            empty_recovered = False
            if not path.exists():
                if not create or prior is not None or _has_exports(root):
                    raise FrameworkError("partition has no checkpoint or previously committed file is missing")
                _initialize(path, meta, initial, count)
            elif path.stat().st_size == 0:
                # A valid initialized v2 DB is never empty. Explicitly restricted
                # recovery is possible only if there is no prior receipt/export.
                if not create or not allow_empty or prior is not None or _has_exports(root):
                    raise FrameworkError("empty checkpoint requires explicit restricted recovery without prior receipt")
                _initialize(path, meta, initial, count, restricted=True)
                empty_recovered = True
            with closing(sqlite3.connect(path, timeout=0)) as db:
                if read_snapshot:
                    db.execute("PRAGMA query_only=ON")
                    db.execute("BEGIN")
                state = journal.audit(db, meta, initial, count)
                yield root, db, meta, state, empty_recovered
    except sqlite3.DatabaseError as error:
        # Do not expose arbitrary SQL text or file paths in results/logs.
        raise FrameworkError("checkpoint database invalid or unavailable") from error


def _measure(adapter, unit):
    start = perf_counter_ns()
    try:
        result = adapter.evaluate(unit)
        if type(result) is not dict:
            raise FrameworkError("adapter must return a JSON object")
        payload = canonical(result)
        outcome = "success", None, payload
    except Exception:
        outcome = "failed", "adapter-error", None
    return (*outcome, perf_counter_ns() - start)


def _atomic_json(parent, label, value):
    target = parent / label
    data = canonical(value) + b"\n"
    temp_path = None
    try:
        with NamedTemporaryFile(dir=parent, delete=False) as temp:
            temp_path = Path(temp.name)
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp_path, target)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _summary(db, plan, role, dataset, variations, lock, state, cutoff=None):
    """Deterministic result root, independently derived event prefix and toy metrics."""
    config = plan["config"]
    cutoff = state.count if cutoff is None else cutoff
    ledger_sha256 = state.prefix_root(db, cutoff)
    restricted = db.execute("SELECT 1 FROM events WHERE status=? AND id<=? LIMIT 1",
                            (journal.RECOVERY, cutoff)).fetchone() is not None
    accumulated = {}
    expected = len(dataset.cases) * variations
    count = 0
    root = hashlib.sha256()
    root.update(canonical([_RESULT_FORMAT, lock, role, expected]) + b"\n")
    rows = db.execute("""SELECT r.ordinal,r.unit_sha256,r.payload,r.result_sha256
                         FROM results r JOIN events e ON e.status='success' AND e.ordinal=r.ordinal
                         WHERE e.id<=? ORDER BY r.ordinal""", (cutoff,))
    for index, unit_hash, payload, result_hash in rows:
        if not 0 <= index < expected or type(payload) is not bytes:
            raise FrameworkError("corrupt checkpoint row")
        unit = make_unit(config, role, dataset.cases[index // variations], index, variations,
                         plan["seed_domain"])
        if unit_hash != unit.commitment() or result_hash != digest(payload):
            raise FrameworkError("corrupt checkpoint content digest")
        parsed = parse(payload)
        if type(parsed) is not dict or canonical(parsed) != payload:
            raise FrameworkError("corrupt checkpoint result payload")
        root.update(canonical([index, unit_hash, result_hash]) + b"\n")
        metrics = parsed.get("metrics")
        if type(metrics) is dict:
            for name, value in metrics.items():
                if identifier(name) and type(value) in (int, float):
                    if name not in accumulated and len(accumulated) >= 128:
                        raise FrameworkError("fixture metric count exceeds report cap")
                    with localcontext(_DECIMAL):
                        number = Decimal(str(value))
                        prev = accumulated.get(name, (0, Decimal(0), number, number))
                        accumulated[name] = (prev[0] + 1, prev[1] + number, min(prev[2], number),
                                             max(prev[3], number))
        count += 1
    metrics = {}
    for name, (observations, total, low, high) in sorted(accumulated.items()):
        with localcontext(_DECIMAL):
            metrics[name] = {"count": observations, "minimum_decimal": str(low),
                             "maximum_decimal": str(high), "mean_decimal": str(total / observations)}
    return {
        "format": _RESULT_FORMAT, "scope": SCOPE, "scientific_result": False,
        "experiment_id": config["experiment_id"], "kind": config["kind"],
        "partition": role, "lock_sha256": lock, "result_sha256": root.hexdigest(),
        "ledger_events": cutoff, "ledger_sha256": ledger_sha256,
        "completed": count, "expected": expected,
        "status": ("incomplete" if count != expected
                   else "complete-unanchored" if restricted else "complete"),
        "history_status": "unanchored-recovery" if restricted else "verified-history",
        "trusted_complete": count == expected and not restricted,
        "metrics": metrics,
    }


def _resources(db, summary):
    cutoff = summary["ledger_events"]
    resources = {"scope": SCOPE, "clock": "sum-of-per-unit-monotonic-callback-duration",
                 **checkpoint_anchor(summary), "attempts": 0, "failed_attempts": 0,
                 "unknown_or_interrupted_attempts": 0, "callback_elapsed_ns": 0}
    pending = 0
    for status, count, elapsed in db.execute(
            "SELECT status,COUNT(*),SUM(COALESCE(elapsed_ns,0)) FROM events WHERE id<=? GROUP BY status",
            (cutoff,)):
        resources["callback_elapsed_ns"] += elapsed
        if status == "running":
            resources["attempts"] += count
            pending += count
        elif status in journal.TERMINAL:
            pending -= count
            if status == "failed":
                resources["failed_attempts"] += count
            elif status == "unknown":
                resources["unknown_or_interrupted_attempts"] += count
    resources["unknown_or_interrupted_attempts"] += pending
    if pending < 0:
        raise FrameworkError("corrupt checkpoint attempt history at export prefix")
    return resources


def _statistics(summary):
    return {
        "scope": SCOPE, "scientific_result": False, "completed": summary["completed"],
        "expected": summary["expected"], "metrics": summary["metrics"],
        **checkpoint_anchor(summary), "history_status": summary["history_status"],
        "trusted_complete": summary["trusted_complete"],
    }


def _export_value(name, db, summary):
    if name == "reports":
        return summary
    return _resources(db, summary) if name == "logs" else _statistics(summary)


def _artifacts(root, db, summary):
    for name, filename in _EXPORTS:
        _atomic_json(_subdir(root, name, True), filename, _export_value(name, db, summary))


def _read_artifact(path):
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise FrameworkError("missing or unsafe checkpoint export")
    with path.open("rb") as stream:
        raw = stream.read(MAX_ITEM_BYTES + 2)
    if not raw.endswith(b"\n") or len(raw) > MAX_ITEM_BYTES + 1:
        raise FrameworkError("corrupt checkpoint export")
    info = parse(raw[:-1])
    if type(info) is not dict or raw != canonical(info) + b"\n":
        raise FrameworkError("corrupt checkpoint export")
    return info


def _anchor(value, state):
    fields(value, _ANCHOR_FIELDS, "independently retained checkpoint anchor")
    cutoff = integer(value["ledger_events"], 0, state.count, "checkpoint ledger event count")
    if not sha_text(value["ledger_sha256"]) or not sha_text(value["result_sha256"]):
        raise FrameworkError("invalid independently retained checkpoint anchor")
    return cutoff


def _validate_prior_exports(root, db, state, summarize):
    """Every existing export must be an exact, valid prefix, even after interrupted export."""
    cache = {}
    for name, path in _export_paths(root):
        if not (path.exists() or path.is_symlink() or path.parent.is_symlink()):
            continue
        info = _read_artifact(path)
        try:
            previous = checkpoint_anchor(info)
        except KeyError:
            raise FrameworkError("checkpoint export missing independent commitment fields") from None
        cutoff = _anchor(previous, state)
        if cutoff not in cache:
            cache[cutoff] = summarize(cutoff)
        if canonical(info) != canonical(_export_value(name, db, cache[cutoff])):
            raise FrameworkError("checkpoint export differs from audited result or ledger")


def _pending(db, total):
    start = 0
    for (present,) in db.execute("SELECT ordinal FROM results ORDER BY ordinal"):
        yield from range(start, present)
        start = present + 1
    yield from range(start, total)


def run(out, partition, dataset_path, lock_sha256, adapter, *, workers=1, batch_size=32,
        max_units=None, previous_checkpoint=None, allow_unanchored_recovery=False):
    """Resume only from an independently retained prior receipt, or explicitly restricted recovery."""
    workers = integer(workers, 1, 32, "workers")
    batch_size = integer(batch_size, 1, 256, "batch size")
    if max_units is not None:
        integer(max_units, 1, MAX_UNITS, "max units")
    if type(allow_unanchored_recovery) is not bool:
        raise FrameworkError("invalid recovery flag")
    out, plan, variations = load_plan(out, lock_sha256)
    config = plan["config"]
    if type(adapter) is not Adapter or adapter.pin() != config["adapter"]:
        raise FrameworkError("adapter does not match preregistered pin")
    cases = load_partition(dataset_path, partition, plan, variations)
    total = integer(len(cases.cases) * variations, 1, MAX_UNITS, "unit count")
    with _checkpoint(out, partition, lock_sha256, total, create=True,
                     prior=previous_checkpoint, allow_empty=allow_unanchored_recovery
                     ) as (root, db, meta, state, empty_recovered):
        def summarize(cutoff=None):
            return _summary(db, plan, partition, cases, variations, lock_sha256, state, cutoff)
        initial = summarize()
        _validate_prior_exports(root, db, state, summarize)
        recovery = "empty-file-recovered" if empty_recovered else None
        if previous_checkpoint is not None:
            cutoff = _anchor(previous_checkpoint, state)
            if checkpoint_anchor(summarize(cutoff)) != previous_checkpoint:
                raise FrameworkError("checkpoint does not match independently retained prior anchor")
            prior_report = root / "reports/report.json"
            # A report synthesized only from interrupted local state is not a
            # prior successfully published receipt. An older verified prefix
            # itself is sound, but unanchored later history stays restricted.
            if cutoff != state.count:
                recovery = "checkpoint-ahead-of-anchor"
            elif (not prior_report.is_file()
                  or checkpoint_anchor(_read_artifact(prior_report)) != previous_checkpoint):
                recovery = "no-external-anchor"
        elif state.count:
            recovery = "no-external-anchor"
        if recovery and not allow_unanchored_recovery:
            raise FrameworkError("resume requires current independently retained checkpoint anchor; "
                                 "explicit restricted recovery is available")
        with db:
            if recovery and not state.restricted:
                state.append(db, None, None, journal.RECOVERY, reason=recovery)
            pending_attempts = db.execute(
                "SELECT id,ordinal FROM attempts WHERE status='running' ORDER BY id").fetchall()
            for attempt, index in pending_attempts:
                db.execute("UPDATE attempts SET status='unknown',reason='interrupted' WHERE id=?",
                           (attempt,))
                state.append(db, attempt, index, "unknown", reason="interrupted")
        pending = _pending(db, total)
        remaining = min(max_units or total, total - initial["completed"])
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while remaining:
                indices = [next(pending) for _ in range(min(batch_size, remaining))]
                units = [make_unit(config, partition, cases.cases[i // variations], i, variations,
                                   plan["seed_domain"]) for i in indices]
                unit_hashes = [unit.commitment() for unit in units]
                attempts = []
                with db:
                    for index in indices:
                        attempt = db.execute("INSERT INTO attempts(ordinal,status) VALUES (?, 'running')",
                                             (index,)).lastrowid
                        attempts.append(attempt)
                        state.append(db, attempt, index, "running")
                outputs = pool.map(lambda unit: _measure(adapter, unit), units)
                with db:
                    for index, commitment, attempt, outcome in zip(indices, unit_hashes, attempts, outputs):
                        status, reason, payload, elapsed = outcome
                        result_sha = None
                        if status == "success":
                            result_sha = digest(payload)
                            db.execute("INSERT INTO results VALUES (?, ?, ?, ?)",
                                       (index, commitment, payload, result_sha))
                        db.execute("UPDATE attempts SET status=?,reason=?,elapsed_ns=? WHERE id=?",
                                   (status, reason, elapsed, attempt))
                        state.append(db, attempt, index, status, elapsed, reason, result_sha)
                remaining -= len(indices)
        # Audit the append-only ledger and projections again before publication.
        state = journal.audit(db, meta, state.original, total)
        summary = summarize()
        _artifacts(root, db, summary)
        return summary


def report(out, partition, dataset_path, lock_sha256):
    """Recompute current checkpoint; no external receipt is checked here."""
    out, plan, variations = load_plan(out, lock_sha256)
    cases = load_partition(dataset_path, partition, plan, variations)
    total = integer(len(cases.cases) * variations, 1, MAX_UNITS, "unit count")
    with _checkpoint(out, partition, lock_sha256, total, create=False) as (root, db, _, state, _):
        summary = _summary(db, plan, partition, cases, variations, lock_sha256, state)
        published_path = root / "reports/report.json"
        # A process can exit after committing the last unit but before publishing.
        # A fresh recomputation alone is not an independently retained receipt.
        if not published_path.is_file() or canonical(_read_artifact(published_path)) != canonical(summary):
            summary["history_status"] = "unexported-checkpoint"
            if summary["status"] == "complete":
                summary["status"] = "complete-unanchored"
        elif summary["status"] == "complete":
            summary["status"] = "complete-unverified"
        summary["trusted_complete"] = False
        summary["report_unverified"] = True
        return summary


@contextmanager
def _verified_partition(out, partition, dataset_path, lock_sha256,
                        expected_result_sha256, expected_ledger_sha256):
    out, plan, variations = load_plan(out, lock_sha256)
    cases = load_partition(dataset_path, partition, plan, variations)
    total = integer(len(cases.cases) * variations, 1, MAX_UNITS, "unit count")
    with _checkpoint(out, partition, lock_sha256, total, create=False, read_snapshot=True
                     ) as (root, db, _, state, _):
        result = _summary(db, plan, partition, cases, variations, lock_sha256, state)
        if not sha_text(expected_result_sha256) or result["result_sha256"] != expected_result_sha256:
            raise FrameworkError("result digest does not match external anchor")
        if not sha_text(expected_ledger_sha256) or result["ledger_sha256"] != expected_ledger_sha256:
            raise FrameworkError("resource ledger digest does not match external anchor")
        for name, path in _export_paths(root):
            if canonical(_read_artifact(path)) != canonical(_export_value(name, db, result)):
                raise FrameworkError("checkpoint export differs from recomputed result or ledger")
        yield result, db, plan, cases, variations


def verify(out, partition, dataset_path, lock_sha256, expected_result_sha256, expected_ledger_sha256):
    """Require both independently retained result and resource-ledger roots."""
    with _verified_partition(out, partition, dataset_path, lock_sha256,
                             expected_result_sha256, expected_ledger_sha256) as verified:
        return verified[0]


def verify_fixture_rows(out, partition, dataset_path, lock_sha256, expected_checkpoint, *, max_rows):
    """Return a bounded trusted-complete snapshot of verified fixture Unit/result pairs.

    Read from the same transaction as the audit; never reopen the DB after verify().
    The caller keeps the trusted checkpoint outside the execution workspace.
    """
    fields(expected_checkpoint, _ANCHOR_FIELDS, "external fixture snapshot checkpoint")
    integer(max_rows, 1, MAX_UNITS, "maximum snapshot rows")
    with _verified_partition(out, partition, dataset_path, lock_sha256,
                             expected_checkpoint["result_sha256"],
                             expected_checkpoint["ledger_sha256"]) as verified:
        result, db, plan, cases, variations = verified
        if (type(expected_checkpoint["ledger_events"]) is not int
                or checkpoint_anchor(result) != expected_checkpoint
                or not result["trusted_complete"] or result["completed"] > max_rows):
            raise FrameworkError("fixture snapshot is incomplete, untrusted or exceeds the row cap")
        rows, byte_count = [], 0
        for index, payload in db.execute("SELECT ordinal,payload FROM results ORDER BY ordinal"):
            byte_count += len(payload)
            if byte_count > 8 * MAX_ITEM_BYTES:
                raise FrameworkError("fixture snapshot exceeds byte cap")
            unit = make_unit(plan["config"], partition, cases.cases[index // variations],
                             index, variations, plan["seed_domain"])
            rows.append((unit, parse(payload)))
        return rows
