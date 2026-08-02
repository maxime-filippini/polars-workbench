import inspect
from collections.abc import Callable
from dataclasses import dataclass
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


@dataclass(frozen=True)
class _Expression:
    expr: pl.Expr
    id: str | None = None
    label: str | None = None


@dataclass(frozen=True)
class _DecisionOutcome:
    value: _Expression


@dataclass(frozen=True)
class _DecisionCase:
    condition: _Expression
    then: "_DecisionNode"
    otherwise: "_DecisionNode"


type _ClientExpression = dict[str, str | bool]
type _ClientDecisionNode = dict[str, Any]
type _DecisionNode = _DecisionCase | _DecisionOutcome | DecisionTreeTransform
type _DecisionValue = pl.Expr | DecisionTreeTransform


class DecisionTreeTransform(Transform):
    """A complete transform that can also be nested in another decision tree."""

    def __init__(
        self,
        *,
        module: str,
        name: str,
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
        result = _as_node(value, id=id, label=label, position="then")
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
        return PendingThen(
            cases=self.cases,
            condition=_expr(condition, id=id, label=label),
            complete=self.complete,
        )

    def otherwise(
        self,
        value: _DecisionValue,
        *,
        id: str | None = None,
        label: str | None = None,
    ) -> DecisionTreeTransform:
        root: _DecisionNode = _as_node(
            value,
            id=id,
            label=label,
            position="otherwise",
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
        return PendingThen(
            cases=(),
            condition=_expr(condition, id=id, label=label),
            complete=self.complete,
        )


def decision_tree(
    name: str,
) -> DecisionTreeBuilder:
    """Start declaring a named decision-tree transform."""

    # This runs upon completion of the tree definition.
    def complete(root: _DecisionCase) -> DecisionTreeTransform:
        return DecisionTreeTransform(
            module=_define_module(),
            name=name,
            root=root,
        )

    return DecisionTreeBuilder(complete=complete)


def _define_module():
    frame = inspect.currentframe()
    try:
        caller = frame.f_back if frame is not None else None
        module = (
            cast(str, caller.f_globals.get("__name__", "__main__"))
            if caller is not None
            else "__main__"
        )
    finally:
        del frame

    return module


def _expr(
    expr: pl.Expr,
    *,
    id: str | None,
    label: str | None,
) -> _Expression:
    if not isinstance(expr, pl.Expr):
        raise TypeError("A decision-tree value must be a Polars expression")
    if id == "":
        raise ValueError("A decision-tree expression id cannot be empty")
    if label == "":
        raise ValueError("A decision-tree expression label cannot be empty")
    return _Expression(expr=expr, id=id, label=label)


def _as_node(
    value: _DecisionValue,
    *,
    id: str | None,
    label: str | None,
    position: str,
) -> _DecisionNode:
    if isinstance(value, pl.Expr):
        return _DecisionOutcome(_expr(value, id=id, label=label))

    if isinstance(value, DecisionTreeTransform):
        if id is not None or label is not None:
            raise ValueError(
                f"A decision tree passed to {position} already owns its metadata"
            )
        return value

    raise TypeError(
        f"A {position} value must be a Polars expression or decision-tree transform"
    )


def _to_expression(node: _DecisionNode) -> pl.Expr:
    if isinstance(node, _DecisionOutcome):
        return node.value.expr
    if isinstance(node, DecisionTreeTransform):
        return node.to_expression()

    expression = pl.when(node.condition.expr).then(_to_expression(node.then))
    otherwise = node.otherwise

    while isinstance(otherwise, _DecisionCase):
        expression = expression.when(otherwise.condition.expr).then(
            _to_expression(otherwise.then)
        )
        otherwise = otherwise.otherwise

    return expression.otherwise(_to_expression(otherwise))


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
    if isinstance(node, DecisionTreeTransform):
        return {
            "kind": "decision_tree",
            "path": path,
            "operation_id": node.id,
            "name": node.name,
            "root": _render_node(node._root, path=f"{path}.root"),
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
