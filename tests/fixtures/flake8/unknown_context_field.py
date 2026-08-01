"""An unknown local context field expected to produce PWB303."""

from polars_workbench import BaseContext, sink, source, workflow


@source
def read(path): ...


@sink
def write(value): ...


class Context(BaseContext):
    path: str


@workflow
def report(ctx: Context):
    value = read(ctx.missing)
    write(value)
