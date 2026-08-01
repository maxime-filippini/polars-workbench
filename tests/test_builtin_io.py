from pathlib import Path

import polars as pl
from polars.testing import assert_frame_equal

from polars_workbench import OperationKind
from polars_workbench.sinks import write_csv
from polars_workbench.sinks import write_excel
from polars_workbench.sinks import write_parquet
from polars_workbench.sources import read_csv
from polars_workbench.sources import read_excel
from polars_workbench.sources import read_parquet
from tests.fixtures.workflow.builtin_io import convert_csv_to_parquet


def sample_dataframe() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "name": ["Ada", "Grace"],
            "score": [10, 20],
        }
    )


def test_builtin_io_operations_have_the_expected_kinds() -> None:
    assert read_csv.kind is OperationKind.SOURCE
    assert read_excel.kind is OperationKind.SOURCE
    assert read_parquet.kind is OperationKind.SOURCE
    assert write_csv.kind is OperationKind.SINK
    assert write_excel.kind is OperationKind.SINK
    assert write_parquet.kind is OperationKind.SINK


def test_csv_operations_round_trip_a_dataframe(tmp_path: Path) -> None:
    expected = sample_dataframe()
    path = tmp_path / "data.csv"

    write_csv.execute(expected, path)

    assert_frame_equal(read_csv.execute(path), expected)


def test_parquet_operations_round_trip_a_dataframe(tmp_path: Path) -> None:
    expected = sample_dataframe()
    path = tmp_path / "data.parquet"

    write_parquet.execute(expected, path)

    assert_frame_equal(read_parquet.execute(path), expected)


def test_excel_operations_round_trip_a_dataframe(tmp_path: Path) -> None:
    expected = sample_dataframe()
    path = tmp_path / "data.xlsx"

    write_excel.execute(expected, path, worksheet="People")

    assert_frame_equal(read_excel.execute(path, sheet_name="People"), expected)


def test_builtin_operations_compile_as_workflow_nodes() -> None:
    compiled = convert_csv_to_parquet.compile(
        {
            "input_path": "input.csv",
            "output_path": "output.parquet",
        }
    )

    assert [node.operation_id for node in compiled.nodes] == [
        read_csv.id,
        write_parquet.id,
    ]
    assert compiled.nodes[0].kwargs == {"separator": ";"}
    assert compiled.nodes[1].kwargs == {"compression": "snappy"}
