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

    assert isinstance(classification, Transform)
    assert classification.kind is OperationKind.TRANSFORM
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
    rendered = classification.to_client()
    nested = rendered["root"]["otherwise"]["then"]
    assert nested["kind"] == "decision_tree"
    assert nested["path"] == "root.otherwise.then"
    assert nested["operation_id"] == french_customer.id
    assert nested["name"] == "french_customer"
    assert "output_column" not in nested
    assert nested["root"]["path"] == "root.otherwise.then.root"
    assert nested["root"]["condition"] == {
        "opaque": True,
        "id": "has_high_score",
        "label": "Score is at least 80",
    }


def test_auto_wraps_expressions_and_renders_them_as_opaque() -> None:
    classification = (
        decision_tree("classification")
        .when(pl.col("matches"), label="Matches")
        .then(pl.lit("yes"), label="Yes")
        .otherwise(pl.lit("no"))
    )

    rendered = classification.to_client()

    assert rendered == {
        "kind": "decision_tree",
        "operation_id": "polars_workbench.decision_tree:classification",
        "name": "classification",
        "root": {
            "kind": "case",
            "path": "root",
            "condition": {"opaque": True, "label": "Matches"},
            "then": {
                "kind": "outcome",
                "path": "root.then",
                "value": {"opaque": True, "label": "Yes"},
            },
            "otherwise": {
                "kind": "outcome",
                "path": "root.otherwise",
                "value": {"opaque": True},
            },
        },
    }
    assert 'col("matches")' not in repr(rendered)


def test_rejects_non_polars_expressions() -> None:
    with pytest.raises(
        TypeError,
        match="A decision-tree value must be a Polars expression",
    ):
        decision_tree("invalid").when(cast(pl.Expr, "not an expression"))
