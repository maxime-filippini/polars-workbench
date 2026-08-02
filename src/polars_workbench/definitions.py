from dataclasses import dataclass


@dataclass(frozen=True)
class SourceSpan:
    file: str
    row: int
    column: int
    end_row: int
    end_column: int
    text: str
