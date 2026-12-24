"""Configuration. API keys come ONLY from environment variables, never files in the repo.

Config file (``freeagent6.json`` in the cwd, or
``~/.config/freeagent6/config.json``) example::

    {
      "providers": ["ollama", "gemini"],
      "monthly_budget_usd": 0,
      "max_steps": 25,
      "provider_overrides": {"ollama": {"model": "qwen3-coder"}},
      "profiles": {
        "local": {"providers": ["ollama"], "max_steps": 10},
        "cloud": {"providers": ["gemini", "groq"], "monthly_budget_usd": 0,
                  "provider_overrides": {"groq": {"model": "openai/gpt-oss-120b"}}}
      }
    }

A profile is selected with ``--profile NAME`` or the ``FREEAGENT6_PROFILE``
environment variable; profile keys override the top-level keys.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Legitimate free-tier presets (verified Dec 2026, see docs/RESEARCH.md).
# GitHub Models was retired 2026-07-30 and is intentionally NOT a preset.
PRESETS: dict[str, dict[str, Any]] = {
    "ollama": {
        "kind": "ollama", "base_url": "http://localhost:11434",
        "model": "qwen3-coder", "key_env": None, "free": True,
        "signup": "https://ollama.com/download",
        "note": "Local open models. No key, no account, unlimited, offline.",
    },
    "gemini": {
        "kind": "openai",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-3.5-flash-lite", "key_env": "GEMINI_API_KEY", "free": True,
        "signup": "https://aistudio.google.com/apikey",
        "note": "Free tier, no card. Per-model daily caps shown in AI Studio.",
    },
    "groq": {
        "kind": "openai", "base_url": "https://api.groq.com/openai/v1",
        "model": "openai/gpt-oss-120b", "key_env": "GROQ_API_KEY", "free": True,
        "signup": "https://console.groq.com/keys",
        "note": "Free plan, no card. Daily token cap is the real ceiling.",
    },
    "openrouter": {
        "kind": "openai", "base_url": "https://openrouter.ai/api/v1",
        "model": "openrouter/free", "key_env": "OPENROUTER_API_KEY", "free": True,
        "signup": "https://openrouter.ai/keys",
        "note": "Models ending :free cost $0. 50 req/day (1,000 after $10 lifetime top-up).",
    },
    "anthropic": {
        "kind": "anthropic", "base_url": "https://api.anthropic.com",
        "model": "claude-sonnet-4-5", "key_env": "ANTHROPIC_API_KEY", "free": False,
        "signup": "https://console.anthropic.com/",
        "note": "Optional, paid, your own key. No free API tier. Budget guard applies.",
        # Blended input+output estimate, only used by the budget guard.
        "price_per_mtok": 9.0,
    },
}

DEFAULT_ORDER = ["ollama", "gemini", "groq", "openrouter", "anthropic"]

# Catalog of known free ($0) models per provider, shown by `freeagent6 models`.
# Anthropic has no free API tier, so it is intentionally absent here.
FREE_MODELS: dict[str, list[dict[str, Any]]] = {
    "ollama": [
        {"model": "qwen3-coder", "free": True,
         "note": "Local; pull once with `ollama pull qwen3-coder`."},
        {"model": "qwen2.5-coder", "free": True,
         "note": "Local; smaller/faster on modest hardware."},
        {"model": "llama3.1", "free": True, "note": "Local general-purpose model."},
    ],
    "gemini": [
        {"model": "gemini-3.5-flash-lite", "free": True,
         "note": "Free tier, no card; per-model daily caps in AI Studio."},
        {"model": "gemini-3.5-flash", "free": True,
         "note": "Free tier where offered; check AI Studio for caps."},
    ],
    "groq": [
        {"model": "openai/gpt-oss-120b", "free": True,
         "note": "Free plan, no card; daily token cap is the ceiling."},
        {"model": "openai/gpt-oss-20b", "free": True,
         "note": "Free plan; faster, smaller."},
    ],
    "openrouter": [
        {"model": "openrouter/free", "free": True,
         "note": "Auto-routes to a $0 model. 50 req/day free."},
    ],
}

_PROVIDER_FIELDS = ("kind", "base_url", "model", "key_env", "free", "signup", "note",
                    "price_per_mtok")


@dataclass
class Provider:
    name: str
    kind: str
    base_url: str
    model: str
    key_env: str | None = None
    free: bool = True
    signup: str = ""
    note: str = ""
    # Estimated USD per 1M tokens (input+output blended) for budget guard.
    price_per_mtok: float = 0.0

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.key_env) if self.key_env else None

    @property
    def configured(self) -> bool:
        return self.key_env is None or bool(self.api_key)

    def to_public_dict(self) -> dict[str, Any]:
        """Serializable view that NEVER contains the API key value."""
        return {
            "name": self.name,
            "kind": self.kind,
            "base_url": self.base_url,
            "model": self.model,
            "free": self.free,
            "key_env": self.key_env,
            "key_set": bool(self.api_key) if self.key_env else None,
            "configured": self.configured,
            "signup": self.signup,
            "note": self.note,
            "price_per_mtok": self.price_per_mtok,
        }


@dataclass
class Config:
    providers: list[Provider] = field(default_factory=list)
    monthly_budget_usd: float = 0.0  # hard stop; $0 = free routes only
    max_steps: int = 25
    usage_log: str = ".freeagent6/usage.jsonl"
    quota_file: str = ".freeagent6/quota.json"
    profile: str | None = None
    profiles: list[str] = field(default_factory=list)  # available profile names

    def to_public_dict(self) -> dict[str, Any]:
        """Effective config for `freeagent6 config`; never prints key values."""
        return {
            "profile": self.profile,
            "profiles": list(self.profiles),
            "monthly_budget_usd": self.monthly_budget_usd,
            "max_steps": self.max_steps,
            "usage_log": self.usage_log,
            "providers": [p.to_public_dict() for p in self.providers],
        }

    @classmethod
    def load(cls, path: str | Path | None = None,
             profile: str | None = None) -> Config:
        data: dict[str, Any] = {}
        candidates = [Path(path)] if path else [
            Path("freeagent6.json"),
            Path.home() / ".config/freeagent6/config.json",
        ]
        for cand in candidates:
            if cand.is_file():
                try:
                    data = json.loads(cand.read_text())
                except json.JSONDecodeError as e:
                    raise ValueError(f"invalid JSON in config {cand}: {e}") from e
                if not isinstance(data, dict):
                    raise ValueError(f"config {cand} must contain a JSON object")
                break

        profiles: dict[str, Any] = data.get("profiles", {}) or {}
        if not isinstance(profiles, dict):
            raise ValueError("config 'profiles' must be an object")
        chosen = profile or os.environ.get("FREEAGENT6_PROFILE") or None
        if chosen is not None:
            if chosen not in profiles:
                available = ", ".join(sorted(profiles)) or "(none defined)"
                raise ValueError(
                    f"unknown profile {chosen!r}; available profiles: {available}")
            spec = profiles[chosen]
            if not isinstance(spec, dict):
                raise ValueError(f"profile {chosen!r} must be an object")
            # Profile keys override top-level keys; provider_overrides merge
            # per provider so a profile can tweak one model only.
            merged = {**data, **spec}
            base_over = data.get("provider_overrides", {}) or {}
            prof_over = spec.get("provider_overrides", {}) or {}
            merged["provider_overrides"] = {
                name: {**base_over.get(name, {}), **prof_over.get(name, {})}
                for name in set(base_over) | set(prof_over)
            }
            data = merged

        order = data.get("providers", DEFAULT_ORDER)
        overrides: dict[str, Any] = data.get("provider_overrides", {}) or {}
        providers: list[Provider] = []
        for name in order:
            if name not in PRESETS and name not in overrides:
                continue
            spec = {**PRESETS.get(name, {}), **overrides.get(name, {})}
            providers.append(Provider(name=name, **{
                k: spec[k] for k in _PROVIDER_FIELDS if k in spec}))
        budget = float(os.environ.get("FREEAGENT6_MONTHLY_BUDGET_USD",
                                      data.get("monthly_budget_usd", 0.0)))
        return cls(
            providers=providers,
            monthly_budget_usd=budget,
            max_steps=int(data.get("max_steps", 25)),
            usage_log=str(data.get("usage_log", ".freeagent6/usage.jsonl")),
            quota_file=str(data.get("quota_file", ".freeagent6/quota.json")),
            profile=chosen,
            profiles=sorted(profiles),
        )
