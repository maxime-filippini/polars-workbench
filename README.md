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
    .when(pl.col("score") >= 80)
    .then(pl.lit("priority"))
    .otherwise(pl.lit("standard"))
)

classify_customer = (
    decision_tree("classify_customer")
    .when(pl.col("age") < 18)
    .then(pl.lit("minor"))
    .when(pl.col("country") == "FR")
    .then(priority_customer)
    .otherwise(pl.lit("international"))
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

`classify_customer.to_client()` returns the nested cases, outcomes, and stable
tree paths as JSON-compatible data, with the Polars expressions omitted.

### Mermaid frontend

The Mermaid frontend turns a completed decision tree into diagram source:

```python
from polars_workbench.frontends import to_mermaid

diagram = to_mermaid(classify_customer)
```

Conditions are rendered as diamonds, outcomes as terminal nodes, and nested
decision trees as named sub-tree nodes. Labels are escaped for Mermaid; when an
expression has no label, its ID or a generic `Condition`/`Outcome` label is
used.
