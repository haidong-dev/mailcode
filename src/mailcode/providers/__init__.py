"""Provider registry and lookup helpers."""

from __future__ import annotations

from typing import Any, Dict, List, Type

from mailcode.providers.agy import AgyProvider
from mailcode.providers.base import BaseProvider, RunRequest, RunResult
from mailcode.providers.claude import ClaudeProvider
from mailcode.providers.codex import CodexProvider
from mailcode.providers.custom import CustomProvider
from mailcode.providers.gemini import GeminiProvider
from mailcode.providers.opencode import OpenCodeProvider

PROVIDER_CLASSES: Dict[str, Type[BaseProvider]] = {
    "claude": ClaudeProvider,
    "codex": CodexProvider,
    "opencode": OpenCodeProvider,
    "gemini": GeminiProvider,
    "agy": AgyProvider,
    "custom": CustomProvider,
}

PROVIDER_ALIASES: Dict[str, str] = {
    "claude": "claude",
    "claude-code": "claude",
    "cc": "claude",
    "codex": "codex",
    "opencode": "opencode",
    "oc": "opencode",
    "gemini": "gemini",
    "agy": "agy",
    "antigravity": "agy",
    "custom": "custom",
}


def list_provider_names() -> List[str]:
    return list(PROVIDER_CLASSES.keys())


def create_provider(name: str, cfg: Dict[str, Any]) -> BaseProvider:
    canonical = PROVIDER_ALIASES.get(name.strip().lower(), name.strip().lower())
    cls = PROVIDER_CLASSES.get(canonical)
    if cls is None:
        raise ValueError(
            f"Unknown provider '{name}'. Supported: {', '.join(PROVIDER_CLASSES)}"
        )
    providers_cfg = cfg.get("providers") or {}
    return cls(providers_cfg.get(canonical) or {})


__all__ = [
    "BaseProvider",
    "RunRequest",
    "RunResult",
    "PROVIDER_CLASSES",
    "PROVIDER_ALIASES",
    "list_provider_names",
    "create_provider",
]
