"""A workflow definition expected to fail with PWB501 on decoration."""

from polars_workbench import workflow
from tests.fixtures.workflow.shared import ReportContext, read_table, write_table


@workflow
def invalid(ctx: ReportContext) -> None:
    current = read_table()
    write_table(current, ctx.output_path)
