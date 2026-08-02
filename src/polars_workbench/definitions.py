from dataclasses import dataclass


@dataclass(frozen=True)
class SourceSpan:
    """Exact source text with one-based, character-oriented coordinates."""

    file: str
    row: int
    column: int
    end_row: int
    end_column: int
    text: str
