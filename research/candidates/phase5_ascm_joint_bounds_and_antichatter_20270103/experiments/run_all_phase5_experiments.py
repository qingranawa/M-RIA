"""Run all Phase 5 deterministic experiments and emit SHA-256 EXPERIMENT_MANIFEST.json."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.candidates.phase5_ascm_joint_bounds_and_antichatter_20270103.experiments import (
    exp01_ascm_sdid_conformal_benchmark,
    exp02_joint_sigma_rho_bounds,
    exp03_antichatter_eprocess_drift,
)

EXP_DIR = Path(__file__).resolve().parent
OUT_DIR = EXP_DIR / "outputs"
SEED = 20270106


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    exp01_ascm_sdid_conformal_benchmark.run_experiment()
    exp02_joint_sigma_rho_bounds.run_experiment()
    exp03_antichatter_eprocess_drift.run_experiment()

    artifacts = {}
    for p in sorted(OUT_DIR.glob("*")):
        if p.is_file():
            rel = p.relative_to(EXP_DIR).as_posix()
            artifacts[rel] = {
                "bytes": p.stat().st_size,
                "sha256": _sha256(p),
            }

    manifest = {
        "phase": "phase5_ascm_joint_bounds_and_antichatter_20270103",
        "seed": SEED,
        "python_stdlib_only": True,
        "candidate_only": True,
        "artifacts": artifacts,
    }
    manifest_path = EXP_DIR / "EXPERIMENT_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Manifest written: {manifest_path} ({len(artifacts)} artifacts)")


if __name__ == "__main__":
    main()
