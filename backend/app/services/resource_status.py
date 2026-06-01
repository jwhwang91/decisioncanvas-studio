from __future__ import annotations

from app.config import get_settings
from app.packages.registry import list_packages
from app.schemas import ResourceStatus


def get_resource_status() -> ResourceStatus:
    settings = get_settings()
    packages = list_packages()
    return ResourceStatus(
        agent_mode=settings.agent_mode,
        demo_mode=settings.demo_mode,
        openai_configured=bool(settings.openai_api_key),
        gemini_configured=bool(settings.gemini_api_key),
        anthropic_configured=bool(settings.anthropic_api_key),
        ollama_configured=bool(settings.ollama_base_url),
        packages_loaded=len(packages),
    )
