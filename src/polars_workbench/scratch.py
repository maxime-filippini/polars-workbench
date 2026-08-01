# A workflow takes a single argument: a context.
# It is responsible for loading and sinking.


import inspect
import pathlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol, cast, get_type_hints

import polars as pl
from pydantic import BaseModel, ConfigDict


class BaseContext(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class Node[**P, T]:
    operation: str
    inputs: tuple["Node[..., Any]", ...]
    func: Callable[P, T]
    args: tuple[Any, ...]
    kwargs: dict[str, Any]


@dataclass(frozen=True)
class PhantomDataframe:
    node: Node[..., pl.DataFrame]

    def concat(self, other: "PhantomDataframe") -> "PhantomDataframe":
        def inner(left: pl.DataFrame, right: pl.DataFrame) -> pl.DataFrame:
            return pl.concat([left, right])

        node = Node(
            operation="concat",
            inputs=(self.node, other.node),
            func=inner,
            args=(),
            kwargs={},
        )
        return PhantomDataframe(node=node)


@dataclass(frozen=True)
class PhantomSink:
    node: Node[..., None]


class SourceFunc[**P](Protocol):
    __name__: str

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> pl.DataFrame: ...


class SinkFunc[**P](Protocol):
    __name__: str

    def __call__(self, df: pl.DataFrame, *args: P.args, **kwargs: P.kwargs) -> None: ...


class TransformFunc[**P](Protocol):
    __name__: str

    def __call__(
        self, df: pl.DataFrame, *args: P.args, **kwargs: P.kwargs
    ) -> pl.DataFrame: ...


class Source[**P]:
    def __init__(self, func: SourceFunc[P]) -> None:
        self._func = func

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> PhantomDataframe:
        node = Node(
            operation=self._func.__name__,
            inputs=(),
            func=self._func,
            args=args,
            kwargs=kwargs,
        )

        return PhantomDataframe(node=node)


class Sink[**P]:
    def __init__(self, func: SinkFunc[P]) -> None:
        self._func = func

    def __call__(
        self, df: PhantomDataframe, *args: P.args, **kwargs: P.kwargs
    ) -> PhantomSink:
        node = Node(
            operation=self._func.__name__,
            inputs=(df.node,),
            func=self._func,
            args=args,
            kwargs=kwargs,
        )
        return PhantomSink(node=node)


class Transform[**P]:
    def __init__(self, func: TransformFunc[P]) -> None:
        self._func = func

    def __call__(
        self, df: PhantomDataframe, *args: P.args, **kwargs: P.kwargs
    ) -> PhantomDataframe:
        node = Node(
            operation=self._func.__name__,
            inputs=(df.node,),
            func=self._func,
            args=args,
            kwargs=kwargs,
        )
        return PhantomDataframe(node=node)


type Operation[**P] = Source[P] | Transform[P] | Sink[P]


class Workflow[T: BaseContext]:
    def __init__(self, func: Callable[[T], None]) -> None:
        parameters = tuple(inspect.signature(func).parameters.values())
        if len(parameters) != 1:
            raise TypeError("A workflow must take exactly one context parameter")

        parameter = parameters[0]
        if parameter.kind not in {
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        }:
            raise TypeError("A workflow context must be a positional parameter")

        context_type = get_type_hints(func).get(parameter.name)
        if not isinstance(context_type, type) or not issubclass(
            context_type, BaseContext
        ):
            raise TypeError(
                "A workflow context must be annotated with a BaseContext subclass"
            )

        self._func = func
        self._context_type = cast(type[T], context_type)

    def validate_inputs(self, inputs: T | Mapping[str, Any], /) -> T:
        return self._context_type.model_validate(inputs)

    def __call__(self, inputs: T | Mapping[str, Any], /) -> None:
        context = self.validate_inputs(inputs)
        self._func(context)


def source[**P](func: SourceFunc[P]) -> Source[P]:
    return Source(func)


def sink[**P](func: SinkFunc[P]) -> Sink[P]:
    return Sink(func)


def transform[**P](func: TransformFunc[P]) -> Transform[P]:
    return Transform(func)


def workflow[T: BaseContext](func: Callable[[T], None]) -> Workflow[T]:
    return Workflow(func)


# ^-------- LIB
# v-------- USER CODE


# A loader is a node with no children
@source
def read_excel(path: pathlib.Path) -> pl.DataFrame:
    return pl.read_excel(path)


@sink
def write_excel(df: pl.DataFrame, path: pathlib.Path) -> None:
    df.write_excel(path)


@transform
def add_some_column(df: pl.DataFrame) -> pl.DataFrame:
    return df.with_columns(a=pl.col("b"))


class Context(BaseContext):
    path_a: pathlib.Path
    path_out: pathlib.Path
    n: int


@workflow
def user_function(ctx: Context):
    df = read_excel(ctx.path_a)
    df_2 = read_excel(pathlib.Path("./b.xlsx"))  # a hard-coded input

    # Multiple code paths based on context. This does NOT lead to a conditional
    # node in the DAG. The code paths are defined as soon as the context is known.
    # We may need to fuzz the context object if we want to render all possible
    # conditionals.
    if ctx.n > 5:
        df_out = df.concat(df_2)
    else:
        df_out = df_2

    write_excel(df_out, ctx.path_out)
