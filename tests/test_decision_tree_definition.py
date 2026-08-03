import ast
from dataclasses import FrozenInstanceError
from dataclasses import fields
from dataclasses import is_dataclass
from importlib.util import module_from_spec
from importlib.util import spec_from_file_location
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from polars_workbench import DecisionCase
from polars_workbench import DecisionNode
from polars_workbench import DecisionOutcome
from polars_workbench import DecisionTreeDefinition
from polars_workbench import DecisionTreeReference
from polars_workbench import DecisionTreeSourceError
from polars_workbench import DecisionTreeTransform
from polars_workbench import Operation
from polars_workbench import SourceSpan
from polars_workbench import decision_tree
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
    assert not hasattr(definition.root.otherwise.then, "tree")
    assert not hasattr(definition.root.otherwise.then, "root")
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


def test_public_definition_is_transitively_immutable() -> None:
    definition = classification.definition
    root = definition.root
    assert isinstance(root.then, DecisionOutcome)
    assert isinstance(root.otherwise, DecisionCase)
    assert isinstance(root.otherwise.then, DecisionTreeReference)

    mutation_attempts = (
        (definition, "name", "changed"),
        (definition.source, "text", "changed"),
        (root, "label", "Changed"),
        (root.then, "id", "changed"),
        (root.otherwise.then, "definition_id", "changed"),
    )
    for value, field_name, replacement in mutation_attempts:
        with pytest.raises(FrozenInstanceError):
            setattr(value, field_name, replacement)


def test_public_definition_contains_only_definition_data() -> None:
    definition = classification.definition
    values = _values(definition)

    assert not any(isinstance(value, pl.Expr) for value in values)
    assert not any(isinstance(value, ast.AST) for value in values)
    assert not any(isinstance(value, dict) for value in values)
    assert not any(isinstance(value, list) for value in values)
    assert not any(isinstance(value, Operation) for value in values)

    definition_types = (
        SourceSpan,
        DecisionTreeDefinition,
        DecisionCase,
        DecisionOutcome,
        DecisionTreeReference,
    )
    assert all(
        isinstance(value, (str, int, type(None), *definition_types)) for value in values
    )

    client_field_names = {"kind", "opaque", "operation_id", "path"}
    assert all(
        client_field_names.isdisjoint(field.name for field in fields(value))
        for value in values
        if is_dataclass(value) and not isinstance(value, type)
    )


def test_missing_metadata_is_none_and_duplicate_display_metadata_is_allowed() -> None:
    without_metadata = (
        decision_tree("without_metadata")
        .when(pl.col("matches"))
        .then(pl.lit("yes"))
        .otherwise(pl.lit("no"))
    ).definition
    assert without_metadata.root.id is None
    assert without_metadata.root.label is None
    assert isinstance(without_metadata.root.then, DecisionOutcome)
    assert without_metadata.root.then.id is None
    assert without_metadata.root.then.label is None
    assert isinstance(without_metadata.root.otherwise, DecisionOutcome)
    assert without_metadata.root.otherwise.id is None
    assert without_metadata.root.otherwise.label is None

    with_duplicates = (
        decision_tree("with_duplicate_metadata")
        .when(pl.col("first"), id="duplicate", label="Duplicate")
        .then(pl.lit("first"), id="duplicate", label="Duplicate")
        .when(pl.col("second"), id="duplicate", label="Duplicate")
        .then(pl.lit("second"), id="duplicate", label="Duplicate")
        .otherwise(pl.lit("other"), id="duplicate", label="Duplicate")
    ).definition
    nodes = _nodes(with_duplicates.root)
    assert tuple(
        node.id for node in nodes if not isinstance(node, DecisionTreeReference)
    ) == (
        "duplicate",
        "duplicate",
        "duplicate",
        "duplicate",
        "duplicate",
    )
    assert tuple(
        node.label for node in nodes if not isinstance(node, DecisionTreeReference)
    ) == (
        "Duplicate",
        "Duplicate",
        "Duplicate",
        "Duplicate",
        "Duplicate",
    )


@pytest.mark.parametrize(("id", "label"), [("", None), (None, "")])
def test_empty_expression_metadata_is_rejected(
    id: str | None,
    label: str | None,
) -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        decision_tree("invalid_condition_metadata").when(
            pl.col("matches"),
            id=id,
            label=label,
        )

    pending_then = decision_tree("invalid_then_metadata").when(pl.col("matches"))
    with pytest.raises(ValueError, match="cannot be empty"):
        pending_then.then(pl.lit("yes"), id=id, label=label)

    ternary = (
        decision_tree("invalid_otherwise_metadata")
        .when(pl.col("matches"))
        .then(pl.lit("yes"))
    )
    with pytest.raises(ValueError, match="cannot be empty"):
        ternary.otherwise(pl.lit("no"), id=id, label=label)


def test_node_ids_are_unique_preorder_and_independent_of_source() -> None:
    nodes = _nodes(classification.definition.root)
    assert tuple(node.node_id for node in nodes) == (
        "node-1",
        "node-2",
        "node-3",
        "node-4",
        "node-5",
    )
    assert len({node.node_id for node in nodes}) == len(nodes)

    compact = (
        decision_tree("compact_node_ids")
        .when(pl.col("matches"))
        .then(pl.lit("yes"))
        .otherwise(pl.lit("no"))
    )
    expanded = (
        decision_tree(
            "expanded_node_ids",
        )
        .when(
            pl.col("matches"),
        )
        .then(
            pl.lit("yes"),
        )
        .otherwise(
            pl.lit("no"),
        )
    )
    assert compact.definition.root.source != expanded.definition.root.source
    assert tuple(node.node_id for node in _nodes(compact.definition.root)) == (
        "node-1",
        "node-2",
        "node-3",
    )
    assert tuple(node.node_id for node in _nodes(expanded.definition.root)) == (
        "node-1",
        "node-2",
        "node-3",
    )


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


def test_same_line_calls_have_distinct_character_based_exclusive_spans() -> None:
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


def test_source_capture_rejects_source_that_changed_since_import(
    tmp_path: Path,
) -> None:
    source_file = tmp_path / "changed_decision_tree_source.py"
    source_file.write_text(
        "from polars_workbench import decision_tree\n\n"
        "def build():\n"
        '    return decision_tree("changed")\n',
        encoding="utf-8",
    )
    module_spec = spec_from_file_location("changed_decision_tree_source", source_file)
    assert module_spec is not None
    assert module_spec.loader is not None
    module = module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    source_file.write_text(
        "from polars_workbench import decision_tree\n\n"
        "def build():\n"
        "    return object()\n",
        encoding="utf-8",
    )

    with pytest.raises(DecisionTreeSourceError, match="matched 0"):
        module.build()


def test_source_capture_accepts_an_aliased_declaration_function() -> None:
    start_tree = decision_tree

    tree = (
        start_tree("aliased")
        .when(pl.col("matches"))
        .then(pl.lit("yes"))
        .otherwise(pl.lit("no"))
    )

    assert tree.definition.id == f"{__name__}:aliased"


def test_operation_and_definition_share_the_declaration_identity() -> None:
    expected_id = "tests.fixtures.decision_tree_definition:classification"

    assert classification.id == expected_id
    assert classification.definition.id == expected_id
    assert classification.definition.module == definition_fixture.__name__
    assert classification.name == classification.definition.name == "classification"
    assert classification.definition.module != "polars_workbench.decision_tree"

    helper_expected_id = "tests.fixtures.decision_tree_definition_helper:helper_built"
    assert helper_built.id == helper_expected_id
    assert helper_built.definition.id == helper_expected_id
    assert helper_built.definition.module == definition_helper.__name__


def test_definition_identity_does_not_depend_on_source_location(
    tmp_path: Path,
) -> None:
    first_source_file = tmp_path / "first_tree.py"
    first_source_file.write_text(
        "import polars as pl\n"
        "from polars_workbench import decision_tree\n"
        'tree = decision_tree("stable").when(pl.col("x")).then(pl.lit(1))'
        ".otherwise(pl.lit(0))\n",
        encoding="utf-8",
    )
    second_source_file = tmp_path / "second_tree.py"
    second_source_file.write_text(
        "import polars as pl\n"
        "from polars_workbench import decision_tree\n\n\n"
        'tree = decision_tree("stable").when(pl.col("x")).then(pl.lit(1))'
        ".otherwise(pl.lit(0))\n",
        encoding="utf-8",
    )

    first_spec = spec_from_file_location("stable_identity_fixture", first_source_file)
    second_spec = spec_from_file_location("stable_identity_fixture", second_source_file)
    assert first_spec is not None
    assert first_spec.loader is not None
    assert second_spec is not None
    assert second_spec.loader is not None
    first_module = module_from_spec(first_spec)
    second_module = module_from_spec(second_spec)
    first_spec.loader.exec_module(first_module)
    second_spec.loader.exec_module(second_module)

    first_tree = first_module.tree
    second_tree = second_module.tree
    assert isinstance(first_tree, DecisionTreeTransform)
    assert isinstance(second_tree, DecisionTreeTransform)
    assert first_tree.definition.source.file != second_tree.definition.source.file
    assert first_tree.definition.source.row != second_tree.definition.source.row
    assert first_tree.id == second_tree.id == "stable_identity_fixture:stable"
    assert first_tree.definition.id == second_tree.definition.id == first_tree.id


def test_declared_name_must_be_a_valid_python_identifier() -> None:
    with pytest.raises(ValueError, match="valid Python identifier"):
        (
            decision_tree("not-valid")
            .when(pl.col("matches"))
            .then(pl.lit("yes"))
            .otherwise(pl.lit("no"))
        )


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


def _nodes(node: DecisionNode) -> tuple[DecisionNode, ...]:
    if not isinstance(node, DecisionCase):
        return (node,)
    return (node, *_nodes(node.then), *_nodes(node.otherwise))
