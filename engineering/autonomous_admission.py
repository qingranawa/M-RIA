"""Prospective admission arithmetic and evidence inventory, engineering only.

This does not start Dot/model tasks, authorize a scientific batch, or authenticate
runtime receipts. Even structurally complete input must be independently verified.
"""
import errno
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import math
import re
import signal
import subprocess
import sys
import time

NS = 1_000_000_000
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", re.ASCII)
ROLES = frozenset({"execution", "evidence", "mathematics", "adversarial", "final", "coordination"})
PRE_DISPATCH = frozenset({"authority", "protocol", "factor", "actual-session", "atomic-reservation", "clock-origin", "termination-guarantee", "isolation", "input-lock"})
POST_EXECUTION = frozenset({"start", "activity", "termination", "output", "sealed-drafts", "independent-reproduction", "review-disagreement"})


class AdmissionError(ValueError):
    pass


def _int(value, *, positive=False):
    if type(value) is not int or value < int(positive):
        raise AdmissionError("integer bound required")
    return value


def _factor(numerator, denominator):
    return Fraction(_int(numerator, positive=True), _int(denominator, positive=True))


def latest_exit_ns(start_ns, reservation_seconds, factor_numerator, factor_denominator, global_exit_ns):
    """Exact floor(e/f) actual seconds, capped by independently locked global exit."""
    start = _int(start_ns)
    e = _int(reservation_seconds, positive=True)
    f = _factor(factor_numerator, factor_denominator)
    end = min(start + (e // f) * NS, _int(global_exit_ns))
    if end <= start:
        raise AdmissionError("no positive execution window")
    return end


def ceiling_charge_seconds(duration_ns, factor_numerator, factor_denominator):
    """Ceil(f*elapsed/NS), for a verified interval or a conservative full-window bound."""
    duration = _int(duration_ns, positive=True)
    f = _factor(factor_numerator, factor_denominator)
    return math.ceil(f * duration / NS)


def inventory(*, role_caps, total_cap, seats, evidence):
    """Validate one six-role seat plan and caps; leave actual capabilities unverified.

    No transition is performed. `evidence` values are raw bytes, not approvals.
    Start/activity/termination/drafts are later evidence, never pre-start claims.
    """
    if type(role_caps) is not dict or set(role_caps) != ROLES:
        raise AdmissionError("exact six role caps required")
    caps = {r: _int(e, positive=True) for r, e in role_caps.items()}
    total = _int(total_cap, positive=True)
    if sum(caps.values()) != total:
        raise AdmissionError("role caps and shared pool inconsistent")
    if type(seats) is not list:
        raise AdmissionError("seat assignment list required")
    by_role = {r: 0 for r in ROLES}
    sessions, lanes, assigned_roles, global_exits, deadlines = set(), set(), set(), set(), []
    for seat in seats:
        if type(seat) is not dict or set(seat) != {"role", "session", "lane", "reserve", "factor_numerator", "factor_denominator", "start_ns", "global_exit_ns"}:
            raise AdmissionError("unexpected or missing seat fields")
        role, session, lane = seat["role"], seat["session"], seat["lane"]
        if (type(role) is not str or role not in ROLES or type(session) is not str or not _ID.fullmatch(session)
                or type(lane) is not str or not _ID.fullmatch(lane)):
            raise AdmissionError("invalid role/session/lane identifier")
        session_key, lane_key = session.casefold(), lane.casefold()
        if role in assigned_roles or session_key in sessions or lane_key in lanes:
            raise AdmissionError("role/session or meter lane reuse")
        assigned_roles.add(role)
        sessions.add(session_key)
        lanes.add(lane_key)
        global_exits.add(_int(seat["global_exit_ns"]))
        if len(global_exits) != 1:
            raise AdmissionError("inconsistent global exit lock")
        e = _int(seat["reserve"], positive=True)
        by_role[role] += e
        deadline = latest_exit_ns(seat["start_ns"], e, seat["factor_numerator"], seat["factor_denominator"], seat["global_exit_ns"])
        deadlines.append({**seat, "latest_exit_ns": deadline})
    if sum(by_role.values()) > total or any(by_role[r] > caps[r] for r in ROLES):
        raise AdmissionError("role or total cap exceeded")
    if type(evidence) is not dict or set(evidence) - PRE_DISPATCH or any(type(v) is not bytes or not v for v in evidence.values()):
        raise AdmissionError("only pre-dispatch evidence bytes allowed")
    missing = sorted(PRE_DISPATCH - evidence.keys())
    missing_roles = sorted(ROLES - assigned_roles)
    locked_shape = {"seat_deadlines": sorted(deadlines, key=lambda s: s["session"]), "role_caps": caps, "total_cap": total}
    shape_sha = sha256(json.dumps(locked_shape, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()
    status = ("BLOCKED_MISSING_SEATS" if missing_roles else
              "BLOCKED_MISSING_EVIDENCE" if missing else "AWAIT_EXTERNAL_VERIFICATION")
    return {"scope": "engineering-fixture-only", "status": status,
            "dispatch_authorized": False, "atomic_reservation_performed": False,
            "factor_verified": False, "hard_stop_verified": False, "role_isolation_verified": False,
            "role_reserved_shape_seconds": by_role, "pool_reserved_shape_seconds": sum(by_role.values()),
            "seat_deadlines_shape": locked_shape["seat_deadlines"], "allocation_shape_sha256": shape_sha,
            "missing_roles": missing_roles, "missing_pre_dispatch": missing, "pre_dispatch_sha256": {k: sha256(v).hexdigest() for k, v in sorted(evidence.items())},
            "post_execution_evidence_not_required_now": sorted(POST_EXECUTION)}


def local_process_probe(timeout_seconds=0.15):
    """Observed harmless subprocess timeout and reaping; not a Dot stop guarantee.

    The process only sleeps. No model invocation, scientific data, or actual
    batch accounting. UTC maps observations to logs and monotonic time measures
    elapsed; process exit observed after kill proves only that process exited.
    """
    if type(timeout_seconds) not in (int, float) or not 0.05 <= timeout_seconds <= 1:
        raise AdmissionError("probe timeout outside safe fixture range")
    started_utc, began = time.time_ns(), time.monotonic_ns()
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    timeout_observed = False
    requested = None
    try:
        proc.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timeout_observed = True
        requested = time.monotonic_ns()
        proc.kill()
        proc.wait(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
    ended = time.monotonic_ns()
    return {"scope": "engineering-fixture-only", "kind": "local-process-observation", "started_unix_ns": started_utc,
            "finished_unix_ns": time.time_ns(), "elapsed_monotonic_ns": ended - began, "timeout_observed": timeout_observed,
            "kill_requested_at_elapsed_ns": None if requested is None else requested - began,
            "returncode": proc.returncode, "process_exit_observed": proc.poll() is not None,
            "dot_or_model_termination_verified": False, "absolute_hard_deadline_guaranteed": False,
            "actual_science_meter_receipt": False}


def mac_containment_probe():
    """Fixed harmless Mac fixture, never accepts arbitrary commands or research inputs.

    The profile denies network and fork; an OS CPU limit is observed separately.
    This is not filesystem isolation, a wall clock cap, or a model meter.
    """
    sandbox = Path("/usr/bin/sandbox-exec")
    if sys.platform != "darwin" or not sandbox.is_file():
        return {"scope": "engineering-fixture-only", "status": "UNAVAILABLE", "dot_or_model_termination_verified": False}
    profile = '(version 1)(allow default)(deny network*)(deny process-fork)'
    program = r"""
import json, os, resource, socket
result = {}
try:
    with socket.socket() as sock:
        sock.settimeout(.1)
        sock.connect(('127.0.0.1', 9))
    result['socket_errno'] = None
except OSError as exc:
    result['socket_errno'] = exc.errno
try:
    child = os.fork()
except OSError as exc:
    result['fork_errno'] = exc.errno
else:
    if child == 0:
        os._exit(0)
    os.waitpid(child, 0)
    result['fork_errno'] = None
resource.setrlimit(resource.RLIMIT_CPU, (1, 1))
result['cpu_limit_seconds'] = list(resource.getrlimit(resource.RLIMIT_CPU))
print(json.dumps(result, sort_keys=True), flush=True)
while True:
    pass
"""
    started_utc, began = time.time_ns(), time.monotonic_ns()
    child = subprocess.Popen([str(sandbox), "-p", profile, sys.executable, "-c", program],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    parent_timeout = False
    try:
        out, err = child.communicate(timeout=8)
    except subprocess.TimeoutExpired:
        parent_timeout = True
        child.kill()
        out, err = child.communicate(timeout=5)
    ended = time.monotonic_ns()
    try:
        details = json.loads(out)
    except (ValueError, TypeError):
        details = None
    observed = (not parent_timeout and child.returncode in {-signal.SIGXCPU, -signal.SIGKILL}
                and type(details) is dict and details.get("socket_errno") == errno.EPERM
                and details.get("fork_errno") == errno.EPERM and details.get("cpu_limit_seconds") == [1, 1])
    return {"scope": "engineering-fixture-only", "kind": "fixed-macos-containment-observation", "status": "OBSERVED" if observed else "UNVERIFIED",
            "started_unix_ns": started_utc, "finished_unix_ns": time.time_ns(), "elapsed_monotonic_ns": ended - began,
            "profile_sha256": sha256(profile.encode("ascii")).hexdigest(), "fixture_sha256": sha256(program.encode("ascii")).hexdigest(),
            "process_exit_observed": child.poll() is not None, "returncode": child.returncode, "parent_timeout": parent_timeout,
            "observations": details, "stderr": err.decode("utf-8", errors="replace")[:2000],
            "absolute_hard_deadline_guaranteed": False, "filesystem_isolation_verified": False,
            "dot_or_model_termination_verified": False, "actual_science_meter_receipt": False}


if __name__ == "__main__":
    probe = mac_containment_probe if sys.argv[1:] == ["--mac-containment"] else local_process_probe
    if sys.argv[1:] not in ([], ["--mac-containment"]):
        raise SystemExit("usage: python -m engineering.autonomous_admission [--mac-containment]")
    print(json.dumps(probe(), sort_keys=True, indent=2))
