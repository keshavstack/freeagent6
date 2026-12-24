# Install

FreeAgent6 needs **Python 3.10 or newer** and nothing else — it is
stdlib-only with zero runtime dependencies.

## From source (recommended today)

```bash
git clone https://github.com/keshavsurname98-web/freeagent6.git
cd freeagent6
pip install -e .
freeagent6 --version
freeagent6 demo        # offline smoke test, no key needed
```

Using a virtual environment is good practice:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
```

## From PyPI

A PyPI release via trusted publishing is wired into the release workflow
but gated until the project is registered on PyPI (see the
[roadmap](roadmap.md)). Until the first PyPI release is announced in the
changelog, install from source or from a GitHub release artifact:

```bash
pip install freeagent6            # once published
# or, from a downloaded wheel:
pip install freeagent6-<version>-py3-none-any.whl
```

## Add a $0 model route

You need at least one provider. The fastest needs no account:

=== "Ollama (local, unlimited)"

    ```bash
    # install Ollama from https://ollama.com/download, then:
    ollama pull qwen3-coder
    ollama serve
    freeagent6 doctor     # ollama should show READY
    freeagent6 ask "explain this repo"
    ```

    Pick a coding model your RAM allows; smaller variants suit modest
    hardware. See `freeagent6 models` for the configured default.

=== "Free tiers (Gemini / Groq / OpenRouter)"

    ```bash
    freeagent6 setup      # prints official signup links; you sign up yourself
    export GEMINI_API_KEY="..."        # keys live in env vars only
    export GROQ_API_KEY="..."
    export OPENROUTER_API_KEY="..."
    freeagent6 doctor
    ```

    Never paste keys into config files, issues, or commits — the secret
    scanner will (correctly) block them. Limits and caveats:
    [Providers](providers.md).

=== "Anthropic (optional, paid)"

    Anthropic has **no free API tier**. If you have your own paid key you
    can opt in explicitly:

    ```bash
    export ANTHROPIC_API_KEY="..."
    export FREEAGENT6_MONTHLY_BUDGET_USD=5   # hard cap; default is 0
    freeagent6 doctor
    ```

    At the default $0 budget the paid route is never called.

## Shell completions

```bash
freeagent6 completions --help   # bash / zsh / fish generation options
```

## Verify the install

```bash
freeagent6 doctor       # provider readiness + budget guard state
freeagent6 demo         # offline agent demo with a mock provider
freeagent6 usage        # local usage/quota summary (empty at first)
```

## Upgrade / uninstall

```bash
git pull && pip install -e .    # source install
pip uninstall freeagent6
```

Local state (usage log, sessions) lives under `.freeagent6/` in your
project/user directories as reported by `freeagent6 config`; delete it to
reset. Keys are never stored by FreeAgent6, so there is nothing secret to
clean up.
