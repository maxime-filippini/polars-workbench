"""Decision-tree declarations used to verify the public definition model."""

import polars as pl

from polars_workbench import decision_tree
from tests.fixtures.decision_tree_definition_helper import start_helper_tree

priority = (
    decision_tree("priority")
    .when(pl.col("score") >= 80, label="High score")
    .then(pl.lit("priority"), id="priority", label="Priority")
    .otherwise(pl.lit("standard"), label="Standard")
)

classification = (
    decision_tree(
        "classification",
    )
    .when(
        pl.col("age") < 18,
        id="is_minor",
        label="Is minor",
    )
    .then(
        pl.lit("minor"),
        id="minor",
        label="Minor",
    )
    .when(
        pl.col("country") == "FR",
        id="is_french",
        label="Is French",
    )
    .then(
        priority,
    )
    .otherwise(
        pl.lit("international"),
        id="international",
        label="International",
    )
)

helper_built = (
    start_helper_tree()
    .when(
        pl.col("country") == "FR",
        label="Is French",
    )
    .then(
        priority,
    )
    .otherwise(
        pl.lit("international"),
        label="International",
    )
)
