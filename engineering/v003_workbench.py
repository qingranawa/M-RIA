"""ENG offline synthetic calculator: Python SDK, CLI and self-contained Web export."""
import argparse
from base64 import b64encode
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from typing import Callable, Protocol

from engineering import v003_platform
from engineering.model_contract import ModelDescriptor, ModelRegistry, RunRequest

FORMAT = "M-RIA-ENG-SYNTHETIC-WORKBENCH/1"
_MANIFEST_FORMAT = "M-RIA-ENG-WORKBENCH-MANIFEST/1"
_ASSETS = Path(__file__).with_name("v003_workbench_assets")
_ARMS = ("A", "B", "C", "D")
_REPORT = "report.json"
_INDEX = "index.html"
_MANIFEST = "manifest.json"
_FILE_NAMES = {_INDEX, _REPORT}
_MAX_BUNDLE_FILE_BYTES = 2 * 1024 * 1024


class RegistryPort(Protocol):
    """The CORE v1 runtime contract, injectable by trusted Python code only."""

    def register(self, descriptor: ModelDescriptor, adapter: Callable[[dict], dict]) -> None: ...
    def evaluate(self, request: RunRequest) -> dict: ...


def _scope():
    return {
        "status": "SYNTHETIC_CANDIDATE_ONLY",
        "data_classification": "synthetic",
        "authorized_for_real_use": False,
    }


def _json(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2)
            + "\n").encode("ascii")


def _arm(name):
    if type(name) is not str or name not in _ARMS:
        raise ValueError("unknown built-in arm")
    return name


def _compare(report, left, right):
    rows = report["result"]["output"]["results"]
    a, b = (tuple(map(Fraction, rows[arm]["bounds"])) for arm in (left, right))
    return {
        **_scope(),
        "fixture": "rp004-replay",
        "comparison_kind": "descriptive_only",
        "left": left,
        "right": right,
        "lower_endpoint_delta": str(a[0] - b[0]),
        "upper_endpoint_delta": str(a[1] - b[1]),
        "possible_interval_enclosure": [str(a[0] - b[1]), str(a[1] - b[0])],
        "source_result_sha256": report["result_sha256"],
    }


def safe_script_json(value):
    """Serialize as inert JSON data, never as executable JavaScript or markup."""
    return _json(value).decode("ascii").replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").strip()


def render(snapshot):
    """Render local trusted assets and the fixed, allowlisted SDK snapshot."""
    # Hash exactly the normalized script bytes between tags, independent of
    # checkout newline conventions. JSON contains no literal '<' or '&'.
    code = (_ASSETS / "workbench.js").read_text(encoding="utf-8").rstrip("\n")
    style = (_ASSETS / "workbench.css").read_text(encoding="utf-8").rstrip("\n")
    template = (_ASSETS / "index.html").read_text(encoding="utf-8")
    if "</script" in code.lower() or "</style" in style.lower():
        raise ValueError("invalid trusted assets")
    integrity = b64encode(sha256(code.encode("utf-8")).digest()).decode("ascii")
    style_integrity = b64encode(sha256(style.encode("utf-8")).digest()).decode("ascii")
    values = {"SCRIPT_HASH": integrity, "STYLE_HASH": style_integrity,
              "INLINE_STYLE": style, "FIXTURE_DATA": safe_script_json(snapshot),
              "INLINE_SCRIPT": code}
    for name, value in values.items():
        token = "@@" + name + "@@"
        if template.count(token) != 1:
            raise ValueError("invalid trusted template")
        template = template.replace(token, value, 1)
    return template.encode("utf-8")


def _read_regular(path, invalid):
    if path.is_symlink() or not path.is_file():
        raise ValueError(invalid)
    with path.open("rb") as source:
        data = source.read(_MAX_BUNDLE_FILE_BYTES + 1)
    if len(data) > _MAX_BUNDLE_FILE_BYTES:
        raise ValueError(invalid)
    return data


def _verify(destination):
    directory = Path(destination)
    invalid = "invalid bundle manifest"
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(invalid)
    raw = _read_regular(directory / _MANIFEST, invalid)
    try:
        receipt = json.loads(raw)
        files = receipt["files"]
        well_formed = (
            type(files) is dict and set(files) == _FILE_NAMES
            and all(type(x) is str and len(x) == 64 and
                    all(c in "0123456789abcdef" for c in x) for x in files.values())
            and raw == _json({**_scope(), "format": _MANIFEST_FORMAT, "files": files})
        )
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise ValueError(invalid) from exc
    if not well_formed:
        raise ValueError(invalid)
    for name, digest in files.items():
        if sha256(_read_regular(directory / name, "invalid bundle bytes")).hexdigest() != digest:
            raise ValueError("invalid bundle bytes")
    return receipt


class SyntheticWorkbench:
    """One bounded SDK for synthetic replay. No user-supplied model request or file upload."""

    def __init__(self, registry_factory: Callable[[], RegistryPort] = ModelRegistry):
        self._registry_factory = registry_factory

    def list_fixtures(self) -> list[dict]:
        return v003_platform.catalog()

    def execute(self, fixture: str) -> dict:
        return v003_platform.run_fixture(fixture, registry_factory=self._registry_factory)

    def compare(self, left: str, right: str) -> dict:
        left, right = _arm(left), _arm(right)
        return _compare(self.execute("rp004-replay"), left, right)

    def snapshot(self) -> dict:
        reports = [self.execute(row["id"]) for row in self.list_fixtures()]
        replay = next(report for report in reports if report["fixture"] == "rp004-replay")
        return {
            **_scope(), "format": FORMAT, "comparison_kind": "descriptive_only",
            "reports": reports,
            "comparisons": [_compare(replay, x, y) for x in _ARMS for y in _ARMS],
        }

    def export(self, destination) -> dict:
        dirpath = Path(destination)
        if dirpath.exists() or dirpath.is_symlink():
            raise FileExistsError("destination must not already exist")
        snapshot = self.snapshot()
        files = {_INDEX: render(snapshot), _REPORT: _json(snapshot)}
        manifest = {
            **_scope(), "format": _MANIFEST_FORMAT,
            "files": {name: sha256(value).hexdigest() for name, value in files.items()},
        }
        dirpath.mkdir(exist_ok=False)
        for name, value in {**files, _MANIFEST: _json(manifest)}.items():
            with (dirpath / name).open("xb") as out:
                out.write(value)
        return manifest

    @staticmethod
    def verify(destination) -> dict:
        """Compare expected generated bytes locally. No authenticity or signature attestation."""
        return _verify(destination)


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "工作台参数无效；请用 --help 查看固定用法。\n")


def main(argv=None):
    parser = _ArgumentParser(description="M-RIA 本地合成证据工作台", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("catalog", allow_abbrev=False)
    run = sub.add_parser("run", allow_abbrev=False)
    run.add_argument("fixture", choices=tuple(row["id"] for row in v003_platform.catalog()))
    compare = sub.add_parser("compare", allow_abbrev=False)
    compare.add_argument("left", choices=_ARMS)
    compare.add_argument("right", choices=_ARMS)
    for command in ("export", "verify"):
        child = sub.add_parser(command, allow_abbrev=False)
        child.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    sdk = SyntheticWorkbench()
    try:
        if args.command == "catalog":
            result = {**_scope(), "fixtures": sdk.list_fixtures()}
        elif args.command == "run":
            result = sdk.execute(args.fixture)
        elif args.command == "compare":
            result = sdk.compare(args.left, args.right)
        elif args.command == "export":
            result = sdk.export(args.directory)
        else:
            result = sdk.verify(args.directory)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError):
        parser.exit(2, "工作台操作未完成；请核对固定参数、仓库基线和输出目录。\n")
    sys.stdout.write(_json(result).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
