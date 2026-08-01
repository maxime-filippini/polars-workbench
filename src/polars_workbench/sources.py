"""Ready-made Polars-backed workflow sources."""

from pathlib import Path
from typing import Literal

import polars as pl

from polars_workbench.operations import source

type CsvEncoding = Literal["utf8", "utf8-lossy"]


@source
def read_csv(
    path: str | Path,
    *,
    has_header: bool = True,
    columns: list[str] | None = None,
    separator: str = ",",
    encoding: CsvEncoding = "utf8",
    try_parse_dates: bool = False,
    infer_schema_length: int | None = 100,
) -> pl.DataFrame:
    """Read a CSV file into a Polars DataFrame."""
    return pl.read_csv(
        path,
        has_header=has_header,
        columns=columns,
        separator=separator,
        encoding=encoding,
        try_parse_dates=try_parse_dates,
        infer_schema_length=infer_schema_length,
    )


@source
def read_parquet(
    path: str | Path,
    *,
    columns: list[str] | None = None,
    n_rows: int | None = None,
    row_index_name: str | None = None,
    rechunk: bool = False,
) -> pl.DataFrame:
    """Read a Parquet file into a Polars DataFrame."""
    return pl.read_parquet(
        path,
        columns=columns,
        n_rows=n_rows,
        row_index_name=row_index_name,
        rechunk=rechunk,
    )


@source
def read_excel(
    path: str | Path,
    *,
    sheet_name: str | None = None,
    table_name: str | None = None,
    has_header: bool = True,
    columns: list[str] | None = None,
    infer_schema_length: int | None = 100,
) -> pl.DataFrame:
    """Read one Excel sheet or table into a Polars DataFrame."""
    result = pl.read_excel(
        path,
        sheet_name=sheet_name,
        table_name=table_name,
        has_header=has_header,
        columns=columns,
        infer_schema_length=infer_schema_length,
    )
    if isinstance(result, dict):
        raise ValueError(
            "read_excel must select one sheet; loading multiple sheets is not "
            "supported by this source"
        )
    return result


__all__ = ["read_csv", "read_excel", "read_parquet"]
