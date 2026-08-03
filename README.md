## Built-in Polars file operations

Polars Workbench includes ready-made sources and sinks for CSV, Parquet, and
Excel files:

```python
from pathlib import Path

from polars_workbench import BaseContext, workflow
from polars_workbench.sinks import write_parquet
from polars_workbench.sources import read_csv


class ConversionContext(BaseContext):
    input_path: Path
    output_path: Path


@workflow
def convert(ctx: ConversionContext) -> None:
    dataframe = read_csv(ctx.input_path, separator=";")
    write_parquet(dataframe, ctx.output_path, compression="zstd")
```

Each built-in delegates execution to Polars while retaining a restricted,
typed signature that can be validated when the workflow is defined.

## Decision-tree transforms

A decision tree is an immutable transform authored with the same
`when().then().otherwise()` vocabulary as Polars. Conditions and outcomes are
ordinary Polars expressions; the decision tree wraps them internally so a
client can display the complete structure without receiving executable code.

```python
import polars as pl

from polars_workbench import decision_tree

priority_customer = (
    decision_tree("priority_customer")
    .when(pl.col("score") >= 80, id="high_score", label="High score")
    .then(pl.lit("priority"), id="priority", label="Priority")
    .otherwise(pl.lit("standard"), id="standard", label="Standard")
)

classify_customer = (
    decision_tree("classify_customer")
    .when(pl.col("age") < 18, id="is_minor", label="Is minor")
    .then(pl.lit("minor"), id="minor", label="Minor")
    .when(pl.col("country") == "FR", id="is_french", label="Is French")
    .then(priority_customer)
    .otherwise(
        pl.lit("international"),
        id="international",
        label="International",
    )
)
```

The tree has no destination column of its own. Supply one each time the tree is
used as a transform in a workflow:

```python
classified_df = classify_customer(df, output_column="segment")
```

At execution time it adds the requested column using Polars'
`when().then().when().then().otherwise()` expression.

Raw expressions need no wrapper. Optional IDs and labels can be supplied on
`when`, `then`, and `otherwise` when the client needs display metadata. Every
completed chain is an independently usable transform, and that transform can
be passed directly to another tree's `then` or `otherwise` to nest it. When
nested, its conditional expression supplies the outer outcome. The same tree
can be applied elsewhere using a different output column.

Decision trees must be declared in readable Python source. If the declaration
source is unavailable or a builder call cannot be identified exactly once,
construction raises `DecisionTreeSourceError` rather than exposing an incomplete
definition or a placeholder source span.

Consumers inspect the complete, non-executable tree through its immutable
definition:

```python
from polars_workbench import DecisionCase
from polars_workbench import DecisionOutcome
from polars_workbench import DecisionTreeReference

definition = classify_customer.definition
minor_case = definition.root
assert isinstance(minor_case, DecisionCase)
assert minor_case.id == "is_minor"
assert minor_case.label == "Is minor"
assert isinstance(minor_case.then, DecisionOutcome)

french_case = minor_case.otherwise
assert isinstance(french_case, DecisionCase)
assert isinstance(french_case.then, DecisionTreeReference)
assert french_case.then.definition_id == priority_customer.definition.id

source = french_case.source
assert source.file.endswith(".py")
assert source.text.startswith("when(")
```

`DecisionCase` and `DecisionOutcome` expose optional author IDs and labels,
while `DecisionTreeReference` links to a nested definition by ID without
duplicating it. Every node has an opaque structural ID and an exact `SourceSpan`
with its file, coordinates, and source text. These values are frozen and contain
no executable Polars expressions.
