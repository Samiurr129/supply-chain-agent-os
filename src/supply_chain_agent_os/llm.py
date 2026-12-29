"""Pluggable LLM provider contract.

Defaults to DeterministicProvider ($0.00, zero API key, 100% reproducible).
Set LLM_PROVIDER=openai_compatible (with LLM_BASE_URL, LLM_API_KEY, LLM_MODEL)
to enable OpenAI, Ollama, Groq or OpenRouter behind the exact same guardrails,
read-only SQL validator, critic and human approval gate.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    tokens_est: int = 0
    cost_usd: float = 0.0
    used_llm: bool = False


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 300) -> LLMResponse | None: ...


class DeterministicProvider:
    """Zero-cost, offline, deterministic default provider."""

    name = "deterministic"
    model = "rule-based-v0.2"

    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 300) -> LLMResponse | None:
        return None


class OpenAICompatibleProvider:
    """Zero-SDK OpenAI-compatible Chat Completions client (works with OpenAI, Ollama, Groq, OpenRouter)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 15.0,
    ) -> None:
        self.name = "openai_compatible"
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 300) -> LLMResponse | None:
        url = f"{self.base_url}/chat/completions"
        payload = json.dumps(
            {
                "model": self.model,
                "temperature": 0.0,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            return None

        choices = body.get("choices") or []
        if not choices:
            return None
        content = (choices[0].get("message") or {}).get("content", "").strip()
        if not content:
            return None
        usage = body.get("usage") or {}
        tokens = int(usage.get("total_tokens", max(1, len(content) // 4)))
        return LLMResponse(
            text=content,
            provider=self.name,
            model=self.model,
            tokens_est=tokens,
            cost_usd=0.0,
            used_llm=True,
        )


def load_provider_from_env() -> LLMProvider:
    """Build the configured LLM provider; defaults cleanly to DeterministicProvider."""
    mode = os.getenv("LLM_PROVIDER", "deterministic").strip().lower()
    if mode in {"", "deterministic", "none", "local"}:
        return DeterministicProvider()
    if mode in {"openai", "openai_compatible", "ollama"}:
        default_url = "http://localhost:11434/v1" if mode == "ollama" else "https://api.openai.com/v1"
        base_url = os.getenv("LLM_BASE_URL", default_url).strip()
        api_key = os.getenv("LLM_API_KEY", "").strip()
        model = os.getenv("LLM_MODEL", "llama3.1" if mode == "ollama" else "gpt-4o-mini").strip()
        if mode != "ollama" and not api_key:
            return DeterministicProvider()
        return OpenAICompatibleProvider(base_url=base_url, api_key=api_key, model=model)
    return DeterministicProvider()
