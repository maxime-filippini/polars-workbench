"""A supported workflow expected to produce no PWB diagnostics."""

from polars_workbench import BaseContext, sink, source, workflow


@source
def read(path): ...


@sink
def write(value, path): ...


class Context(BaseContext):
    input_path: str
    output_path: str
    enabled: bool


@workflow
def report(ctx: Context):
    value = read(ctx.input_path)
    if ctx.enabled:
        output = value
    else:
        output = read("fallback")
    write(output, ctx.output_path)
