from __future__ import annotations

import ast
import inspect
import operator
import textwrap
from collections.abc import Callable
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import FunctionType
from types import MappingProxyType
from typing import Any
from typing import Literal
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
from polars_workbench.definitions import SourceSpan
from polars_workbench.operations import Operation
from polars_workbench.operations import OperationKind
from polars_workbench.operations import is_operation

type WorkflowScalar = None | bool | int | float | str


@dataclass(frozen=True)
class WorkflowValueProducer:
    node_id: str
    name: str


@dataclass(frozen=True)
class WorkflowValueReference:
    name: str
    producer: WorkflowValueProducer
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


@dataclass(frozen=True)
class ContextFieldReference:
    field: str
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


@dataclass(frozen=True)
class ScalarExpression:
    value: WorkflowScalar
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


@dataclass(frozen=True)
class ListExpression:
    items: tuple[WorkflowExpression, ...]
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


@dataclass(frozen=True)
class TupleExpression:
    items: tuple[WorkflowExpression, ...]
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


@dataclass(frozen=True)
class DictionaryExpression:
    items: tuple[tuple[WorkflowExpression, WorkflowExpression], ...]
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


@dataclass(frozen=True)
class UnaryNumericExpression:
    operator: Literal["+", "-"]
    operand: ScalarExpression
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


type WorkflowExpression = (
    WorkflowValueReference
    | ContextFieldReference
    | ScalarExpression
    | ListExpression
    | TupleExpression
    | DictionaryExpression
    | UnaryNumericExpression
)


@dataclass(frozen=True)
class WorkflowKeywordArgument:
    name: str
    value: WorkflowExpression


@dataclass(frozen=True)
class OperationNode:
    node_id: str
    assignment_target: str | None
    operation_id: str
    operation_name: str
    kind: OperationKind
    args: tuple[WorkflowExpression, ...]
    kwargs: tuple[WorkflowKeywordArgument, ...]
    inputs: tuple[WorkflowValueReference, ...]
    output: WorkflowValueProducer | None
    source: SourceSpan


@dataclass(frozen=True)
class AliasNode:
    node_id: str
    assignment_target: str
    input: WorkflowValueReference
    output: WorkflowValueProducer
    source: SourceSpan


@dataclass(frozen=True)
class NotExpression:
    operand: WorkflowCondition
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


@dataclass(frozen=True)
class BooleanExpression:
    operator: Literal["and", "or"]
    values: tuple[WorkflowCondition, ...]
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


type ComparisonOperator = Literal[
    "==", "!=", "<", "<=", ">", ">=", "in", "not in", "is", "is not"
]


@dataclass(frozen=True)
class ComparisonExpression:
    left: WorkflowConditionOperand
    operators: tuple[ComparisonOperator, ...]
    comparators: tuple[WorkflowConditionOperand, ...]
    source: SourceSpan

    @property
    def text(self) -> str:
        return self.source.text


type WorkflowConditionOperand = (
    ContextFieldReference
    | ScalarExpression
    | ListExpression
    | TupleExpression
    | DictionaryExpression
    | UnaryNumericExpression
)
type WorkflowCondition = (
    ContextFieldReference
    | ScalarExpression
    | NotExpression
    | BooleanExpression
    | ComparisonExpression
)


@dataclass(frozen=True)
class WorkflowBlock:
    nodes: tuple[WorkflowNode, ...]


@dataclass(frozen=True)
class ConditionalBranch:
    branch_id: str
    kind: Literal["then", "otherwise"]
    block: WorkflowBlock
    source: SourceSpan
    implicit: bool


@dataclass(frozen=True)
class ConditionalOutputProducer:
    branch_id: str
    producer: WorkflowValueProducer


@dataclass(frozen=True)
class ConditionalOutput:
    name: str
    output: WorkflowValueProducer
    producers: tuple[ConditionalOutputProducer, ...]
    source: SourceSpan


@dataclass(frozen=True)
class ConditionalNode:
    node_id: str
    condition: WorkflowCondition
    branches: tuple[ConditionalBranch, ConditionalBranch]
    outputs: tuple[ConditionalOutput, ...]
    source: SourceSpan


type WorkflowNode = OperationNode | AliasNode | ConditionalNode


@dataclass(frozen=True)
class WorkflowDefinition:
    id: str
    name: str
    module: str
    docstring: str | None
    source: SourceSpan
    root: WorkflowBlock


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
        dedented_source = textwrap.dedent("".join(source_lines))

        self._file = inspect.getsourcefile(func) or inspect.getfile(func)
        self._first_line = first_line
        self._source_lines = tuple(source_lines)
        self._dedented_lines = tuple(dedented_source.splitlines(keepends=True))
        self._context_name = context_name
        self._context_type = context_type
        self._namespace = {
            **func.__globals__,
            **inspect.getclosurevars(func).nonlocals,
        }

        module = ast.parse(dedented_source)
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

    def source_span(self, node: ast.AST) -> SourceSpan:
        return self.source_span_between(node, node)

    def source_span_between(self, start: ast.AST, end: ast.AST) -> SourceSpan:
        row = cast(int | None, getattr(start, "lineno", None))
        column = cast(int | None, getattr(start, "col_offset", None))
        end_row = cast(int | None, getattr(end, "end_lineno", None))
        end_column = cast(int | None, getattr(end, "end_col_offset", None))
        if row is None or column is None or end_row is None or end_column is None:
            raise AssertionError("Validated workflow syntax has no complete span")

        column = self._original_byte_column(row, column)
        end_column = self._original_byte_column(end_row, end_column)
        start_offset = _character_offset(self._source_lines[row - 1], column)
        end_offset = _character_offset(self._source_lines[end_row - 1], end_column)

        if row == end_row:
            text = self._source_lines[row - 1][start_offset:end_offset]
        else:
            text = "".join(
                (
                    self._source_lines[row - 1][start_offset:],
                    *self._source_lines[row : end_row - 1],
                    self._source_lines[end_row - 1][:end_offset],
                )
            )

        return SourceSpan(
            file=str(Path(self._file).resolve()),
            row=self._first_line + row - 1,
            column=start_offset + 1,
            end_row=self._first_line + end_row - 1,
            end_column=end_offset + 1,
            text=text,
        )

    def _original_byte_column(self, row: int, column: int) -> int:
        original = self._source_lines[row - 1]
        dedented = self._dedented_lines[row - 1]
        if original.endswith(dedented):
            prefix = original[: len(original) - len(dedented)]
            return len(prefix.encode("utf-8")) + column
        return column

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


class _WorkflowDefinitionBuilder:
    def __init__(self, parser: WorkflowParser, func: FunctionType) -> None:
        self._parser = parser
        self._func = func
        self._next_node_id = 0

    def build(self) -> WorkflowDefinition:
        statements = self._parser.function.body
        if statements and _is_docstring(statements[0]):
            statements = statements[1:]
        root, _ = self._block(statements, {})

        module = self._func.__module__
        return WorkflowDefinition(
            id=f"{module}:{self._func.__qualname__}",
            name=self._func.__name__,
            module=module,
            docstring=inspect.getdoc(self._func),
            source=self._parser.source_span(self._parser.function),
            root=root,
        )

    def _block(
        self,
        statements: list[ast.stmt],
        values: dict[str, WorkflowValueProducer],
    ) -> tuple[WorkflowBlock, dict[str, WorkflowValueProducer]]:
        current = dict(values)
        nodes: list[WorkflowNode] = []
        for statement in statements:
            if isinstance(statement, ast.Assign):
                target = cast(ast.Name, statement.targets[0]).id
                if isinstance(statement.value, ast.Call):
                    operation = self._operation(statement.value, target, current)
                    nodes.append(operation)
                    current[target] = cast(WorkflowValueProducer, operation.output)
                else:
                    alias = self._alias(
                        statement,
                        target,
                        cast(ast.Name, statement.value),
                        current,
                    )
                    nodes.append(alias)
                    current[target] = alias.output
                continue
            if isinstance(statement, ast.Expr) and isinstance(
                statement.value, ast.Call
            ):
                nodes.append(self._operation(statement.value, None, current))
                continue
            if isinstance(statement, ast.If):
                conditional, current = self._conditional(statement, current)
                nodes.append(conditional)
                continue
            raise AssertionError(
                f"Validated workflow statement was not handled: {ast.dump(statement)}"
            )
        return WorkflowBlock(nodes=tuple(nodes)), current

    def _operation(
        self,
        call: ast.Call,
        target: str | None,
        values: dict[str, WorkflowValueProducer],
    ) -> OperationNode:
        operation = self._parser.resolve_operation(call.func)
        args = tuple(self._expression(argument, values) for argument in call.args)
        kwargs = tuple(
            WorkflowKeywordArgument(
                name=cast(str, keyword.arg),
                value=self._expression(keyword.value, values),
            )
            for keyword in call.keywords
        )
        node_id = self._next_id()
        return OperationNode(
            node_id=node_id,
            assignment_target=target,
            operation_id=operation.id,
            operation_name=operation.name,
            kind=operation.kind,
            args=args,
            kwargs=kwargs,
            inputs=_definition_inputs((*args, *(item.value for item in kwargs))),
            output=(
                WorkflowValueProducer(node_id=node_id, name=target)
                if target is not None
                else None
            ),
            source=self._parser.source_span(call),
        )

    def _alias(
        self,
        statement: ast.Assign,
        target: str,
        value: ast.Name,
        values: dict[str, WorkflowValueProducer],
    ) -> AliasNode:
        node_id = self._next_id()
        input_reference = self._expression(value, values)
        if not isinstance(input_reference, WorkflowValueReference):
            raise AssertionError("Validated alias input was not a workflow value")
        return AliasNode(
            node_id=node_id,
            assignment_target=target,
            input=input_reference,
            output=WorkflowValueProducer(node_id=node_id, name=target),
            source=self._parser.source_span(statement),
        )

    def _conditional(
        self,
        statement: ast.If,
        values: dict[str, WorkflowValueProducer],
    ) -> tuple[ConditionalNode, dict[str, WorkflowValueProducer]]:
        node_id = self._next_id()
        source = self._parser.source_span(statement)
        then_block, then_values = self._block(statement.body, values)
        otherwise_block, otherwise_values = self._block(statement.orelse, values)
        then_branch = ConditionalBranch(
            branch_id=f"{node_id}:then",
            kind="then",
            block=then_block,
            source=self._branch_source(statement.body, statement),
            implicit=False,
        )
        otherwise_branch = ConditionalBranch(
            branch_id=f"{node_id}:otherwise",
            kind="otherwise",
            block=otherwise_block,
            source=self._branch_source(statement.orelse, statement),
            implicit=not statement.orelse,
        )

        outputs: list[ConditionalOutput] = []
        merged: dict[str, WorkflowValueProducer] = {}
        for name, then_producer in then_values.items():
            otherwise_producer = otherwise_values.get(name)
            if otherwise_producer is None:
                continue
            if then_producer == otherwise_producer:
                merged[name] = then_producer
                continue
            output = WorkflowValueProducer(node_id=node_id, name=name)
            outputs.append(
                ConditionalOutput(
                    name=name,
                    output=output,
                    producers=(
                        ConditionalOutputProducer(
                            branch_id=then_branch.branch_id,
                            producer=then_producer,
                        ),
                        ConditionalOutputProducer(
                            branch_id=otherwise_branch.branch_id,
                            producer=otherwise_producer,
                        ),
                    ),
                    source=source,
                )
            )
            merged[name] = output

        return (
            ConditionalNode(
                node_id=node_id,
                condition=self._condition(statement.test),
                branches=(then_branch, otherwise_branch),
                outputs=tuple(outputs),
                source=source,
            ),
            merged,
        )

    def _branch_source(
        self, statements: list[ast.stmt], fallback: ast.If
    ) -> SourceSpan:
        if not statements:
            return self._parser.source_span(fallback)
        return self._parser.source_span_between(statements[0], statements[-1])

    def _expression(
        self,
        node: ast.expr,
        values: dict[str, WorkflowValueProducer],
    ) -> WorkflowExpression:
        source = self._parser.source_span(node)
        if isinstance(node, ast.Constant):
            return ScalarExpression(
                value=cast(WorkflowScalar, node.value), source=source
            )
        if isinstance(node, ast.Name):
            return WorkflowValueReference(
                name=node.id,
                producer=values[node.id],
                source=source,
            )
        if isinstance(node, ast.Attribute):
            return ContextFieldReference(field=node.attr, source=source)
        if isinstance(node, ast.List):
            return ListExpression(
                items=tuple(self._expression(item, values) for item in node.elts),
                source=source,
            )
        if isinstance(node, ast.Tuple):
            return TupleExpression(
                items=tuple(self._expression(item, values) for item in node.elts),
                source=source,
            )
        if isinstance(node, ast.Dict):
            return DictionaryExpression(
                items=tuple(
                    (
                        self._expression(cast(ast.expr, key), values),
                        self._expression(value, values),
                    )
                    for key, value in zip(node.keys, node.values, strict=True)
                ),
                source=source,
            )
        if isinstance(node, ast.UnaryOp):
            operand = self._expression(node.operand, values)
            if not isinstance(operand, ScalarExpression) or not isinstance(
                operand.value, (int, float)
            ):
                raise AssertionError("Validated unary numeric literal was malformed")
            operator_value: Literal["+", "-"] = (
                "+" if isinstance(node.op, ast.UAdd) else "-"
            )
            return UnaryNumericExpression(
                operator=operator_value,
                operand=operand,
                source=source,
            )
        raise AssertionError(
            f"Validated workflow expression was not handled: {ast.dump(node)}"
        )

    def _condition(self, node: ast.expr) -> WorkflowCondition:
        source = self._parser.source_span(node)
        if isinstance(node, ast.Constant):
            return ScalarExpression(value=cast(bool, node.value), source=source)
        if isinstance(node, ast.Attribute):
            return ContextFieldReference(field=node.attr, source=source)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return NotExpression(operand=self._condition(node.operand), source=source)
        if isinstance(node, ast.BoolOp):
            return BooleanExpression(
                operator="and" if isinstance(node.op, ast.And) else "or",
                values=tuple(self._condition(value) for value in node.values),
                source=source,
            )
        if isinstance(node, ast.Compare):
            return ComparisonExpression(
                left=self._condition_operand(node.left),
                operators=tuple(_comparison_operator(item) for item in node.ops),
                comparators=tuple(
                    self._condition_operand(item) for item in node.comparators
                ),
                source=source,
            )
        raise AssertionError(
            f"Validated workflow condition was not handled: {ast.dump(node)}"
        )

    def _condition_operand(self, node: ast.expr) -> WorkflowConditionOperand:
        expression = self._expression(node, {})
        if isinstance(expression, WorkflowValueReference):
            raise AssertionError("Validated condition referenced a workflow value")
        return expression

    def _next_id(self) -> str:
        self._next_node_id += 1
        return f"node-{self._next_node_id}"


def _is_docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _comparison_operator(node: ast.cmpop) -> ComparisonOperator:
    operators: dict[type[ast.cmpop], ComparisonOperator] = {
        ast.Eq: "==",
        ast.NotEq: "!=",
        ast.Lt: "<",
        ast.LtE: "<=",
        ast.Gt: ">",
        ast.GtE: ">=",
        ast.In: "in",
        ast.NotIn: "not in",
        ast.Is: "is",
        ast.IsNot: "is not",
    }
    return operators[type(node)]


def _definition_inputs(
    expressions: tuple[WorkflowExpression, ...],
) -> tuple[WorkflowValueReference, ...]:
    inputs: list[WorkflowValueReference] = []
    names: set[str] = set()

    def collect(expression: WorkflowExpression) -> None:
        if isinstance(expression, WorkflowValueReference):
            if expression.name not in names:
                names.add(expression.name)
                inputs.append(expression)
            return
        if isinstance(expression, (ListExpression, TupleExpression)):
            for item in expression.items:
                collect(item)
            return
        if isinstance(expression, DictionaryExpression):
            for _, value in expression.items:
                collect(value)

    for expression in expressions:
        collect(expression)
    return tuple(inputs)


def _character_offset(line: str, byte_offset: int) -> int:
    return len(line.encode("utf-8")[:byte_offset].decode("utf-8"))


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
        self._definition = _WorkflowDefinitionBuilder(self._parser, func).build()

    @property
    def definition(self) -> WorkflowDefinition:
        return self._definition

    def validate_inputs(self, inputs: T | Mapping[str, Any], /) -> T:
        return self._context_type.model_validate(inputs)

    def compile(self, inputs: T | Mapping[str, Any], /) -> CompiledWorkflow:
        context = self.validate_inputs(inputs)
        return _WorkflowCompiler(self._parser, context).compile()


def workflow[T: BaseContext](func: Callable[[T], None]) -> Workflow[T]:
    """Workflow decorator."""
    return Workflow(func)
