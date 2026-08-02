from dataclasses import fields
from dataclasses import is_dataclass
from typing import Any

import polars as pl

from polars_workbench.decision_tree import DecisionCase
from polars_workbench.decision_tree import DecisionOutcome
from polars_workbench.decision_tree import DecisionTreeDefinition
from polars_workbench.decision_tree import DecisionTreeReference
from polars_workbench.decision_tree import DecisionTreeTransform
from polars_workbench.decision_tree import decision_tree


def test_public_decision_tree_values_are_non_executable() -> None:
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

    definition = classification.definition

    assert definition is classification.definition
    assert isinstance(definition, DecisionTreeDefinition)
    assert definition.id == f"{__name__}:classification"
    assert definition.name == "classification"
    assert definition.module == __name__
    assert definition.source.row > 0
    assert definition.source.column > 0
    assert isinstance(definition.root, DecisionCase)
    assert definition.root.node_id == "node-1"
    assert definition.root.id == "is_french"
    assert definition.root.label == "Is French"
    assert isinstance(definition.root.then, DecisionTreeReference)
    assert definition.root.then.node_id == "node-2"
    assert definition.root.then.definition_id == priority.definition.id
    assert isinstance(definition.root.otherwise, DecisionOutcome)
    assert definition.root.otherwise.node_id == "node-3"
    assert definition.root.otherwise.label == "International"
    assert not any(isinstance(value, pl.Expr) for value in _values(definition))
    assert not any(
        isinstance(value, DecisionTreeTransform) for value in _values(definition)
    )

    assert isinstance(DecisionTreeTransform.definition, property)
    assert DecisionTreeTransform.definition.fset is None


def _values(value: Any) -> tuple[Any, ...]:
    if not is_dataclass(value) or isinstance(value, type):
        return (value,)

    return (
        value,
        *(
            nested
            for field in fields(value)
            for nested in _values(getattr(value, field.name))
        ),
    )
