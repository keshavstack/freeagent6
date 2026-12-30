"""Router: free-first fallback chain, quota tracker, hard budget guard, usage log."""
from __future__ import annotations

import calendar
import csv
import io
import json
import random
import re
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .config import Config, Provider
from .providers import (
    ChatClient,
    Message,
    OnToken,
    ProviderError,
    Reply,
    estimate_cost,
    hint_for_error,
    make_client,
)

__all__ = ["AllProvidersFailed", "BudgetExceeded", "DAILY_CAPS", "Router",
           "UsageLog", "budget_alert", "estimate_cost", "quota_reset_info"]


class BudgetExceeded(Exception):
    pass


class AllProvidersFailed(Exception):
    """Every route was skipped or failed. Carries per-provider errors + hints."""

    def __init__(self, message: str, errors: list[str] | None = None,
                 hints: list[str] | None = None) -> None:
        super().__init__(message)
        self.errors = errors or []
        self.hints = hints or []


def budget_alert(spend_usd: float, budget_usd: float,
                 alert_usd: float | None = None) -> dict[str, Any] | None:
    """Warning when recorded month spend approaches/exceeds its guard.

    - Explicit ``alert_usd`` (CLI ``--alert-usd`` or config
      ``budget_alert_usd``): warn at or above it; ``0`` means "warn on
      any paid spend at all".
    - No explicit threshold and a positive budget: warn at 80% of the
      budget ("approaching") and at 100% ("reached").
    - The $0 default budget: warn if ANY paid spend is recorded -- at
      $0 the guard should have blocked paid routes, so recorded spend
      means the budget was raised earlier or the log came from
      elsewhere, and the user should know.

    Returns None when there is nothing to warn about. This only
    reports; the hard stop stays in Router._allowed.
    """
    spend = round(float(spend_usd), 6)
    if alert_usd is not None:
        threshold = float(alert_usd)
        triggered = spend > 0 if threshold == 0 else spend >= threshold
        if not triggered:
            return None
        return {"level": "alert-threshold", "spend_usd": spend,
                "budget_usd": budget_usd, "alert_usd": threshold,
                "message": f"month spend ${spend:.4f} reached your "
                           f"alert threshold ${threshold:.2f}"}
    if budget_usd <= 0:
        if spend <= 0:
            return None
        return {"level": "paid-spend-at-zero-budget", "spend_usd": spend,
                "budget_usd": budget_usd, "alert_usd": None,
                "message": f"${spend:.4f} of paid spend is recorded this "
                           "month while the budget guard is $0 -- paid "
                           "routes are blocked now, but check how this "
                           "spend was recorded"}
    if spend >= budget_usd:
        level, wording = "budget-reached", "reached"
    elif spend >= 0.8 * budget_usd:
        level, wording = "approaching-budget", "is approaching"
    else:
        return None
    pct = round(100 * spend / budget_usd)
    return {"level": level, "spend_usd": spend, "budget_usd": budget_usd,
            "alert_usd": None,
            "message": f"month spend ${spend:.4f} {wording} your "
                       f"${budget_usd:.2f} budget ({pct}%)"}


def quota_reset_info(now: datetime | None = None) -> dict[str, Any]:
    """When the local daily-quota counter rolls over, stated honestly.

    FreeAgent6 counts "requests today" by the *local* calendar date,
    so its counter resets at local midnight. Providers reset their
    own free-tier quotas in their own timezone (often UTC or US
    Pacific), which may be earlier or later -- this reports the
    local reset exactly and says so, instead of implying the two
    are the same instant.
    """
    local = now.astimezone() if now is not None else datetime.now().astimezone()
    midnight = (local + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    return {
        "today": local.date().isoformat(),
        "timezone": str(local.tzinfo) if local.tzinfo else "local",
        "utc_offset": local.strftime("%z"),
        "local_reset_at": midnight.isoformat(),
        "note": ("FreeAgent6's daily counter resets at local midnight; "
                 "each provider resets its own free-tier quota in its "
                 "own timezone, so a route may free up earlier or later."),
    }


class UsageLog:
    """Append-only JSONL usage log; summaries feed `freeagent6 usage`."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _append(self, entry: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(entry) + "\n")

    def record(self, reply: Reply, cost_usd: float,
               latency_ms: float | None = None) -> None:
        entry: dict[str, Any] = {
            "ts": time.time(), "date": date.today().isoformat(),
            "provider": reply.provider, "model": reply.model,
            "input_tokens": reply.input_tokens,
            "output_tokens": reply.output_tokens,
            "total_tokens": reply.total_tokens,
            "cost_usd": round(cost_usd, 6),
            "estimated_cost_usd": round(cost_usd, 6), "ok": True}
        if latency_ms is not None:
            entry["latency_ms"] = round(float(latency_ms), 1)
        self._append(entry)

    def record_failure(self, provider: str, model: str,
                       latency_ms: float | None = None,
                       status: int | None = None) -> None:
        """Record a failed attempt (no tokens, no cost).

        Failures feed per-provider success/latency stats and count
        toward the local daily cap -- providers count attempts too,
        and hammering a rate-limited route helps nobody. They never
        count as requests/tokens/spend in summaries.
        """
        entry: dict[str, Any] = {
            "ts": time.time(), "date": date.today().isoformat(),
            "provider": provider, "model": model,
            "input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
            "cost_usd": 0.0, "estimated_cost_usd": 0.0, "ok": False}
        if latency_ms is not None:
            entry["latency_ms"] = round(float(latency_ms), 1)
        if status is not None:
            entry["error_status"] = int(status)
        self._append(entry)

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        out: list[dict[str, Any]] = []
        for line in self.path.read_text().splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict):
                out.append(entry)
        return out

    @staticmethod
    def _num(value: Any, cast: Any = float) -> Any:
        """Coerce a log field to a number; corrupt values count as 0."""
        try:
            return cast(value or 0)
        except (TypeError, ValueError):
            return cast(0)


    @staticmethod
    def validate_month(month: str | None) -> str | None:
        """Reject malformed YYYY-MM instead of silently matching nothing."""
        if month is None:
            return None
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
            raise ValueError(f"invalid month {month!r}; use YYYY-MM")
        return month

    def daily(self, days: int = 7) -> list[dict[str, Any]]:
        """Per-day requests/tokens/cost for the last ``days`` days."""
        if days < 1:
            raise ValueError("days must be >= 1")
        today = date.today()
        rows: dict[str, dict[str, Any]] = {
            (today - timedelta(days=i)).isoformat(): {
            "date": (today - timedelta(days=i)).isoformat(),
            "requests": 0, "total_tokens": 0, "cost_usd": 0.0}
            for i in range(days)}
        for e in self.entries():
            row = rows.get(str(e.get("date", "")))
            if row is None:
                continue
            if e.get("ok") is False:
                continue  # failed attempts are not usage
            row["requests"] += 1
            row["total_tokens"] += (self._num(e.get("input_tokens"), int)
                                    + self._num(e.get("output_tokens"), int))
            row["cost_usd"] = round(row["cost_usd"]
                                    + self._num(e.get("cost_usd")), 6)
        return [rows[d] for d in sorted(rows)]

    def month_spend(self, month: str | None = None) -> float:
        month = self.validate_month(month) or date.today().strftime("%Y-%m")
        return sum(self._num(e.get("cost_usd")) for e in self.entries()
                   if str(e.get("date", "")).startswith(month))

    def today_requests(self, provider: str) -> int:
        """Attempts today (successes + failures) for the daily cap."""
        today = date.today().isoformat()
        return sum(1 for e in self.entries()
                   if e.get("date") == today and e.get("provider") == provider)

    def summary(self, month: str | None = None) -> dict[str, Any]:
        """Token/cost totals for a month (default: current), by provider.

        ``requests`` counts successes only (legacy entries without an
        ``ok`` field are successes). Per-provider ``attempts``,
        ``failures``, ``success_rate`` and ``avg_latency_ms`` show
        which free routes actually answer, so router order can be an
        informed choice instead of a guess. ``avg_latency_ms`` is
        None when no latency was recorded (older logs).
        """
        month = self.validate_month(month) or date.today().strftime("%Y-%m")
        today = date.today().isoformat()
        by_provider: dict[str, dict[str, Any]] = {}
        latency: dict[str, list[float]] = {}
        totals = {"requests": 0, "input_tokens": 0, "output_tokens": 0,
                  "total_tokens": 0, "cost_usd": 0.0}
        for e in self.entries():
            if not str(e.get("date", "")).startswith(month):
                continue
            name = str(e.get("provider", "unknown"))
            bucket = by_provider.setdefault(name, {
                "requests": 0, "requests_today": 0, "attempts": 0,
                "attempts_today": 0, "failures": 0,
                "input_tokens": 0, "output_tokens": 0,
                "total_tokens": 0, "cost_usd": 0.0})
            bucket["attempts"] += 1
            if e.get("date") == today:
                bucket["attempts_today"] += 1
            if isinstance(e.get("latency_ms"), (int, float)):
                latency.setdefault(name, []).append(float(e["latency_ms"]))
            if e.get("ok") is False:
                bucket["failures"] += 1
                continue
            in_tok = self._num(e.get("input_tokens"), int)
            out_tok = self._num(e.get("output_tokens"), int)
            cost = self._num(e.get("cost_usd"))
            for target in (bucket, totals):
                target["requests"] += 1
                target["input_tokens"] += in_tok
                target["output_tokens"] += out_tok
                target["total_tokens"] += in_tok + out_tok
                target["cost_usd"] = round(float(target["cost_usd"]) + cost, 6)
            if e.get("date") == today:
                bucket["requests_today"] += 1
        for name, bucket in by_provider.items():
            attempts = bucket["attempts"]
            bucket["success_rate"] = (
                round(bucket["requests"] / attempts, 4) if attempts else None)
            samples = latency.get(name) or []
            bucket["avg_latency_ms"] = (
                round(sum(samples) / len(samples), 1) if samples else None)
        return {"month": month, **totals,
                "estimated_cost_usd": totals["cost_usd"],
                "by_provider": by_provider}

    def forecast(self, month: str | None = None,
                 today: date | None = None) -> dict[str, Any]:
        """Project month-end spend from the days elapsed so far.

        A straight-line projection (spend / elapsed days * days in
        month) -- deliberately simple, and labelled an estimate: one
        heavy day early in the month skews it, which the caller
        should say out loud. Past months forecast as their actual
        total; future months are an error, not a guess.
        """
        today = today or date.today()
        month = self.validate_month(month) or today.strftime("%Y-%m")
        year, mon = int(month[:4]), int(month[5:7])
        if (year, mon) > (today.year, today.month):
            raise ValueError(f"cannot forecast future month {month}")
        days_in_month = calendar.monthrange(year, mon)[1]
        elapsed = (today.day if (year, mon) == (today.year, today.month)
                   else days_in_month)
        spend = round(self.month_spend(month), 6)
        projected = round(spend / elapsed * days_in_month, 6) if elapsed else spend
        return {"month": month, "spend_so_far_usd": spend,
                "days_elapsed": elapsed, "days_in_month": days_in_month,
                "projected_month_end_usd": projected,
                "daily_average_usd": round(spend / elapsed, 6) if elapsed else 0.0}

    def export_csv(self, month: str | None = None) -> str:
        """Usage entries as CSV (all months, or one YYYY-MM month)."""
        month = self.validate_month(month)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["date", "provider", "model", "input_tokens",
                         "output_tokens", "total_tokens", "cost_usd",
                         "ok", "latency_ms"])
        for e in self.entries():
            if month and not str(e.get("date", "")).startswith(month):
                continue
            writer.writerow([e.get("date", ""), e.get("provider", ""),
                             e.get("model", ""),
                             self._num(e.get("input_tokens"), int),
                             self._num(e.get("output_tokens"), int),
                             self._num(e.get("total_tokens"), int),
                             self._num(e.get("cost_usd")),
                             "" if e.get("ok") is None else str(bool(e["ok"])).lower(),
                             e.get("latency_ms", "")])
        return buf.getvalue()


# Known free daily request caps (Dec 2026, docs/RESEARCH.md). None = unpublished/local.
DAILY_CAPS: dict[str, int | None] = {
    "ollama": None, "gemini": None, "groq": 100, "openrouter": 50,
    "anthropic": None,
}


class Router:
    """Try providers in order; skip unconfigured, over-quota, or over-budget ones.

    Budget guard: with the default $0 monthly budget, paid providers are never
    called. Paid calls also hard-stop once recorded month spend reaches budget.
    """

    #: Transient statuses worth retrying on the SAME free provider.
    #: 429 is excluded: rate limits fall back to the next route instead.
    RETRY_STATUSES = frozenset({408, 409, 425, 500, 502, 503, 504})
    MAX_RETRIES = 2          # extra attempts after the first
    BASE_DELAY_S = 0.5       # doubles each retry, plus jitter

    def __init__(self, config: Config,
                 client_factory: Callable[[Provider], ChatClient] = make_client,
                 usage: UsageLog | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 jitter: Callable[[], float] = random.random) -> None:
        self.config = config
        self.factory = client_factory
        self.usage = usage or UsageLog(config.usage_log)
        self._sleep = sleep
        self._jitter = jitter
        self._clients: dict[str, ChatClient] = {}

    def _chat_with_retry(self, p: Provider, messages: list[Message],
                         on_token: OnToken | None) -> Reply:
        """Call one provider, retrying transient failures on free routes.

        Bounded exponential backoff with jitter. Paid routes are never
        retried (a retry must not become unexpected spend), 429 falls
        back immediately, and streaming retries only before any token
        has been emitted so output is never duplicated.
        """
        emitted = False

        def tracking_token(tok: str) -> None:
            nonlocal emitted
            emitted = True
            if on_token is not None:
                on_token(tok)

        attempt = 0
        while True:
            try:
                return self._client(p).chat(
                    messages,
                    on_token=tracking_token if on_token is not None else None)
            except ProviderError as e:
                attempt += 1
                if (not p.free or emitted or attempt > self.MAX_RETRIES
                        or e.status not in self.RETRY_STATUSES):
                    raise
                delay = self.BASE_DELAY_S * (2 ** (attempt - 1))
                self._sleep(delay + self._jitter() * delay * 0.5)

    def _client(self, p: Provider) -> ChatClient:
        if p.name not in self._clients:
            self._clients[p.name] = self.factory(p)
        return self._clients[p.name]

    def _allowed(self, p: Provider) -> tuple[bool, str]:
        if not p.configured:
            return False, f"no key (set {p.key_env})"
        cap = DAILY_CAPS.get(p.name)
        if cap is not None and self.usage.today_requests(p.name) >= cap:
            return False, f"free daily cap reached ({cap}/day)"
        if not p.free:
            if self.config.monthly_budget_usd <= 0:
                return False, "paid provider blocked by $0 budget guard"
            if self.usage.month_spend() >= self.config.monthly_budget_usd:
                return False, "monthly budget reached"
        return True, "ok"

    def chat(self, messages: list[Message],
             on_token: OnToken | None = None,
             on_fallback: Callable[[str, str], None] | None = None) -> Reply:
        errors: list[str] = []
        hints: list[str] = []

        def add_hint(hint: str) -> None:
            if hint and hint not in hints:
                hints.append(hint)

        for p in self.config.providers:
            ok, why = self._allowed(p)
            if not ok:
                errors.append(f"{p.name}: skipped ({why})")
                if not p.configured:
                    add_hint(hint_for_error(401, p))
                elif "cap" in why:
                    add_hint(hint_for_error(429, p))
                continue
            started = time.monotonic()
            try:
                reply = self._chat_with_retry(p, messages, on_token)
            except ProviderError as e:
                self.usage.record_failure(
                    p.name, p.model,
                    latency_ms=(time.monotonic() - started) * 1000,
                    status=e.status)
                errors.append(f"{p.name}: {e}")
                add_hint(hint_for_error(e.status, p, str(e)))
                if on_fallback:
                    on_fallback(p.name, str(e))
                continue
            cost = 0.0 if p.free else estimate_cost(
                reply.input_tokens, reply.output_tokens, p.price_per_mtok)
            if not p.free and self.usage.month_spend() + cost \
                    > self.config.monthly_budget_usd:
                raise BudgetExceeded(
                    f"{p.name} call would exceed monthly budget "
                    f"${self.config.monthly_budget_usd:.2f}; "
                    "refusing to record overspend")
            self.usage.record(
                reply, cost,
                latency_ms=(time.monotonic() - started) * 1000)
            return reply
        message = ("No provider could answer. Tried:\n  " + "\n  ".join(errors)
                   + "\nRun `freeagent6 doctor` or `freeagent6 setup`.")
        if hints:
            message += "\nHints:\n  " + "\n  ".join(f"- {h}" for h in hints)
        raise AllProvidersFailed(message, errors=errors, hints=hints)
