"""Ready-made Polars-backed workflow sinks."""

from pathlib import Path
from typing import Literal

import polars as pl

from polars_workbench.operations import sink

type CsvCompression = Literal["uncompressed", "gzip", "zstd"]
type ParquetCompression = Literal[
    "lz4", "uncompressed", "snappy", "gzip", "brotli", "zstd"
]


@sink
def write_csv(
    df: pl.DataFrame,
    path: str | Path,
    *,
    include_header: bool = True,
    include_bom: bool = False,
    separator: str = ",",
    compression: CsvCompression = "uncompressed",
    compression_level: int | None = None,
    date_format: str | None = None,
    datetime_format: str | None = None,
    float_precision: int | None = None,
    null_value: str | None = None,
) -> None:
    """Write a Polars DataFrame to a CSV file."""
    df.write_csv(
        path,
        include_header=include_header,
        include_bom=include_bom,
        separator=separator,
        compression=compression,
        compression_level=compression_level,
        date_format=date_format,
        datetime_format=datetime_format,
        float_precision=float_precision,
        null_value=null_value,
    )


@sink
def write_parquet(
    df: pl.DataFrame,
    path: str | Path,
    *,
    compression: ParquetCompression = "zstd",
    compression_level: int | None = None,
    statistics: bool = True,
    row_group_size: int | None = None,
    mkdir: bool = False,
) -> None:
    """Write a Polars DataFrame to a Parquet file."""
    df.write_parquet(
        path,
        compression=compression,
        compression_level=compression_level,
        statistics=statistics,
        row_group_size=row_group_size,
        mkdir=mkdir,
    )


@sink
def write_excel(
    df: pl.DataFrame,
    path: str | Path,
    *,
    worksheet: str = "Sheet1",
    position: str = "A1",
    table_style: str | None = None,
    table_name: str | None = None,
    float_precision: int = 3,
    include_header: bool = True,
    autofilter: bool = True,
    autofit: bool = False,
    hide_gridlines: bool = False,
    sheet_zoom: int | None = None,
    freeze_panes: str | None = None,
) -> None:
    """Write a Polars DataFrame to one Excel worksheet."""
    df.write_excel(
        path,
        worksheet=worksheet,
        position=position,
        table_style=table_style,
        table_name=table_name,
        float_precision=float_precision,
        include_header=include_header,
        autofilter=autofilter,
        autofit=autofit,
        hide_gridlines=hide_gridlines,
        sheet_zoom=sheet_zoom,
        freeze_panes=freeze_panes,
    )


__all__ = ["write_csv", "write_excel", "write_parquet"]
