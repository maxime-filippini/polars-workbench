from dataclasses import dataclass


@dataclass(frozen=True)
class SourceSpan:
    row: int
    column: int
