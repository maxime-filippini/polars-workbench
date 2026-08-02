# Polars Workbench

Polars Workbench is a declarative language for authoring inspectable Polars
data workflows and the transforms within them.

## Language

**Decision tree**:
A complete, named transform that selects a row-level outcome through ordered
conditions and a required fallback. It does not own a destination column and
can be reused or nested as an outcome of another decision tree.
_Avoid_: Branch, when chain

**Decision-tree application**:
One use of a decision tree against a dataframe, assigning its selected outcomes
to a destination column.
_Avoid_: Decision tree instance

**Decision path**:
One route through nested decision-tree conditions that ends at an outcome.
_Avoid_: Workflow path
