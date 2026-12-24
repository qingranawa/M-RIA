"""Reproducible research-validation infrastructure; engineering fixtures only."""
from .datasets import preregister, write_fixture_dataset
from .design import FrameworkError, KINDS, Unit
from .runner import Adapter, checkpoint_anchor, report, run, verify

__all__ = (
    "Adapter", "FrameworkError", "KINDS", "Unit", "checkpoint_anchor", "preregister", "report",
    "run", "verify", "write_fixture_dataset",
)
