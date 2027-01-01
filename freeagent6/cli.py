"""FreeAgent6 CLI: ask, chat, review, test, explain, init, commit-msg,
todo, changelog, check, stats, map, templates, doctor, setup, usage, models,
config, sessions, completions, scan-secrets, demo. Stdlib only."""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import __version__
from .agent import Agent
from .checkpoints import CheckpointError, CheckpointStore
from .completions import SHELLS, generate
from .config import (
    FREE_MODELS,
    Config,
    Provider,
    check_portable_config,
    diff_configs,
    exportable_config,
    read_raw_config,
)
from .offline import (
    MARKERS,
    generate_changelog,
    render_stats_markdown,
    render_todos_markdown,
    repo_stats,
    run_checks,
    scan_todos,
)
from .project import (
    generate_commit_message,
    git_diff,
    init_project,
    load_context_files,
    review_diff,
    run_tests,
)
from .providers import (
    Message,
    MockProvider,
    health,
    suggest_ollama_model,
    system_ram_gb,
)
from .repomap import render_map_markdown, render_map_text, repo_map
from .router import (
    DAILY_CAPS,
    AllProvidersFailed,
    BudgetExceeded,
    Router,
    UsageLog,
    budget_alert,
    quota_reset_info,
    quota_status,
)
from .search import render_search_text, search_code
from .secrets import scan_tree
from .sessions import (
    SessionStore,
    export_session,
    import_session,
    prune_sessions,
    rename_session,
)
from .templates import apply_template, get_template, list_templates
from .tools import Tools


def _load(args: argparse.Namespace) -> Config:
    """Effective config; per-command --config/--profile beat the global ones.

    An explicitly passed --config must exist and be a file: silently
    falling back to defaults when the user named a config (typo'd
    path, a directory) would run with different providers/budget than
    they asked for. The default search (no --config) is unchanged.
    """
    path = getattr(args, "config_file", None) or getattr(args, "config", None)
    if path:
        named = Path(path)
        if named.is_dir():
            raise ValueError(
                f"--config path is a directory, not a file: {path}")
        if not named.is_file():
            raise ValueError(f"no such config file: {path} "
                             "(passed via --config)")
    profile = getattr(args, "profile_name", None) or getattr(args, "profile", None)
    return Config.load(path, profile=profile)


def _emit_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2))


def _quota_line(quota: dict[str, Any]) -> str:
    """One human line: when the daily free-quota counter resets.

    Both clocks, because they answer different questions: local
    midnight is when FreeAgent6's own daily-cap counter resets;
    the UTC time is what to compare against providers that reset
    their free tiers at UTC midnight.
    """
    local = str(quota["resets_at_local"]).replace("T", " ")[:16]
    utc = str(quota["resets_at_utc"]).replace("T", " ")[:16]
    seconds = int(quota["seconds_until_reset"])
    hours, minutes = divmod(seconds // 60, 60)
    wait = f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"
    return (f"Daily free-quota counter resets {local} "
            f"{quota['timezone']} ({utc} UTC), in {wait}. "
            "Caps are counted by local date; a provider's own reset "
            "may differ.")


def _make_agent(args: argparse.Namespace, cfg: Config) -> tuple[Agent, SessionStore | None]:
    """Build an agent, resuming ``--session ID`` history when it exists."""
    store: SessionStore | None = None
    initial: list[Message] | None = None
    session_id = getattr(args, "session", None)
    if session_id:
        store = SessionStore()
        if store.exists(session_id):
            initial = store.load(session_id).messages
    if getattr(args, "map", False):
        outline = repo_map(".")
        note = {"role": "user", "content":
                "Repo map (compact outline, generated offline):\n\n"
                + render_map_text(outline)}
        initial = [note, *(initial or [])]
        print(f"[map: {outline['total_files']} file(s), "
              f"{outline['total_symbols']} symbol(s), "
              f"~{outline['estimated_tokens']} tokens estimated]",
              file=sys.stderr)
    patterns = getattr(args, "context", None) or []
    if patterns:
        ctx = load_context_files(
            patterns,
            max_chars=getattr(args, "context_max_chars", 60_000) or 60_000,
            exclude=getattr(args, "context_exclude", None) or [])
        note = {"role": "user", "content":
                "Context files the user attached:\n\n" + ctx["text"]}
        initial = [note, *(initial or [])]
        print(f"[context: {len(ctx['files'])} file(s), {ctx['chars']} chars, "
              f"~{ctx['estimated_tokens']} tokens estimated"
              + (", truncated to budget" if ctx["truncated"] else "") + "]",
              file=sys.stderr)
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
    if args.stream and args.json:
        print("error: --stream and --json cannot be combined", file=sys.stderr)
        return 2
    task = " ".join(args.task)
    if getattr(args, "stdin", False):
        piped = sys.stdin.read()
        if not piped.strip():
            print("error: --stdin given but stdin was empty", file=sys.stderr)
            return 2
        task = (task + "\n\n" if task else "") + \
            "Input piped on stdin:\n\n" + piped[:100_000]
    if not task.strip():
        print("error: give a task, or pipe one with --stdin", file=sys.stderr)
        return 2
    if getattr(args, "template", None):
        task = apply_template(args.template, task)
    try:
        answer = agent.run(
            task,
            on_token=(lambda tok: print(tok, end="", flush=True))
            if args.stream else None,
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
                    "dry_run": args.dry_run, "profile": cfg.profile,
                    "template": getattr(args, "template", None)})
    elif args.stream:
        print()  # tokens already printed as they arrived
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
        if task in ("/help", "/compact", "/exit", "/quit",
                    "/undo", "/redo"):
            if task == "/help":
                print("Commands: /compact (shrink history), /undo, /redo, "
                      "/exit. Anything else is sent to the agent.")
            elif task in ("/undo", "/redo"):
                store_cp = CheckpointStore(".")
                try:
                    done = (store_cp.undo() if task == "/undo"
                            else store_cp.redo())
                    for item in done:
                        print(f"{task[1:]}: {item['label']} "
                              f"({', '.join(item['files'])})")
                except CheckpointError as e:
                    print(f"error: {e}", file=sys.stderr)
            elif task == "/compact":
                changed = agent.compact(max_chars=1)
                print(f"History compacted ({len(agent.messages)} messages)."
                      if changed else "History is already compact.")
                _save_session(args, agent, store)
            else:
                _save_session(args, agent, store)
                return 0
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
    quota = quota_status(usage, [p.name for p in cfg.providers])
    providers: list[dict[str, Any]] = []
    for p in cfg.providers:
        info = health(p, live=args.live)
        cap = DAILY_CAPS.get(p.name)
        info.update({"note": p.note, "signup": p.signup,
                     "requests_today": usage.today_requests(p.name),
                     "daily_cap": cap,
                     "remaining_today":
                         quota["providers"][p.name]["remaining_today"],
                     "cap_reached":
                         quota["providers"][p.name]["cap_reached"]})
        providers.append(info)
    ready_free = sum(1 for i in providers if i["ready"] and i["free"])
    alert = budget_alert(usage.month_spend(), cfg.monthly_budget_usd,
                         cfg.budget_alert_usd)
    # Local-model guidance sized to this machine, so "install Ollama"
    # advice never recommends a model the RAM cannot hold.
    ram_gb = system_ram_gb()
    suggested = suggest_ollama_model(ram_gb)
    ollama_info = next((i for i in providers if i["kind"] == "ollama"), None)
    guidance = None
    if ollama_info is not None:
        guidance = {
            "ram_gb": round(ram_gb, 1) if ram_gb is not None else None,
            "suggested_model": suggested,
            "pull_command": f"ollama pull {suggested}",
            "configured_model": ollama_info["model"],
            "model_installed": ollama_info.get("model_installed"),
        }
    payload = {"ok": ready_free > 0, "version": __version__,
               "profile": cfg.profile,
               "monthly_budget_usd": cfg.monthly_budget_usd,
               "budget_alert_usd": cfg.budget_alert_usd,
               "alert": alert,
               "month_spend_usd": round(usage.month_spend(), 6),
               "ready_free_routes": ready_free, "providers": providers,
               "quota": quota,
               "quota_reset": quota_reset_info(),
               "ollama_guidance": guidance}
    if args.json:
        _emit_json(payload)
        # Scripts/CI can gate on this: 0 = a $0 route is ready,
        # 1 = no free route ready (payload above says why).
        return 0 if ready_free else 1
    print(f"FreeAgent6 {__version__} doctor"
          + (f" (profile: {cfg.profile})" if cfg.profile else ""))
    print(f"Monthly budget guard: ${cfg.monthly_budget_usd:.2f} "
          f"(spent this month: ${usage.month_spend():.4f})")
    print(_quota_line(quota))
    if alert:
        print(f"WARNING: {alert['message']}", file=sys.stderr)
    for info in providers:
        cap = info["daily_cap"]
        detail = str(info["detail"])
        if info["status"] == "configured":
            detail = (f"key set, {info['requests_today']} requests today"
                      + (f" / ~{cap} free cap "
                         f"({info['remaining_today']} left)"
                         if cap else ""))
        elif info["status"] == "unreachable" and info["kind"] == "ollama":
            detail = "not running (start: ollama serve)"
        latency = info.get("latency_ms")
        suffix = f" ({latency:.0f} ms)" if isinstance(latency, (int, float)) else ""
        print(f"  {info['name']:<11} {'FREE' if info['free'] else 'PAID'}  "
              f"{info['model']:<28} {detail}{suffix}")
        print(f"  {'':<11} {info['note']}")
        if info.get("hint") and not info["ready"]:
            print(f"  {'':<11} hint: {info['hint']}")
        if info["kind"] == "ollama" and not info["ready"] and guidance:
            ram = (f"~{guidance['ram_gb']:.0f} GB RAM"
                   if guidance["ram_gb"] is not None else "unknown RAM")
            print(f"  {'':<11} guidance: this machine has {ram}; a coding "
                  f"model that fits: {suggested} "
                  f"(`ollama pull {suggested}`)")
    if args.fix:
        print("\nFix suggestions:")
        for info in providers:
            if not info["ready"]:
                print(f"  - {info['name']}: {info.get('hint') or info['detail']}")
        state_dir = Path(cfg.usage_log).parent
        state_dir.mkdir(parents=True, exist_ok=True)
        print(f"  - ensured local state directory exists: {state_dir}/")
        if not Path("freeagent6.json").is_file():
            print("  - no freeagent6.json here; run `freeagent6 init` to "
                  "create project config + AGENTS.md")
        if ready_free == 0:
            print("  - fastest $0 route: install Ollama, then "
                  f"`ollama pull {suggested} && ollama serve` "
                  "(model sized to this machine's RAM)")
    reset: dict[str, Any] = payload["quota_reset"]  # type: ignore[assignment]
    print(f"Daily quota counter resets {reset['local_reset_at']} "
          f"({reset['timezone']}); providers reset in their own timezone.")
    if ready_free:
        print(f"\n$0 runway: {ready_free} free route(s) ready. Local Ollama never "
              "expires; free tiers reset daily, so long-term $0 coding is "
              "realistic if you stay within daily caps "
              "(router falls back automatically).")
    else:
        print("\nNo free route ready yet. Run `freeagent6 setup`.")
    return 0 if ready_free else 1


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


def _usage_alert(args: argparse.Namespace, cfg: Config,
                 usage: UsageLog) -> dict[str, Any] | None:
    """Budget warning for this month; --alert-usd beats config."""
    alert_usd = getattr(args, "alert_usd", None)
    if alert_usd is None:
        alert_usd = cfg.budget_alert_usd
    if alert_usd is not None and (not math.isfinite(alert_usd)
                                  or alert_usd < 0):
        raise ValueError("--alert-usd must be a finite number >= 0")
    return budget_alert(usage.month_spend(month=args.month),
                        cfg.monthly_budget_usd, alert_usd)


def cmd_usage(args: argparse.Namespace) -> int:
    cfg = _load(args)
    usage = UsageLog(cfg.usage_log)
    alert = _usage_alert(args, cfg, usage)
    if args.format == "csv" or args.export:
        text = usage.export_csv(month=args.month)
        if args.export:
            Path(args.export).write_text(text)
            print(f"Wrote usage export to {args.export} "
                  f"({max(0, len(text.splitlines()) - 1)} rows).")
        else:
            sys.stdout.write(text)
        if alert:  # keep CSV on stdout pure; warn on stderr
            print(f"WARNING: {alert['message']}", file=sys.stderr)
        return 0
    quota = quota_status(usage, [p.name for p in cfg.providers])
    if args.days:
        rows = usage.daily(args.days)
        if args.json:
            _emit_json({"days": rows, "profile": cfg.profile,
                        "alert": alert, "quota": quota})
            return 0
        if alert:
            print(f"WARNING: {alert['message']}", file=sys.stderr)
        print(f"Last {args.days} day(s):")
        for row in rows:
            bar = "#" * min(40, row["requests"])
            print(f"  {row['date']}  {row['requests']:>4} req  "
                  f"{row['total_tokens']:>8} tok  "
                  f"${row['cost_usd']:.4f}  {bar}")
        print(_quota_line(quota))
        return 0
    summary = usage.summary(month=args.month)
    by_provider = summary["by_provider"]
    for p in cfg.providers:  # show configured routes even with zero usage
        by_provider.setdefault(p.name, {
            "requests": 0, "requests_today": 0, "attempts": 0,
            "attempts_today": usage.today_requests(p.name),
            "failures": 0, "success_rate": None, "avg_latency_ms": None,
            "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
            "cost_usd": 0.0})
    for name, bucket in by_provider.items():
        # Daily-cap state rides along per provider, so scripts do not
        # have to join two objects to answer "how much free quota is
        # left on this route today?".
        state = quota["providers"].get(name)
        if state is None:
            cap = DAILY_CAPS.get(name)
            used = usage.today_requests(name)
            state = {"requests_today": used, "daily_cap": cap,
                     "remaining_today": (max(0, cap - used)
                                         if cap is not None else None),
                     "cap_reached": cap is not None and used >= cap}
        bucket.update({"daily_cap": state["daily_cap"],
                       "remaining_today": state["remaining_today"],
                       "cap_reached": state["cap_reached"]})
    forecast = usage.forecast(month=args.month) if args.forecast else None
    payload = {**summary, "monthly_budget_usd": cfg.monthly_budget_usd,
               "budget_alert_usd": cfg.budget_alert_usd,
               "alert": alert, "profile": cfg.profile,
               "forecast": forecast, "quota": quota,
               "quota_reset": quota_reset_info()}
    if args.json:
        _emit_json(payload)
        return 0
    print(f"Month {summary['month']}: {summary['requests']} requests, "
          f"{summary['total_tokens']} tokens "
          f"({summary['input_tokens']} in / {summary['output_tokens']} out), "
          f"est. cost ${summary['estimated_cost_usd']:.4f} "
          f"/ budget ${cfg.monthly_budget_usd:.2f}")
    for name, s in sorted(by_provider.items()):
        cap_note = ""
        if s.get("daily_cap") is not None:
            cap_note = (f" (~{s['daily_cap']}/day free cap, "
                        f"{s['remaining_today']} left today"
                        + (", cap reached" if s["cap_reached"] else "")
                        + ")")
        extra = ""
        if s.get("attempts"):
            rate = (f"{100 * s['success_rate']:.0f}% success"
                    if s.get("success_rate") is not None else "no attempts")
            latency = (f", avg {s['avg_latency_ms']:.0f} ms"
                       if s.get("avg_latency_ms") is not None else "")
            extra = f" [{s['attempts']} attempt(s), {rate}{latency}]"
        print(f"  {name}: {s['requests_today']} requests today"
              f"{cap_note}, "
              f"{s['requests']} this month, {s['total_tokens']} tokens, "
              f"est. cost ${s['cost_usd']:.4f}{extra}")
    print(_quota_line(quota))
    if forecast:
        print(f"Forecast: ${forecast['spend_so_far_usd']:.4f} over "
              f"{forecast['days_elapsed']}/{forecast['days_in_month']} "
              f"days -> ~${forecast['projected_month_end_usd']:.4f} by "
              "month end at this pace (straight-line estimate; one "
              "heavy day skews it).")
        if (cfg.monthly_budget_usd > 0
                and forecast["projected_month_end_usd"]
                > cfg.monthly_budget_usd):
            print("WARNING: at this pace you will hit the "
                  f"${cfg.monthly_budget_usd:.2f} budget guard before "
                  "month end; free routes keep working either way.",
                  file=sys.stderr)
    if alert:
        print(f"WARNING: {alert['message']}", file=sys.stderr)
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
    chosen = [name for name, on in (("--export", args.export),
                                    ("--import", args.import_path),
                                    ("--diff", args.diff),
                                    ("--check", args.check),
                                    ("--profiles", args.profiles)) if on]
    if len(chosen) > 1:
        print(f"error: {' and '.join(chosen)} cannot be combined",
              file=sys.stderr)
        return 2
    source = getattr(args, "config_file", None) or getattr(args, "config", None)
    if args.diff:
        # Compare before importing: "what would change on this machine?"
        # Both sides are secret-checked first, because a diff prints
        # values and must never become a key-leak channel.
        mine = exportable_config(source)
        theirs = check_portable_config(
            read_raw_config(args.diff, required=True))
        result = diff_configs(mine, theirs)
        if args.json:
            _emit_json({"ok": result["identical"], **result})
        elif result["identical"]:
            print(f"Configs are identical ({args.diff} matches yours).")
        else:
            print(f"Differences (yours -> {args.diff}):")
            for row in result["added"]:
                print(f"  + {row['key']} = {row['value']!r}  (only there)")
            for row in result["removed"]:
                print(f"  - {row['key']} = {row['value']!r}  (only yours)")
            for row in result["changed"]:
                print(f"  ~ {row['key']}: {row['from']!r} -> {row['to']!r}")
            print("Apply with: freeagent6 config --import "
                  f"{args.diff} --force")
        return 0 if result["identical"] else 1
    if args.export:
        # Whole config file (all profiles); key values can never be in
        # it, and secret-looking values are refused before writing.
        data = exportable_config(source)
        target = Path(args.export)
        if target.exists() and not args.force:
            print(f"error: {target} already exists (use --force to "
                  "overwrite)", file=sys.stderr)
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2) + "\n")
        if args.json:
            _emit_json({"ok": True, "exported": str(target),
                        "providers": data.get("providers", []),
                        "profiles": sorted(data.get("profiles", {}))})
        else:
            print(f"Exported config to {target} (no key values; keys "
                  "stay in environment variables).")
        return 0
    if args.import_path:
        # Handled before _load so importing can replace a broken config.
        try:
            data = json.loads(
                Path(args.import_path).read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"error: cannot read config import: {e}", file=sys.stderr)
            return 1
        data = check_portable_config(data)
        target = Path(source) if source else Path("freeagent6.json")
        if Path(args.import_path).resolve() == target.resolve():
            print("error: import source and destination are the same file",
                  file=sys.stderr)
            return 1
        if target.exists() and not args.force:
            print(f"error: {target} already exists (use --force to "
                  "overwrite)", file=sys.stderr)
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2) + "\n")
        if args.json:
            _emit_json({"ok": True, "imported": str(target),
                        "providers": data.get("providers", []),
                        "profiles": sorted(data.get("profiles", {}))})
        else:
            print(f"Imported config to {target}. Set any API keys in "
                  "your environment, then run `freeagent6 doctor`.")
        return 0
    cfg = _load(args)
    if args.profiles:
        payload = {"active": cfg.profile, "profiles": cfg.profiles}
        if args.json:
            _emit_json(payload)
        elif cfg.profiles:
            for name in cfg.profiles:
                marker = "*" if name == cfg.profile else " "
                print(f"  {marker} {name}")
        else:
            print("No profiles defined (add a 'profiles' object to "
                  "freeagent6.json; `freeagent6 init` creates offline + "
                  "free-cloud).")
        return 0
    if args.check:
        problems: list[str] = []
        if not cfg.providers:
            problems.append("no providers configured")
        for warning in cfg.warnings:
            problems.append(f"warning: {warning}")
        if args.json:
            _emit_json({"ok": not problems, "problems": problems,
                        "providers": [p.name for p in cfg.providers],
                        "profile": cfg.profile})
        elif problems:
            print("Config check found problems:")
            for problem in problems:
                print(f"  - {problem}")
        else:
            print(f"Config OK: {len(cfg.providers)} provider(s), "
                  f"budget ${cfg.monthly_budget_usd:.2f}, "
                  f"max_steps {cfg.max_steps}"
                  + (f", profile {cfg.profile}" if cfg.profile else "") + ".")
        return 1 if problems else 0
    payload = cfg.to_public_dict()  # key_set booleans only, never key values
    if args.json:
        _emit_json(payload)
        return 0
    print(f"Profile: {cfg.profile or '(none)'}"
          + (f"  available: {', '.join(cfg.profiles)}" if cfg.profiles else ""))
    print(f"Monthly budget guard: ${cfg.monthly_budget_usd:.2f}")
    if cfg.budget_alert_usd is not None:
        print(f"Budget alert at: ${cfg.budget_alert_usd:.2f} month spend")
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
    store = SessionStore()
    if getattr(args, "new_id", None) and args.action != "rename":
        message = (f"sessions {args.action} takes no second argument "
                   f"({args.new_id!r}); only rename takes OLD and NEW")
        if args.json:
            _emit_json({"ok": False, "error": message})
        else:
            print(f"error: {message}", file=sys.stderr)
        return 2
    if args.action == "rename":
        # Both spellings work: `rename OLD NEW` and `rename OLD --as NEW`.
        new_id = args.new_id or args.as_id
        if args.new_id and args.as_id and args.new_id != args.as_id:
            message = ("sessions rename got two different new ids "
                       f"({args.new_id!r} and --as {args.as_id!r})")
            if args.json:
                _emit_json({"ok": False, "error": message})
            else:
                print(f"error: {message}", file=sys.stderr)
            return 2
        if not args.session_id or not new_id:
            message = ("sessions rename needs OLD and NEW session ids "
                       "(rename OLD NEW, or rename OLD --as NEW)")
            if args.json:
                _emit_json({"ok": False, "error": message})
            else:
                print(f"error: {message}", file=sys.stderr)
            return 2
        # Missing/corrupt source, existing target, same id, and invalid
        # ids raise ValueError/FileNotFoundError, which main() renders
        # as {"ok": false, "error": ...} under --json like other
        # commands.
        renamed = rename_session(store, args.session_id, new_id)
        if args.json:
            # Each spelling keeps its original JSON shape.
            if args.as_id and not args.new_id:
                _emit_json({"ok": True,
                            "renamed_from": args.session_id,
                            "session": renamed.summary()})
            else:
                _emit_json({"ok": True, "from": args.session_id,
                            "to": new_id})
        else:
            print(f"Renamed session {args.session_id} to {new_id} "
                  f"({len(renamed.messages)} messages preserved).")
        return 0
    if args.action == "show":
        if not args.session_id:
            print("error: sessions show needs a session id", file=sys.stderr)
            return 2
        session = store.load(args.session_id)
        if args.json:
            _emit_json(session.to_dict())
            return 0
        for m in session.messages:
            print(f"{m['role']}: {m['content'][:500]}")
        return 0
    if args.action == "delete":
        if not args.session_id:
            print("error: sessions delete needs a session id", file=sys.stderr)
            return 2
        path = store.path_for(args.session_id)
        if not path.is_file():
            print(f"error: no such session: {args.session_id}",
                  file=sys.stderr)
            return 1
        if not args.yes:
            try:
                answer = input(f"Delete session {args.session_id}? [y/N] ")
            except EOFError:
                answer = ""
            if answer.strip().lower() not in ("y", "yes"):
                print("Kept.")
                return 0
        path.unlink()
        print(f"Deleted session {args.session_id}.")
        return 0
    if args.action == "export":
        if not args.session_id:
            print("error: sessions export needs a session id",
                  file=sys.stderr)
            return 2
        payload = export_session(store, args.session_id)
        text = json.dumps(payload, indent=2) + "\n"
        if args.output:
            Path(args.output).write_text(text)
            print(f"Exported session {args.session_id} to {args.output} "
                  "(messages only, no keys).")
        else:
            print(text, end="")
        return 0
    if args.action == "import":
        if not args.session_id:
            print("error: sessions import needs a file path",
                  file=sys.stderr)
            return 2
        try:
            payload = json.loads(Path(args.session_id).read_text())
        except (OSError, json.JSONDecodeError) as e:
            print(f"error: cannot read session export: {e}",
                  file=sys.stderr)
            return 1
        session = import_session(store, payload, new_id=args.as_id,
                                 overwrite=args.force)
        print(f"Imported session {session.id} "
              f"({len(session.messages)} messages). Resume with: "
              f"freeagent6 chat --session {session.id}")
        return 0
    if args.action == "prune":
        removed = prune_sessions(store, keep=args.keep)
        if args.json:
            _emit_json({"removed": removed, "kept": args.keep})
        elif removed:
            print(f"Pruned {len(removed)} session(s): "
                  + ", ".join(removed))
        else:
            print("Nothing to prune.")
        return 0
    sessions = store.list()
    corrupt = store.corrupt()
    if args.json:
        _emit_json({"sessions": sessions, "corrupt": corrupt})
        return 0
    if not sessions and not corrupt:
        print("No saved sessions yet. Start one: "
              "freeagent6 ask --session my-session \"...\"")
        return 0
    if sessions:
        print("Saved sessions (most recent first):")
        for s in sessions:
            print(f"  {s['id']:<24} {s['messages']:>3} messages  "
                  f"{s.get('chars', 0):>7} chars  {s['title']}")
        print("\nResume with: freeagent6 ask --session <id> \"...\" "
              "or freeagent6 chat --session <id>")
    for bad in corrupt:
        print(f"warning: {bad['error']}; it is left untouched — "
              "fix it, or "
              f"delete it with: freeagent6 sessions delete {bad['id']} "
              "--yes", file=sys.stderr)
    return 0


_COMPLETION_PATHS = {
    "bash": Path.home() / ".local/share/bash-completion/completions/freeagent6",
    "zsh": Path.home() / ".zsh/completions/_freeagent6",
    "fish": Path.home() / ".config/fish/completions/freeagent6.fish",
}


def cmd_completions(args: argparse.Namespace) -> int:
    script = generate(args.shell)
    if args.install:
        target = _COMPLETION_PATHS[args.shell]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(script)
        print(f"Installed {args.shell} completions to {target}.")
        if args.shell == "zsh":
            print("Ensure ~/.zsh/completions is in your fpath, then restart "
                  "zsh or run compinit.")
        return 0
    sys.stdout.write(script)
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    findings = scan_tree(args.path)
    if findings:
        print("SECRET SCAN FAILED:")
        print("\n".join(findings))
        return 1
    print("Secret scan clean: no API keys/tokens/env files found.")
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    report = init_project(args.path, force=args.force)
    if args.json:
        _emit_json({"ok": True, **report})
        return 0
    for rel in report["created"]:
        print(f"  created {rel}")
    for rel in report["skipped"]:
        print(f"  kept existing {rel} (use --force to overwrite)")
    print("Next: edit AGENTS.md, run `freeagent6 doctor`, then "
          "`freeagent6 ask \"explain this project\"`.")
    return 0


def cmd_commit_msg(args: argparse.Namespace) -> int:
    cfg = _load(args)
    diff = git_diff(".", staged=not args.unstaged)
    router = None if args.offline else Router(cfg)
    message = generate_commit_message(diff, router=router)
    if args.json:
        _emit_json({"ok": True, "message": message,
                    "staged": not args.unstaged})
    else:
        print(message)
    return 0


EXPLAIN_MAX_BYTES = 200_000


def build_explain_prompt(path: str, content: str,
                         focus: str | None = None) -> list[Message]:
    """Messages for `explain`: file content in, plain-language tour out."""
    ask = (f"Explain the file `{path}` for a developer seeing it first "
           "time: what it does, its main parts, how data flows through "
           "it, and anything surprising or risky. Be concrete and brief.")
    if focus:
        ask += f" Focus especially on: {focus}"
    return [
        {"role": "system",
         "content": "You are a senior engineer explaining code clearly."},
        {"role": "user", "content": f"{ask}\n\n```\n{content}\n```"},
    ]


def cmd_explain(args: argparse.Namespace) -> int:
    cfg = _load(args)
    path = Path(args.file)
    if not path.is_file():
        print(f"error: no such file: {args.file}", file=sys.stderr)
        return 1
    raw = path.read_bytes()
    truncated = len(raw) > EXPLAIN_MAX_BYTES
    content = raw[:EXPLAIN_MAX_BYTES].decode("utf-8", errors="replace")
    messages = build_explain_prompt(args.file, content, args.focus)
    try:
        reply = Router(cfg).chat(messages)
    except (AllProvidersFailed, BudgetExceeded) as e:
        if args.json:
            _emit_json({"ok": False, "error": str(e),
                        "hints": getattr(e, "hints", [])})
        else:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.json:
        _emit_json({"ok": True, "file": args.file, "truncated": truncated,
                    "provider": reply.provider, "model": reply.model,
                    "explanation": reply.text})
    else:
        if truncated:
            print(f"(note: {args.file} truncated to "
                  f"{EXPLAIN_MAX_BYTES} bytes)", file=sys.stderr)
        print(reply.text)
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    cfg = _load(args)
    diff = git_diff(".", staged=not args.unstaged)
    router = None if args.offline else Router(cfg)
    result = review_diff(diff, router=router)
    if args.json:
        _emit_json({"ok": True, **result})
    else:
        stats = result["stats"]
        print(f"Review: {stats['files_changed']} file(s), "
              f"+{stats['added']}/-{stats['removed']} lines")
        if result["findings"]:
            for f in result["findings"]:
                where = f" {f['file']}" if f["file"] else ""
                print(f"  [{f['severity']}]{where}: {f['message']}")
                if f.get("line"):
                    print(f"      {f['line']}")
        else:
            print("  Offline checks: clean.")
        if result["ai_review"]:
            print(f"\nAI review ({result.get('provider')}/"
                  f"{result.get('model')}):\n{result['ai_review']}")
        elif not args.offline:
            print("\n(no provider answered; offline findings above "
                  "still stand — run `freeagent6 doctor`)")
    errors = sum(1 for f in result["findings"]
                 if f["severity"] == "error")
    return 1 if errors and args.strict else 0


def cmd_test(args: argparse.Namespace) -> int:
    result = run_tests(".", command=args.command, timeout=args.timeout)
    if args.json:
        _emit_json({"ok": result["passed"], **result})
    else:
        print(f"$ {' '.join(result['command'])}")
        if result["output_tail"]:
            print(result["output_tail"])
        print(f"{'PASSED' if result['passed'] else 'FAILED'} "
              f"(exit {result['exit_code']}, {result['duration_s']}s)")
    return 0 if result["passed"] else 1


def cmd_undo_redo(args: argparse.Namespace) -> int:
    store = CheckpointStore(".")
    direction = args.cmd  # "undo" or "redo"
    if args.list:
        entries = store.list_entries()
        if args.json:
            _emit_json({"ok": True, **entries})
        else:
            for stack in ("undo", "redo"):
                print(f"{stack} stack ({len(entries[stack])}):")
                for e in reversed(entries[stack]):
                    print(f"  {e['label']} — {', '.join(e['files'])}")
            if not entries["undo"] and not entries["redo"]:
                print("  (no checkpoints yet; agent edits create them)")
        return 0
    if not args.yes:
        stack_entries = store.list_entries()[direction]
        if not stack_entries:
            print(f"error: nothing to {direction}", file=sys.stderr)
            return 1
        nxt = stack_entries[-1]
        try:
            answer = input(f"{direction} '{nxt['label']}' "
                           f"({', '.join(nxt['files'])})? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("cancelled")
            return 1
    try:
        done = (store.undo(steps=args.steps, force=args.force)
                if direction == "undo"
                else store.redo(steps=args.steps, force=args.force))
    except CheckpointError as e:
        if args.json:
            _emit_json({"ok": False, "error": str(e)})
        else:
            print(f"error: {e}", file=sys.stderr)
        return 1
    if args.json:
        _emit_json({"ok": True, "action": direction, "done": done})
    else:
        for item in done:
            print(f"{direction}: {item['label']} "
                  f"({', '.join(item['files'])})")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    result = search_code(args.pattern, args.path, glob=args.glob,
                         regex=args.regex, ignore_case=args.ignore_case,
                         max_results=args.max_results)
    if args.json:
        _emit_json({"ok": True, **result})
    else:
        print(render_search_text(result))
    return 0 if result["matches"] else 1


def cmd_fix(args: argparse.Namespace) -> int:
    """Test-fix loop: run tests, feed failures to the agent, re-run.

    Bounded rounds, same confirmation gates/sandbox/$0 guard as `ask`.
    Passing tests mean no model call at all. Every edit the agent makes
    is checkpointed, so `freeagent6 undo` reverses the whole attempt
    one edit at a time.
    """
    if args.max_rounds < 1 or args.max_rounds > 10:
        print("error: --max-rounds must be between 1 and 10",
              file=sys.stderr)
        return 2
    cfg = _load(args)
    rounds: list[dict[str, Any]] = []
    result = run_tests(".", command=args.command, timeout=args.timeout)
    rounds.append({"round": 0, **result})
    if result["passed"]:
        payload = {"ok": True, "fixed": False, "already_passing": True,
                   "rounds": rounds}
        if args.json:
            _emit_json(payload)
        else:
            print(f"$ {' '.join(result['command'])}")
            print("tests already pass — no model call needed")
        return 0
    agent, store = _make_agent(args, cfg)
    for round_no in range(1, args.max_rounds + 1):
        if not args.json:
            print(f"[fix round {round_no}/{args.max_rounds}: tests failed "
                  f"(exit {result['exit_code']}); asking the agent]")
        task = (
            "The test suite is failing. Fix the code so the tests pass. "
            "Do not weaken or delete tests unless a test is plainly wrong "
            "and you say why. Make the smallest change that fixes the "
            "failure.\n\n"
            f"Test command: {' '.join(result['command'])}\n"
            f"Exit code: {result['exit_code']}\n"
            f"Output (tail):\n{result['output_tail']}")
        if args.focus:
            task += f"\n\nFocus: {args.focus}"
        try:
            answer = agent.run(
                task, on_event=lambda e: print(f"[{e}]", file=sys.stderr))
        except (AllProvidersFailed, BudgetExceeded) as e:
            _save_session(args, agent, store)
            if args.json:
                _emit_json({"ok": False, "error": str(e), "rounds": rounds})
            else:
                print(f"error: {e}", file=sys.stderr)
            return 1
        _save_session(args, agent, store)
        if not args.json:
            print(answer)
        if args.dry_run:
            payload = {"ok": False, "fixed": False, "dry_run": True,
                       "rounds": rounds}
            if args.json:
                _emit_json(payload)
            else:
                print("[dry-run] diffs shown above; tests not re-run")
            return 1
        # Same-size edits within one second can leave stale .pyc files
        # that Python happily reuses; clear caches before re-running.
        for cache in Path(".").rglob("__pycache__"):
            if ".venv" not in cache.parts and ".git" not in cache.parts:
                for stale in cache.glob("*.pyc"):
                    stale.unlink(missing_ok=True)
        result = run_tests(".", command=args.command, timeout=args.timeout)
        rounds.append({"round": round_no, **result})
        if result["passed"]:
            if args.json:
                _emit_json({"ok": True, "fixed": True, "rounds": rounds})
            else:
                print(f"tests pass after {round_no} fix round(s) "
                      f"({' '.join(result['command'])}, "
                      f"{result['duration_s']}s). "
                      "Undo any edit with `freeagent6 undo`.")
            return 0
    if args.json:
        _emit_json({"ok": False, "fixed": False, "rounds": rounds})
    else:
        print(f"tests still failing after {args.max_rounds} round(s); "
              "last output:")
        print(result["output_tail"])
        print("Edits are checkpointed: `freeagent6 undo --list`.")
    return 1


def cmd_todo(args: argparse.Namespace) -> int:
    if args.json and args.format == "markdown":
        print("error: --json and --format markdown cannot be combined; "
              "pick one output", file=sys.stderr)
        return 2
    result = scan_todos(args.path, markers=args.marker, owner=args.owner,
                        exclude=args.exclude)
    if args.json:
        _emit_json({"ok": True, **result})
    elif args.format == "markdown":
        sys.stdout.write(render_todos_markdown(result))
    elif not result["items"]:
        print(f"No TODO/FIXME/HACK/XXX markers found in {args.path}.")
    else:
        for item in result["items"]:
            owner = f" ({item['owner']})" if item["owner"] else ""
            text = f": {item['text']}" if item["text"] else ""
            print(f"{item['file']}:{item['line']}: "
                  f"{item['marker']}{owner}{text}")
        counts = ", ".join(f"{m} {n}" for m, n in result["counts"].items()
                           if n)
        print(f"\n{result['total']} marker(s): {counts}")
    if args.strict and result["counts"]["FIXME"]:
        print(f"strict: {result['counts']['FIXME']} FIXME marker(s) found",
              file=sys.stderr)
        return 1
    return 0


def cmd_changelog(args: argparse.Namespace) -> int:
    result = generate_changelog(".", since=args.since, limit=args.limit,
                                include_sha=not args.no_sha)
    if args.output:
        target = Path(args.output)
        if target.exists() and not args.force:
            print(f"error: {target} already exists (use --force to "
                  "overwrite, or pick a new file so you never lose "
                  "hand-written notes)", file=sys.stderr)
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(result["markdown"])
        if args.json:
            _emit_json({"ok": True, "written": str(target),
                        "total": result["total"], "since": result["since"]})
        else:
            print(f"Wrote {result['total']} change(s) to {target}. "
                  "Review before publishing -- generated notes are a "
                  "draft, not a substitute for reading them.")
        return 0
    if args.json:
        _emit_json({"ok": True, **result})
    else:
        sys.stdout.write(result["markdown"])
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Pre-commit gate; exit 1 only on fail, warnings stay advisory."""
    if not math.isfinite(args.max_file_mb) \
            or not 0 < args.max_file_mb <= 1_000_000:
        # The upper bound stops 1e308 from overflowing the byte
        # conversion; the byte threshold stays a float so a tiny
        # value (1e-9 MB) is a tiny threshold, not truncated to 0.
        raise ValueError("--max-file-mb must be a finite number > 0 "
                         "and <= 1000000")
    result = run_checks(args.path, strict=args.strict,
                        large_file_bytes=args.max_file_mb * 1_000_000)
    if args.json:
        _emit_json(result)
        return 0 if result["ok"] else 1
    marks = {"pass": "ok  ", "warn": "warn", "fail": "FAIL"}
    for check in result["checks"]:
        print(f"[{marks[check['status']]}] {check['name']}: "
              f"{check['detail']}")
        if check["name"] == "secrets":
            for item in check["items"]:
                print(f"       {item}")
        elif check["name"] == "fixme" and check["items"]:
            for item in check["items"][:10]:
                print(f"       {item['file']}:{item['line']}: "
                      f"{item['text'] or 'FIXME'}")
            if len(check["items"]) > 10:
                print(f"       ... and {len(check['items']) - 10} more "
                      "(`freeagent6 todo --marker FIXME` lists all)")
        elif check["name"] == "large-files":
            for item in check["items"]:
                print(f"       {item['file']} "
                      f"({item['bytes'] / 1_000_000:.1f} MB)")
    if result["ok"]:
        warned = any(c["status"] == "warn" for c in result["checks"])
        print("\nCheck passed" + (" with warnings above." if warned
                                    else ". Safe to commit."))
        return 0
    print("\nCheck FAILED -- fix the FAIL line(s) above before "
          "committing.", file=sys.stderr)
    return 1


def cmd_stats(args: argparse.Namespace) -> int:
    if args.json and args.format == "markdown":
        print("error: --json and --format markdown cannot be combined; "
              "pick one output", file=sys.stderr)
        return 2
    result = repo_stats(args.path, top=args.top, exclude=args.exclude)
    if args.json:
        _emit_json({"ok": True, **result})
        return 0
    if args.format == "markdown":
        sys.stdout.write(render_stats_markdown(result))
        return 0
    print(f"Stats for {result['root']}: {result['total_files']} files, "
          f"{result['total_lines']:,} lines, "
          f"{result['total_bytes']:,} bytes")
    if result["languages"]:
        width = max(len(row["language"]) for row in result["languages"])
        print(f"\n  {'language':<{width}}  {'files':>6}  {'lines':>8}  "
              f"{'code':>8}  {'share':>6}")
        for row in result["languages"]:
            share = (100 * row["lines"] / result["total_lines"]
                     if result["total_lines"] else 0.0)
            print(f"  {row['language']:<{width}}  {row['files']:>6}  "
                  f"{row['lines']:>8,}  {row['code_lines']:>8,}  "
                  f"{share:>5.1f}%")
    if result["largest_files"]:
        print("\nLargest files (by lines):")
        for row in result["largest_files"]:
            print(f"  {row['lines']:>7,} lines  {row['bytes']:>9,} B  "
                  f"{row['file']}")
    print(f"\nTests: ~{result['test_count_estimate']} test(s) estimated "
          f"in {result['test_files']} test file(s) "
          "(heuristic count of test definitions).")
    skipped = []
    if result["skipped_binary"]:
        skipped.append(f"{result['skipped_binary']} binary")
    if result["skipped_large"]:
        skipped.append(f"{result['skipped_large']} oversized")
    if skipped:
        print(f"Skipped: {', '.join(skipped)} file(s); .git/dependency/"
              "cache dirs and symlinks are always skipped.")
    return 0


def cmd_map(args: argparse.Namespace) -> int:
    if args.json and args.format == "markdown":
        print("error: --json and --format markdown cannot be combined; "
              "pick one output", file=sys.stderr)
        return 2
    result = repo_map(args.path, max_files=args.max_files,
                      exclude=args.exclude)
    if args.output:
        text = (render_map_markdown(result) if args.format == "markdown"
                else render_map_text(result))
        target = Path(args.output)
        if target.exists() and not args.force:
            print(f"error: {target} already exists (use --force to "
                  "overwrite)", file=sys.stderr)
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        if args.json:
            _emit_json({"ok": True, "written": str(target),
                        "total_files": result["total_files"],
                        "total_symbols": result["total_symbols"],
                        "estimated_tokens": result["estimated_tokens"]})
        else:
            print(f"Wrote repo map ({result['total_files']} file(s), "
                  f"~{result['estimated_tokens']} tokens estimated) "
                  f"to {target}.")
        return 0
    if args.json:
        _emit_json({"ok": True, **result})
        return 0
    if args.format == "markdown":
        sys.stdout.write(render_map_markdown(result))
        return 0
    if not result["files"]:
        print(f"No code files found in {args.path}.")
        return 0
    sys.stdout.write(render_map_text(result))
    print(f"\n{result['total_files']} file(s), "
          f"{result['total_symbols']} symbol(s), "
          f"{result['total_lines']:,} lines; map is "
          f"~{result['estimated_tokens']} tokens (estimate). "
          "Attach it with: freeagent6 ask --map \"...\"")
    if result["truncated"]:
        print(f"(truncated at {result['max_files']} files; raise "
              "--max-files or narrow with --exclude)", file=sys.stderr)
    return 0


def cmd_templates(args: argparse.Namespace) -> int:
    if args.action == "show":
        if not args.name:
            print("error: templates show needs a template name",
                  file=sys.stderr)
            return 2
        template = get_template(args.name)
        if args.json:
            _emit_json({"ok": True, **template})
        else:
            print(f"{template['name']} — {template['summary']}\n")
            print(template["prompt"].format(task="<your task>"))
            print(f"\nUse it: freeagent6 ask --template {template['name']} "
                  "\"<task>\"")
        return 0
    templates = list_templates()
    if args.json:
        _emit_json({"ok": True, "templates": templates})
        return 0
    print("Prompt templates (wrap a task in a tight brief):")
    for t in templates:
        print(f"  {t['name']:<10} {t['summary']}")
    print("\nUse one: freeagent6 ask --template review \"src/auth.py\"")
    print("See the full brief: freeagent6 templates show review")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Offline demo with a mock provider — no key, no network.

    Self-contained on purpose: it builds its own mock config (a broken
    user config must not break the demo), records mock calls only to
    a throwaway usage log (never the real one), and refuses to
    overwrite an existing hello.py that is not already the demo file.
    """
    content = "print('hello from FreeAgent6')\n"
    hello = Path("hello.py")
    if hello.exists():
        try:
            existing = hello.read_text(errors="replace") \
                if hello.is_file() else None
        except OSError:
            existing = None
        if existing != content:
            print("error: hello.py already exists and is not the demo "
                  "file; refusing to overwrite it. Move it aside or "
                  "run `freeagent6 demo` in an empty directory.",
                  file=sys.stderr)
            return 1
    script = [
        'I will create hello.py for you.\n```tool\n'
        '{"tool": "write_file", "args": {"path": "hello.py", '
        '"content": "print(\'hello from FreeAgent6\')\\n"}}\n```',
        "Done — created hello.py. Run it with: python3 hello.py",
    ]
    cfg = Config(providers=[Provider(
        name="mock", kind="openai", base_url="http://localhost",
        model="mock-1", free=True)])
    with tempfile.TemporaryDirectory() as tmp:
        router = Router(cfg,
                        client_factory=lambda p: MockProvider(script),
                        usage=UsageLog(Path(tmp) / "usage.jsonl"))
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
        description="Claude-class AI coding for $0 — free forever "
        "with local models and free tiers.")
    ap.add_argument("--version", action="version",
                    version=f"freeagent6 {__version__}")
    ap.add_argument("--config", default=None, help="path to freeagent6.json")
    ap.add_argument("--profile", default=None,
                    help="config profile name (or FREEAGENT6_PROFILE)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ask", help="one-shot agent task")
    p.add_argument("task", nargs="*",
                   help="the task (optional with --stdin)")
    p.add_argument("--yes", action="store_true",
                   help="auto-approve writes/commands")
    p.add_argument("--session", default=None,
                   help="resume/save this named session")
    p.add_argument("--dry-run", action="store_true",
                   help="show diffs; write nothing, run no shell commands")
    p.add_argument("--context", action="append", default=[],
                   metavar="GLOB",
                   help="attach matching files as context (repeatable)")
    p.add_argument("--template", default=None, metavar="NAME",
                   help="wrap the task in a prompt template "
                        "(see `freeagent6 templates`)")
    p.add_argument("--stdin", action="store_true",
                   help="append piped stdin to the task "
                        "(e.g. `git diff | freeagent6 ask --stdin review`)")
    p.add_argument("--context-max-chars", type=int, default=60_000,
                   metavar="N",
                   help="context budget in chars (default 60000)")
    p.add_argument("--context-exclude", action="append", default=[],
                   metavar="GLOB",
                   help="exclude matching context files (repeatable)")
    p.add_argument("--map", action="store_true",
                   help="attach a compact repo map as context "
                        "(offline outline; see `freeagent6 map`)")
    p.add_argument("--stream", action="store_true",
                   help="print tokens as they arrive (not with --json)")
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
    p.add_argument("--context", action="append", default=[],
                   metavar="GLOB",
                   help="attach matching files as context (repeatable)")
    p.add_argument("--context-max-chars", type=int, default=60_000,
                   metavar="N", help="context budget in chars")
    p.add_argument("--context-exclude", action="append", default=[],
                   metavar="GLOB", help="exclude context files (repeatable)")
    p.add_argument("--map", action="store_true",
                   help="attach a compact repo map as context")
    _common(p)
    p.set_defaults(fn=cmd_chat)

    p = sub.add_parser(
        "doctor", help="check free routes and $0 runway",
        epilog="examples:\n"
               "  freeagent6 doctor          # human-readable report\n"
               "  freeagent6 doctor --json   # for scripts and CI\n"
               "Exit code is 0 when at least one free ($0) route is "
               "ready, 1 when none is — so scripts can gate on it. "
               "The JSON payload carries the same verdict as \"ok\" "
               "plus \"ready_free_routes\".",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--live", action="store_true",
                   help="also ping remote providers (Ollama is always pinged)")
    p.add_argument("--fix", action="store_true",
                   help="print fix suggestions and create local state dir")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("setup", help="guided legitimate free signups")
    p.add_argument("--non-interactive", action="store_true")
    p.set_defaults(fn=cmd_setup)

    p = sub.add_parser(
        "usage", help="spend, token and quota usage",
        epilog="examples:\n"
               "  freeagent6 usage                 # this month\n"
               "  freeagent6 usage --days 7        # per-day dashboard\n"
               "  freeagent6 usage --forecast      # month-end projection\n"
               "  freeagent6 usage --alert-usd 0   # warn on any paid spend",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--format", choices=("text", "csv"), default="text",
                   help="output format (csv = one row per recorded call)")
    p.add_argument("--export", default=None, metavar="PATH",
                   help="write CSV usage export to PATH")
    p.add_argument("--month", default=None, metavar="YYYY-MM",
                   help="limit to one month (YYYY-MM)")
    p.add_argument("--days", type=int, default=0, metavar="N",
                   help="show per-day dashboard for the last N days "
                        "(1-366)")
    p.add_argument("--alert-usd", type=float, default=None, metavar="X",
                   help="warn when month spend reaches $X "
                        "(0 = warn on any paid spend)")
    p.add_argument("--forecast", action="store_true",
                   help="project month-end spend at the current pace "
                        "(straight-line estimate)")
    _common(p)
    p.set_defaults(fn=cmd_usage)

    p = sub.add_parser("models", help="list free ($0) models per provider")
    p.add_argument("--provider", default=None, help="only this provider")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_models)

    p = sub.add_parser(
        "config", help="show effective config (never key values)",
        epilog="examples:\n"
               "  freeagent6 config --check              # validate\n"
               "  freeagent6 config --export mine.json   # move machines\n"
               "  freeagent6 config --diff mine.json     # preview import\n"
               "  freeagent6 config --import mine.json --force",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--check", action="store_true",
                   help="validate config and exit non-zero on problems")
    p.add_argument("--profiles", action="store_true",
                   help="list config profiles (active marked *)")
    p.add_argument("--export", default=None, metavar="PATH",
                   help="export config file to PATH (never key values; "
                        "secret-looking values are refused)")
    p.add_argument("--import", dest="import_path", default=None,
                   metavar="PATH",
                   help="import config from PATH (validated; "
                        "secret-looking values are refused)")
    p.add_argument("--diff", default=None, metavar="PATH",
                   help="compare your config with PATH setting by "
                        "setting (exit 1 if they differ; preview "
                        "before --import)")
    p.add_argument("--force", action="store_true",
                   help="export/import: overwrite an existing file")
    _common(p)
    p.set_defaults(fn=cmd_config)

    p = sub.add_parser(
        "sessions",
        help="list/show/delete/export/import/prune/rename saved sessions")
    p.add_argument("action", nargs="?",
                   choices=("list", "show", "delete", "export", "import",
                            "prune", "rename"),
                   default="list")
    p.add_argument("session_id", nargs="?", default=None,
                   help="session id (or export file path for import; "
                        "OLD id for rename)")
    p.add_argument("new_id", nargs="?", default=None,
                   help="rename: NEW session id")
    p.add_argument("--yes", action="store_true",
                   help="skip delete confirmation")
    p.add_argument("--output", default=None,
                   help="export: write to this file instead of stdout")
    p.add_argument("--as", dest="as_id", default=None,
                   help="import: store under this id; rename: the new id")
    p.add_argument("--force", action="store_true",
                   help="import: overwrite an existing session")
    p.add_argument("--keep", type=int, default=10,
                   help="prune: sessions to keep (most recent)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_sessions)

    p = sub.add_parser("completions", help="print/install shell completions")
    p.add_argument("shell", choices=SHELLS)
    p.add_argument("--install", action="store_true",
                   help="write to the standard completion path for the shell")
    p.set_defaults(fn=cmd_completions)

    p = sub.add_parser("init", help="scaffold freeagent6.json + AGENTS.md")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--force", action="store_true",
                   help="overwrite existing files")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("commit-msg",
                       help="generate a commit message from your diff")
    p.add_argument("--unstaged", action="store_true",
                   help="use unstaged instead of staged changes")
    p.add_argument("--offline", action="store_true",
                   help="local heuristic only; call no provider")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_commit_msg)

    p = sub.add_parser("explain", help="explain a file in plain language")
    p.add_argument("file", help="path to the file to explain")
    p.add_argument("--focus", default=None,
                   help="aspect to focus on, e.g. 'error handling'")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_explain)

    p = sub.add_parser("review", help="review your diff (offline + AI)")
    p.add_argument("--unstaged", action="store_true",
                   help="review unstaged instead of staged changes")
    p.add_argument("--offline", action="store_true",
                   help="local checks only; call no provider")
    p.add_argument("--strict", action="store_true",
                   help="exit non-zero if error-severity findings exist")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("test", help="detect and run this project's tests")
    p.add_argument("--command", default=None,
                   help='override detected command, e.g. "pytest -q"')
    p.add_argument("--timeout", type=int, default=600,
                   help="seconds before giving up (default 600, "
                        "max 86400)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_test)

    p = sub.add_parser(
        "todo", help="scan for TODO/FIXME/HACK/XXX markers (offline)",
        epilog="examples:\n"
               "  freeagent6 todo                 # every marker here\n"
               "  freeagent6 todo --marker FIXME  # only the urgent ones\n"
               "  freeagent6 todo --owner alice   # TODO(alice) items\n"
               "  freeagent6 todo --exclude '*.md' --format markdown\n"
               "                                  # checklist for an issue\n"
               "  freeagent6 todo --strict        # CI gate on FIXME",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("path", nargs="?", default=".",
                   help="file or directory to scan (default: .)")
    p.add_argument("--marker", action="append", default=[], metavar="KIND",
                   choices=MARKERS,
                   help="only this marker kind (repeatable)")
    p.add_argument("--owner", default=None, metavar="NAME",
                   help="only markers tagged TODO(NAME) etc.")
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                   help="skip paths matching GLOB (repeatable), "
                        "e.g. '*.md' or 'vendor'")
    p.add_argument("--format", choices=("text", "markdown"), default="text",
                   help="markdown = checklist grouped by file, for "
                        "pasting into an issue or PR")
    p.add_argument("--strict", action="store_true",
                   help="exit non-zero if any FIXME marker is found")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_todo)

    p = sub.add_parser(
        "changelog", help="markdown release notes from git log (offline)",
        epilog="examples:\n"
               "  freeagent6 changelog --since v0.4.0\n"
               "  freeagent6 changelog --since v0.4.0 --output NOTES.md\n"
               "  freeagent6 changelog --limit 20 --no-sha   # recent, clean",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--since", default=None, metavar="TAG",
                   help="only commits after this tag/ref (default: all)")
    p.add_argument("--limit", type=int, default=None, metavar="N",
                   help="only the newest N commits")
    p.add_argument("--no-sha", action="store_true",
                   help="omit short commit hashes from the notes")
    p.add_argument("--output", default=None, metavar="PATH",
                   help="write notes to PATH instead of stdout")
    p.add_argument("--force", action="store_true",
                   help="with --output: overwrite an existing file")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_changelog)

    p = sub.add_parser(
        "check", help="pre-commit gate: secrets, FIXME, oversized files",
        epilog="examples:\n"
               "  freeagent6 check            # before every commit\n"
               "  freeagent6 check --strict   # CI: FIXME also fails\n"
               "  freeagent6 check --json     # for scripts and hooks\n"
               "Exit code is 1 only when a check FAILs; warnings are "
               "advisory. Secret findings always fail.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("path", nargs="?", default=".",
                   help="file or directory to check (default: .)")
    p.add_argument("--strict", action="store_true",
                   help="fail on FIXME markers too (for CI)")
    p.add_argument("--max-file-mb", type=float, default=5.0, metavar="MB",
                   help="warn about files larger than MB (default 5)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser(
        "stats", help="repo files/lines by language (offline)",
        epilog="examples:\n"
               "  freeagent6 stats                       # whole repo\n"
               "  freeagent6 stats --exclude '*.md'      # code only\n"
               "  freeagent6 stats --exclude tests       # production size\n"
               "  freeagent6 stats --format markdown     # paste into README",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("path", nargs="?", default=".",
                   help="file or directory to measure (default: .)")
    p.add_argument("--top", type=int, default=5, metavar="N",
                   help="largest files to list (default 5)")
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                   help="skip paths matching GLOB (repeatable)")
    p.add_argument("--format", choices=("text", "markdown"), default="text",
                   help="markdown = table for a README or release note")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_stats)

    p = sub.add_parser(
        "map", help="compact repo outline: files + symbols (offline)",
        epilog="examples:\n"
               "  freeagent6 map                    # outline this repo\n"
               "  freeagent6 map src --format markdown\n"
               "  freeagent6 map --output MAP.md    # save it\n"
               "  freeagent6 ask --map \"where is auth?\"  # attach it",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("path", nargs="?", default=".",
                   help="file or directory to outline (default: .)")
    p.add_argument("--max-files", type=int, default=200, metavar="N",
                   help="stop after N files (default 200)")
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                   help="skip paths matching this glob (repeatable)")
    p.add_argument("--format", choices=("text", "markdown"), default="text",
                   help="markdown = outline for an issue/PR/AGENTS.md")
    p.add_argument("--output", default=None, metavar="PATH",
                   help="write the map to PATH instead of stdout")
    p.add_argument("--force", action="store_true",
                   help="output: overwrite an existing file")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_map)

    p = sub.add_parser(
        "templates", help="built-in prompt templates for ask",
        epilog="examples:\n"
               "  freeagent6 templates              # list them\n"
               "  freeagent6 templates show review  # full brief\n"
               "  freeagent6 ask --template fix \"login 500s on empty email\"",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", nargs="?", choices=("list", "show"),
                   default="list")
    p.add_argument("name", nargs="?", default=None,
                   help="template name (for show)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_templates)

    for name, help_text in (
            ("undo", "undo the last agent edit (checkpoint)"),
            ("redo", "redo an undone agent edit")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--steps", type=int, default=1, metavar="N",
                       help="how many checkpoints to step (default 1)")
        p.add_argument("--list", action="store_true",
                       help="list undo/redo checkpoints, change nothing")
        p.add_argument("--yes", action="store_true",
                       help="skip the confirmation prompt")
        p.add_argument("--force", action="store_true",
                       help="override the changed-since-checkpoint guard")
        p.add_argument("--json", action="store_true",
                       help="machine-readable output")
        p.set_defaults(fn=cmd_undo_redo)

    p = sub.add_parser("search", help="search the codebase (offline)")
    p.add_argument("pattern", help="text to search for")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--glob", default=None, metavar="GLOB",
                   help="only search matching files, e.g. '*.py'")
    p.add_argument("--regex", action="store_true",
                   help="treat PATTERN as a regular expression")
    p.add_argument("-i", "--ignore-case", action="store_true")
    p.add_argument("--max-results", type=int, default=100, metavar="N")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(fn=cmd_search)

    p = sub.add_parser(
        "fix", help="run tests, ask the agent to fix failures, re-run",
        epilog="examples:\n"
               "  freeagent6 fix                  # detect tests, loop\n"
               "  freeagent6 fix --max-rounds 2 --yes\n"
               "  freeagent6 fix --dry-run        # diffs only",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--command", default=None,
                   help="test command (default: auto-detect)")
    p.add_argument("--timeout", type=int, default=600, metavar="SECONDS")
    p.add_argument("--max-rounds", type=int, default=3, metavar="N",
                   help="fix attempts before giving up (default 3)")
    p.add_argument("--focus", default=None,
                   help="extra guidance for the agent")
    p.add_argument("--yes", action="store_true",
                   help="auto-approve writes/commands")
    p.add_argument("--dry-run", action="store_true",
                   help="show diffs; write nothing")
    p.add_argument("--session", default=None,
                   help="resume/save this named session")
    p.add_argument("--context", action="append", default=[], metavar="GLOB",
                   help="attach matching files as context (repeatable)")
    p.add_argument("--context-max-chars", type=int, default=60_000,
                   metavar="N", help="context budget in chars")
    p.add_argument("--context-exclude", action="append", default=[],
                   metavar="GLOB", help="exclude context files (repeatable)")
    p.add_argument("--map", action="store_true",
                   help="attach a compact repo map as context")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    _common(p)
    p.set_defaults(fn=cmd_fix)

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
    except (AllProvidersFailed, BudgetExceeded, ValueError, OSError) as e:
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
