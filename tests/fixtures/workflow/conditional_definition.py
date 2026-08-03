"""Conditional workflow fixture covering every Slice 3 definition node."""

from pathlib import Path

from polars_workbench import BaseContext
from polars_workbench import workflow
from tests.fixtures.workflow.shared import join_tables
from tests.fixtures.workflow.shared import read_table
from tests.fixtures.workflow.shared import write_table


class ConditionalContext(BaseContext):
    input_path: Path
    output_path: Path
    include_archive: bool
    archive_only: bool
    write_backup: bool
    mode: str


@workflow
def conditional_report(ctx: ConditionalContext) -> None:
    """Build every branch without executing one until compilation."""
    df = read_table(ctx.input_path)
    archive_df = read_table("archive.parquet")

    if ctx.include_archive and ctx.mode != "current":
        if not ctx.archive_only:
            result_df = join_tables(df, archive_df)
        else:
            result_df = archive_df

        if ctx.write_backup or ctx.mode == "backup":
            backup_df = join_tables(result_df, archive_df)
            write_table(backup_df, "backup.parquet")
    else:
        result_df = df

    write_table(result_df, ctx.output_path)
    write_table(result_df, "audit.parquet")
