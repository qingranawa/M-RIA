"""Build and verify deterministic construction-only M-RIA usable assets."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
HEX = re.compile(r"[a-f0-9]{64}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


_WINDOWS_DEVICE_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", re.IGNORECASE)


def safe_name(name):
    if not isinstance(name, str):
        raise ValueError("unsafe member")
    p = PurePosixPath(name)
    if not name or p.as_posix() != name or not p.parts or p.is_absolute() or any(
            part in (".", "..") or part.endswith((".", " "))
            or _WINDOWS_DEVICE_NAME.fullmatch(part.split(".", 1)[0].rstrip(" "))
            or any(ord(c) < 32 or c in '<>:"/\\|?*' for c in part)
            for part in p.parts):
        raise ValueError("unsafe member")


def validate_dependencies(entries):
    if not isinstance(entries, list):
        raise ValueError("invalid result entries")
    graph = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("invalid result entry")
        name = entry.get("path")
        safe_name(name)
        dependencies = entry.get("dependencies")
        if name in graph or not isinstance(dependencies, list):
            raise ValueError("invalid or duplicate result dependency declaration")
        for dependency in dependencies:
            safe_name(dependency)
        if len(set(dependencies)) != len(dependencies):
            raise ValueError("duplicate result dependency")
        graph[name] = dependencies
    if any(dependency not in graph for dependencies in graph.values() for dependency in dependencies):
        raise ValueError("missing result dependency")
    # Kahn's algorithm rejects direct and indirect cycles without recursion.
    unresolved = set(graph)
    while unresolved:
        ready = {name for name in unresolved if not (set(graph[name]) & unresolved)}
        if not ready:
            raise ValueError("cyclic result dependency")
        unresolved -= ready


def digest_map(files):
    return {name: sha(data) for name, data in sorted(files.items())}


def checked_zip(path):
    result = {}
    seen = set()
    with zipfile.ZipFile(path) as archive:
        for item in archive.infolist():
            safe_name(item.filename)
            key = item.filename.casefold()
            if key in seen or item.external_attr >> 16 != 0o100644:
                raise ValueError("duplicate or non-regular member")
            seen.add(key)
            result[item.filename] = archive.read(item)
    return result


def collect():
    root = ROOT / "results"
    registry_data = (root / "registry.json").read_bytes()
    registry = json.loads(registry_data)
    if (registry["schema"] != 1 or registry["classification"] != "construction_only"
            or registry["formal_models"] != []):
        raise ValueError("invalid construction registry")
    validate_dependencies(registry["entries"])
    files = {"results/registry.json": registry_data}
    for entry in registry["entries"]:
        name = entry["path"]
        safe_name(name)
        target = root / name
        key = "results/" + name
        if key in files or entry["scientific_status"] != "not_formally_released":
            raise ValueError("duplicate or unauthorized formal model")
        if target.is_symlink() or not target.is_file() or any(
                parent.is_symlink() for parent in target.parents if parent != ROOT.parent):
            raise ValueError("invalid registered file")
        payload = target.read_bytes()
        if sha(payload) != entry["sha256"]:
            raise ValueError("registered content changed")
        source = entry["source"]
        if entry["source_commit"] != "construction-tree":
            if not re.fullmatch("[0-9a-f]{40}", entry["source_commit"]) or not source:
                raise ValueError("invalid source reference")
            for origin, digest in source.items():
                safe_name(origin)
                if not HEX.fullmatch(digest) or sha(git("show", entry["source_commit"] + ":" + origin)) != digest:
                    raise ValueError("source mismatch")
            if target.suffix == ".zip":
                if digest_map(checked_zip(target)) != source:
                    raise ValueError("source archive mismatch")
            elif list(source.values()) != [sha(payload)]:
                raise ValueError("source artifact mismatch")
        elif source:
            raise ValueError("unexpected construction source")
        files[key] = payload
    actual = {"results/" + p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink()}
    if actual != files.keys():
        raise ValueError("unregistered results paths")
    return files


def build(version, out):
    if not VERSION.fullmatch(version):
        raise ValueError("invalid version")
    if git("status", "--porcelain", "--untracked-files=all").strip():
        raise ValueError("source checkout must be clean")
    out = Path(out).resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError("output must be outside source checkout")
    files = collect()
    out.mkdir(parents=True, exist_ok=False)
    name = f"M-RIA-v{version}.zip"
    with zipfile.ZipFile(out / name, "w") as archive:
        for member, data in sorted(files.items()):
            item = zipfile.ZipInfo(member, (1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            # STORED makes the archive deterministic across compression library versions.
            archive.writestr(item, data, compress_type=zipfile.ZIP_STORED)
    manifest = {"schema": 1, "classification": "construction_only",
                "version": version, "source_commit": git("rev-parse", "HEAD").decode().strip(),
                "source_tree": git("rev-parse", "HEAD^{tree}").decode().strip(),
                "source_track": "GitHub automatic source archive, not produced by this construction",
                "formal_models": [], "files": digest_map(files),
                "assets": {name: sha((out / name).read_bytes())}}
    (out / "manifest.json").write_bytes(json_bytes(manifest))
    checks = {**manifest["assets"], "manifest.json": sha((out / "manifest.json").read_bytes())}
    (out / "SHA256SUMS").write_bytes("".join(f"{v}  {k}\n" for k, v in sorted(checks.items())).encode())
    verify(out)


def verify(out):
    out = Path(out)
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if (manifest["schema"] != 1 or manifest["classification"] != "construction_only"
            or manifest["formal_models"] != [] or not VERSION.fullmatch(manifest["version"])):
        raise ValueError("not an admitted construction manifest")
    name = f'M-RIA-v{manifest["version"]}.zip'
    if list(manifest["assets"]) != [name]:
        raise ValueError("unexpected asset")
    for path in (manifest_path, out / name, out / "SHA256SUMS"):
        if path.is_symlink():
            raise ValueError("unexpected symlink")
    checks = {name: sha((out / name).read_bytes()), "manifest.json": sha(manifest_path.read_bytes())}
    if checks[name] != manifest["assets"][name] or (
            "".join(f"{v}  {k}\n" for k, v in sorted(checks.items())).encode() !=
            (out / "SHA256SUMS").read_bytes()):
        raise ValueError("asset or checksum mismatch")
    payload = checked_zip(out / name)
    if digest_map(payload) != manifest["files"]:
        raise ValueError("archive contents mismatch")
    registry = json.loads(payload["results/registry.json"])
    validate_dependencies(registry["entries"])
    return manifest


def verify_signature(out, fingerprint):
    if not re.fullmatch("[0-9A-Fa-f]{40}", fingerprint):
        raise ValueError("full signer fingerprint required")
    out = Path(out)
    verify(out)
    # No keys are imported and no network lookup is requested.
    result = subprocess.run(["gpg", "--batch", "--no-auto-key-retrieve", "--status-fd", "1",
                             "--verify", str(out / "SHA256SUMS.asc"), str(out / "SHA256SUMS")],
                            capture_output=True, check=True)
    valid = [line.split()[2:] for line in result.stdout.decode().splitlines()
             if line.startswith("[GNUPG:] VALIDSIG ")]
    if len(valid) != 1 or fingerprint.upper() not in (valid[0][0], valid[0][-1]):
        raise ValueError("unexpected signer")


def sign(out, fingerprint):
    """Explicit authorized construction signer; never called by CI/build."""
    if not re.fullmatch("[0-9A-Fa-f]{40}", fingerprint):
        raise ValueError("full signer fingerprint required")
    out = Path(out)
    verify(out)
    signature = out / "SHA256SUMS.asc"
    if signature.exists() or signature.is_symlink():
        raise ValueError("signature already exists")
    subprocess.run(["gpg", "--batch", "--armor", "--detach-sign", "--local-user",
                    fingerprint, "--output", str(signature), str(out / "SHA256SUMS")],
                   check=True)
    verify_signature(out, fingerprint)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("build", "verify", "sign", "verify-signature"):
        sub = actions.add_parser(action)
        sub.add_argument("--out", required=True)
        if action == "build":
            sub.add_argument("--version", required=True)
        if action in ("sign", "verify-signature"):
            sub.add_argument("--fingerprint", required=True)
    args = parser.parse_args()
    if args.action == "build":
        build(args.version, args.out)
    elif args.action == "verify":
        verify(args.out)
    elif args.action == "sign":
        sign(args.out, args.fingerprint)
    else:
        verify_signature(args.out, args.fingerprint)


if __name__ == "__main__":
    main()
