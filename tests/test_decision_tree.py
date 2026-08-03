from typing import cast

import polars as pl
import pytest

from polars_workbench import OperationKind
from polars_workbench import Transform
from polars_workbench import decision_tree


def test_executes_chained_and_nested_decision_tree_as_a_transform() -> None:
    french_customer = (
        decision_tree("french_customer")
        .when(
            pl.col("score") >= 80,
            id="has_high_score",
            label="Score is at least 80",
        )
        .then(pl.lit("priority"), id="priority", label="Priority")
        .otherwise(pl.lit("standard"), id="standard", label="Standard")
    )
    classification = (
        decision_tree("classification")
        .when(
            pl.col("age") < 18,
            id="is_minor",
            label="Age is below 18",
        )
        .then(pl.lit("minor"), id="minor", label="Minor")
        .when(
            pl.col("country") == "FR",
            id="is_french",
            label="Country is France",
        )
        .then(french_customer)
        .otherwise(pl.lit("intl"), id="international", label="International")
    )
    df = pl.DataFrame(
        {
            "age": [12, 30, 30, 30],
            "country": ["FR", "FR", "FR", "US"],
            "score": [90, 90, 50, 90],
        }
    )

    result = classification.execute(df, output_column="classification")
    french_result = french_customer.execute(df, output_column="french_segment")
    reused_result = french_customer.execute(df, output_column="reused_segment")

    assert french_result["french_segment"].to_list() == [
        "priority",
        "priority",
        "standard",
        "priority",
    ]
    assert (
        reused_result["reused_segment"].to_list()
        == french_result["french_segment"].to_list()
    )
    assert result["classification"].to_list() == [
        "minor",
        "priority",
        "standard",
        "intl",
    ]


def test_decision_tree_retains_the_transform_interface() -> None:
    tree = (
        decision_tree("transform_interface")
        .when(pl.col("matches"))
        .then(pl.lit("yes"))
        .otherwise(pl.lit("no"))
    )

    assert isinstance(tree, Transform)
    assert tree.kind is OperationKind.TRANSFORM
    assert isinstance(tree.to_expression(), pl.Expr)


def test_rejects_an_empty_output_column() -> None:
    tree = (
        decision_tree("empty_output_column")
        .when(pl.col("matches"))
        .then(pl.lit("yes"))
        .otherwise(pl.lit("no"))
    )
    df = pl.DataFrame({"matches": [True]})

    with pytest.raises(
        ValueError,
        match="A decision tree output column cannot be empty",
    ):
        tree.execute(df, output_column="")


def test_rejects_non_polars_conditions() -> None:
    with pytest.raises(
        TypeError,
        match="A decision-tree value must be a Polars expression",
    ):
        decision_tree("invalid").when(cast(pl.Expr, "not an expression"))


@pytest.mark.parametrize("position", ["then", "otherwise"])
def test_rejects_non_polars_outcomes(position: str) -> None:
    pending_then = decision_tree(f"invalid_{position}").when(pl.col("matches"))

    with pytest.raises(
        TypeError,
        match=rf"A {position} value must be a Polars expression or decision-tree transform",
    ):
        if position == "then":
            pending_then.then(cast(pl.Expr, "not an expression"))
        else:
            pending_then.then(pl.lit("yes")).otherwise(
                cast(pl.Expr, "not an expression")
            )


@pytest.mark.parametrize(("id", "label"), [("nested", None), (None, "Nested")])
@pytest.mark.parametrize("position", ["then", "otherwise"])
def test_rejects_metadata_attached_to_nested_trees(
    position: str,
    id: str | None,
    label: str | None,
) -> None:
    nested = (
        decision_tree(f"nested_{position}")
        .when(pl.col("nested"))
        .then(pl.lit("yes"))
        .otherwise(pl.lit("no"))
    )
    pending_then = decision_tree(f"outer_{position}").when(pl.col("outer"))

    with pytest.raises(
        ValueError,
        match=rf"A decision tree passed to {position} already owns its metadata",
    ):
        if position == "then":
            pending_then.then(nested, id=id, label=label)
        else:
            pending_then.then(pl.lit("yes")).otherwise(
                nested,
                id=id,
                label=label,
            )
