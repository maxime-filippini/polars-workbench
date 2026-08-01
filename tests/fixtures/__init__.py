"""Helpers for loading Python source fixtures without importing them."""

from pathlib import Path

FIXTURE_ROOT = Path(__file__).parent


def fixture_source(relative_path: str) -> str:
    return (FIXTURE_ROOT / relative_path).read_text()
