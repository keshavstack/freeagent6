"""FreeAgent6 CLI: ask, chat, doctor, setup, usage, models, config, sessions,
completions, scan-secrets, demo. Stdlib only; ``--json`` where it makes sense."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import __version__
from .agent import Agent
from .completions import SHELLS, generate
from .config import FREE_MODELS, Config
from .providers import Message, MockProvider, health
from .router import (DAILY_CAPS, AllProvidersFailed, BudgetExceeded, Router,
                     UsageLog)
from .secrets import scan_tree
from .sessions import SessionStore
from .tools import Tools


def _load(args: argparse.Namespace) -> Config:
    """Effective config; per-command --config/--profile beat the global ones."""
    path = getattr(args, "config_file", None) or getattr(args, "config", None)
    profile = getattr(args, "profile_name", None) or getattr(args, "profile", None)
    return Config.load(path, profile=profile)


def _emit_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2))


def _make_agent(args: argparse.Namespace, cfg: Config) -> tuple[Agent, SessionStore | None]:
    """Build an agent, resuming ``--session ID`` history when it exists."""
    store: SessionStore | None = None
    initial: list[Message] | None = None
    session_id = getattr(args, "session", None)
    if session_id:
        store = SessionStore()
        if store.exists(session_id):
            initial = store.load(session_id).messages
    tools = Tools(".", auto_approve=getattr(args, "yes", False),
                  dry_run=getattr(args, "dry_run", False))
    agent = Agent(Router(cfg), tools, max_steps=cfg.max_steps,
                  initial_messages=initial)
    return agent, store


def _save_session(args: argparse.Namespace, agent: Agent,
                  store: SessionStore | None) -> None:
    if store is not None and getattr(args, "session", None):
        store.save(args.session, agent.messages)


def cmd_ask(args: argparse.Namespace) -> int:
    cfg = _load(args)
    agent, store = _make_agent(args, cfg)
    try:
        answer = agent.run(
            " ".join(args.task),
            on_event=lambda e: print(f"[{e}]", file=sys.stderr))
    except (AllProvidersFailed, BudgetExceeded) as e:
        _save_session(args, agent, store)
        if args.json:
            _emit_json({"ok": False, "error": str(e),
                        "hints": getattr(e, "hints", []),
                        "session": args.session, "dry_run": args.dry_run})
        else:
            print(f"error: {e}", file=sys.stderr)
        return 1
    _save_session(args, agent, store)
    if args.json:
        _emit_json({"ok": True, "answer": answer, "session": args.session,
                    "dry_run": args.dry_run, "profile": cfg.profile})
    else:
        print(answer)
    return 0


def cmd_chat(args: argparse.Namespace) -> int:
    cfg = _load(args)
    agent, store = _make_agent(args, cfg)
    resumed = bool(args.session and store is not None and store.exists(args.session))
    print("FreeAgent6 chat — Ctrl-D to exit. Writes/commands ask first."
          + (f" Session: {args.session} ({'resumed' if resumed else 'new'})."
             if args.session else "")
          + (" Dry-run: nothing will be written or executed." if args.dry_run else ""))
    while True:
        try:
            task = input("\nyou> ").strip()
        except EOFError:
            print()
            _save_session(args, agent, store)
            return 0
        except KeyboardInterrupt:
            print()
            _save_session(args, agent, store)
            return 130
        if not task:
            continue
        try:
            print(agent.run(task,
                            on_event=lambda e: print(f"[{e}]", file=sys.stderr)))
        except (AllProvidersFailed, BudgetExceeded) as e:
            print(f"error: {e}", file=sys.stderr)
        _save_session(args, agent, store)


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = _load(args)
    usage = UsageLog(cfg.usage_log)
    providers: list[dict[str, Any]] = []
    for p in cfg.providers:
        info = health(p, live=args.live)
        cap = DAILY_CAPS.get(p.name)
        info.update({"note": p.note, "signup": p.signup,
                     "requests_today": usage.today_requests(p.name),
                     "daily_cap": cap})
        providers.append(info)
    ready_free = sum(1 for i in providers if i["ready"] and i["free"])
    payload = {"version": __version__, "profile": cfg.profile,
               "monthly_budget_usd": cfg.monthly_budget_usd,
               "month_spend_usd": round(usage.month_spend(), 6),
               "ready_free_routes": ready_free, "providers": providers}
    if args.json:
        _emit_json(payload)
        return 0
    print(f"FreeAgent6 {__version__} doctor"
          + (f" (profile: {cfg.profile})" if cfg.profile else ""))
    print(f"Monthly budget guard: ${cfg.monthly_budget_usd:.2f} "
          f"(spent this month: ${usage.month_spend():.4f})")
    for info in providers:
        cap = info["daily_cap"]
        detail = str(info["detail"])
        if info["status"] == "configured":
            detail = (f"key set, {info['requests_today']} requests today"
                      + (f" / ~{cap} free cap" if cap else ""))
        elif info["status"] == "unreachable" and info["kind"] == "ollama":
            detail = "not running (start: ollama serve)"
        print(f"  {info['name']:<11} {'FREE' if info['free'] else 'PAID'}  "
              f"{info['model']:<28} {detail}")
        print(f"  {'':<11} {info['note']}")
        if info.get("hint") and not info["ready"]:
            print(f"  {'':<11} hint: {info['hint']}")
    if ready_free:
        print(f"\n$0 runway: {ready_free} free route(s) ready. Local Ollama never "
              "expires; free tiers reset daily, so long-term $0 coding is "
              "realistic if you stay within daily caps "
              "(router falls back automatically).")
    else:
        print("\nNo free route ready yet. Run `freeagent6 setup`.")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    print("FreeAgent6 setup — legitimate free routes only. You sign up yourself;")
    print("keys go in your shell environment, never in this repo.\n")
    steps = [
        ("1. Ollama (best: unlimited, offline, no account)",
         "Install from https://ollama.com/download, then:\n"
         "     ollama pull qwen3-coder && ollama serve"),
        ("2. Gemini free tier (no card)",
         "Get a key at https://aistudio.google.com/apikey then:\n"
         "     export GEMINI_API_KEY=your-key-here"),
        ("3. Groq free plan (no card)",
         "Get a key at https://console.groq.com/keys then:\n"
         "     export GROQ_API_KEY=your-key-here"),
        ("4. OpenRouter :free models (no card)",
         "Get a key at https://openrouter.ai/keys then:\n"
         "     export OPENROUTER_API_KEY=your-key-here"),
        ("5. Optional: your own Anthropic key (paid, budget-capped)",
         "     export ANTHROPIC_API_KEY=your-key-here\n"
         "     export FREEAGENT6_MONTHLY_BUDGET_USD=5"
         "   # hard cap; default 0 = never called"),
    ]
    for title, body in steps:
        print(title)
        print(body)
        if not args.non_interactive:
            try:
                input("   Press Enter when done (or to skip)... ")
            except EOFError:
                print()
                break
        print()
    print("Verify with: freeagent6 doctor")
    print("Provider details and verified free-tier limits: docs/providers.md")
    return 0


def cmd_usage(args: argparse.Namespace) -> int:
    cfg = _load(args)
    usage = UsageLog(cfg.usage_log)
    summary = usage.summary()
    by_provider = summary["by_provider"]
    for p in cfg.providers:  # show configured routes even with zero usage
        by_provider.setdefault(p.name, {
            "requests": 0, "requests_today": usage.today_requests(p.name),
            "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
            "cost_usd": 0.0})
    payload = {**summary, "monthly_budget_usd": cfg.monthly_budget_usd,
               "profile": cfg.profile}
    if args.json:
        _emit_json(payload)
        return 0
    print(f"Month {summary['month']}: {summary['requests']} requests, "
          f"{summary['total_tokens']} tokens "
          f"({summary['input_tokens']} in / {summary['output_tokens']} out), "
          f"est. cost ${summary['estimated_cost_usd']:.4f} "
          f"/ budget ${cfg.monthly_budget_usd:.2f}")
    for name, s in sorted(by_provider.items()):
        print(f"  {name}: {s['requests_today']} requests today, "
              f"{s['requests']} this month, {s['total_tokens']} tokens, "
              f"est. cost ${s['cost_usd']:.4f}")
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    cfg = _load(args)
    catalog = FREE_MODELS
    if args.provider:
        if args.provider not in catalog:
            raise ValueError(
                f"no free-model catalog for {args.provider!r}; known providers: "
                + ", ".join(sorted(catalog))
                + " (anthropic has no free API tier)")
        catalog = {args.provider: catalog[args.provider]}
    configured = {p.name: p.model for p in cfg.providers}
    payload = {"providers": {
        name: {"configured_model": configured.get(name), "models": models}
        for name, models in catalog.items()}}
    if args.json:
        _emit_json(payload)
        return 0
    print("Free ($0) models by provider:")
    for name, models in catalog.items():
        current = configured.get(name)
        print(f"\n{name}" + (f" (configured: {current})" if current else ""))
        for m in models:
            marker = "*" if m["model"] == current else " "
            print(f"  {marker} {m['model']:<28} {m['note']}")
    print("\nOverride a model in freeagent6.json under provider_overrides.")
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    cfg = _load(args)
    payload = cfg.to_public_dict()  # key_set booleans only, never key values
    if args.json:
        _emit_json(payload)
        return 0
    print(f"Profile: {cfg.profile or '(none)'}"
          + (f"  available: {', '.join(cfg.profiles)}" if cfg.profiles else ""))
    print(f"Monthly budget guard: ${cfg.monthly_budget_usd:.2f}")
    print(f"Max agent steps: {cfg.max_steps}")
    print(f"Usage log: {cfg.usage_log}")
    print("Providers (in fallback order):")
    for p in cfg.providers:
        key = "no key needed" if p.key_env is None else (
            f"{p.key_env}={'set' if p.api_key else 'not set'}")
        print(f"  {p.name:<11} {'FREE' if p.free else 'PAID'}  {p.model:<28} "
              f"{p.base_url}  [{key}]")
    return 0


def cmd_sessions(args: argparse.Namespace) -> int:
    sessions = SessionStore().list()
    if args.json:
        _emit_json({"sessions": sessions})
        return 0
    if not sessions:
        print("No saved sessions yet. Start one: "
              "freeagent6 ask --session my-session \"...\"")
        return 0
    print("Saved sessions (most recent first):")
    for s in sessions:
        print(f"  {s['id']:<24} {s['messages']:>3} messages  {s['title']}")
    print("\nResume with: freeagent6 ask --session <id> \"...\" "
          "or freeagent6 chat --session <id>")
    return 0


def cmd_completions(args: argparse.Namespace) -> int:
    sys.stdout.write(generate(args.shell))
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    findings = scan_tree(args.path)
    if findings:
        print("SECRET SCAN FAILED:")
        print("\n".join(findings))
        return 1
    print("Secret scan clean: no API keys/tokens/env files found.")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Offline demo with a mock provider — no key, no network."""
    script = [
        'I will create hello.py for you.\n```tool\n'
        '{"tool": "write_file", "args": {"path": "hello.py", '
        '"content": "print(\'hello from FreeAgent6\')\\n"}}\n```',
        "Done — created hello.py. Run it with: python3 hello.py",
    ]
    cfg = Config.load(None)
    router = Router(cfg, client_factory=lambda p: MockProvider(script))
    agent = Agent(router, Tools(".", confirm=lambda prompt: True),
                  include_context=False)
    print(agent.run("create hello.py that prints a greeting",
                    on_event=lambda e: print(f"[{e}]")))
    return 0


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", dest="config_file", default=None,
                   help="path to freeagent6.json")
    p.add_argument("--profile", dest="profile_name", default=None,
                   help="config profile name (or FREEAGENT6_PROFILE)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="freeagent6",
        description="Claude-class AI coding for $0 — free forever with local models and free tiers.")
    ap.add_argument("--version", action="version",
                    version=f"freeagent6 {__version__}")
    ap.add_argument("--config", default=None, help="path to freeagent6.json")
    ap.add_argument("--profile", default=None,
                    help="config profile name (or FREEAGENT6_PROFILE)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ask", help="one-shot agent task")
    p.add_argument("task", nargs="+")
    p.add_argument("--yes", action="store_true",
                   help="auto-approve writes/commands")
    p.add_argument("--session", default=None,
                   help="resume/save this named session")
    p.add_argument("--dry-run", action="store_true",
                   help="show diffs; write nothing, run no shell commands")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_ask)

    p = sub.add_parser("chat", help="interactive agent chat")
    p.add_argument("--yes", action="store_true",
                   help="auto-approve writes/commands")
    p.add_argument("--session", default=None,
                   help="resume/save this named session")
    p.add_argument("--dry-run", action="store_true",
                   help="show diffs; write nothing, run no shell commands")
    _common(p)
    p.set_defaults(fn=cmd_chat)

    p = sub.add_parser("doctor", help="check free routes and $0 runway")
    p.add_argument("--live", action="store_true",
                   help="also ping remote providers (Ollama is always pinged)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("setup", help="guided legitimate free signups")
    p.add_argument("--non-interactive", action="store_true")
    p.set_defaults(fn=cmd_setup)

    p = sub.add_parser("usage", help="spend, token and quota usage")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_usage)

    p = sub.add_parser("models", help="list free ($0) models per provider")
    p.add_argument("--provider", default=None, help="only this provider")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_models)

    p = sub.add_parser("config", help="show effective config (never key values)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_config)

    p = sub.add_parser("sessions", help="list saved conversation sessions")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_sessions)

    p = sub.add_parser("completions", help="print shell completion script")
    p.add_argument("shell", choices=SHELLS)
    p.set_defaults(fn=cmd_completions)

    p = sub.add_parser("scan-secrets", help="scan tree for leaked keys")
    p.add_argument("path", nargs="?", default=".")
    p.set_defaults(fn=cmd_scan)

    sub.add_parser("demo", help="offline mock demo, no key needed") \
        .set_defaults(fn=cmd_demo)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result: int = args.fn(args)
        return result
    except (AllProvidersFailed, BudgetExceeded, ValueError,
            FileNotFoundError) as e:
        if getattr(args, "json", False):
            _emit_json({"ok": False, "error": str(e),
                        "hints": getattr(e, "hints", [])})
        else:
            print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
