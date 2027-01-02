#!/usr/bin/env python3
"""Master runner for M-RIA Phase 2 reproducible computational experiments.
Executes exp01..exp04 deterministically and writes EXPERIMENT_MANIFEST.json with SHA-256 digests.
"""
from __future__ import annotations
import hashlib
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "outputs"
SCRIPTS = [
    "exp01_irrm_gsa_and_weights.py",
    "exp02_jirrm_aggregation_and_dissent.py",
    "exp03_ricm_properties_and_expost_causal.py",
    "exp04_cross_model_unification.py",
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def main():
    t0 = time.perf_counter()
    runs = []
    for s in SCRIPTS:
        script_path = ROOT / s
        st = time.perf_counter()
        proc = subprocess.run([sys.executable, "-B", str(script_path)], capture_output=True, text=True, check=True)
        dt = time.perf_counter() - st
        print(proc.stdout.strip())
        runs.append({
            "script": s,
            "sha256": sha256_file(script_path),
            "exit_code": proc.returncode,
            "elapsed_sec": round(dt, 3),
        })

    outputs = []
    for p in sorted(OUT_DIR.glob("*")):
        if p.is_file():
            outputs.append({
                "file": f"outputs/{p.name}",
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            })

    cst = timezone(timedelta(hours=8))
    manifest = {
        "schema": "mria-independent-review-experiments-v1",
        "seed": 20270102,
        "generated_at_cst": datetime.now(cst).strftime("%Y-%m-%d %H:%M:%S UTC+8"),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "validation_boundary": "仅包含理论证明、计算验证、模拟验证与构造案例验证；不包含真实案件、独立人类评审员或真实实证验证。",
        "total_elapsed_sec": round(time.perf_counter() - t0, 3),
        "scripts": runs,
        "outputs": outputs,
    }
    manifest_path = ROOT / "EXPERIMENT_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[manifest] OK -> {manifest_path} ({len(outputs)} output files, {manifest['total_elapsed_sec']}s total)")


if __name__ == "__main__":
    main()
