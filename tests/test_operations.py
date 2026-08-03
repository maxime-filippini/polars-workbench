import inspect

from polars_workbench import Sink
from polars_workbench import Source
from polars_workbench import Transform
from polars_workbench import sink
from polars_workbench import source
from polars_workbench import transform


class Increment:
    def __call__(self, value: int) -> int:
        return value + 1


def test_operation_identity_is_explicit_and_accepts_a_non_function_executor() -> None:
    executor = Increment()
    operation = Transform(
        module="declared.module",
        name="increment",
        executor=executor,
    )

    assert operation.id == "declared.module:increment"
    assert operation.name == "increment"
    assert operation.signature == inspect.signature(executor)
    assert operation.execute(1) == 2


def test_operation_decorators_extract_function_identity() -> None:
    def implementation(value: int) -> int:
        return value + 1

    expected_id = f"{__name__}:{implementation.__qualname__}"
    decorated_operations = (
        (source(implementation), Source),
        (transform(implementation), Transform),
        (sink(implementation), Sink),
    )

    for operation, operation_type in decorated_operations:
        assert isinstance(operation, operation_type)
        assert operation.id == expected_id
        assert operation.name == implementation.__name__
        assert operation.signature == inspect.signature(implementation)
        assert operation.execute(1) == 2
