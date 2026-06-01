from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProviderCapabilities:
    structured_output: bool
    local_runtime: bool = False
    knowledge_retrieval: bool = False


class StructuredAgentProvider(ABC):
    """Provider contract used by a future graph runtime Agent Block executor.

    The current trading template is executed through the existing tested pipeline.
    Agent Block configuration already stores provider/model/role so the executor can
    route to OpenAI, Gemini, Claude or a local server without changing workflows.
    """

    name: str
    capabilities: ProviderCapabilities

    @abstractmethod
    async def generate_structured(
        self,
        *,
        model: str,
        system_instruction: str,
        payload: dict[str, Any],
        response_schema: dict[str, Any],
    ) -> dict[str, Any]:
        raise NotImplementedError
