from __future__ import annotations

from dataclasses import asdict

from app.providers.base import ProviderCapabilities


PROVIDER_CATALOG = {
    "external_manual": {
        "label": "External / Human Import",
        "capabilities": ProviderCapabilities(structured_output=False, local_runtime=True),
        "status": "available",
    },
    "openai": {
        "label": "OpenAI",
        "capabilities": ProviderCapabilities(structured_output=True, knowledge_retrieval=True),
        "status": "connected_by_existing_pipeline",
    },
    "gemini": {
        "label": "Google Gemini",
        "capabilities": ProviderCapabilities(structured_output=True, knowledge_retrieval=True),
        "status": "connected_by_existing_pipeline",
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "capabilities": ProviderCapabilities(structured_output=True),
        "status": "adapter_ready_for_runtime_extension",
    },
    "ollama": {
        "label": "Ollama / Local LLM",
        "capabilities": ProviderCapabilities(structured_output=True, local_runtime=True),
        "status": "adapter_ready_for_runtime_extension",
    },
}


def provider_catalog() -> list[dict]:
    return [
        {
            "id": provider_id,
            "label": value["label"],
            "capabilities": asdict(value["capabilities"]),
            "status": value["status"],
        }
        for provider_id, value in PROVIDER_CATALOG.items()
    ]
