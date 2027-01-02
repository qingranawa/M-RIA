"""Run all Phase 6 deterministic experiments and emit byte-exact SHA-256 EXPERIMENT_MANIFEST.json."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research.candidates.phase6_robust_conformal_edetector_20270103.experiments import (
    exp01_prewhitened_huber_donut_causal as exp01,
    exp02_heavy_tail_tightened_bounds as exp02,
    exp03_resettable_edetector_drift as exp03,
)

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "outputs"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    s1 = exp01.run_experiment()
    s2 = exp02.run_experiment()
    s3 = exp03.run_experiment()

    artifacts = {}
    for p in sorted(OUT_DIR.glob("*")):
        if p.is_file():
            rel = str(p.relative_to(BASE_DIR)).replace("\\", "/")
            artifacts[rel] = {
                "bytes": p.stat().st_size,
                "sha256": _sha256(p),
            }

    manifest = {
        "phase": "phase6_robust_conformal_edetector_20270103",
        "seed": 20270107,
        "python_version": platform.python_version(),
        "stdlib_only": True,
        "experiments": {
            "exp01": {"rows": len(s1["rows"]), "regimes": s1["regimes"]},
            "exp02": {"rows": len(s2["rows"]), "aggregate_by_dist": s2["aggregate_by_dist"]},
            "exp03": {"rows": len(s3["rows"]), "regimes": s3["regimes"]},
        },
        "artifacts": artifacts,
    }
    manifest_path = BASE_DIR / "EXPERIMENT_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {manifest_path} with {len(artifacts)} artifacts.")


if __name__ == "__main__":
    main()
