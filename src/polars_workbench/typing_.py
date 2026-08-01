from collections.abc import Callable
from typing import Any
from typing import Protocol


class NamedCallable(Protocol):
    __module__: str
    __qualname__: str
    __name__: str

    def __call__(self, *args: Any, **kwargs: Any) -> Any: ...


type OperationCallable = Callable[..., Any]
