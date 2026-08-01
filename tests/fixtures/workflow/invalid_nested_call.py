"""A workflow definition expected to fail with PWB207 on decoration."""

from pathlib import Path

from polars_workbench import workflow
from tests.fixtures.workflow.shared import ReportContext, read_table, write_table


@workflow
def invalid(ctx: ReportContext) -> None:
    current = read_table(Path("hard-coded.parquet"))
    write_table(current, ctx.output_path)
