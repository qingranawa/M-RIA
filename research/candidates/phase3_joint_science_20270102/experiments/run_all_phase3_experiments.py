#!/usr/bin/env python3
"""Master runner for Phase 3 scientific experiments (SEED = 20270104).
Executes exp01..exp03, normalizes LF line endings, and emits EXPERIMENT_MANIFEST.json
with exact byte sizes and SHA-256 checksums.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

SEED = 20270104


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def main() -> None:
    exp_dir = Path(__file__).resolve().parent
    out_dir = exp_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    scripts = [
        "exp01_joint_uncertainty_and_double_counting.py",
        "exp02_small_panel_identifiability_and_credal.py",
        "exp03_competing_paradigms_unified_benchmark.py",
    ]
    for sc in scripts:
        res = subprocess.run([sys.executable, str(exp_dir / sc)], check=True, capture_output=True, text=True)
        print(f"=== {sc} ===")
        print(res.stdout.strip())

    artifacts = []
    for p in sorted(out_dir.iterdir()):
        if p.is_file():
            raw = p.read_bytes()
            if b"\r\n" in raw:
                raw = raw.replace(b"\r\n", b"\n")
                p.write_bytes(raw)
            artifacts.append({
                "relative_path": f"outputs/{p.name}",
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "lf_only": b"\r" not in raw,
            })

    manifest = {
        "phase": "phase3_joint_science_20270102",
        "seed": SEED,
        "python_version": sys.version.split()[0],
        "scripts": [
            {"name": sc, "sha256": sha256_file(exp_dir / sc)} for sc in scripts
        ],
        "artifacts": artifacts,
    }
    manifest_path = exp_dir / "EXPERIMENT_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Manifest written: {manifest_path} ({len(artifacts)} artifacts)")


if __name__ == "__main__":
    main()
