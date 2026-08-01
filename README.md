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
