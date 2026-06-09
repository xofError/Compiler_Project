from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnostic:
    phase: str
    code: str
    line: int
    column: int
    message: str

    def __str__(self) -> str:
        return f"{self.phase} {self.code} at {self.line}:{self.column}: {self.message}"
