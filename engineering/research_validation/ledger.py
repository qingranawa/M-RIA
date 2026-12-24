"""Append-only attempt events and structural verification of resource history."""
from dataclasses import dataclass

from .design import FrameworkError, canonical, digest, sha_text

FORMAT = "MRIA-VALIDATION-LEDGER/1"
RECOVERY = "recovery_unanchored"
RECOVERY_REASONS = {"no-external-anchor", "checkpoint-ahead-of-anchor", "empty-file-recovered"}
TERMINAL = {"success", "failed", "unknown"}

SCHEMA = """
CREATE TABLE metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE attempts (
    id INTEGER PRIMARY KEY,
    ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
    status TEXT NOT NULL CHECK (status IN ('running', 'success', 'failed', 'unknown')),
    elapsed_ns INTEGER CHECK (elapsed_ns >= 0),
    reason TEXT
);
CREATE INDEX attempts_by_ordinal ON attempts(ordinal,id);
CREATE TABLE results (
    ordinal INTEGER PRIMARY KEY CHECK (ordinal >= 0),
    unit_sha256 TEXT NOT NULL,
    payload BLOB NOT NULL,
    result_sha256 TEXT NOT NULL
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    attempt_id INTEGER,
    ordinal INTEGER,
    status TEXT NOT NULL,
    elapsed_ns INTEGER,
    reason TEXT,
    result_sha256 TEXT,
    chain_sha256 TEXT NOT NULL
);
CREATE UNIQUE INDEX events_started ON events(attempt_id) WHERE status='running';
CREATE UNIQUE INDEX events_finished ON events(attempt_id)
    WHERE status IN ('success','failed','unknown');
CREATE INDEX events_attempt ON events(attempt_id,id);
"""


def genesis(lock, partition, count):
    return digest(canonical([FORMAT, lock, partition, count]))


def _corrupt():
    raise FrameworkError("corrupt checkpoint attempt ledger")


def _natural(value, lo=0):
    return type(value) is int and lo <= value < (1 << 63)


def _event_shape(attempt, ordinal, status, elapsed, reason, result, total):
    if status == RECOVERY:
        if (attempt is not None or ordinal is not None or elapsed is not None
                or result is not None or reason not in RECOVERY_REASONS):
            _corrupt()
        return
    if not _natural(attempt, 1) or not _natural(ordinal) or ordinal >= total:
        _corrupt()
    if status == "running":
        valid = elapsed is None and reason is None and result is None
    elif status == "success":
        valid = _natural(elapsed) and reason is None and sha_text(result)
    elif status == "failed":
        valid = _natural(elapsed) and reason == "adapter-error" and result is None
    elif status == "unknown":
        valid = elapsed is None and reason == "interrupted" and result is None
    else:
        valid = False
    if not valid:
        _corrupt()


@dataclass
class Ledger:
    count: int
    head: str
    original: str
    total: int
    restricted: bool

    def append(self, db, attempt, ordinal, status, elapsed=None, reason=None, result=None):
        """Append exactly one event within the enclosing result/attempt transaction."""
        _event_shape(attempt, ordinal, status, elapsed, reason, result, self.total)
        if status == RECOVERY:
            if self.restricted:
                _corrupt()
            self.restricted = True
        sequence = self.count + 1
        previous = self.head
        event = (sequence, attempt, ordinal, status, elapsed, reason, result)
        head = digest(canonical([previous, list(event)]))
        db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?)", (*event, head))
        db.executemany("UPDATE metadata SET value=? WHERE name=?",
                       ((str(sequence), "ledger_events"), (head, "ledger_sha256")))
        self.count, self.head = sequence, head

    def prefix_root(self, db, cutoff):
        if not _natural(cutoff) or cutoff > self.count:
            raise FrameworkError("checkpoint ledger prefix out of range")
        if not cutoff:
            return self.original
        found = db.execute("SELECT chain_sha256 FROM events WHERE id=?", (cutoff,)).fetchone()
        if found is None:
            _corrupt()
        return found[0]


def audit(db, expected_metadata, initial, total):
    """Verify both the event chain and exact projections before any recovery writes."""
    meta = dict(db.execute("SELECT name,value FROM metadata"))
    if (set(meta) != {*expected_metadata, "ledger_events", "ledger_sha256"}
            or any(meta[key] != val for key, val in expected_metadata.items())):
        _corrupt()
    count = 0
    head = initial
    recovery_count = 0
    for row in db.execute("""SELECT id,attempt_id,ordinal,status,elapsed_ns,reason,
                             result_sha256,chain_sha256 FROM events ORDER BY id"""):
        sequence, attempt, ordinal, status, elapsed, reason, result, claimed = row
        count += 1
        if sequence != count:
            _corrupt()
        _event_shape(attempt, ordinal, status, elapsed, reason, result, total)
        recovery_count += status == RECOVERY
        head = digest(canonical([head, list(row[:-1])]))
        if claimed != head:
            _corrupt()
    if (meta["ledger_events"] != str(count) or meta["ledger_sha256"] != head
            or recovery_count > 1):
        _corrupt()

    # No event (other than the explicitly typed recovery marker) can exist without
    # exactly one corresponding attempt row.
    if db.execute("""SELECT 1 FROM events e LEFT JOIN attempts a ON e.attempt_id=a.id
                     WHERE e.status<>? AND a.id IS NULL LIMIT 1""", (RECOVERY,)).fetchone():
        _corrupt()

    old_id = 0
    old_start = 0
    # The join exposes missing/duplicate events and permits checking the persisted
    # attempt projection without constructing an in-memory million-unit ledger.
    rows = db.execute("""SELECT a.id, a.ordinal, a.status, a.elapsed_ns, a.reason,
                                initial.id, initial.ordinal,
                                final.id, final.ordinal, final.status, final.elapsed_ns,
                                final.reason, final.result_sha256, r.result_sha256
                         FROM attempts a
                         LEFT JOIN events initial ON initial.attempt_id=a.id AND initial.status='running'
                         LEFT JOIN events final ON final.attempt_id=a.id
                             AND final.status IN ('success','failed','unknown')
                         LEFT JOIN results r ON r.ordinal=a.ordinal
                         ORDER BY a.id""")
    for row in rows:
        (number, ordinal, status, elapsed, reason, start, start_ord, finish, finish_ord,
         finish_status, finish_elapsed, finish_reason, finish_result, stored_result) = row
        if number != old_id + 1 or start is None or start <= old_start or start_ord != ordinal:
            _corrupt()
        old_id, old_start = number, start
        if status == "running":
            if finish is not None or elapsed is not None or reason is not None:
                _corrupt()
        elif (finish is None or finish <= start or finish_ord != ordinal
              or (status, elapsed, reason) != (finish_status, finish_elapsed, finish_reason)
              or (status == "success" and stored_result != finish_result)):
            _corrupt()
    # All result rows need exactly one successful attempt, no fictitious successes.
    if db.execute("""SELECT 1 FROM results r LEFT JOIN attempts a
                        ON a.ordinal=r.ordinal AND a.status='success'
                     GROUP BY r.ordinal HAVING COUNT(a.id)<>1 LIMIT 1""").fetchone():
        _corrupt()
    # A successful attempt or a still-running attempt is always the last one for
    # that ordinal. A previous interrupted one must be recorded as unknown first.
    previous = previous_finish = previous_status = None
    for ordinal, status, started, finished in db.execute("""SELECT a.ordinal,a.status,s.id,t.id
            FROM attempts a JOIN events s ON s.attempt_id=a.id AND s.status='running'
            LEFT JOIN events t ON t.attempt_id=a.id AND t.status IN ('success','failed','unknown')
            ORDER BY a.ordinal,a.id"""):
        if ordinal == previous and (previous_status in ("running", "success")
                                    or previous_finish is None or previous_finish >= started):
            _corrupt()
        previous, previous_status, previous_finish = ordinal, status, finished
    return Ledger(count, head, initial, total, bool(recovery_count))
