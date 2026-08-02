import ast
import importlib
from dataclasses import fields
from dataclasses import is_dataclass
from pathlib import Path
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
from polars_workbench.definitions import SourceSpan
from tests.fixtures import decision_tree_definition as definition_fixture
from tests.fixtures import decision_tree_definition_helper as definition_helper
from tests.fixtures.decision_tree_definition import classification
from tests.fixtures.decision_tree_definition import helper_built
from tests.fixtures.decision_tree_definition import priority
from tests.fixtures.decision_tree_definition_helper import unicode_tree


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
    assert definition.root.id == "is_minor"
    assert definition.root.label == "Is minor"
    assert isinstance(definition.root.then, DecisionOutcome)
    assert definition.root.then.node_id == "node-2"
    assert definition.root.then.id == "minor"
    assert definition.root.then.label == "Minor"
    assert isinstance(definition.root.otherwise, DecisionCase)
    assert definition.root.otherwise.node_id == "node-3"
    assert definition.root.otherwise.id == "is_french"
    assert definition.root.otherwise.label == "Is French"
    assert isinstance(definition.root.otherwise.then, DecisionTreeReference)
    assert definition.root.otherwise.then.node_id == "node-4"
    assert definition.root.otherwise.then.definition_id == priority.definition.id
    assert isinstance(definition.root.otherwise.otherwise, DecisionOutcome)
    assert definition.root.otherwise.otherwise.node_id == "node-5"
    assert definition.root.otherwise.otherwise.id == "international"
    assert definition.root.otherwise.otherwise.label == "International"
    assert not any(isinstance(value, pl.Expr) for value in _values(definition))
    assert not any(
        isinstance(value, DecisionTreeTransform) for value in _values(definition)
    )

    assert isinstance(DecisionTreeTransform.definition, property)
    assert DecisionTreeTransform.definition.fset is None


def test_multiline_fixture_has_exact_source_spans() -> None:
    definition = classification.definition
    fixture_file = str(Path(definition_fixture.__file__).resolve())
    root = definition.root
    assert isinstance(root.then, DecisionOutcome)
    assert isinstance(root.otherwise, DecisionCase)
    second_case = root.otherwise
    assert isinstance(second_case.then, DecisionTreeReference)
    assert isinstance(second_case.otherwise, DecisionOutcome)

    assert Path(definition.source.file).is_absolute()
    assert definition.source == SourceSpan(
        file=fixture_file,
        row=16,
        column=5,
        end_row=18,
        end_column=6,
        text='decision_tree(\n        "classification",\n    )',
    )
    assert root.source == SourceSpan(
        file=fixture_file,
        row=19,
        column=6,
        end_row=23,
        end_column=6,
        text=(
            'when(\n        pl.col("age") < 18,\n        id="is_minor",\n'
            '        label="Is minor",\n    )'
        ),
    )
    assert root.then.source == SourceSpan(
        file=fixture_file,
        row=24,
        column=6,
        end_row=28,
        end_column=6,
        text=(
            'then(\n        pl.lit("minor"),\n        id="minor",\n'
            '        label="Minor",\n    )'
        ),
    )
    assert second_case.source == SourceSpan(
        file=fixture_file,
        row=29,
        column=6,
        end_row=33,
        end_column=6,
        text=(
            'when(\n        pl.col("country") == "FR",\n        id="is_french",\n'
            '        label="Is French",\n    )'
        ),
    )
    assert second_case.then.source == SourceSpan(
        file=fixture_file,
        row=34,
        column=6,
        end_row=36,
        end_column=6,
        text="then(\n        priority,\n    )",
    )
    assert second_case.otherwise.source == SourceSpan(
        file=fixture_file,
        row=37,
        column=6,
        end_row=41,
        end_column=6,
        text=(
            'otherwise(\n        pl.lit("international"),\n'
            '        id="international",\n        label="International",\n    )'
        ),
    )


def test_helper_built_tree_captures_each_call_independently() -> None:
    definition = helper_built.definition
    fixture_file = str(Path(definition_fixture.__file__).resolve())
    helper_file = str(Path(definition_helper.__file__).resolve())
    root = definition.root
    assert isinstance(root.then, DecisionOutcome)
    assert isinstance(root.otherwise, DecisionCase)
    second_case = root.otherwise
    assert isinstance(second_case.then, DecisionTreeReference)
    assert isinstance(second_case.otherwise, DecisionOutcome)

    assert definition.module == "tests.fixtures.decision_tree_definition_helper"
    assert tuple(
        source.file
        for source in (
            definition.source,
            root.source,
            root.then.source,
            second_case.source,
            second_case.then.source,
            second_case.otherwise.source,
        )
    ) == (
        helper_file,
        helper_file,
        helper_file,
        fixture_file,
        fixture_file,
        fixture_file,
    )
    assert tuple(
        source.text
        for source in (
            definition.source,
            root.source,
            root.then.source,
            second_case.source,
            second_case.then.source,
            second_case.otherwise.source,
        )
    ) == (
        'decision_tree(\n            "helper_built",\n        )',
        (
            'when(\n            pl.col("score") >= 80,\n'
            '            label="High score",\n        )'
        ),
        (
            'then(\n            pl.lit("priority"),\n'
            '            label="Priority",\n        )'
        ),
        (
            'when(\n        pl.col("country") == "FR",\n'
            '        label="Is French",\n    )'
        ),
        "then(\n        priority,\n    )",
        (
            'otherwise(\n        pl.lit("international"),\n'
            '        label="International",\n    )'
        ),
    )


def test_source_columns_are_character_based_and_exclusive() -> None:
    definition = unicode_tree.definition
    helper_file = str(Path(definition_helper.__file__).resolve())
    root = definition.root
    assert isinstance(root.then, DecisionOutcome)
    assert isinstance(root.otherwise, DecisionOutcome)

    assert definition.source == SourceSpan(
        file=helper_file,
        row=25,
        column=9,
        end_row=25,
        end_column=27,
        text='decision_tree("é")',
    )
    assert root.source == SourceSpan(
        file=helper_file,
        row=25,
        column=28,
        end_row=25,
        end_column=45,
        text='when(pl.col("x"))',
    )
    assert root.then.source == SourceSpan(
        file=helper_file,
        row=25,
        column=46,
        end_row=25,
        end_column=61,
        text="then(pl.lit(1))",
    )
    assert root.otherwise.source == SourceSpan(
        file=helper_file,
        row=25,
        column=62,
        end_row=25,
        end_column=82,
        text="otherwise(pl.lit(0))",
    )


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
