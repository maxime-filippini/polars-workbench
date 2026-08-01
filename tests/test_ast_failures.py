import ast

from polars_workbench.ast_.failures import WORKFLOW_AST_FAILURES
from polars_workbench.ast_.failures import UnregisteredOperationError
from polars_workbench.ast_.failures import WorkflowAstError


def test_every_ast_failure_subclass_is_listed_in_the_failure_catalog() -> None:
    assert tuple(WorkflowAstError.__subclasses__()) == WORKFLOW_AST_FAILURES


def test_every_ast_failure_has_a_unique_code() -> None:
    codes = [failure.code for failure in WORKFLOW_AST_FAILURES]

    assert len(codes) == len(set(codes))


def test_failure_subclasses_own_their_code_and_message() -> None:
    call = ast.parse("print('side effect')").body[0]
    assert isinstance(call, ast.Expr)
    assert isinstance(call.value, ast.Call)

    error = UnregisteredOperationError(call.value.func)

    assert error.code == "PWB202"
    assert error.message == ("'print' is not a registered source, transform, or sink")
    assert error.diagnostic().line == 1
    assert error.diagnostic().column == 0
