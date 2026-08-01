"""A valid workflow using the ready-made CSV source and Parquet sink."""

from pathlib import Path

from polars_workbench import BaseContext, workflow
from polars_workbench.sinks import write_parquet
from polars_workbench.sources import read_csv


class ConversionContext(BaseContext):
    input_path: Path
    output_path: Path


@workflow
def convert_csv_to_parquet(ctx: ConversionContext) -> None:
    dataframe = read_csv(ctx.input_path, separator=";")
    write_parquet(dataframe, ctx.output_path, compression="snappy")
