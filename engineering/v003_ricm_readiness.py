"""RICM 立项证据状态：只读诊断，不执行模型，不授予权限。"""
import argparse
from datetime import date
import json
from pathlib import Path, PurePosixPath
import stat


ROOT = Path(__file__).resolve().parents[1]
AVAILABILITY_VERSION = "1.0.0"
_REGISTRY_PATHS = ("governance/governance_registry.json", "engineering/governance_registry.json")
_REVIEW_DIRS = (PurePosixPath("modules/RICM/reviews"), PurePosixPath("research/RICM/reviews"))
_MAX_REGISTRY_BYTES = 1024 * 1024


def _unique_fields(fields):
    result = {}
    for key, value in fields:
        if key in result:
            raise ValueError("ambiguous registry object")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("non-finite registry number")


def registry_path(root):
    """Read one authoritative registry; historical checkouts retain the old path."""
    root = Path(root).resolve(strict=True)
    paths = [root / name for name in _REGISTRY_PATHS]
    present = [path for path in paths if path.exists() or path.is_symlink()]
    if not present:
        raise FileNotFoundError("governance registry missing")
    if len(present) != 1:
        raise ValueError("ambiguous governance registry")
    path = present[0]
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("registry must be the canonical repository file")
    return path


def _read_ricm_control(root):
    path = registry_path(root)
    with path.open("rb") as handle:
        data = handle.read(_MAX_REGISTRY_BYTES + 1)
    if len(data) > _MAX_REGISTRY_BYTES:
        raise ValueError("registry exceeds size bound")
    registry = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_fields,
                          parse_constant=_reject_constant)
    controls = registry.get("series_controls") if type(registry) is dict else None
    control = controls.get("RICM") if type(controls) is dict else None
    if type(control) is not dict or type(control.get("state")) is not str:
        raise ValueError("invalid RICM control")
    if control["state"] not in ("reserve", "existing", "approved"):
        raise ValueError("unrecognized RICM state")
    if control["state"] == "existing" and not _nonblank(control.get("evidence")):
        raise ValueError("historical evidence reference missing")
    return control


def _nonblank(value):
    return type(value) is str and bool(value.strip())


def _review_file_present(root, value):
    if (not _nonblank(value) or len(value) > 512 or "\\" in value or ":" in value
            or any(ord(char) < 32 for char in value)):
        return False
    relative = PurePosixPath(value)
    if (relative.is_absolute() or relative.as_posix() != value or ".." in relative.parts
            or not any(relative.is_relative_to(directory) and relative != directory
                       for directory in _REVIEW_DIRS)
            or relative.name.casefold() == "readme.md"):
        return False
    path = root.joinpath(*relative.parts)
    try:
        if path.resolve(strict=True) != path:
            return False
        info = path.stat()
        return stat.S_ISREG(info.st_mode) and info.st_size > 0
    except (OSError, RuntimeError, ValueError):
        return False


def _activation_record(root, control):
    if control["state"] != "approved":
        # An attached decision on a non-approved state is a contradiction, not authority.
        return "MISSING" if control.get("decision") is None else "INVALID"

    decision = control.get("decision")
    if (type(decision) is not dict or decision.get("status") != "approved"
            or not all(_nonblank(decision.get(field)) for field in ("id", "actor", "date", "scope"))):
        return "INVALID"
    try:
        if date.fromisoformat(decision["date"]).isoformat() != decision["date"]:
            return "INVALID"
    except ValueError:
        return "INVALID"

    # Presence/shape is deliberately not a claim about the document or signer.
    return "RECORDED_UNVERIFIED" if _review_file_present(root, decision.get("path")) else "INVALID"


def model_availability(repo_root=ROOT):
    """供 CORE/ENG 查询 RICM 不可执行状态；repo_root 仅用于指定本地签出或隔离测试。"""
    try:
        root = Path(repo_root).resolve(strict=True)
        control = _read_ricm_control(root)
        registry_state = control["state"]
        activation_record = _activation_record(root, control)
    except OSError:
        registry_state, activation_record = "UNAVAILABLE", "NOT_CHECKED"
    except (ValueError, RuntimeError):
        registry_state, activation_record = "INVALID", "NOT_CHECKED"

    if activation_record == "NOT_CHECKED":
        first_check = "REGISTRY_REPAIR_REQUIRED"
    elif activation_record == "MISSING":
        first_check = "PROJECT_LEAD_DECISION_REQUIRED"
    elif activation_record == "INVALID":
        first_check = "ACTIVATION_RECORD_REVIEW_REQUIRED"
    else:
        first_check = "DECISION_AUTHORITY_REVIEW_REQUIRED"

    return {
        "availability_version": AVAILABILITY_VERSION,
        "model_id": "RICM",
        "status": "NOT_AUTHORIZED",
        "executable": False,
        "authorized_for_research_execution": False,
        "authorized_for_real_use": False,
        "registry_state": registry_state,
        "activation_record": activation_record,
        "remaining_checks": [
            first_check,
            "RESOURCE_LIMIT_AND_SCOPE_REVIEW_REQUIRED",
            "INDEPENDENT_REVIEWER_CONFIRMATION_REQUIRED",
        ],
    }


class _StatusParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "Invalid RICM status arguments. See --help.\n")


def main(argv=None):
    _StatusParser(description=__doc__, allow_abbrev=False).parse_args(argv)
    report = model_availability()
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 2 if report["registry_state"] in {"INVALID", "UNAVAILABLE"} else 3


if __name__ == "__main__":
    raise SystemExit(main())
