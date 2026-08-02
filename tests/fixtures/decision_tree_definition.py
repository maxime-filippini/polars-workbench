"""Decision-tree declarations used to verify the public definition model."""

import polars as pl

from polars_workbench import decision_tree

priority = (
    decision_tree("priority")
    .when(pl.col("score") >= 80, label="High score")
    .then(pl.lit("priority"), id="priority", label="Priority")
    .otherwise(pl.lit("standard"), label="Standard")
)

classification = (
    decision_tree("classification")
    .when(pl.col("country") == "FR", id="is_french", label="Is French")
    .then(priority)
    .otherwise(pl.lit("international"), label="International")
)
