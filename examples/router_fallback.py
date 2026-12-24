"""Offline example: automatic fallback when a provider rate-limits (429).

The first provider always fails with HTTP 429; the router moves to the
next route automatically. Run from the repo root:

    PYTHONPATH=. python3 examples/router_fallback.py
"""
from freeagent6.config import Config, Provider
from freeagent6.providers import MockProvider
from freeagent6.router import Router


def main() -> None:
    cfg = Config.load(None)
    # Two keyless routes are enough for the demo.
    cfg.providers = [
        Provider("route-a", "openai", "http://localhost:9", "m", None, True),
        Provider("route-b", "openai", "http://localhost:9", "m", None, True),
    ]
    clients = iter([MockProvider(fail_first=99),
                    MockProvider(["Answered by the fallback route."])])
    router = Router(cfg, client_factory=lambda p: next(clients))
    reply = router.chat(
        [{"role": "user", "content": "say hello"}],
        on_fallback=lambda name, err: print(f"fallback after {name}: {err}"))
    print(reply.text)
    print(f"provider={reply.provider} model={reply.model} "
          f"tokens={reply.total_tokens} cost=$0.00")


if __name__ == "__main__":
    main()
