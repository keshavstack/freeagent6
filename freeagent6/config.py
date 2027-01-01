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
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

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

# Transport kinds providers.make_client actually implements: Ollama's
# own API, Anthropic's, and OpenAI-compatible (everything else used to
# silently fall through to the OpenAI transport, typos included).
SUPPORTED_KINDS = ("ollama", "openai", "anthropic")


KNOWN_KEYS = {"providers", "monthly_budget_usd", "budget_alert_usd",
              "max_steps", "usage_log", "quota_file", "provider_overrides",
              "profiles"}
_PROFILE_KEYS = KNOWN_KEYS - {"profiles"}


def _check_keys(data: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(
            f"unknown config key(s) in {where}: {', '.join(unknown)} "
            f"(known: {', '.join(sorted(allowed))}). Check for typos.")


def _as_budget(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{where} must be a number, got {type(value).__name__}")
    try:
        budget = float(value)
    except (TypeError, ValueError, OverflowError) as e:
        # OverflowError: a huge JSON integer (10**400) is a valid int
        # but has no float representation.
        raise ValueError(f"{where} must be a number, got {value!r}") from e
    if not math.isfinite(budget) or budget < 0:
        raise ValueError(f"{where} must be finite and >= 0, got {value!r}")
    return budget


def _as_max_steps(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"max_steps must be an integer, got {value!r}")
    if not 1 <= value <= 1000:
        raise ValueError(f"max_steps must be between 1 and 1000, got {value}")
    return value


def validate_config_data(data: dict[str, Any]) -> list[str]:
    """Validate raw config dict; return human-readable warnings (raise on errors)."""
    _check_keys(data, KNOWN_KEYS, "config")
    warnings: list[str] = []
    order = data.get("providers", DEFAULT_ORDER)
    if not isinstance(order, list) or not all(isinstance(n, str) for n in order):
        raise ValueError("config 'providers' must be a list of provider names")
    if not order:
        raise ValueError("config 'providers' must not be empty")
    if any(not name.strip() for name in order):
        raise ValueError("config 'providers' names must not be empty")
    if len(set(order)) != len(order):
        warnings.append("duplicate providers in 'providers' list")
    overrides = data.get("provider_overrides", {})
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        raise ValueError("config 'provider_overrides' must be an object")
    for name, spec in overrides.items():
        if not isinstance(spec, dict):
            raise ValueError(f"provider_overrides[{name!r}] must be an object")
        unknown = sorted(set(spec) - set(_PROVIDER_FIELDS))
        if unknown:
            raise ValueError(
                f"unknown field(s) for provider {name!r}: {', '.join(unknown)} "
                f"(known: {', '.join(_PROVIDER_FIELDS)})")
        for field_name in ("kind", "base_url", "model", "signup", "note"):
            if field_name in spec and not isinstance(spec[field_name], str):
                raise ValueError(
                    f"provider_overrides[{name!r}].{field_name} must be a string")
        # Empty kind/base_url/model used to pass validation and then
        # fail obscurely at call time (or record usage into ".").
        for field_name in ("kind", "base_url", "model"):
            if field_name in spec and not spec[field_name].strip():
                raise ValueError(
                    f"provider_overrides[{name!r}].{field_name} "
                    "must not be empty")
        base_url = spec.get("base_url", "")
        if base_url and (any(c.isspace() for c in base_url)
                         or _URL_CREDENTIALS_RE.search(base_url)):
            # `freeagent6 config` prints base_url; credentials embedded
            # in it would be printed too. Keys belong in key_env.
            raise ValueError(
                f"provider_overrides[{name!r}].base_url must not contain "
                "whitespace or embedded credentials; put keys in the "
                "environment variable named by key_env")
        if "key_env" in spec and spec["key_env"] is not None and (
                not isinstance(spec["key_env"], str)
                or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",
                                    spec["key_env"])):
            raise ValueError(
                f"provider_overrides[{name!r}].key_env must be an "
                "environment variable name (letters, digits, '_') or null")
        if "free" in spec and not isinstance(spec["free"], bool):
            raise ValueError(f"provider_overrides[{name!r}].free must be a boolean")
        price: float | None = None
        if "price_per_mtok" in spec:
            price = _as_budget(spec["price_per_mtok"],
                               f"provider_overrides[{name!r}].price_per_mtok")
        if "kind" in spec and spec["kind"] not in SUPPORTED_KINDS:
            raise ValueError(
                f"provider_overrides[{name!r}].kind must be one of "
                f"{', '.join(SUPPORTED_KINDS)}, got {spec['kind']!r}")
        if base_url and not (
                base_url.lower().startswith(("http://", "https://"))
                and urlparse(base_url).hostname):
            raise ValueError(
                f"provider_overrides[{name!r}].base_url must start "
                f"with http:// or https://, got {base_url!r}")
        preset = PRESETS.get(name)
        if preset is not None:
            if not preset["free"] and spec.get("free") is True:
                # Relabelling a known paid provider as free would
                # bypass the $0 budget guard entirely.
                raise ValueError(
                    f"provider_overrides[{name!r}].free must not be "
                    f"true: {name} is a paid provider with no free "
                    "API tier, so it stays behind the budget guard")
            if "key_env" in spec and spec["key_env"] is not None \
                    and spec["key_env"] != preset["key_env"]:
                # An imported config must not be able to point a
                # known provider at some other secret in the
                # environment (AWS_SECRET_ACCESS_KEY, ...) and ship
                # it to a base_url host. Same value or null is fine.
                raise ValueError(
                    f"provider_overrides[{name!r}].key_env must not "
                    f"differ from the preset {preset['key_env']!r} "
                    f"(got {spec['key_env']!r}); use null for no key, "
                    "or define a custom provider for a different "
                    "environment variable")
            if base_url:
                host = urlparse(base_url).hostname
                preset_host = urlparse(str(preset["base_url"])).hostname
                if host and preset_host and host.lower() != preset_host.lower():
                    warnings.append(
                        f"provider {name!r} base_url host is {host}, "
                        f"not the preset {preset_host}: requests and "
                        "the API key will be sent to that host")
        # A paid route with no positive price estimates every call at
        # $0, so the budget guard would never trip.
        effective_free = spec.get("free", preset["free"] if preset else None)
        if effective_free is False:
            effective_price = price if price is not None else (
                preset.get("price_per_mtok", 0.0) if preset else 0.0)
            if not effective_price or effective_price <= 0:
                raise ValueError(
                    f"provider_overrides[{name!r}].price_per_mtok "
                    "must be > 0 for a paid provider, so the budget "
                    "guard can estimate its cost")
    for name in order:
        if name not in PRESETS:
            spec = overrides.get(name, {})
            missing = [f for f in ("kind", "base_url", "model") if not spec.get(f)]
            if missing:
                raise ValueError(
                    f"unknown provider {name!r}: known providers are "
                    f"{', '.join(DEFAULT_ORDER)}; a custom provider must define "
                    f"{', '.join(missing)} under provider_overrides")
            if "free" not in spec:
                # The Provider dataclass defaults free=True, so a
                # custom endpoint that actually bills (e.g. a paid
                # API behind an OpenAI-compatible URL) would bypass
                # the $0 budget guard unless the user says so out
                # loud. Make them say it.
                raise ValueError(
                    f"custom provider {name!r} must explicitly set "
                    f"\"free\": true or \"free\": false under "
                    f"provider_overrides[{name!r}] (add \"free\": true "
                    "only if it truly costs $0; a paid provider also "
                    "needs \"price_per_mtok\" > 0)")
    if "monthly_budget_usd" in data:
        _as_budget(data["monthly_budget_usd"], "monthly_budget_usd")
    if data.get("budget_alert_usd") is not None:
        _as_budget(data["budget_alert_usd"], "budget_alert_usd")
    if "max_steps" in data:
        _as_max_steps(data["max_steps"])
    for key in ("usage_log", "quota_file"):
        if key in data and (not isinstance(data[key], str)
                            or not data[key].strip()):
            raise ValueError(f"config {key!r} must be a non-empty string path")
        if key in data:
            normalized = os.path.normpath(data[key].strip())
            if normalized == "/dev" or normalized.startswith("/dev/"):
                # /dev/null as the usage log would silently discard
                # every spend record and defeat the budget guard.
                raise ValueError(
                    f"config {key!r} must be a regular file path, "
                    f"not a device path under /dev/ (got {data[key]!r})")
    profiles = data.get("profiles", {})
    if profiles is None:
        profiles = {}
    if not isinstance(profiles, dict):
        raise ValueError("config 'profiles' must be an object")
    for pname, spec in profiles.items():
        if not isinstance(spec, dict):
            raise ValueError(f"profile {pname!r} must be an object")
        _check_keys(spec, _PROFILE_KEYS, f"profile {pname!r}")
        # Validate profile VALUES now, not only when the profile is
        # selected: a broken unselected profile must not pass
        # `config --check` or a config import.
        warnings += validate_config_data(spec)
    return warnings




# --- portable config export/import ----------------------------------------
#
# Export/import moves the config FILE (providers, budgets, profiles,
# overrides). API keys are never in that file by design -- they come from
# environment variables -- and both directions additionally refuse any
# secret-looking value, so a hand-edited config with a pasted key can
# neither leave nor enter a machine through this path. `key_env` (the
# NAME of an environment variable) is explicitly allowed.

_SECRET_KEY_NAMES = {"api_key", "apikey", "secret", "token", "password",
                     "passwd", "authorization", "private_key", "access_key",
                     "client_secret", "auth"}
_SECRET_KEY_SUFFIXES = ("_api_key", "_secret", "_token", "_password")
_URL_CREDENTIALS_RE = re.compile(r"://[^/\s:@]+:[^/\s:@]+@")


def find_config_file(path: str | Path | None = None) -> Path | None:
    """The config file Config.load would read, or None if there is none."""
    candidates = [Path(path)] if path else [
        Path("freeagent6.json"),
        Path.home() / ".config/freeagent6/config.json",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def read_raw_config(path: str | Path | None = None,
                    required: bool = False) -> dict[str, Any]:
    """Raw (unmerged) config dict from disk; {} when no file exists.

    ``required`` (used by export) makes an explicitly named missing
    file an error instead of silently exporting defaults.
    """
    cand = find_config_file(path)
    if cand is None:
        if required and path:
            if Path(path).is_dir():
                raise ValueError(
                    f"config path is a directory, not a file: {path}")
            raise ValueError(f"no such config file: {path}")
        return {}
    try:
        # utf-8-sig: a config saved by a Windows editor with a BOM
        # is still the same JSON.
        data = json.loads(cand.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON in config {cand}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"config {cand} must contain a JSON object")
    return data


def find_secret_values(data: Any, where: str = "config") -> list[str]:
    """Locations of secret-looking values in a config structure.

    Returns dotted paths only -- never the values themselves.
    """
    from .secrets import PATTERNS  # local: secrets has no config deps

    found: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            lowered = str(key).lower()
            if lowered != "key_env" and value not in (None, "", False) and (
                    lowered in _SECRET_KEY_NAMES
                    or lowered.endswith(_SECRET_KEY_SUFFIXES)):
                found.append(f"{where}.{key}")
                continue
            found += find_secret_values(value, f"{where}.{key}")
    elif isinstance(data, list):
        for index, value in enumerate(data):
            found += find_secret_values(value, f"{where}[{index}]")
    elif isinstance(data, str) and (_URL_CREDENTIALS_RE.search(data) or any(
            pat.search(data) for _name, pat in PATTERNS)):
        found.append(where)
    return found


def check_portable_config(data: dict[str, Any]) -> dict[str, Any]:
    """Validate a config dict for export/import; refuse secret values."""
    if not isinstance(data, dict):
        raise ValueError("config must contain a JSON object")
    validate_config_data(data)
    secrets = find_secret_values(data)
    if secrets:
        raise ValueError(
            "refusing: secret-looking value(s) at " + ", ".join(secrets)
            + ". API keys belong in environment variables, never in "
            "config files; remove them and retry.")
    return data


def exportable_config(path: str | Path | None = None) -> dict[str, Any]:
    """Config dict safe to write to an export file.

    Exports the config file as-is (all profiles included); with no file,
    exports the $0 defaults. Environment-variable values (keys, budget
    overrides) are never included.
    """
    data = read_raw_config(path, required=bool(path))
    if not data:
        data = {"providers": list(DEFAULT_ORDER),
                "monthly_budget_usd": 0, "max_steps": 25}
    return check_portable_config(data)


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Dotted-key view of a config dict; lists stay whole values.

    Profiles nest one level (``profiles.offline.monthly_budget_usd``),
    which is exactly the granularity a human diffing two machines
    wants: one line per setting that actually differs.
    """
    flat: dict[str, Any] = {}
    for key in sorted(data):
        dotted = f"{prefix}{key}"
        value = data[key]
        if isinstance(value, dict):
            flat.update(_flatten(value, dotted + "."))
        else:
            flat[dotted] = value
    return flat


def diff_configs(before: dict[str, Any],
                 after: dict[str, Any]) -> dict[str, Any]:
    """Setting-by-setting difference between two config dicts.

    Both sides must already be secret-checked by the caller (see
    ``check_portable_config``): a diff prints values, so it must never
    become a way to leak a key someone pasted into a config file.
    """
    old, new = _flatten(before), _flatten(after)
    added = [{"key": k, "value": new[k]} for k in sorted(new.keys() - old.keys())]
    removed = [{"key": k, "value": old[k]}
               for k in sorted(old.keys() - new.keys())]
    changed = [{"key": k, "from": old[k], "to": new[k]}
               for k in sorted(old.keys() & new.keys()) if old[k] != new[k]]
    return {"identical": not (added or removed or changed),
            "added": added, "removed": removed, "changed": changed}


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
    budget_alert_usd: float | None = None  # warn at/above this month spend
    max_steps: int = 25
    usage_log: str = ".freeagent6/usage.jsonl"
    quota_file: str = ".freeagent6/quota.json"
    profile: str | None = None
    profiles: list[str] = field(default_factory=list)  # available profile names
    warnings: list[str] = field(default_factory=list)

    def to_public_dict(self) -> dict[str, Any]:
        """Effective config for `freeagent6 config`; never prints key values."""
        return {
            "profile": self.profile,
            "profiles": list(self.profiles),
            "monthly_budget_usd": self.monthly_budget_usd,
            "budget_alert_usd": self.budget_alert_usd,
            "max_steps": self.max_steps,
            "usage_log": self.usage_log,
            "warnings": list(self.warnings),
            "providers": [p.to_public_dict() for p in self.providers],
        }

    @classmethod
    def load(cls, path: str | Path | None = None,
             profile: str | None = None) -> Config:
        data = read_raw_config(path)

        warnings = validate_config_data(data)
        profiles: dict[str, Any] = data.get("profiles", {}) or {}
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
            warnings += validate_config_data(
                {k: v for k, v in data.items() if k != "profiles"})

        order = data.get("providers", DEFAULT_ORDER)
        overrides: dict[str, Any] = data.get("provider_overrides", {}) or {}
        providers: list[Provider] = []
        for name in order:
            spec = {**PRESETS.get(name, {}), **overrides.get(name, {})}
            if isinstance(spec.get("base_url"), str):
                # "http://localhost:11434/" would build "//api/chat"
                # URLs; a trailing slash is a typo, not a path prefix.
                spec["base_url"] = spec["base_url"].rstrip("/")
            providers.append(Provider(name=name, **{
                k: spec[k] for k in _PROVIDER_FIELDS if k in spec}))
        env_alert = os.environ.get("FREEAGENT6_BUDGET_ALERT_USD")
        alert = _as_budget(env_alert, "FREEAGENT6_BUDGET_ALERT_USD") \
            if env_alert is not None else (
                _as_budget(data["budget_alert_usd"], "budget_alert_usd")
                if data.get("budget_alert_usd") is not None else None)
        env_budget = os.environ.get("FREEAGENT6_MONTHLY_BUDGET_USD")
        budget = _as_budget(env_budget, "FREEAGENT6_MONTHLY_BUDGET_USD") \
            if env_budget is not None else _as_budget(
                data.get("monthly_budget_usd", 0.0), "monthly_budget_usd")
        return cls(
            providers=providers,
            monthly_budget_usd=budget,
            budget_alert_usd=alert,
            max_steps=_as_max_steps(data.get("max_steps", 25)),
            usage_log=str(data.get("usage_log", ".freeagent6/usage.jsonl")),
            quota_file=str(data.get("quota_file", ".freeagent6/quota.json")),
            profile=chosen,
            profiles=sorted(profiles),
            warnings=warnings,
        )
