"""A valid branched workflow expected to compile without executing operations."""

from polars_workbench import workflow
from tests.fixtures.workflow.shared import (
    ReportContext,
    join_tables,
    read_table,
    write_table,
)


@workflow
def report(ctx: ReportContext) -> None:
    current = read_table(ctx.input_path)
    archive = read_table("archive.parquet")

    if ctx.include_archive:
        result = join_tables(current, archive)
    else:
        result = current

    write_table(result, ctx.output_path)
