from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

@dataclass
class AdapterResult:
    source_name: str
    records: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

class SourceAdapter(ABC):
    source_name = "UNDEFINED"

    @abstractmethod
    def collect(self, **kwargs) -> AdapterResult:
        """Coleta dados de uma fonte sem assumir persistência."""
        raise NotImplementedError
