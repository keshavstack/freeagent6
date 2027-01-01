"""Provider transports: Ollama, OpenAI-compatible, Anthropic, and a mock for tests/demo.

Stdlib only (urllib). Streaming via SSE for OpenAI-compatible endpoints.
Also home to token/cost estimation, error hints, and provider health checks.
"""
from __future__ import annotations

import json
import math
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

from .config import Provider

Message = dict[str, str]
OnToken = Callable[[str], None]
# urllib.request.urlopen-compatible callable; injectable for tests.
Opener = Callable[..., Any]


class ChatClient(Protocol):
    """Anything the router can call: real transports and the mock alike."""

    def chat(self, messages: list[Message],
             on_token: OnToken | None = None) -> Reply:
        ...


class ProviderError(Exception):
    def __init__(self, message: str, status: int | None = None,
                 provider: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.provider = provider

    @property
    def retryable(self) -> bool:
        return self.status in (408, 409, 425, 429, 500, 502, 503, 504) \
            or self.status is None

    @property
    def hint(self) -> str:
        return hint_for_error(self.status, self.provider, str(self))


def hint_for_error(status: int | None, provider: Provider | str | None = None,
                   message: str = "") -> str:
    """Actionable next step for a provider failure. Never includes key values."""
    name = provider.name if isinstance(provider, Provider) else (provider or "")
    key_env = provider.key_env if isinstance(provider, Provider) else None
    model = provider.model if isinstance(provider, Provider) else ""
    signup = provider.signup if isinstance(provider, Provider) else ""
    text = message.lower()
    if status in (401, 403):
        hint = "authentication failed — check your API key"
        if key_env:
            hint += f" in ${key_env} (is it set, current, and for {name or 'this provider'}?)"
        if signup:
            hint += f"; get/rotate a key at {signup}"
        return hint + ". Keys belong in the environment, never in the repo."
    if status == 429:
        return ("rate limited / free quota exhausted — the router falls back to the "
                "next provider automatically; wait for the daily reset, switch model "
                "(`freeagent6 models`), or use local Ollama (unlimited).")
    if status == 404 or "not found" in text and "model" in text:
        if name == "ollama" or (isinstance(provider, Provider)
                                and provider.kind == "ollama"):
            return (f"model not found locally — pull it first: "
                    f"`ollama pull {model or '<model>'}` (see `freeagent6 models`).")
        return ("model not found — check the model name for this provider "
                "(`freeagent6 models`) or override it in freeagent6.json.")
    if status is None or "connection" in text or "timed out" in text:
        if name == "ollama" or (isinstance(provider, Provider)
                                and provider.kind == "ollama"):
            return ("cannot reach Ollama — start it with `ollama serve` "
                    "(install: https://ollama.com/download), then re-run "
                    "`freeagent6 doctor`.")
        return ("connection failed — check your network and the provider base_url "
                "(`freeagent6 config`), then retry; the router falls back meanwhile.")
    if status == 400:
        return ("bad request — the model may not support this request shape; "
                "try another model (`freeagent6 models`).")
    if status is not None and status >= 500:
        return ("provider server error — usually transient; retry shortly, "
                "the router falls back to the next provider meanwhile.")
    return "run `freeagent6 doctor` to check each route, or `freeagent6 setup`."


def estimate_tokens(text: str | Iterable[Message]) -> int:
    """Rough token estimate (~4 chars/token). Good enough for budgets/usage."""
    if isinstance(text, str):
        return 0 if not text else max(1, math.ceil(len(text) / 4))
    total = 0
    for msg in text:
        total += 4 + estimate_tokens(msg.get("content", ""))  # per-message overhead
    return total


def estimate_cost(input_tokens: int, output_tokens: int,
                  price_per_mtok: float = 0.0) -> float:
    """Estimated USD for a call at a blended price per million tokens.

    Free routes have ``price_per_mtok == 0`` and always estimate to $0.
    Non-finite or negative inputs estimate to $0 rather than poisoning
    the budget guard with NaN/infinity arithmetic.
    """
    if not math.isfinite(price_per_mtok) or price_per_mtok <= 0:
        return 0.0
    tokens = _token_count(input_tokens, 0) + _token_count(output_tokens, 0)
    return tokens / 1_000_000 * price_per_mtok


def _token_count(value: Any, fallback: int) -> int:
    """A provider-reported token count, sanitized.

    Providers (and proxies in front of them) occasionally report
    usage as strings, nulls, or negative numbers. Passing those
    through used to crash cost estimation or corrupt the usage log,
    so anything that is not a finite, non-negative number falls back
    to the local estimate.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    if not math.isfinite(value) or value < 0 or value > 10**15:
        return fallback
    return int(value)


def _usage_dict(body: dict[str, Any]) -> dict[str, Any]:
    usage = body.get("usage")
    return usage if isinstance(usage, dict) else {}


def _content_text(content: Any) -> str:
    """Message content as text: plain string, or text parts of a list."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(part["text"] for part in content
                       if isinstance(part, dict)
                       and isinstance(part.get("text"), str))
    return ""


@dataclass
class Reply:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def estimated_cost(self, price_per_mtok: float = 0.0) -> float:
        return estimate_cost(self.input_tokens, self.output_tokens, price_per_mtok)


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirects that never forward credentials to a different host.

    urllib's default handler copies every header (Authorization,
    x-api-key, ...) onto the redirected request, so a provider or
    proxy answering 302 to another host would receive the API key.
    Same-host redirects (http->https upgrades, path moves) keep
    working with headers intact.
    """

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str,
                         headers: Any, newurl: str) -> Any:
        new_req = super().redirect_request(req, fp, code, msg, headers,
                                           newurl)
        if new_req is None:
            return None
        old_host = (urlparse(req.full_url).hostname or "").lower()
        new_host = (urlparse(newurl).hostname or "").lower()
        if old_host != new_host:
            for store in (new_req.headers, new_req.unredirected_hdrs):
                for key in [k for k in store
                            if k.lower() in ("authorization", "x-api-key")]:
                    del store[key]
        return new_req


def _open_url(req: Any, timeout: float) -> Any:
    """urlopen with the credential-safe redirect handler."""
    opener = urllib.request.build_opener(_SafeRedirectHandler)
    return opener.open(req, timeout=timeout)


def _post(url: str, payload: dict[str, Any], headers: dict[str, str],
          timeout: float = 120.0) -> Any:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        return _open_url(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode(errors="replace")[:300]
        except OSError:
            detail = ""
        raise ProviderError(f"HTTP {e.code}: {detail}",
                            status=e.code) from e
    except urllib.error.URLError as e:
        raise ProviderError(f"connection failed: {e.reason}", status=None) from e
    except OSError as e:
        # Timeouts and connection resets surface as bare OSError /
        # TimeoutError, not URLError. They are provider failures the
        # router should fall back from, not tracebacks.
        raise ProviderError(f"connection failed: {e}", status=None) from e


def _read_json(resp: Any, provider_name: str) -> dict[str, Any]:
    """Response body as a JSON object, or a clean ProviderError."""
    try:
        body = json.loads(resp.read())
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ProviderError(
            f"malformed response from {provider_name}: {e}",
            status=None, provider=provider_name) from e
    except OSError as e:
        raise ProviderError(
            f"connection failed reading {provider_name} response: {e}",
            status=None, provider=provider_name) from e
    if not isinstance(body, dict):
        raise ProviderError(
            f"malformed response from {provider_name}: "
            f"expected a JSON object, got {type(body).__name__}",
            status=None, provider=provider_name)
    return body


def _stream_delta(chunk: Any) -> str:
    """Text delta from one streamed chunk; '' for any malformed shape.

    A single odd chunk (choice as a string, delta content as a list,
    null content) must not crash the stream -- it is skipped, like a
    non-JSON keepalive line.
    """
    if not isinstance(chunk, dict):
        return ""
    choices = chunk.get("choices")
    if not isinstance(choices, list) or not choices \
            or not isinstance(choices[0], dict):
        return ""
    delta = choices[0].get("delta")
    if not isinstance(delta, dict):
        return ""
    return _content_text(delta.get("content"))


class OpenAICompat:
    def __init__(self, provider: Provider) -> None:
        self.p = provider

    def chat(self, messages: list[Message],
             on_token: OnToken | None = None) -> Reply:
        headers: dict[str, str] = {}
        if self.p.api_key:
            headers["Authorization"] = f"Bearer {self.p.api_key}"
        payload: dict[str, Any] = {"model": self.p.model, "messages": messages,
                                   "stream": bool(on_token)}
        resp = _post(f"{self.p.base_url}/chat/completions", payload, headers)
        if on_token:
            text = ""
            try:
                for raw in resp:
                    line = raw.decode(errors="replace").strip() \
                        if isinstance(raw, bytes) else str(raw).strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    delta = _stream_delta(chunk)
                    if delta:
                        text += delta
                        on_token(delta)
            except OSError as e:
                raise ProviderError(
                    f"connection failed reading {self.p.name} stream: {e}",
                    status=None, provider=self.p.name) from e
            return Reply(text, self.p.name, self.p.model,
                         estimate_tokens(messages), estimate_tokens(text))
        body = _read_json(resp, self.p.name)
        choices = body.get("choices")
        message = choices[0].get("message") if (
            isinstance(choices, list) and choices
            and isinstance(choices[0], dict)) else None
        if not isinstance(message, dict):
            raise ProviderError(
                f"malformed response from {self.p.name}: no message "
                "in first choice", status=None, provider=self.p.name)
        text = _content_text(message.get("content"))
        usage = _usage_dict(body)
        return Reply(text, self.p.name, self.p.model,
                     _token_count(usage.get("prompt_tokens"),
                                  estimate_tokens(messages)),
                     _token_count(usage.get("completion_tokens"),
                                  estimate_tokens(text)))


class Ollama:
    def __init__(self, provider: Provider) -> None:
        self.p = provider

    def chat(self, messages: list[Message],
             on_token: OnToken | None = None) -> Reply:
        payload: dict[str, Any] = {"model": self.p.model, "messages": messages,
                                   "stream": bool(on_token)}
        resp = _post(f"{self.p.base_url}/api/chat", payload, {})
        if on_token:
            text = ""
            try:
                for line in resp:
                    try:
                        chunk = json.loads(line)
                    except (json.JSONDecodeError, UnicodeDecodeError,
                            TypeError):
                        continue
                    message = chunk.get("message") \
                        if isinstance(chunk, dict) else None
                    delta = _content_text(message.get("content")) \
                        if isinstance(message, dict) else ""
                    if delta:
                        text += delta
                        on_token(delta)
            except OSError as e:
                raise ProviderError(
                    f"connection failed reading ollama stream: {e}",
                    status=None, provider=self.p.name) from e
            return Reply(text, self.p.name, self.p.model,
                         estimate_tokens(messages), estimate_tokens(text))
        body = _read_json(resp, self.p.name)
        message = body.get("message")
        text = _content_text(message.get("content")) \
            if isinstance(message, dict) else ""
        return Reply(text, self.p.name, self.p.model,
                     _token_count(body.get("prompt_eval_count"),
                                  estimate_tokens(messages)),
                     _token_count(body.get("eval_count"),
                                  estimate_tokens(text)))

    def ping(self, opener: Opener | None = None) -> bool:
        open_fn = opener or _open_url
        try:
            with open_fn(f"{self.p.base_url}/api/tags", timeout=3) as r:
                return int(getattr(r, "status", 200)) == 200
        except Exception:
            return False


class Anthropic:
    def __init__(self, provider: Provider) -> None:
        self.p = provider

    def chat(self, messages: list[Message],
             on_token: OnToken | None = None) -> Reply:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"]
        headers = {"x-api-key": self.p.api_key or "",
                   "anthropic-version": "2023-06-01"}
        payload: dict[str, Any] = {"model": self.p.model, "max_tokens": 4096,
                                   "messages": turns}
        if system:
            payload["system"] = system
        resp = _post(f"{self.p.base_url}/v1/messages", payload, headers)
        body = _read_json(resp, self.p.name)
        blocks = body.get("content")
        text = "".join(block["text"] for block in blocks
                       if isinstance(block, dict)
                       and isinstance(block.get("text"), str)) \
            if isinstance(blocks, list) else ""
        if on_token:
            on_token(text)
        usage = _usage_dict(body)
        return Reply(text, self.p.name, self.p.model,
                     _token_count(usage.get("input_tokens"),
                                  estimate_tokens(messages)),
                     _token_count(usage.get("output_tokens"),
                                  estimate_tokens(text)))


class MockProvider:
    """Deterministic offline provider for tests and `freeagent6 demo`."""

    name = "mock"

    def __init__(self, script: Iterable[str] | None = None,
                 fail_first: int = 0) -> None:
        self.script = list(script or ["Hello from the mock provider."])
        self.fail_first = fail_first
        self.calls = 0

    def chat(self, messages: list[Message],
             on_token: OnToken | None = None) -> Reply:
        self.calls += 1
        if self.calls <= self.fail_first:
            raise ProviderError("HTTP 429: rate limited (mock)", status=429,
                                provider=self.name)
        text = self.script[min(self.calls - self.fail_first - 1,
                               len(self.script) - 1)]
        if on_token:
            for word in text.split(" "):
                on_token(word + " ")
        return Reply(text, self.name, "mock-1", estimate_tokens(messages),
                     estimate_tokens(text))


def make_client(provider: Provider) -> ChatClient:
    classes: dict[str, type[Ollama | Anthropic | OpenAICompat]] = {
        "ollama": Ollama, "anthropic": Anthropic}
    cls = classes.get(provider.kind, OpenAICompat)
    return cls(provider)


def ollama_model_installed(model: str, installed: Iterable[str]) -> bool:
    """Is ``model`` among the pulled Ollama models?

    Ollama resolves an untagged name to ``:latest``, so ``qwen3-coder``
    matches only ``qwen3-coder``/``qwen3-coder:latest`` — having some
    other tag pulled does not make the configured name work. A tagged
    name must match exactly.
    """
    names = set(installed)
    if model in names:
        return True
    return ":" not in model and f"{model}:latest" in names


def system_ram_gb() -> float | None:
    """Total physical RAM in GiB, stdlib only; None when unknown."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / (1024 * 1024)
    except (OSError, ValueError, IndexError):
        pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and page_size > 0:
            return pages * page_size / (1024 ** 3)
    except (ValueError, OSError, AttributeError):
        pass
    return None


def suggest_ollama_model(ram_gb: float | None) -> str:
    """A coding model that fits this machine's RAM (quantized weights
    plus context headroom). Unknown RAM gets the safe middle choice."""
    if ram_gb is None:
        return "qwen2.5-coder:7b"
    if ram_gb < 6:
        return "qwen2.5-coder:1.5b"
    if ram_gb < 12:
        return "qwen2.5-coder:7b"
    if ram_gb < 24:
        return "qwen2.5-coder:14b"
    return "qwen3-coder"


def _health_url(provider: Provider) -> str:
    if provider.kind == "ollama":
        return f"{provider.base_url}/api/tags"
    if provider.kind == "anthropic":
        return f"{provider.base_url}/v1/models"
    return f"{provider.base_url}/models"


def health(provider: Provider, live: bool = False,
           opener: Opener | None = None) -> dict[str, Any]:
    """Health of one provider route.

    Ollama is always pinged (it is local). Other providers are only checked
    for configuration unless ``live=True``, which performs a real GET against
    the provider's models endpoint. ``opener`` is a ``urlopen``-compatible
    callable injected by tests so no network is needed.
    """
    result: dict[str, Any] = {
        "name": provider.name,
        "kind": provider.kind,
        "model": provider.model,
        "free": provider.free,
        "configured": provider.configured,
        "key_env": provider.key_env,
        "key_set": bool(provider.api_key) if provider.key_env else None,
        "status": "unknown",
        "detail": "",
        "ready": False,
    }
    if provider.kind != "ollama" and not provider.configured:
        result["status"] = "missing-key"
        result["detail"] = f"no key — set {provider.key_env} (signup: {provider.signup})"
        result["hint"] = hint_for_error(401, provider)
        return result
    if provider.kind != "ollama" and not live:
        result["status"] = "configured"
        result["detail"] = "key set (use --live to verify with the provider)"
        result["ready"] = True
        return result
    # Ollama ping, or a live check for a configured remote provider.
    open_fn = opener or _open_url
    headers: dict[str, str] = {}
    if provider.kind == "anthropic" and provider.api_key:
        headers = {"x-api-key": provider.api_key,
                   "anthropic-version": "2023-06-01"}
    elif provider.api_key:
        headers = {"Authorization": f"Bearer {provider.api_key}"}
    req = urllib.request.Request(_health_url(provider), headers=headers)
    started = time.perf_counter()
    body: bytes | None = None
    try:
        with open_fn(req, timeout=3) as resp:
            status = int(getattr(resp, "status", 200))
            if provider.kind == "ollama" and status == 200:
                try:
                    raw = resp.read()
                    body = raw if isinstance(raw, bytes) else None
                except Exception:
                    body = None  # unreadable body: cannot verify models
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception as e:  # connection refused, DNS, timeout, injected fakes
        result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        result["status"] = "unreachable"
        result["detail"] = f"connection failed: {e}"
        result["hint"] = hint_for_error(None, provider, str(e))
        return result
    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    if status == 200 and provider.kind == "ollama":
        # A running server is not a ready route: if the configured model
        # was never pulled, every chat fails with model-not-found, so
        # doctor must not count it as a ready $0 route.
        installed: list[str] | None = None
        if body is not None:
            try:
                parsed = json.loads(body)
                models = parsed.get("models") if isinstance(parsed, dict) \
                    else None
                if isinstance(models, list):
                    installed = [str(m["name"]) for m in models
                                 if isinstance(m, dict) and m.get("name")]
            except (json.JSONDecodeError, UnicodeDecodeError):
                installed = None
        result["installed_models"] = installed
        if installed is None:
            result["model_installed"] = None
            result["status"] = "running"
            result["detail"] = "reachable (model list unreadable)"
            result["ready"] = True
        elif ollama_model_installed(provider.model, installed):
            result["model_installed"] = True
            result["status"] = "running"
            result["detail"] = f"reachable, model {provider.model} pulled"
            result["ready"] = True
        else:
            result["model_installed"] = False
            result["status"] = "model-missing"
            have = (", ".join(installed[:5])
                    + ("…" if len(installed) > 5 else "")) \
                if installed else "no models pulled yet"
            result["detail"] = (f"running, but model {provider.model} is "
                                f"not pulled ({have})")
            result["hint"] = (f"pull it with `ollama pull {provider.model}`, "
                              "or set a pulled model in config "
                              "(`freeagent6 models`)")
            result["ready"] = False
    elif status == 200:
        result["status"] = "ok"
        result["detail"] = "live check passed"
        result["ready"] = True
    else:
        result["status"] = "error"
        result["detail"] = f"HTTP {status}"
        result["hint"] = hint_for_error(status, provider)
    return result


# Descriptive alias.
provider_health = health
