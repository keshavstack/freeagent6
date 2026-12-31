"""Shell completion scripts for bash, zsh, and fish.

Generated from one spec so every command and flag stays covered; keep
``COMMAND_FLAGS`` in sync with the argparse parser in ``cli.py``.
Usage: ``freeagent6 completions bash >> ~/.bashrc`` (or the zsh/fish file).
"""
from __future__ import annotations

GLOBAL_FLAGS = ["--version", "--config", "--profile", "--help"]

COMMAND_FLAGS: dict[str, list[str]] = {
    "ask": ["--yes", "--session", "--dry-run", "--stream", "--json",
            "--context", "--template", "--map", "--stdin",
            "--context-max-chars", "--context-exclude", "--config",
            "--profile", "--help"],
    "chat": ["--yes", "--session", "--dry-run", "--context", "--map",
             "--context-max-chars", "--context-exclude",
             "--config",
             "--profile",
             "--help"],
    "doctor": ["--live", "--fix", "--json", "--config", "--profile", "--help"],
    "setup": ["--non-interactive", "--help"],
    "usage": ["--json", "--format", "--export", "--month", "--days",
              "--alert-usd", "--forecast",
              "--config",
              "--profile", "--help"],
    "models": ["--provider", "--json", "--config", "--profile", "--help"],
    "config": ["--json", "--check", "--profiles", "--export", "--import",
               "--diff", "--force", "--config", "--profile",
               "--help"],
    "sessions": ["--yes", "--json", "--output", "--as", "--force",
                 "--keep", "--help"],
    "completions": ["--install", "--help"],
    "init": ["--force", "--json", "--help"],
    "commit-msg": ["--unstaged", "--offline", "--json", "--config",
                   "--profile", "--help"],
    "explain": ["--focus", "--json", "--config", "--profile", "--help"],
    "review": ["--unstaged", "--offline", "--strict", "--json", "--config",
               "--profile", "--help"],
    "test": ["--command", "--timeout", "--json", "--help"],
    "todo": ["--marker", "--owner", "--exclude", "--format", "--strict",
             "--json", "--help"],
    "changelog": ["--since", "--limit", "--no-sha", "--output", "--force",
                  "--json", "--help"],
    "check": ["--strict", "--max-file-mb", "--json", "--help"],
    "stats": ["--top", "--exclude", "--format", "--json", "--help"],
    "map": ["--max-files", "--exclude", "--format", "--output", "--force",
            "--json", "--help"],
    "templates": ["--json", "--help"],
    "undo": ["--steps", "--list", "--yes", "--force", "--json", "--help"],
    "redo": ["--steps", "--list", "--yes", "--force", "--json", "--help"],
    "search": ["--glob", "--regex", "--ignore-case", "--max-results",
               "--json", "--help"],
    "fix": ["--command", "--timeout", "--max-rounds", "--focus", "--yes",
            "--dry-run", "--session", "--context", "--context-max-chars",
            "--context-exclude", "--map", "--json", "--config", "--profile",
            "--help"],
    "scan-secrets": ["--help"],
    "demo": ["--help"],
}

COMMANDS = list(COMMAND_FLAGS)
SHELLS = ("bash", "zsh", "fish")


def _bash() -> str:
    cases = "\n".join(
        f'        {cmd}) opts="{" ".join(flags)}" ;;'
        for cmd, flags in COMMAND_FLAGS.items())
    return f"""# FreeAgent6 bash completion. Install: freeagent6 completions bash >> ~/.bashrc
_freeagent6() {{
    local cur prev cmd opts
    cur="${{COMP_WORDS[COMP_CWORD]}}"
    cmd=""
    local i
    for ((i = 1; i < COMP_CWORD; i++)); do
        case "${{COMP_WORDS[i]}}" in
            {"|".join(COMMANDS)}) cmd="${{COMP_WORDS[i]}}" ;;
        esac
    done
    if [[ -z "$cmd" ]]; then
        opts="{" ".join(COMMANDS)} {" ".join(GLOBAL_FLAGS)}"
    else
        case "$cmd" in
{cases}
        *) opts="--help" ;;
        esac
        if [[ "$cmd" == "completions" ]]; then
            opts="$opts {" ".join(SHELLS)}"
        fi
    fi
    COMPREPLY=( $(compgen -W "$opts" -- "$cur") )
}}
complete -F _freeagent6 freeagent6
"""


def _zsh() -> str:
    lines = "\n".join(
        f"        {cmd}) _arguments '*: :({ ' '.join(flags) })' ;;"
        for cmd, flags in COMMAND_FLAGS.items())
    return f"""#compdef freeagent6
# FreeAgent6 zsh completion. Install: freeagent6 completions zsh > \\
#   "${{fpath[1]}}/_freeagent6"  (then restart zsh / run compinit)
_freeagent6() {{
    local -a commands
    commands=({" ".join(COMMANDS)})
    if (( CURRENT == 2 )); then
        _describe 'command' commands
        _arguments '*: :({" ".join(GLOBAL_FLAGS)})'
        return
    fi
    case "${{words[2]}}" in
{lines}
        *) _arguments '*: :(--help)' ;;
    esac
}}
_freeagent6 "$@"
"""


def _fish() -> str:
    lines = [
        "# FreeAgent6 fish completion. Install:",
        "#   freeagent6 completions fish > ~/.config/fish/completions/freeagent6.fish",
        "complete -c freeagent6 -f",
    ]
    for flag in GLOBAL_FLAGS:
        lines.append(
            f"complete -c freeagent6 -n '__fish_use_subcommand' -l {flag[2:]}")
    for cmd, flags in COMMAND_FLAGS.items():
        lines.append(
            f"complete -c freeagent6 -n '__fish_use_subcommand' -a {cmd}")
        for flag in flags:
            if flag == "--help":
                continue
            lines.append(
                f"complete -c freeagent6 -n '__fish_seen_subcommand_from {cmd}' "
                f"-l {flag[2:]}")
    for shell in SHELLS:
        lines.append(
            "complete -c freeagent6 -n '__fish_seen_subcommand_from completions' "
            f"-a {shell}")
    return "\n".join(lines) + "\n"


def generate(shell: str) -> str:
    """Return the completion script for ``bash``, ``zsh``, or ``fish``."""
    if shell == "bash":
        return _bash()
    if shell == "zsh":
        return _zsh()
    if shell == "fish":
        return _fish()
    raise ValueError(f"unsupported shell {shell!r}; choose one of: {', '.join(SHELLS)}")
