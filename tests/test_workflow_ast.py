from importlib import import_module
from pathlib import Path

import pytest

from polars_workbench import NodeOutput
from polars_workbench import OperationKind
from polars_workbench import Workflow
from polars_workbench import WorkflowCompilationError
from polars_workbench import WorkflowSyntaxError
from tests.fixtures.workflow.callable_object import CallableWorkflow
from tests.fixtures.workflow.conditional_sink import conditional_sink
from tests.fixtures.workflow.decision_tree import classify_customer
from tests.fixtures.workflow.decision_tree import decision_tree_workflow
from tests.fixtures.workflow.multiple_sinks import multiple_sinks
from tests.fixtures.workflow.report import report
from tests.fixtures.workflow.shared import ReportContext
from tests.fixtures.workflow.shared import events
from tests.fixtures.workflow.shared import join_tables
from tests.fixtures.workflow.shared import read_table
from tests.fixtures.workflow.shared import write_table


def import_invalid_fixture(name: str) -> None:
    import_module(f"tests.fixtures.workflow.{name}")


def test_compile_interprets_the_selected_path_without_executing_operations() -> None:
    events.clear()

    compiled = report.compile(
        {
            "input_path": "current.parquet",
            "output_path": "report.parquet",
            "include_archive": True,
        }
    )

    assert events == []
    assert [node.id for node in compiled.nodes] == [
        "current",
        "archive",
        "result",
        "write_table",
    ]
    assert [node.kind for node in compiled.nodes] == [
        OperationKind.SOURCE,
        OperationKind.SOURCE,
        OperationKind.TRANSFORM,
        OperationKind.SINK,
    ]
    assert compiled.nodes[0].args == (Path("current.parquet"),)
    assert compiled.nodes[2].inputs == ("current", "archive")
    assert compiled.nodes[3].args == (
        NodeOutput("result"),
        Path("report.parquet"),
    )
    assert compiled.sinks == ("write_table",)
    assert set(compiled.bindings) == {
        read_table.id,
        join_tables.id,
        write_table.id,
    }


def test_compile_can_select_an_alias_branch() -> None:
    compiled = report.compile(
        ReportContext(
            input_path=Path("current.parquet"),
            output_path=Path("report.parquet"),
            include_archive=False,
        )
    )

    assert [node.id for node in compiled.nodes] == [
        "current",
        "archive",
        "write_table",
    ]
    assert compiled.nodes[-1].inputs == ("current",)


def test_compile_collects_multiple_sinks_without_walking_from_them() -> None:
    compiled = multiple_sinks.compile(
        {
            "input_path": "current.parquet",
            "output_path": "report.parquet",
            "include_archive": False,
        }
    )

    assert [node.id for node in compiled.nodes] == [
        "current",
        "write_table",
        "write_table-2",
    ]
    assert compiled.sinks == ("write_table", "write_table-2")
    assert compiled.nodes[1].inputs == compiled.nodes[2].inputs == ("current",)


def test_compile_treats_a_decision_tree_as_a_transform() -> None:
    compiled = decision_tree_workflow.compile(
        {
            "input_path": "current.parquet",
            "output_path": "report.parquet",
            "include_archive": False,
        }
    )

    assert [node.id for node in compiled.nodes] == [
        "df",
        "classified_df",
        "write_table",
    ]
    assert compiled.nodes[1].kind is OperationKind.TRANSFORM
    assert compiled.nodes[1].operation_id == classify_customer.id
    assert compiled.nodes[1].inputs == ("df",)
    assert compiled.nodes[1].kwargs == {"output_column": "segment"}
    assert compiled.bindings[classify_customer.id] is classify_customer


def test_rejects_arbitrary_calls_even_in_an_unselected_branch() -> None:
    with pytest.raises(WorkflowSyntaxError, match="not a registered"):
        import_invalid_fixture("invalid_unregistered_call")


def test_rejects_unknown_context_fields_at_definition_time() -> None:
    with pytest.raises(WorkflowSyntaxError, match="Unknown context field 'missing'"):
        import_invalid_fixture("invalid_context_field")


def test_rejects_nested_calls_in_operation_arguments() -> None:
    with pytest.raises(WorkflowSyntaxError, match="Workflow arguments may only use"):
        import_invalid_fixture("invalid_nested_call")


def test_checks_operation_call_shapes_at_definition_time() -> None:
    with pytest.raises(WorkflowSyntaxError, match="Invalid arguments for operation"):
        import_invalid_fixture("invalid_operation_arguments")


def test_rejects_callable_objects_as_workflow_definitions() -> None:
    with pytest.raises(TypeError, match="must be defined by a Python function"):
        Workflow(CallableWorkflow())


def test_selected_path_requires_a_sink() -> None:
    with pytest.raises(WorkflowCompilationError, match="at least one sink"):
        conditional_sink.compile(
            {
                "input_path": "current.parquet",
                "output_path": "report.parquet",
                "include_archive": False,
            }
        )
