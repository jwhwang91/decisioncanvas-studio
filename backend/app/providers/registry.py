from __future__ import annotations

from dataclasses import asdict

from app.providers.base import ProviderCapabilities


# Curated, selectable model ids per provider. These populate the Agent Block's model
# dropdown; the UI also offers a "Custom…" option so any model id can still be entered
# (lists go stale, and Ollama models are user-defined locally). The first entry per
# provider should track the corresponding default in app.config.Settings.
PROVIDER_CATALOG = {
    "external_manual": {
        "label": "External / Human Import",
        "capabilities": ProviderCapabilities(structured_output=False, local_runtime=True),
        "status": "available",
        "models": [],
    },
    "openai": {
        "label": "OpenAI",
        "capabilities": ProviderCapabilities(structured_output=True, knowledge_retrieval=True),
        "status": "connected_by_existing_pipeline",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini", "o3", "o4-mini"],
    },
    "gemini": {
        "label": "Google Gemini",
        "capabilities": ProviderCapabilities(structured_output=True, knowledge_retrieval=True),
        "status": "connected_by_existing_pipeline",
        "models": ["gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash", "gemini-2.5-pro", "gemini-2.5-flash"],
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "capabilities": ProviderCapabilities(structured_output=True),
        "status": "adapter_ready_for_runtime_extension",
        "models": ["claude-sonnet-4-6", "claude-opus-4-1", "claude-haiku-4-5", "claude-3-5-sonnet-latest"],
    },
    "ollama": {
        "label": "Ollama / Local LLM",
        "capabilities": ProviderCapabilities(structured_output=True, local_runtime=True),
        "status": "adapter_ready_for_runtime_extension",
        "models": [],  # user-defined locally; entered via the Custom… option
    },
}


def provider_catalog() -> list[dict]:
    return [
        {
            "id": provider_id,
            "label": value["label"],
            "capabilities": asdict(value["capabilities"]),
            "status": value["status"],
            "models": list(value.get("models", [])),
        }
        for provider_id, value in PROVIDER_CATALOG.items()
    ]
