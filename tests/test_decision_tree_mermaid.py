from typing import cast

import polars as pl
import pytest

from polars_workbench import DecisionTreeTransform
from polars_workbench import decision_tree
from polars_workbench.frontends import to_mermaid


def test_renders_a_decision_tree_as_mermaid() -> None:
    classification = (
        decision_tree("classification")
        .when(pl.col("matches"), label="Matches")
        .then(pl.lit("yes"), label="Yes")
        .otherwise(pl.lit("no"))
    )

    assert (
        to_mermaid(classification)
        == """flowchart TD
    n0[["classification"]]
    n1{"Matches"}
    n0 --> n1
    n2(["Yes"])
    n1 -->|then| n2
    n3(["Outcome"])
    n1 -->|otherwise| n3
"""
    )


def test_keeps_nested_decision_trees_visible() -> None:
    priority = (
        decision_tree("priority")
        .when(pl.col("score") >= 80, label="High score")
        .then(pl.lit("priority"), label="Priority")
        .otherwise(pl.lit("standard"), label="Standard")
    )
    classification = (
        decision_tree("classification")
        .when(pl.col("country") == "FR", label="French customer")
        .then(priority)
        .otherwise(pl.lit("international"), label="International")
    )

    mermaid = to_mermaid(classification)

    assert 'n2[["priority"]]' in mermaid
    assert "n1 -->|then| n2" in mermaid
    assert 'n3{"High score"}' in mermaid
    assert "n2 --> n3" in mermaid
    assert mermaid == to_mermaid(classification)


def test_escapes_mermaid_labels_and_uses_expression_ids_as_fallbacks() -> None:
    classification = (
        decision_tree("classification")
        .when(
            pl.col("age") < 18,
            label='Age < 18 & "member"',
        )
        .then(pl.lit("minor"), id="minor_result")
        .otherwise(pl.lit("adult"), label="Adult\ncustomer")
    )

    mermaid = to_mermaid(classification)

    assert 'n1{"Age &lt; 18 &amp; &quot;member&quot;"}' in mermaid
    assert 'n2(["minor_result"])' in mermaid
    assert 'n3(["Adult<br/>customer"])' in mermaid


def test_rejects_values_that_are_not_decision_trees() -> None:
    with pytest.raises(
        TypeError,
        match="Mermaid rendering requires a completed decision tree",
    ):
        to_mermaid(cast(DecisionTreeTransform, object()))
