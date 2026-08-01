import inspect
from collections.abc import Callable
from enum import StrEnum
from typing import Any
from typing import TypeIs
from typing import cast

from polars_workbench.typing_ import NamedCallable


class OperationKind(StrEnum):
    SOURCE = "source"
    TRANSFORM = "transform"
    SINK = "sink"


type OperationCallable = Callable[..., Any]


class WorkflowAuthoringError(RuntimeError):
    pass


class PhantomDataframe:
    """A typing-only marker for values produced by workflow operations."""


class PhantomSink:
    """A typing-only marker for sink invocations in workflow definitions."""


class Operation:
    kind: OperationKind

    def __init__(self, func: NamedCallable) -> None:
        self._func = func

    @property
    def id(self) -> str:
        return f"{self._func.__module__}:{self._func.__qualname__}"

    @property
    def name(self) -> str:
        return self._func.__name__

    @property
    def signature(self) -> inspect.Signature:
        return inspect.signature(self._func)

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        return self._func(*args, **kwargs)

    def _cannot_execute_definition(self) -> WorkflowAuthoringError:
        return WorkflowAuthoringError(
            "Workflow operation calls are declarative and may only appear inside "
            "a @workflow function compiled with Workflow.compile(...)"
        )


class Source(Operation):
    kind = OperationKind.SOURCE

    def __call__(self, *args: Any, **kwargs: Any) -> PhantomDataframe:
        raise self._cannot_execute_definition()


class Transform(Operation):
    kind = OperationKind.TRANSFORM

    def __call__(self, *args: Any, **kwargs: Any) -> PhantomDataframe:
        raise self._cannot_execute_definition()


class Sink(Operation):
    kind = OperationKind.SINK

    def __call__(self, *args: Any, **kwargs: Any) -> PhantomSink:
        raise self._cannot_execute_definition()


# Decorators


def source(func: OperationCallable) -> Source:
    return Source(cast(NamedCallable, func))


def transform(func: OperationCallable) -> Transform:
    return Transform(cast(NamedCallable, func))


def sink(func: OperationCallable) -> Sink:
    return Sink(cast(NamedCallable, func))


# Utility function


def is_operation(value: Any) -> TypeIs[Operation]:
    return isinstance(value, (Source, Transform, Sink))
