"""Canonical Round 4 entry point using the original byte-pinned generator.

The historical generator hashes its own source. Only its location context
changes here; registered inputs, source digest, replay logic and results are
verified by the original generator.
"""
from pathlib import Path

from . import m5_round4 as study


def configure():
    root = Path(__file__).resolve().parents[1]
    study.PACK = root / "research/IRRM/stages/M5/M5-Round4"
    study.PROTOCOL = study.PACK / "protocol.lock.json"
    return study


def main():
    configure().main()


if __name__ == "__main__":
    main()
