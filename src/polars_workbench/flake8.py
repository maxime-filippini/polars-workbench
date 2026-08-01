from __future__ import annotations

import ast
import builtins
import inspect
from collections.abc import Iterator

from polars_workbench.ast_.analysis import OperationReference
from polars_workbench.ast_.analysis import WorkflowAstValidator
from polars_workbench.ast_.failures import AsyncWorkflowError
from polars_workbench.ast_.failures import InvalidWorkflowSignatureError
from polars_workbench.ast_.failures import WorkflowAstError
from polars_workbench.ast_.failures import WorkflowDiagnostic
from polars_workbench.operations import OperationKind

_OPERATION_DECORATORS = {
    "source": OperationKind.SOURCE,
    "transform": OperationKind.TRANSFORM,
    "sink": OperationKind.SINK,
}


class _ModuleIndex:
    def __init__(self, module: ast.Module) -> None:
        self.workflow_decorators = {"workflow"}
        self.operation_decorators = dict(_OPERATION_DECORATORS)
        self.imported_names: set[str] = set()
        self.operations: dict[str, OperationReference] = {}
        self.non_operations: set[str] = set(dir(builtins))
        self.context_fields: dict[str, frozenset[str]] = {}

        self._collect_imports(module)
        self._collect_definitions(module)

    def resolve_operation(self, name: str) -> OperationReference | None:
        operation = self.operations.get(name)
        if operation is not None:
            return operation
        if name in self.imported_names and name not in self.non_operations:
            # Cross-module operation identity cannot be proven from one file's AST.
            # Keep checking its arguments and placement without guessing its kind.
            return OperationReference(kind=None)
        return None

    def fields_for(self, annotation: ast.expr | None) -> frozenset[str] | None:
        if isinstance(annotation, ast.Name):
            return self.context_fields.get(annotation.id)
        return None

    def is_workflow(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        return any(
            self._decorator_name(decorator) in self.workflow_decorators
            for decorator in function.decorator_list
        )

    def _collect_imports(self, module: ast.Module) -> None:
        for statement in module.body:
            if isinstance(statement, ast.Import):
                for alias in statement.names:
                    self.imported_names.add(alias.asname or alias.name.split(".")[0])
                continue
            if not isinstance(statement, ast.ImportFrom):
                continue
            for alias in statement.names:
                local_name = alias.asname or alias.name
                self.imported_names.add(local_name)
                if alias.name == "workflow":
                    self.workflow_decorators.add(local_name)
                operation_kind = _OPERATION_DECORATORS.get(alias.name)
                if operation_kind is not None:
                    self.operation_decorators[local_name] = operation_kind

    def _collect_definitions(self, module: ast.Module) -> None:
        for statement in module.body:
            if isinstance(statement, ast.ClassDef):
                self.non_operations.add(statement.name)
                fields = {
                    child.target.id
                    for child in statement.body
                    if isinstance(child, ast.AnnAssign)
                    and isinstance(child.target, ast.Name)
                }
                self.context_fields[statement.name] = frozenset(fields)
                continue
            if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            operation_kind = self._operation_kind(statement)
            if operation_kind is None:
                self.non_operations.add(statement.name)
                continue
            self.operations[statement.name] = OperationReference(
                kind=operation_kind,
                signature=_signature(statement.args),
            )

    def _operation_kind(
        self, function: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> OperationKind | None:
        for decorator in function.decorator_list:
            name = self._decorator_name(decorator)
            if name is not None and name in self.operation_decorators:
                return self.operation_decorators[name]
        return None

    @staticmethod
    def _decorator_name(decorator: ast.expr) -> str | None:
        if isinstance(decorator, ast.Call):
            return _ModuleIndex._decorator_name(decorator.func)
        if isinstance(decorator, ast.Name):
            return decorator.id
        if isinstance(decorator, ast.Attribute):
            return decorator.attr
        return None


def _signature(arguments: ast.arguments) -> inspect.Signature:
    parameters: list[inspect.Parameter] = []
    positional = [*arguments.posonlyargs, *arguments.args]
    default_offset = len(positional) - len(arguments.defaults)
    for index, argument in enumerate(positional):
        kind = (
            inspect.Parameter.POSITIONAL_ONLY
            if index < len(arguments.posonlyargs)
            else inspect.Parameter.POSITIONAL_OR_KEYWORD
        )
        default = inspect.Parameter.empty if index < default_offset else object()
        parameters.append(inspect.Parameter(argument.arg, kind=kind, default=default))
    if arguments.vararg is not None:
        parameters.append(
            inspect.Parameter(
                arguments.vararg.arg,
                kind=inspect.Parameter.VAR_POSITIONAL,
            )
        )
    for argument, default_node in zip(
        arguments.kwonlyargs, arguments.kw_defaults, strict=True
    ):
        default = inspect.Parameter.empty if default_node is None else object()
        parameters.append(
            inspect.Parameter(
                argument.arg,
                kind=inspect.Parameter.KEYWORD_ONLY,
                default=default,
            )
        )
    if arguments.kwarg is not None:
        parameters.append(
            inspect.Parameter(
                arguments.kwarg.arg,
                kind=inspect.Parameter.VAR_KEYWORD,
            )
        )
    return inspect.Signature(parameters)


def analyze_module(module: ast.Module) -> tuple[WorkflowDiagnostic, ...]:
    index = _ModuleIndex(module)
    diagnostics: list[WorkflowDiagnostic] = []
    for node in ast.walk(module):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not index.is_workflow(node):
            continue
        if isinstance(node, ast.AsyncFunctionDef):
            diagnostics.append(AsyncWorkflowError(node).diagnostic())
            continue
        positional = [*node.args.posonlyargs, *node.args.args]
        if (
            len(positional) != 1
            or node.args.vararg is not None
            or node.args.kwonlyargs
            or node.args.kwarg is not None
        ):
            diagnostics.append(InvalidWorkflowSignatureError(node).diagnostic())
            continue

        context = positional[0]
        context_fields = index.fields_for(context.annotation)

        def context_field_exists(
            name: str,
            fields: frozenset[str] | None = context_fields,
        ) -> bool | None:
            if fields is None:
                return None
            return name in fields

        validator = WorkflowAstValidator(
            function=node,
            context_name=context.arg,
            resolve_operation=index.resolve_operation,
            context_field_exists=context_field_exists,
        )
        try:
            validator.validate()
        except WorkflowAstError as error:
            diagnostics.append(error.diagnostic())
    return tuple(diagnostics)


class Plugin:
    name = "polars-workbench"
    version = "0.1.0"

    def __init__(self, tree: ast.AST) -> None:
        self._tree = tree

    def run(self) -> Iterator[tuple[int, int, str, type[Plugin]]]:
        if not isinstance(self._tree, ast.Module):
            return
        for diagnostic in analyze_module(self._tree):
            yield (
                diagnostic.line,
                diagnostic.column,
                f"{diagnostic.code} {diagnostic.message}",
                type(self),
            )
