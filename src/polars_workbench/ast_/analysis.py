import ast
import inspect
from collections.abc import Callable
from dataclasses import dataclass

from polars_workbench.ast_ import failures
from polars_workbench.operations import OperationKind


@dataclass(frozen=True)
class OperationReference:
    """Static information the workflow grammar needs about a called name."""

    kind: OperationKind | None
    signature: inspect.Signature | None = None


type OperationResolver = Callable[[str], OperationReference | None]
type ContextFieldResolver = Callable[[str], bool | None]


class WorkflowAstValidator:
    """Validate the restricted workflow grammar without executing Python code."""

    def __init__(
        self,
        function: ast.FunctionDef,
        context_name: str,
        resolve_operation: OperationResolver,
        context_field_exists: ContextFieldResolver,
    ) -> None:
        self._function = function
        self._context_name = context_name
        self._resolve_operation = resolve_operation
        self._context_field_exists = context_field_exists

    def validate(self) -> None:
        statements = self._function.body
        if (
            statements
            and isinstance(statements[0], ast.Expr)
            and isinstance(statements[0].value, ast.Constant)
            and isinstance(statements[0].value.value, str)
        ):
            statements = statements[1:]

        self._validate_block(statements, set())

    def _resolve_call(self, node: ast.expr) -> OperationReference:
        if not isinstance(node, ast.Name):
            raise failures.IndirectOperationCallError(node)

        operation = self._resolve_operation(node.id)
        if operation is None:
            raise failures.UnregisteredOperationError(node)

        return operation

    def _validate_block(
        self, statements: list[ast.stmt], defined: set[str]
    ) -> set[str]:
        current = set(defined)
        for statement in statements:
            if isinstance(statement, ast.Assign):
                if len(statement.targets) != 1 or not isinstance(
                    statement.targets[0], ast.Name
                ):
                    raise failures.InvalidAssignmentTargetError(statement)

                target = statement.targets[0].id
                if target == self._context_name:
                    raise failures.ContextReassignmentError(statement.targets[0])

                target_operation = self._resolve_operation(target)
                if target_operation is not None and target_operation.kind is not None:
                    raise failures.OperationShadowingError(statement.targets[0])

                if isinstance(statement.value, ast.Call):
                    operation = self._validate_call(statement.value, current)
                    if operation.kind is OperationKind.SINK:
                        raise failures.SinkAssignmentError(statement.value)

                elif isinstance(statement.value, ast.Name):
                    self._validate_workflow_name(statement.value, current)

                else:
                    raise failures.InvalidAssignmentValueError(statement.value)

                current.add(target)
                continue

            if isinstance(statement, ast.Expr) and isinstance(
                statement.value, ast.Call
            ):
                operation = self._validate_call(statement.value, current)
                if (
                    operation.kind is not None
                    and operation.kind is not OperationKind.SINK
                ):
                    raise failures.NonSinkExpressionError(statement.value)
                continue

            if isinstance(statement, ast.If):
                self._validate_condition(statement.test)
                body_names = self._validate_block(statement.body, current)
                else_names = self._validate_block(statement.orelse, current)
                current.update(body_names & else_names)
                continue

            raise failures.UnsupportedStatementError(statement)
        return current

    def _validate_call(self, node: ast.Call, defined: set[str]) -> OperationReference:
        operation = self._resolve_call(node.func)

        for argument in node.args:
            if isinstance(argument, ast.Starred):
                raise failures.StarredArgumentError(argument)
            self._validate_value(argument, defined)

        for keyword in node.keywords:
            if keyword.arg is None:
                raise failures.ExpandedKeywordArgumentsError(keyword)
            self._validate_value(keyword.value, defined)

        has_workflow_input = any(
            self._contains_workflow_value(argument, defined) for argument in node.args
        ) or any(
            self._contains_workflow_value(keyword.value, defined)
            for keyword in node.keywords
        )

        operation_kind = operation.kind
        if operation_kind is OperationKind.SOURCE and has_workflow_input:
            raise failures.SourceConsumesWorkflowValueError(node)

        if (
            operation_kind is OperationKind.TRANSFORM
            or operation_kind is OperationKind.SINK
        ) and not has_workflow_input:
            raise failures.OperationMissingWorkflowValueError(
                node, operation_kind.value.title()
            )

        if operation.signature is not None:
            try:
                operation.signature.bind(
                    *(object() for _ in node.args),
                    **{
                        keyword.arg: object()
                        for keyword in node.keywords
                        if keyword.arg is not None
                    },
                )
            except TypeError as error:
                operation_name = (
                    node.func.id if isinstance(node.func, ast.Name) else "operation"
                )
                raise failures.InvalidOperationArgumentsError(
                    node,
                    f"{operation_name!r}: {error}",
                ) from error
        return operation

    def _contains_workflow_value(self, node: ast.expr, defined: set[str]) -> bool:
        if isinstance(node, ast.Name):
            return node.id in defined
        if isinstance(node, (ast.List, ast.Tuple)):
            return any(
                self._contains_workflow_value(element, defined) for element in node.elts
            )
        if isinstance(node, ast.Dict):
            return any(
                self._contains_workflow_value(value, defined) for value in node.values
            )
        return False

    def _validate_value(self, node: ast.expr, defined: set[str]) -> None:
        if isinstance(node, ast.Constant):
            if node.value is not None and not isinstance(
                node.value, (bool, int, float, str)
            ):
                raise failures.NonJsonConstantError(node)
            return

        if isinstance(node, ast.Name):
            self._validate_workflow_name(node, defined)
            return

        if isinstance(node, ast.Attribute):
            self._validate_context_field(node)
            return

        if isinstance(node, (ast.List, ast.Tuple)):
            for element in node.elts:
                self._validate_value(element, defined)
            return

        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                if key is None:
                    raise failures.ExpandedDictionaryError(node)
                self._validate_value(key, defined)
                self._validate_value(value, defined)
            return

        if (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.op, (ast.UAdd, ast.USub))
            and isinstance(node.operand, ast.Constant)
            and isinstance(node.operand.value, (int, float))
        ):
            return

        raise failures.InvalidWorkflowArgumentError(node)

    def _validate_workflow_name(self, node: ast.Name, defined: set[str]) -> None:
        if node.id not in defined:
            raise failures.UnknownWorkflowValueError(node)

    def _validate_context_field(self, node: ast.Attribute) -> None:
        if not isinstance(node.value, ast.Name) or node.value.id != self._context_name:
            raise failures.IndirectContextAccessError(node)
        field_exists = self._context_field_exists(node.attr)
        if field_exists is False:
            raise failures.UnknownContextFieldError(node)

    def _validate_condition(self, node: ast.expr) -> None:
        if isinstance(node, ast.Constant) and isinstance(node.value, bool):
            return

        if isinstance(node, ast.Attribute):
            self._validate_context_field(node)
            return

        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            self._validate_condition(node.operand)
            return

        if isinstance(node, ast.BoolOp):
            for value in node.values:
                self._validate_condition(value)
            return

        if isinstance(node, ast.Compare):
            self._validate_condition_operand(node.left)

            for comparator in node.comparators:
                self._validate_condition_operand(comparator)

            if all(
                isinstance(
                    operation,
                    (
                        ast.Eq,
                        ast.NotEq,
                        ast.Lt,
                        ast.LtE,
                        ast.Gt,
                        ast.GtE,
                        ast.In,
                        ast.NotIn,
                        ast.Is,
                        ast.IsNot,
                    ),
                )
                for operation in node.ops
            ):
                return

        raise failures.InvalidWorkflowConditionError(node)

    def _validate_condition_operand(self, node: ast.expr) -> None:
        if isinstance(node, ast.Attribute):
            self._validate_context_field(node)
            return
        self._validate_value(node, set())
