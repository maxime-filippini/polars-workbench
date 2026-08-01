"""A callable object expected to be rejected as a workflow definition."""

from tests.fixtures.workflow.shared import ReportContext


class CallableWorkflow:
    def __call__(self, ctx: ReportContext) -> None:
        del ctx
