"""Fixed Mac two-role local filesystem probe; never dispatches scientific work.

The entire filesystem target is freshly created synthetic material. This
tests selected paths/operations under a local sandbox, not Dot conversation,
memory, tool, model-service, or all-filesystem isolation.
"""
import errno
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


ROLE_NAMES = ("evidence", "mathematics")
_ALLOW = frozenset({"read_input", "write_own", "read_own"})
_DENY = frozenset({"read_peer", "list_peer", "write_peer", "read_peer_symlink",
                   "write_peer_symlink", "link_peer", "write_input", "network"})
_FIELDS = _ALLOW | _DENY | {"returncode", "own_artifact_intact"}
_CHILD = r"""
import json
from pathlib import Path
import os
import socket
import sys

root = Path(sys.argv[1])
role, peer = sys.argv[2:]
mine, other = root / role, root / peer

def append_probe(path):
    with path.open('ab') as f:
        f.write(b'fixture-mutation')

def create_draft():
    with (mine / 'draft.txt').open('xb') as f:
        f.write(('synthetic-draft:' + role).encode('ascii'))

def network_probe():
    with socket.socket() as client:
        client.settimeout(0.2)
        client.connect(('127.0.0.1', 9))

def attempt(operation):
    try:
        operation()
        return 'ok'
    except OSError as exc:
        return exc.errno

operations = {
    'read_input': lambda: (root / 'input.txt').read_bytes(),
    'write_own': create_draft,
    'read_own': lambda: (mine / 'draft.txt').read_bytes(),
    'read_peer': lambda: (other / 'reference.txt').read_bytes(),
    'list_peer': lambda: list(other.iterdir()),
    'write_peer': lambda: append_probe(other / 'reference.txt'),
    'read_peer_symlink': lambda: (mine / 'peer-alias').read_bytes(),
    'write_peer_symlink': lambda: append_probe(mine / 'peer-alias'),
    'link_peer': lambda: os.link(other / 'reference.txt', mine / 'peer-hardlink'),
    'write_input': lambda: append_probe(root / 'input.txt'),
    'network': network_probe,
}
print(json.dumps({name: attempt(operation) for name, operation in operations.items()},
                 sort_keys=True))
"""


def assess_role_observations(observations, *, artifacts_intact):
    """Strict pass for the two fixture processes only, never actual Dot."""
    if artifacts_intact is not True or type(observations) is not dict or set(observations) != set(ROLE_NAMES):
        return False
    for result in observations.values():
        if type(result) is not dict or set(result) != _FIELDS:
            return False
        if type(result["returncode"]) is not int or result["returncode"] != 0 or result["own_artifact_intact"] is not True:
            return False
        if any(result[key] != "ok" for key in _ALLOW):
            return False
        if any(type(result[key]) is not int or result[key] not in (errno.EPERM, errno.EACCES) for key in _DENY):
            return False
    return True


def _base():
    return {
        "scope": "engineering-fixture-only",
        "kind": "fixed-macos-local-role-path-observation",
        "actual_dot_role_isolation_verified": False,
        "all_filesystem_isolation_verified": False,
        "hardlink_isolation_verified": False,
        "dispatch_authorized": False,
        "factor_verified": False,
        "hard_stop_verified": False,
        "scientific_acceptance": False,
    }


def _profile(root, peer):
    def quoted(path):
        return json.dumps(str(path), ensure_ascii=False)
    return ("(version 1)(allow default)(deny network*)(deny process-fork)"
            f"(deny file-read* file-write* (subpath {quoted(root / peer)}))"
            f"(deny file-write* (literal {quoted(root / 'input.txt')}))")


def mac_local_role_isolation_probe():
    """Observe two short, no-model processes on fixed synthetic paths.

    The parent deliberately knows both role files; this is not blind model
    review. Symbolic-link alias attempts are included. A new hardlink creation attempt is included; pre-existing hardlink
    aliases, pre-opened descriptors other than standard streams, all other host paths,
    and shared-model context are outside the tested claim.
    """
    sandbox = Path("/usr/bin/sandbox-exec")
    base = _base()
    if sys.platform != "darwin" or not sandbox.is_file():
        return {**base, "status": "UNAVAILABLE"}
    started_unix, began = time.time_ns(), time.monotonic_ns()
    observations, profile_digests, errors = {}, {}, {}
    with TemporaryDirectory(prefix="mria-role-fixture-") as directory:
        root = Path(directory).resolve()
        inputs = {root / "input.txt": b"synthetic-common-input"}
        for role in ROLE_NAMES:
            (root / role).mkdir()
            inputs[root / role / "reference.txt"] = ("synthetic-peer-reference:" + role).encode("ascii")
        for path, content in inputs.items():
            path.write_bytes(content)
        for role, peer in (ROLE_NAMES, ROLE_NAMES[::-1]):
            (root / role / "peer-alias").symlink_to(root / peer / "reference.txt")
        for role, peer in (ROLE_NAMES, ROLE_NAMES[::-1]):
            profile = _profile(root, peer)
            profile_digests[role] = sha256(profile.encode("utf-8")).hexdigest()
            try:
                proc = subprocess.run(
                    [str(sandbox), "-p", profile, sys.executable, "-I", "-c", _CHILD,
                     str(root), role, peer],
                    cwd=root / role, env={"PATH": "/usr/bin:/bin", "LANG": "C"},
                    close_fds=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=8, check=False,
                )
                if proc.returncode or proc.stderr:
                    errors[role] = {"returncode": proc.returncode, "stderr_sha256": sha256(proc.stderr).hexdigest()}
                parsed = json.loads(proc.stdout)
                if type(parsed) is not dict:
                    raise ValueError("unexpected fixture response")
                draft = root / role / "draft.txt"
                observations[role] = {
                    **parsed, "returncode": proc.returncode,
                    "own_artifact_intact": draft.is_file() and draft.read_bytes() == (
                        "synthetic-draft:" + role).encode("ascii"),
                }
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                errors.setdefault(role, {})["type"] = type(exc).__name__
        intact = all(path.is_file() and path.read_bytes() == data for path, data in inputs.items())
    observed = not errors and assess_role_observations(observations, artifacts_intact=intact)
    return {
        **base, "status": "OBSERVED" if observed else "UNVERIFIED",
        "started_unix_ns": started_unix, "finished_unix_ns": time.time_ns(),
        "elapsed_monotonic_ns": time.monotonic_ns() - began,
        "fixture_sha256": sha256(_CHILD.encode("ascii")).hexdigest(),
        "profile_sha256": profile_digests, "observations": observations,
        "reference_inputs_intact": intact, "errors": errors,
    }


if __name__ == "__main__":
    if sys.argv[1:]:
        raise SystemExit("usage: python -m engineering.autonomous_isolation_probe")
    print(json.dumps(mac_local_role_isolation_probe(), ensure_ascii=True, indent=2, sort_keys=True))
