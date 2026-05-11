"""LLM provider factory.

Resolution order:
  1. Workspace setting (llm_provider + api key)
  2. Groq free tier if GROQ_API_KEY set
  3. Ollama (always available, zero cost)
  4. Raise RuntimeError with clear message
"""

from __future__ import annotations

import structlog

from app.config import get_settings
from app.providers.llm.base import LLMProvider

log = structlog.get_logger(__name__)


def _get_workspace_provider(
    provider: str,
    model: str,
    workspace_keys: dict[str, str | None],
) -> LLMProvider | None:
    """Try to build requested provider; return None if key missing."""
    from app.providers.llm.anthropic import AnthropicProvider
    from app.providers.llm.groq import GroqProvider
    from app.providers.llm.openai import OpenAIProvider
    from app.providers.llm.ollama import OllamaProvider

    settings = get_settings()

    if provider == "anthropic":
        key = workspace_keys.get("anthropic") or settings.anthropic_api_key
        if key:
            return AnthropicProvider(api_key=key, model=model)
    elif provider == "openai":
        key = workspace_keys.get("openai") or settings.openai_api_key
        if key:
            return OpenAIProvider(api_key=key, model=model)
    elif provider == "groq":
        key = workspace_keys.get("groq") or settings.groq_api_key
        if key:
            return GroqProvider(api_key=key, model=model)
    elif provider == "ollama":
        return OllamaProvider(base_url=settings.ollama_base_url, model=model)
    return None


def get_llm_provider(
    *,
    provider: str | None = None,
    model: str | None = None,
    workspace_keys: dict[str, str | None] | None = None,
    small: bool = False,
) -> LLMProvider:
    """Return configured LLM provider for a workspace, with free-tier fallback.

    Args:
        provider: Workspace-configured provider name (e.g. 'anthropic').
        model: Workspace-configured model string.
        workspace_keys: Decrypted keys from workspace row.
        small: If True, resolve the small/cheap model (for titles, summaries).
    """
    from app.providers.llm.ollama import OllamaProvider

    settings = get_settings()
    ws_keys = workspace_keys or {}

    effective_provider = provider or settings.default_llm_provider

    # Pick model appropriate for the provider
    if model:
        effective_model = model
    elif effective_provider == "groq":
        effective_model = "llama-3.1-8b-instant" if small else "llama-3.3-70b-versatile"
    elif effective_provider in ("anthropic",):
        effective_model = "claude-3-haiku-20240307" if small else "claude-3-5-sonnet-20241022"
    elif effective_provider == "openai":
        effective_model = "gpt-4o-mini" if small else "gpt-4o"
    else:
        effective_model = settings.ollama_small_model if small else settings.ollama_llm_model

    # Try requested provider
    p = _get_workspace_provider(effective_provider, effective_model, ws_keys)
    if p is not None:
        log.debug("llm.provider.resolved", provider=effective_provider, model=effective_model)
        return p

    # Fallback: Groq free tier
    if settings.groq_api_key:
        groq_model = "llama-3.1-8b-instant" if small else "llama-3.3-70b-versatile"
        from app.providers.llm.groq import GroqProvider
        log.warning("llm.provider.fallback", from_=effective_provider, to="groq")
        return GroqProvider(api_key=settings.groq_api_key, model=groq_model)

    # Final fallback: Ollama (always free, might be slow)
    ollama_model = settings.ollama_small_model if small else settings.ollama_llm_model
    log.warning("llm.provider.fallback", from_=effective_provider, to="ollama")
    return OllamaProvider(base_url=settings.ollama_base_url, model=ollama_model)
