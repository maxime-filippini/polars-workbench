"""A straight workflow fixture covering every Slice 2 argument expression."""

import polars as pl

from polars_workbench import BaseContext
from polars_workbench import sink
from polars_workbench import source
from polars_workbench import transform
from polars_workbench import workflow

events: list[str] = []


@source
def read_records(
    path: str,
    *,
    columns: list[str],
    options: tuple[str, bool, None],
    settings: dict[str, int | float],
) -> pl.DataFrame:
    events.append(f"read:{path}:{columns}:{options}:{settings}")
    return pl.DataFrame()


@transform
def normalize_records(
    df: pl.DataFrame,
    *,
    weights: list[int | float],
    metadata: dict[str, bool],
) -> pl.DataFrame:
    events.append(f"normalize:{weights}:{metadata}")
    return df


@sink
def write_records(df: pl.DataFrame, path: str) -> None:
    events.append(f"write:{path}:{df.height}")


class DefinitionContext(BaseContext):
    input_path: str
    selected_column: str
    output_path: str


@workflow
def straight_report(ctx: DefinitionContext) -> None:
    """Build a normalized report without executing its operations."""
    df = read_records(
        ctx.input_path,
        columns=["record_id", ctx.selected_column],
        options=("strict", True, None),
        settings={"retries": -2, "scale": +1.5},
    )
    normalized_df = normalize_records(
        df,
        weights=[1, 2.5],
        metadata={"enabled": True},
    )
    write_records(normalized_df, ctx.output_path)
