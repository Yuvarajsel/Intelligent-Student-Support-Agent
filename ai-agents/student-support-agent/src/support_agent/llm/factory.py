from __future__ import annotations

from support_agent.llm.base import LLMClient, LLMError


def create_llm(provider: str, model: str | None = None) -> LLMClient:
    """`nexus` for real runs; `offline` to explore the code without an API key."""
    provider = provider.lower()
    if provider == "nexus":
        from support_agent.llm.nexus_client import NexusClient

        return NexusClient(model=model)
    if provider == "offline":
        from support_agent.llm.offline import OfflineLLM

        return OfflineLLM()
    raise LLMError(f"Unknown LLM_PROVIDER {provider!r}. Use nexus or offline.")
