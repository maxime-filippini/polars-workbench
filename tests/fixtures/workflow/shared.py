"""Shared operations, context, and event state for workflow parser fixtures."""

from pathlib import Path

import polars as pl

from polars_workbench import BaseContext, sink, source, transform

events: list[str] = []


@source
def read_table(path: Path) -> pl.DataFrame:
    events.append(f"read:{path}")
    return pl.DataFrame()


@transform
def join_tables(left: pl.DataFrame, right: pl.DataFrame) -> pl.DataFrame:
    events.append("join")
    return left.join(right, how="cross")


@sink
def write_table(df: pl.DataFrame, path: Path) -> None:
    events.append(f"write:{path}")


class ReportContext(BaseContext):
    input_path: Path
    output_path: Path
    include_archive: bool
