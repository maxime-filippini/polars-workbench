import ast
import inspect
import tokenize
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from typing import cast

import polars as pl

from polars_workbench.definitions import SourceSpan
from polars_workbench.operations import Transform


@dataclass(frozen=True)
class DecisionOutcome:
    node_id: str
    source: SourceSpan
    id: str | None = None
    label: str | None = None


@dataclass(frozen=True)
class DecisionTreeReference:
    node_id: str
    definition_id: str
    source: SourceSpan


@dataclass(frozen=True)
class DecisionCase:
    node_id: str
    source: SourceSpan
    then: "DecisionNode"
    otherwise: "DecisionNode"
    id: str | None = None
    label: str | None = None


type DecisionNode = DecisionCase | DecisionOutcome | DecisionTreeReference


@dataclass(frozen=True)
class DecisionTreeDefinition:
    id: str
    name: str
    module: str
    source: SourceSpan
    root: DecisionCase


class DecisionTreeSourceError(RuntimeError):
    """The exact source of a decision-tree declaration could not be captured."""


@dataclass(frozen=True)
class _Expression:
    expr: pl.Expr
    source: SourceSpan
    id: str | None = None
    label: str | None = None


@dataclass(frozen=True)
class _CapturedCall:
    module: str
    span: SourceSpan


@dataclass(frozen=True)
class _DecisionOutcome:
    value: _Expression


@dataclass(frozen=True)
class _DecisionCase:
    condition: _Expression
    then: "_DecisionNode"
    otherwise: "_DecisionNode"


@dataclass(frozen=True)
class _DecisionTreeReference:
    tree: "DecisionTreeTransform"
    source: SourceSpan


type _ClientExpression = dict[str, str | bool]
type _ClientDecisionNode = dict[str, Any]
type _DecisionNode = _DecisionCase | _DecisionOutcome | _DecisionTreeReference
type _DecisionValue = pl.Expr | DecisionTreeTransform


class DecisionTreeTransform(Transform):
    """A complete transform that can also be nested in another decision tree."""

    def __init__(
        self,
        *,
        module: str,
        name: str,
        source: SourceSpan,
        root: _DecisionCase,
    ) -> None:
        self._root = root

        if not name.isidentifier():
            raise ValueError("A decision tree name must be a valid Python identifier")

        # The transform itself has to be a callable, so we patch it here.
        def apply_decision_tree(
            df: pl.DataFrame,
            *,
            output_column: str,
        ) -> pl.DataFrame:
            if not output_column:
                raise ValueError("A decision tree output column cannot be empty")
            return df.with_columns(self.to_expression().alias(output_column))

        apply_decision_tree.__module__ = module
        apply_decision_tree.__name__ = name
        apply_decision_tree.__qualname__ = name

        super().__init__(apply_decision_tree)
        self._definition = _build_definition(
            definition_id=self.id,
            module=module,
            name=name,
            source=source,
            root=root,
        )

    @property
    def definition(self) -> DecisionTreeDefinition:
        return self._definition

    def to_expression(self) -> pl.Expr:
        return _to_expression(self._root)

    def to_client(self) -> dict[str, Any]:
        """Return the complete tree without exposing executable expressions."""

        return {
            "kind": "decision_tree",
            "operation_id": self.id,
            "name": self.name,
            "root": _render_node(self._root, path="root"),
        }


@dataclass(frozen=True)
class PendingThen:
    cases: tuple[tuple[_Expression, _DecisionNode], ...]
    condition: _Expression
    complete: Callable[[_DecisionCase], DecisionTreeTransform]

    def then(
        self,
        value: _DecisionValue,
        *,
        id: str | None = None,
        label: str | None = None,
    ) -> "TernaryExpression":
        source = _capture_callsite("then").span
        result = _as_node(
            value,
            id=id,
            label=label,
            position="then",
            source=source,
        )
        return TernaryExpression(
            cases=(*self.cases, (self.condition, result)),
            complete=self.complete,
        )


@dataclass(frozen=True)
class TernaryExpression:
    """A complete ternary expression."""

    cases: tuple[tuple[_Expression, _DecisionNode], ...]
    complete: Callable[[_DecisionCase], DecisionTreeTransform]

    def when(
        self,
        condition: pl.Expr,
        *,
        id: str | None = None,
        label: str | None = None,
    ) -> PendingThen:
        source = _capture_callsite("when").span
        return PendingThen(
            cases=self.cases,
            condition=_expr(condition, id=id, label=label, source=source),
            complete=self.complete,
        )

    def otherwise(
        self,
        value: _DecisionValue,
        *,
        id: str | None = None,
        label: str | None = None,
    ) -> DecisionTreeTransform:
        source = _capture_callsite("otherwise").span
        root: _DecisionNode = _as_node(
            value,
            id=id,
            label=label,
            position="otherwise",
            source=source,
        )
        for condition, result in reversed(self.cases):
            root = _DecisionCase(
                condition=condition,
                then=result,
                otherwise=root,
            )
        return self.complete(cast(_DecisionCase, root))


@dataclass(frozen=True)
class DecisionTreeBuilder:
    complete: Callable[[_DecisionCase], DecisionTreeTransform]

    def when(
        self,
        condition: pl.Expr,
        *,
        id: str | None = None,
        label: str | None = None,
    ) -> PendingThen:
        source = _capture_callsite("when").span
        return PendingThen(
            cases=(),
            condition=_expr(condition, id=id, label=label, source=source),
            complete=self.complete,
        )


def decision_tree(
    name: str,
) -> DecisionTreeBuilder:
    """Start declaring a named decision-tree transform."""

    declaration = _capture_callsite("decision_tree")

    # This runs upon completion of the tree definition.
    def complete(root: _DecisionCase) -> DecisionTreeTransform:
        return DecisionTreeTransform(
            module=declaration.module,
            name=name,
            source=declaration.span,
            root=root,
        )

    return DecisionTreeBuilder(complete=complete)


def _capture_callsite(call_name: str) -> _CapturedCall:
    """Capture one user-facing builder invocation from its executing frame."""

    frame = inspect.currentframe()
    caller = None
    try:
        caller = (
            frame.f_back.f_back
            if frame is not None and frame.f_back is not None
            else None
        )
        if caller is None:
            raise DecisionTreeSourceError(
                f"Cannot capture source for {call_name}(): caller frame is unavailable"
            )

        module = caller.f_globals.get("__name__")
        if not isinstance(module, str):
            raise DecisionTreeSourceError(
                f"Cannot capture source for {call_name}(): caller module is unavailable"
            )

        positions = inspect.getframeinfo(caller, context=0).positions
        if (
            positions is None
            or positions.lineno is None
            or positions.end_lineno is None
            or positions.col_offset is None
            or positions.end_col_offset is None
        ):
            raise DecisionTreeSourceError(
                f"Cannot capture source for {call_name}(): exact call position is "
                "unavailable"
            )

        source_file = inspect.getsourcefile(caller)
        if source_file is None:
            raise DecisionTreeSourceError(
                f"Cannot capture source for {call_name}(): source file is unavailable"
            )

        try:
            with tokenize.open(source_file) as source_stream:
                source = source_stream.read()
            syntax_tree = ast.parse(source, filename=source_file)
        except (OSError, SyntaxError, UnicodeError) as error:
            raise DecisionTreeSourceError(
                f"Cannot capture source for {call_name}() at {source_file}: "
                f"source file cannot be read or parsed: {error}"
            ) from error

        matches = _matching_calls(
            syntax_tree,
            call_name=call_name,
            line=positions.lineno,
            column=positions.col_offset,
            end_line=positions.end_lineno,
            end_column=positions.end_col_offset,
        )
        if len(matches) != 1:
            raise DecisionTreeSourceError(
                f"Cannot capture source for {call_name}() at "
                f"{source_file}:{positions.lineno}:{positions.col_offset + 1}: "
                f"expected exactly one matching call, matched {len(matches)}"
            )

        call = matches[0]
        if call.end_lineno is None or call.end_col_offset is None:
            raise DecisionTreeSourceError(
                f"Cannot capture source for {call_name}(): call end is unavailable"
            )
        row, column = _call_start(call, call_name=call_name)
        return _CapturedCall(
            module=module,
            span=_source_span(
                source_file=source_file,
                source=source,
                row=row,
                column=column,
                end_row=call.end_lineno,
                end_column=call.end_col_offset,
            ),
        )
    finally:
        del caller
        del frame


def _matching_calls(
    syntax_tree: ast.Module,
    *,
    call_name: str,
    line: int,
    column: int,
    end_line: int,
    end_column: int,
) -> tuple[ast.Call, ...]:
    position = (line, column)
    matches: list[ast.Call] = []

    for node in ast.walk(syntax_tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name):
            if call_name != "decision_tree":
                continue
        elif not (isinstance(node.func, ast.Attribute) and node.func.attr == call_name):
            continue
        if node.end_lineno != end_line or node.end_col_offset != end_column:
            continue
        if not (node.lineno, node.col_offset) <= position < (end_line, end_column):
            continue
        matches.append(node)

    return tuple(matches)


def _call_start(call: ast.Call, *, call_name: str) -> tuple[int, int]:
    function = call.func
    if isinstance(function, ast.Name) and call_name == "decision_tree":
        return function.lineno, function.col_offset
    if (
        isinstance(function, ast.Attribute)
        and function.attr == call_name
        and function.end_lineno is not None
        and function.end_col_offset is not None
    ):
        return (
            function.end_lineno,
            function.end_col_offset - len(call_name.encode("utf-8")),
        )
    raise DecisionTreeSourceError(
        f"Cannot capture source for {call_name}(): matched syntax is not that call"
    )


def _source_span(
    *,
    source_file: str,
    source: str,
    row: int,
    column: int,
    end_row: int,
    end_column: int,
) -> SourceSpan:
    lines = source.splitlines(keepends=True)
    start_offset = _character_offset(lines[row - 1], column)
    end_offset = _character_offset(lines[end_row - 1], end_column)

    if row == end_row:
        text = lines[row - 1][start_offset:end_offset]
    else:
        text = "".join(
            (
                lines[row - 1][start_offset:],
                *lines[row : end_row - 1],
                lines[end_row - 1][:end_offset],
            )
        )

    return SourceSpan(
        file=str(Path(source_file).resolve()),
        row=row,
        column=start_offset + 1,
        end_row=end_row,
        end_column=end_offset + 1,
        text=text,
    )


def _character_offset(line: str, byte_offset: int) -> int:
    return len(line.encode("utf-8")[:byte_offset].decode("utf-8"))


def _expr(
    expr: pl.Expr,
    *,
    id: str | None,
    label: str | None,
    source: SourceSpan,
) -> _Expression:
    if not isinstance(expr, pl.Expr):
        raise TypeError("A decision-tree value must be a Polars expression")
    if id == "":
        raise ValueError("A decision-tree expression id cannot be empty")
    if label == "":
        raise ValueError("A decision-tree expression label cannot be empty")
    return _Expression(expr=expr, source=source, id=id, label=label)


def _as_node(
    value: _DecisionValue,
    *,
    id: str | None,
    label: str | None,
    position: str,
    source: SourceSpan,
) -> _DecisionNode:
    if isinstance(value, pl.Expr):
        return _DecisionOutcome(_expr(value, id=id, label=label, source=source))

    if isinstance(value, DecisionTreeTransform):
        if id is not None or label is not None:
            raise ValueError(
                f"A decision tree passed to {position} already owns its metadata"
            )
        return _DecisionTreeReference(tree=value, source=source)

    raise TypeError(
        f"A {position} value must be a Polars expression or decision-tree transform"
    )


def _to_expression(node: _DecisionNode) -> pl.Expr:
    if isinstance(node, _DecisionOutcome):
        return node.value.expr
    if isinstance(node, _DecisionTreeReference):
        return node.tree.to_expression()

    expression = pl.when(node.condition.expr).then(_to_expression(node.then))
    otherwise = node.otherwise

    while isinstance(otherwise, _DecisionCase):
        expression = expression.when(otherwise.condition.expr).then(
            _to_expression(otherwise.then)
        )
        otherwise = otherwise.otherwise

    return expression.otherwise(_to_expression(otherwise))


def _build_definition(
    *,
    definition_id: str,
    module: str,
    name: str,
    source: SourceSpan,
    root: _DecisionCase,
) -> DecisionTreeDefinition:
    next_id = 0

    def convert(node: _DecisionNode) -> DecisionNode:
        nonlocal next_id
        next_id += 1
        node_id = f"node-{next_id}"

        if isinstance(node, _DecisionOutcome):
            return DecisionOutcome(
                node_id=node_id,
                source=node.value.source,
                id=node.value.id,
                label=node.value.label,
            )
        if isinstance(node, _DecisionTreeReference):
            return DecisionTreeReference(
                node_id=node_id,
                definition_id=node.tree.definition.id,
                source=node.source,
            )
        return DecisionCase(
            node_id=node_id,
            source=node.condition.source,
            then=convert(node.then),
            otherwise=convert(node.otherwise),
            id=node.condition.id,
            label=node.condition.label,
        )

    return DecisionTreeDefinition(
        id=definition_id,
        name=name,
        module=module,
        source=source,
        root=cast(DecisionCase, convert(root)),
    )


# TODO: Maybe move somewhere else?


def _render_expression(expression: _Expression) -> _ClientExpression:
    rendered: _ClientExpression = {"opaque": True}
    if expression.id is not None:
        rendered["id"] = expression.id
    if expression.label is not None:
        rendered["label"] = expression.label
    return rendered


def _render_node(node: _DecisionNode, *, path: str) -> _ClientDecisionNode:
    if isinstance(node, _DecisionOutcome):
        return {
            "kind": "outcome",
            "path": path,
            "value": _render_expression(node.value),
        }
    if isinstance(node, _DecisionTreeReference):
        return {
            "kind": "decision_tree",
            "path": path,
            "operation_id": node.tree.id,
            "name": node.tree.name,
            "root": _render_node(node.tree._root, path=f"{path}.root"),
        }

    return {
        "kind": "case",
        "path": path,
        "condition": _render_expression(node.condition),
        "then": _render_node(node.then, path=f"{path}.then"),
        "otherwise": _render_node(
            node.otherwise,
            path=f"{path}.otherwise",
        ),
    }
