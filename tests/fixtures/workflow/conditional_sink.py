"""A workflow expected to fail compilation when its selected path has no sink."""

from polars_workbench import workflow
from tests.fixtures.workflow.shared import ReportContext, read_table, write_table


@workflow
def conditional_sink(ctx: ReportContext) -> None:
    current = read_table(ctx.input_path)
    if ctx.include_archive:
        write_table(current, ctx.output_path)
