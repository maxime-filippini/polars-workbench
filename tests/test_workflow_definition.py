import ast
from dataclasses import FrozenInstanceError
from dataclasses import fields
from dataclasses import is_dataclass
from pathlib import Path
from typing import Any

import pytest

from polars_workbench import ContextFieldReference
from polars_workbench import DictionaryExpression
from polars_workbench import ListExpression
from polars_workbench import Operation
from polars_workbench import OperationKind
from polars_workbench import OperationNode
from polars_workbench import ScalarExpression
from polars_workbench import SourceSpan
from polars_workbench import TupleExpression
from polars_workbench import UnaryNumericExpression
from polars_workbench import Workflow
from polars_workbench import WorkflowBlock
from polars_workbench import WorkflowDefinition
from polars_workbench import WorkflowKeywordArgument
from polars_workbench import WorkflowValueReference
from tests.fixtures.workflow import straight_definition as fixture
from tests.fixtures.workflow.straight_definition import normalize_records
from tests.fixtures.workflow.straight_definition import read_records
from tests.fixtures.workflow.straight_definition import straight_report
from tests.fixtures.workflow.straight_definition import write_records


def test_public_straight_workflow_definition_is_complete_and_non_executable() -> None:
    definition = straight_report.definition

    assert fixture.events == []
    assert definition is straight_report.definition
    assert isinstance(definition, WorkflowDefinition)
    assert definition.id == (
        "tests.fixtures.workflow.straight_definition:straight_report"
    )
    assert definition.name == "straight_report"
    assert definition.module == "tests.fixtures.workflow.straight_definition"
    assert definition.docstring == (
        "Build a normalized report without executing its operations."
    )
    assert isinstance(definition.root, WorkflowBlock)
    assert len(definition.root.nodes) == 3

    source, transform, sink = definition.root.nodes
    assert isinstance(source, OperationNode)
    assert source.node_id == "node-1"
    assert source.assignment_target == "df"
    assert source.operation_id == read_records.id
    assert source.operation_name == "read_records"
    assert source.kind is OperationKind.SOURCE
    assert source.inputs == ()

    assert isinstance(transform, OperationNode)
    assert transform.node_id == "node-2"
    assert transform.assignment_target == "normalized_df"
    assert transform.operation_id == normalize_records.id
    assert transform.operation_name == "normalize_records"
    assert transform.kind is OperationKind.TRANSFORM
    assert tuple(value.name for value in transform.inputs) == ("df",)

    assert isinstance(sink, OperationNode)
    assert sink.node_id == "node-3"
    assert sink.assignment_target is None
    assert sink.operation_id == write_records.id
    assert sink.operation_name == "write_records"
    assert sink.kind is OperationKind.SINK
    assert tuple(value.name for value in sink.inputs) == ("normalized_df",)

    assert isinstance(Workflow.definition, property)
    assert Workflow.definition.fset is None


def test_arguments_use_the_closed_source_bound_expression_model() -> None:
    source, transform, sink = straight_report.definition.root.nodes

    input_path = source.args[0]
    assert isinstance(input_path, ContextFieldReference)
    assert input_path.field == "input_path"
    assert input_path.text == "ctx.input_path"

    source_kwargs = {argument.name: argument.value for argument in source.kwargs}
    columns = source_kwargs["columns"]
    assert isinstance(columns, ListExpression)
    assert isinstance(columns.items[0], ScalarExpression)
    assert columns.items[0].value == "record_id"
    assert isinstance(columns.items[1], ContextFieldReference)
    assert columns.items[1].field == "selected_column"

    options = source_kwargs["options"]
    assert isinstance(options, TupleExpression)
    assert tuple(
        item.value for item in options.items if isinstance(item, ScalarExpression)
    ) == ("strict", True, None)

    settings = source_kwargs["settings"]
    assert isinstance(settings, DictionaryExpression)
    settings_items = {
        key.value: value
        for key, value in settings.items
        if isinstance(key, ScalarExpression)
    }
    retries = settings_items["retries"]
    assert isinstance(retries, UnaryNumericExpression)
    assert retries.operator == "-"
    assert retries.operand.value == 2
    assert retries.text == "-2"
    scale = settings_items["scale"]
    assert isinstance(scale, UnaryNumericExpression)
    assert scale.operator == "+"
    assert scale.operand.value == 1.5
    assert scale.text == "+1.5"

    transform_input = transform.args[0]
    assert isinstance(transform_input, WorkflowValueReference)
    assert transform_input.name == "df"
    assert transform_input.text == "df"
    transform_kwargs = {argument.name: argument.value for argument in transform.kwargs}
    assert isinstance(transform_kwargs["weights"], ListExpression)
    assert isinstance(transform_kwargs["metadata"], DictionaryExpression)

    sink_input, output_path = sink.args
    assert isinstance(sink_input, WorkflowValueReference)
    assert sink_input.name == "normalized_df"
    assert isinstance(output_path, ContextFieldReference)
    assert output_path.field == "output_path"


def test_definition_and_operation_calls_have_exact_source_spans() -> None:
    definition = straight_report.definition
    source, transform, sink = definition.root.nodes
    fixture_file = str(Path(fixture.__file__).resolve())

    assert definition.source == SourceSpan(
        file=fixture_file,
        row=49,
        column=1,
        end_row=62,
        end_column=50,
        text=(
            "def straight_report(ctx: DefinitionContext) -> None:\n"
            '    """Build a normalized report without executing its operations."""\n'
            "    df = read_records(\n"
            "        ctx.input_path,\n"
            '        columns=["record_id", ctx.selected_column],\n'
            '        options=("strict", True, None),\n'
            '        settings={"retries": -2, "scale": +1.5},\n'
            "    )\n"
            "    normalized_df = normalize_records(\n"
            "        df,\n"
            "        weights=[1, 2.5],\n"
            '        metadata={"enabled": True},\n'
            "    )\n"
            "    write_records(normalized_df, ctx.output_path)"
        ),
    )
    assert source.source == SourceSpan(
        file=fixture_file,
        row=51,
        column=10,
        end_row=56,
        end_column=6,
        text=(
            "read_records(\n"
            "        ctx.input_path,\n"
            '        columns=["record_id", ctx.selected_column],\n'
            '        options=("strict", True, None),\n'
            '        settings={"retries": -2, "scale": +1.5},\n'
            "    )"
        ),
    )
    assert transform.source == SourceSpan(
        file=fixture_file,
        row=57,
        column=21,
        end_row=61,
        end_column=6,
        text=(
            "normalize_records(\n"
            "        df,\n"
            "        weights=[1, 2.5],\n"
            '        metadata={"enabled": True},\n'
            "    )"
        ),
    )
    assert sink.source == SourceSpan(
        file=fixture_file,
        row=62,
        column=5,
        end_row=62,
        end_column=50,
        text="write_records(normalized_df, ctx.output_path)",
    )


def test_public_definition_is_transitively_immutable_and_hides_parser_state() -> None:
    definition = straight_report.definition
    first_node = definition.root.nodes[0]
    first_argument = first_node.args[0]

    for value, field_name, replacement in (
        (definition, "name", "changed"),
        (definition.root, "nodes", ()),
        (first_node, "operation_name", "changed"),
        (first_argument, "field", "changed"),
        (first_argument.source, "text", "changed"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, field_name, replacement)

    values = _values(definition)
    assert not any(isinstance(value, ast.AST) for value in values)
    assert not any(isinstance(value, Operation) for value in values)
    assert not any(isinstance(value, dict) for value in values)
    assert not any(isinstance(value, list) for value in values)
    assert all(
        not isinstance(value, WorkflowKeywordArgument) or value.name for value in values
    )


def _values(value: Any) -> tuple[Any, ...]:
    if isinstance(value, tuple):
        return (value, *(nested for item in value for nested in _values(item)))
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
