"""An unregistered ``print`` call expected to produce PWB202."""

from polars_workbench import BaseContext, sink, source, workflow


@source
def read(path): ...


@sink
def write(value): ...


class Context(BaseContext):
    path: str


@workflow
def report(ctx: Context):
    value = read(ctx.path)
    print("side effect")
    write(value)
