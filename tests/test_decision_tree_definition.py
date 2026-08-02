from dataclasses import fields
from dataclasses import is_dataclass
from typing import Any

import polars as pl

from polars_workbench.decision_tree import DecisionCase
from polars_workbench.decision_tree import DecisionOutcome
from polars_workbench.decision_tree import DecisionTreeDefinition
from polars_workbench.decision_tree import DecisionTreeReference
from polars_workbench.definitions import SourceSpan


def test_public_decision_tree_values_are_non_executable() -> None:
    source = SourceSpan(row=1, column=1)
    outcome = DecisionOutcome(
        node_id="outcome-1",
        source=source,
        id="approved",
        label="Approved",
    )
    reference = DecisionTreeReference(
        node_id="reference-1",
        definition_id="tests.fixtures:priority",
        source=source,
    )
    root = DecisionCase(
        node_id="case-1",
        source=source,
        then=reference,
        otherwise=outcome,
        id="is_approved",
        label="Is approved",
    )
    definition = DecisionTreeDefinition(
        id="tests.fixtures:classification",
        name="classification",
        module="tests.fixtures",
        source=source,
        root=root,
    )

    assert definition.root.then == reference
    assert reference.definition_id == "tests.fixtures:priority"
    assert outcome.id == "approved"
    assert not any(isinstance(value, pl.Expr) for value in _values(definition))


def _values(value: Any) -> tuple[Any, ...]:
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
