"""An unsupported ``for`` statement expected to produce PWB105."""

from my_project.context import Context
from my_project.operations import load, publish
from polars_workbench import workflow


@workflow
def report(ctx: Context):
    for path in ctx.paths:
        value = load(path)
        publish(value)
