"""Decision-tree fixture helpers that capture source outside the consuming module."""

import polars as pl

from polars_workbench import decision_tree


def start_helper_tree():
    return (
        decision_tree(
            "helper_built",
        )
        .when(
            pl.col("score") >= 80,
            label="High score",
        )
        .then(
            pl.lit("priority"),
            label="Priority",
        )
    )


def build_unicode_tree():
    é = decision_tree("é").when(pl.col("x")).then(pl.lit(1)).otherwise(pl.lit(0))
    return é


unicode_tree = build_unicode_tree()
