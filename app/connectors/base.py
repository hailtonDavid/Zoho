from dataclasses import dataclass, field
from typing import Any

@dataclass
class ConnectorResult:
    source_code: str
    technologies: list[dict[str, Any]] = field(default_factory=list)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    provider_evidence: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] | list[Any] | None = None

class ConnectorError(RuntimeError):
    pass
