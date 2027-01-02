"""Master deterministic runner for Phase 2 Scientific Research experiments (SEED = 20270103).

Executes exp_p2_01 through exp_p2_04 and writes EXPERIMENT_MANIFEST.json with exact
byte lengths and SHA-256 hashes verified against LF-normalized files on disk.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import time

EXP_DIR = Path(__file__).resolve().parent
if str(EXP_DIR) not in sys.path:
    sys.path.insert(0, str(EXP_DIR))

import exp_p2_01_competing_models
import exp_p2_02_adversarial_suite
import exp_p2_03_jirrm_dawid_skene_kemeny
import exp_p2_04_causal_small_n_competition


def sha256_file(path: Path) -> tuple[int, str]:
    data = path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def main() -> None:
    t0 = time.perf_counter()
    results = {
        "exp_p2_01": exp_p2_01_competing_models.run(),
        "exp_p2_02": exp_p2_02_adversarial_suite.run(),
        "exp_p2_03": exp_p2_03_jirrm_dawid_skene_kemeny.run(),
        "exp_p2_04": exp_p2_04_causal_small_n_competition.run(),
    }
    elapsed = round(time.perf_counter() - t0, 3)

    out_dir = EXP_DIR / "outputs"
    files_manifest = []
    for p in sorted(out_dir.glob("*")):
        if p.is_file():
            size, digest = sha256_file(p)
            # Verify LF-only (no CRLF bytes)
            raw = p.read_bytes()
            if b"\r\n" in raw:
                raise RuntimeError(f"CRLF detected in {p.name}; LF required")
            files_manifest.append({
                "file": f"outputs/{p.name}",
                "bytes": size,
                "sha256": digest,
            })

    manifest = {
        "phase": "M-RIA Next-Phase Scientific Research (Phase 2, 2027-01-02)",
        "seed": 20270103,
        "line_endings": "LF",
        "elapsed_seconds": elapsed,
        "experiments_run": list(results.keys()),
        "outputs": files_manifest,
    }
    manifest_path = EXP_DIR / "EXPERIMENT_MANIFEST.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Completed {len(results)} experiments in {elapsed}s; {len(files_manifest)} LF outputs hashed.")


if __name__ == "__main__":
    main()
