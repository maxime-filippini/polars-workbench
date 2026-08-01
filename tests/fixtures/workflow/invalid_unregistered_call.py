"""A workflow definition expected to fail with PWB202 on decoration."""

from polars_workbench import workflow
from tests.fixtures.workflow.shared import ReportContext, read_table, write_table


@workflow
def invalid(ctx: ReportContext) -> None:
    current = read_table(ctx.input_path)
    if ctx.include_archive:
        print("not declarative")
    write_table(current, ctx.output_path)
