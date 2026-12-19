"""The interface every LLM client implements, plus a small JSON-over-HTTP helper."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Protocol

from support_agent.messages import LLMResponse


class LLMError(RuntimeError):
    """Raised when a provider call fails."""


class LLMClient(Protocol):
    def complete(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        """Return the model's next message.

        `tools` uses a neutral schema: {"name", "description", "parameters"}, where
        `parameters` is a JSON Schema object.
        """
        ...


def post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_s: float = 60.0,
) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise LLMError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise LLMError(f"Could not reach {url}: {exc}") from exc


def llm_info(llm: object) -> dict[str, str | None]:
    """Describe the model client for traces: which provider, model and endpoint ran the turn."""
    return {
        "provider": getattr(llm, "provider", type(llm).__name__),
        "model": getattr(llm, "model", None),
        "endpoint": getattr(llm, "endpoint", None),
    }
