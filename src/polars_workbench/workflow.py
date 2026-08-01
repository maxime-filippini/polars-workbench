import ast
import inspect
import operator
import textwrap
from collections.abc import Callable
from collections.abc import Mapping
from dataclasses import dataclass
from types import FunctionType
from types import MappingProxyType
from typing import Any
from typing import Never
from typing import cast
from typing import get_type_hints

from pydantic import BaseModel
from pydantic import ConfigDict

from polars_workbench.ast_.analysis import OperationReference
from polars_workbench.ast_.analysis import WorkflowAstValidator
from polars_workbench.ast_.failures import OperationMissingWorkflowValueError
from polars_workbench.ast_.failures import SourceConsumesWorkflowValueError
from polars_workbench.ast_.failures import WorkflowAstError
from polars_workbench.operations import Operation
from polars_workbench.operations import OperationKind
from polars_workbench.operations import is_operation


class BaseContext(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class SourceLocation:
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class NodeOutput:
    node_id: str


@dataclass(frozen=True)
class PlanNode:
    id: str
    operation_id: str
    operation_name: str
    kind: OperationKind
    args: tuple[Any, ...]
    kwargs: Mapping[str, Any]
    source: SourceLocation

    @property
    def inputs(self) -> tuple[str, ...]:
        inputs: list[str] = []

        def collect(value: Any) -> None:
            if isinstance(value, NodeOutput):
                if value.node_id not in inputs:
                    inputs.append(value.node_id)
            elif isinstance(value, (list, tuple)):
                for item in value:
                    collect(item)
            elif isinstance(value, Mapping):
                for item in value.values():
                    collect(item)

        collect(self.args)
        collect(self.kwargs)
        return tuple(inputs)


@dataclass(frozen=True)
class CompiledWorkflow:
    nodes: tuple[PlanNode, ...]
    sinks: tuple[str, ...]
    bindings: Mapping[str, Operation]
    context: BaseContext


class WorkflowSyntaxError(Exception):
    def __init__(
        self, message: str, source: SourceLocation, code: str = "PWB000"
    ) -> None:
        self.code = code
        self.message = message
        self.source = source
        super().__init__(
            f"{code} {message} ({source.file}:{source.line}:{source.column})"
        )


class WorkflowCompilationError(Exception):
    pass


class WorkflowParser:
    def __init__(
        self,
        func: FunctionType,
        context_name: str,
        context_type: type[BaseContext],
    ) -> None:
        source_lines, first_line = inspect.getsourcelines(func)

        self._file = inspect.getsourcefile(func) or inspect.getfile(func)
        self._first_line = first_line
        self._context_name = context_name
        self._context_type = context_type
        self._namespace = {
            **func.__globals__,
            **inspect.getclosurevars(func).nonlocals,
        }

        module = ast.parse(textwrap.dedent("".join(source_lines)))
        definitions = [
            node
            for node in module.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        if len(definitions) != 1 or not isinstance(definitions[0], ast.FunctionDef):
            raise TypeError("A workflow must be a synchronous function")
        self.function = definitions[0]

    def validate(self) -> None:
        validator = WorkflowAstValidator(
            function=self.function,
            context_name=self._context_name,
            resolve_operation=self._operation_reference,
            context_field_exists=self._context_field_exists,
        )
        try:
            validator.validate()
        except WorkflowAstError as error:
            self.fail(error.node, error.message, error.code)

    def location(self, node: ast.AST) -> SourceLocation:
        return SourceLocation(
            file=self._file,
            line=self._first_line + getattr(node, "lineno", 1) - 1,
            column=getattr(node, "col_offset", 0) + 1,
        )

    def fail(self, node: ast.AST, message: str, code: str = "PWB000") -> Never:
        raise WorkflowSyntaxError(message, self.location(node), code)

    def _operation_reference(self, name: str) -> OperationReference | None:
        value = self._namespace.get(name)
        if not is_operation(value):
            return None
        return OperationReference(kind=value.kind, signature=value.signature)

    def _context_field_exists(self, name: str) -> bool:
        return name in self._context_type.model_fields

    def resolve_operation(self, node: ast.expr) -> Operation:
        if not isinstance(node, ast.Name):
            self.fail(
                node,
                "Operation calls must use a directly imported name; method and "
                "module attribute calls are not supported",
            )

        value = self._namespace.get(node.id)
        if not is_operation(value):
            self.fail(
                node,
                f"{node.id!r} is not a registered source, transform, or sink",
            )
        return value


class _WorkflowCompiler:
    def __init__(self, parser: WorkflowParser, context: BaseContext) -> None:
        self._parser = parser
        self._context = context
        self._values: dict[str, NodeOutput] = {}
        self._nodes: list[PlanNode] = []
        self._sinks: list[str] = []
        self._bindings: dict[str, Operation] = {}
        self._id_counts: dict[str, int] = {}
        self._used_ids: set[str] = set()

    def compile(self) -> CompiledWorkflow:
        statements = self._parser.function.body
        if (
            statements
            and isinstance(statements[0], ast.Expr)
            and isinstance(statements[0].value, ast.Constant)
            and isinstance(statements[0].value.value, str)
        ):
            statements = statements[1:]
        self._compile_block(statements)
        if not self._sinks:
            raise WorkflowCompilationError(
                "The selected workflow path must contain at least one sink"
            )
        return CompiledWorkflow(
            nodes=tuple(self._nodes),
            sinks=tuple(self._sinks),
            bindings=MappingProxyType(dict(self._bindings)),
            context=self._context,
        )

    def _compile_block(self, statements: list[ast.stmt]) -> None:
        for statement in statements:
            if isinstance(statement, ast.Assign):
                target = cast(ast.Name, statement.targets[0]).id
                if isinstance(statement.value, ast.Name):
                    self._values[target] = self._values[statement.value.id]
                else:
                    self._values[target] = self._compile_call(
                        cast(ast.Call, statement.value), target
                    )
                continue
            if isinstance(statement, ast.Expr) and isinstance(
                statement.value, ast.Call
            ):
                self._compile_call(statement.value, None)
                continue
            if isinstance(statement, ast.If):
                branch = (
                    statement.body
                    if self._condition(statement.test)
                    else statement.orelse
                )
                self._compile_block(branch)
                continue

    def _compile_call(self, node: ast.Call, target: str | None) -> NodeOutput:
        operation = self._parser.resolve_operation(node.func)
        args = tuple(self._value(argument) for argument in node.args)
        kwargs = {
            cast(str, keyword.arg): self._value(keyword.value)
            for keyword in node.keywords
        }
        inputs = self._collect_inputs((args, kwargs))
        if operation.kind is OperationKind.SOURCE and inputs:
            self._parser.fail(
                node,
                "Source calls cannot consume workflow values",
                SourceConsumesWorkflowValueError.code,
            )
        if operation.kind is not OperationKind.SOURCE and not inputs:
            self._parser.fail(
                node,
                f"{operation.kind.value.title()} calls must consume a workflow value",
                OperationMissingWorkflowValueError.code,
            )

        node_id = self._next_id(target or operation.name)
        plan_node = PlanNode(
            id=node_id,
            operation_id=operation.id,
            operation_name=operation.name,
            kind=operation.kind,
            args=args,
            kwargs=MappingProxyType(kwargs),
            source=self._parser.location(node),
        )
        self._nodes.append(plan_node)
        existing_binding = self._bindings.get(operation.id)
        if existing_binding is not None and existing_binding is not operation:
            raise WorkflowCompilationError(
                f"Operation id {operation.id!r} refers to multiple definitions"
            )
        self._bindings[operation.id] = operation
        if operation.kind is OperationKind.SINK:
            self._sinks.append(node_id)
        return NodeOutput(node_id)

    def _next_id(self, base: str) -> str:
        count = self._id_counts.get(base, 0) + 1
        candidate = base if count == 1 else f"{base}-{count}"
        while candidate in self._used_ids:
            count += 1
            candidate = f"{base}-{count}"
        self._id_counts[base] = count
        self._used_ids.add(candidate)
        return candidate

    def _value(self, node: ast.expr) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return self._values[node.id]
        if isinstance(node, ast.Attribute):
            return getattr(self._context, node.attr)
        if isinstance(node, ast.List):
            return [self._value(element) for element in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(self._value(element) for element in node.elts)
        if isinstance(node, ast.Dict):
            return {
                self._value(cast(ast.expr, key)): self._value(value)
                for key, value in zip(node.keys, node.values, strict=True)
            }
        if isinstance(node, ast.UnaryOp):
            value = self._value(node.operand)
            return +value if isinstance(node.op, ast.UAdd) else -value
        raise AssertionError(
            f"Validated workflow value was not handled: {ast.dump(node)}"
        )

    def _condition(self, node: ast.expr) -> bool:
        if isinstance(node, ast.Constant):
            return cast(bool, node.value)
        if isinstance(node, ast.Attribute):
            return bool(getattr(self._context, node.attr))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not self._condition(node.operand)
        if isinstance(node, ast.BoolOp):
            values = (self._condition(value) for value in node.values)
            return all(values) if isinstance(node.op, ast.And) else any(values)
        if isinstance(node, ast.Compare):
            left = self._condition_operand(node.left)
            for operation_node, comparator in zip(
                node.ops, node.comparators, strict=True
            ):
                right = self._condition_operand(comparator)
                comparison = _COMPARISONS[type(operation_node)](left, right)
                if not comparison:
                    return False
                left = right
            return True
        raise AssertionError(f"Validated condition was not handled: {ast.dump(node)}")

    def _condition_operand(self, node: ast.expr) -> Any:
        if isinstance(node, ast.Attribute):
            return getattr(self._context, node.attr)
        return self._value(node)

    @staticmethod
    def _collect_inputs(value: Any) -> tuple[str, ...]:
        inputs: list[str] = []

        def collect(item: Any) -> None:
            if isinstance(item, NodeOutput):
                if item.node_id not in inputs:
                    inputs.append(item.node_id)
            elif isinstance(item, (list, tuple)):
                for nested in item:
                    collect(nested)
            elif isinstance(item, Mapping):
                for nested in item.values():
                    collect(nested)

        collect(value)
        return tuple(inputs)


_COMPARISONS: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda left, right: left in right,
    ast.NotIn: lambda left, right: left not in right,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}


class Workflow[T: BaseContext]:
    def __init__(self, func: Callable[[T], None]) -> None:
        if not isinstance(func, FunctionType):
            raise TypeError("A workflow must be defined by a Python function")

        parameters = tuple(inspect.signature(func).parameters.values())
        if len(parameters) != 1:
            raise TypeError("A workflow must take exactly one context parameter")

        parameter = parameters[0]
        if parameter.kind not in {
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        }:
            raise TypeError(
                "A workflow context must be allowed as a positional parameter"
            )

        context_type = get_type_hints(func).get(parameter.name)
        if not isinstance(context_type, type) or not issubclass(
            context_type, BaseContext
        ):
            raise TypeError(
                "A workflow context must be annotated with a BaseContext subclass"
            )

        self._context_type = cast(type[T], context_type)
        self._parser = WorkflowParser(func, parameter.name, context_type)
        self._parser.validate()

    def validate_inputs(self, inputs: T | Mapping[str, Any], /) -> T:
        return self._context_type.model_validate(inputs)

    def compile(self, inputs: T | Mapping[str, Any], /) -> CompiledWorkflow:
        context = self.validate_inputs(inputs)
        return _WorkflowCompiler(self._parser, context).compile()


def workflow[T: BaseContext](func: Callable[[T], None]) -> Workflow[T]:
    """Workflow decorator."""
    return Workflow(func)
