"""Imported symbols expected to be accepted when their definitions are unavailable."""

from my_project.context import Context
from my_project.operations import load, publish
from polars_workbench import workflow


@workflow
def report(ctx: Context):
    value = load(ctx.input_path)
    publish(value, ctx.output_path)
