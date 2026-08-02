import ast
import importlib
from dataclasses import fields
from dataclasses import is_dataclass
from typing import Any
from typing import cast

import polars as pl
import pytest

from polars_workbench.decision_tree import DecisionCase
from polars_workbench.decision_tree import DecisionOutcome
from polars_workbench.decision_tree import DecisionTreeDefinition
from polars_workbench.decision_tree import DecisionTreeReference
from polars_workbench.decision_tree import DecisionTreeSourceError
from polars_workbench.decision_tree import DecisionTreeTransform
from polars_workbench.decision_tree import decision_tree
from tests.fixtures.decision_tree_definition import classification
from tests.fixtures.decision_tree_definition import priority


def test_public_decision_tree_values_are_non_executable() -> None:
    definition = classification.definition

    assert definition is classification.definition
    assert isinstance(definition, DecisionTreeDefinition)
    assert definition.id == "tests.fixtures.decision_tree_definition:classification"
    assert definition.name == "classification"
    assert definition.module == "tests.fixtures.decision_tree_definition"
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


def test_source_capture_rejects_unavailable_source() -> None:
    dynamic_declaration = compile(
        'decision_tree("dynamic")',
        "<dynamic-decision-tree>",
        "eval",
    )

    with pytest.raises(DecisionTreeSourceError, match="source file"):
        eval(
            dynamic_declaration,
            {"__name__": "dynamic_decision_tree", "decision_tree": decision_tree},
        )


def test_source_capture_accepts_an_aliased_declaration_function() -> None:
    start_tree = decision_tree

    tree = (
        start_tree("aliased")
        .when(pl.col("matches"))
        .then(pl.lit("yes"))
        .otherwise(pl.lit("no"))
    )

    assert tree.definition.id == f"{__name__}:aliased"


@pytest.mark.parametrize("match_count", [0, 2])
def test_source_capture_requires_exactly_one_matching_call(
    monkeypatch: pytest.MonkeyPatch,
    match_count: int,
) -> None:
    expression = cast(ast.Expr, ast.parse('decision_tree("ambiguous")').body[0])
    call = cast(ast.Call, expression.value)

    def matching_calls(*args: Any, **kwargs: Any) -> tuple[ast.Call, ...]:
        return (call,) * match_count

    decision_tree_module = importlib.import_module("polars_workbench.decision_tree")
    monkeypatch.setattr(decision_tree_module, "_matching_calls", matching_calls)

    with pytest.raises(DecisionTreeSourceError, match=f"matched {match_count}"):
        decision_tree("ambiguous")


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
