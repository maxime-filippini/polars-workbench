"""A sink without a graph input expected to produce PWB404."""

from polars_workbench import BaseContext, sink, workflow


@sink
def write(value, path): ...


class Context(BaseContext):
    output_path: str


@workflow
def report(ctx: Context):
    write("not a workflow value", ctx.output_path)
