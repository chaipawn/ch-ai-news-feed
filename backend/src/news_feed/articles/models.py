from dataclasses import dataclass


@dataclass(frozen=True)
class SourceRef:
    id: int
    name: str
