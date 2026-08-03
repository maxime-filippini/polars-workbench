import inspect
from collections.abc import Callable
from enum import StrEnum
from typing import Any
from typing import TypeIs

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

    def __init__(
        self,
        *,
        module: str,
        name: str,
        executor: OperationCallable,
        qualified_name: str | None = None,
    ) -> None:
        self._module = module
        self._name = name
        self._qualified_name = qualified_name or name
        self._executor = executor

    @property
    def id(self) -> str:
        return f"{self._module}:{self._qualified_name}"

    @property
    def name(self) -> str:
        return self._name

    @property
    def signature(self) -> inspect.Signature:
        return inspect.signature(self._executor)

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        return self._executor(*args, **kwargs)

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


def source(func: NamedCallable) -> Source:
    return Source(
        module=func.__module__,
        name=func.__name__,
        qualified_name=func.__qualname__,
        executor=func,
    )


def transform(func: NamedCallable) -> Transform:
    return Transform(
        module=func.__module__,
        name=func.__name__,
        qualified_name=func.__qualname__,
        executor=func,
    )


def sink(func: NamedCallable) -> Sink:
    return Sink(
        module=func.__module__,
        name=func.__name__,
        qualified_name=func.__qualname__,
        executor=func,
    )


# Utility function


def is_operation(value: Any) -> TypeIs[Operation]:
    return isinstance(value, (Source, Transform, Sink))
