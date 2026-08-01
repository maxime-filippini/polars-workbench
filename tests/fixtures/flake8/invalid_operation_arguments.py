"""A missing required operation argument expected to produce PWB501."""

from polars_workbench import BaseContext, sink, source, workflow


@source
def read(path): ...


@sink
def write(value): ...


class Context(BaseContext):
    path: str


@workflow
def report(ctx: Context):
    value = read()
    write(value)
