import ast

from polars_workbench.flake8 import analyze_module
from tests.fixtures import fixture_source


def analyze(fixture_name: str) -> list[tuple[str, int, str]]:
    diagnostics = analyze_module(
        ast.parse(fixture_source(f"flake8/{fixture_name}.py"))
    )
    return [
        (diagnostic.code, diagnostic.line, diagnostic.message)
        for diagnostic in diagnostics
    ]


def test_accepts_the_supported_workflow_grammar() -> None:
    assert analyze("valid_workflow") == []


def test_reports_arbitrary_calls_inside_workflows() -> None:
    assert analyze("unregistered_call") == [
        (
            "PWB202",
            21,
            "'print' is not a registered source, transform, or sink",
        )
    ]


def test_reports_unknown_local_context_fields() -> None:
    assert analyze("unknown_context_field") == [
        ("PWB303", 20, "Unknown context field 'missing'")
    ]


def test_checks_local_operation_call_shapes() -> None:
    diagnostics = analyze("invalid_operation_arguments")

    assert diagnostics[0][0] == "PWB501"
    assert diagnostics[0][1] == 20
    assert "missing a required argument: 'path'" in diagnostics[0][2]


def test_checks_that_sinks_consume_workflow_values() -> None:
    assert analyze("sink_without_workflow_value") == [
        ("PWB404", 16, "Sink calls must consume a workflow value")
    ]


def test_conservatively_accepts_operations_and_contexts_imported_from_other_modules() -> (
    None
):
    assert analyze("imported_symbols") == []


def test_reports_unsupported_statements() -> None:
    assert analyze("unsupported_statement") == [
        ("PWB105", 10, "For is not supported in workflow definitions")
    ]
