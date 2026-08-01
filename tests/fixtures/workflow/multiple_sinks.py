"""A valid workflow expected to compile both sink calls with distinct node IDs."""

from polars_workbench import workflow
from tests.fixtures.workflow.shared import ReportContext, read_table, write_table


@workflow
def multiple_sinks(ctx: ReportContext) -> None:
    current = read_table(ctx.input_path)
    write_table(current, ctx.output_path)
    write_table(current, "backup.parquet")
