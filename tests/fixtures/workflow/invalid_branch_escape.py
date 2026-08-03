"""A workflow where a value defined in one branch is used after the condition."""

from polars_workbench import workflow
from tests.fixtures.workflow.shared import ReportContext
from tests.fixtures.workflow.shared import read_table
from tests.fixtures.workflow.shared import write_table


@workflow
def invalid_branch_escape(ctx: ReportContext) -> None:
    df = read_table(ctx.input_path)
    if ctx.include_archive:
        branch_df = read_table("archive.parquet")
    write_table(branch_df, ctx.output_path)
