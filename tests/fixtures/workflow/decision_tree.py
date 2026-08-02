"""Workflow fixture containing a decision-tree transform."""

import polars as pl

from polars_workbench import decision_tree
from polars_workbench import workflow
from tests.fixtures.workflow.shared import ReportContext
from tests.fixtures.workflow.shared import read_table
from tests.fixtures.workflow.shared import write_table


classify_customer = (
    decision_tree("classify_customer")
    .when(pl.col("score") >= 80, label="Score is at least 80")
    .then(pl.lit("priority"), label="Priority")
    .otherwise(pl.lit("standard"), label="Standard")
)


@workflow
def decision_tree_workflow(ctx: ReportContext) -> None:
    df = read_table(ctx.input_path)
    classified_df = classify_customer(df, output_column="segment")
    write_table(classified_df, ctx.output_path)
