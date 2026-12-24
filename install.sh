#!/bin/sh
# FreeAgent6 installer: installs THIS checkout. No remote code is downloaded
# or executed by this script (pip/pipx only build the local source tree).
# Usage: ./install.sh [--help]
set -eu

case "${1:-}" in
    -h|--help)
        echo "Usage: ./install.sh"
        echo "Installs FreeAgent6 from this directory with pipx if available,"
        echo "otherwise with 'python3 -m pip install --user .'. Requires Python >= 3.10."
        exit 0
        ;;
    "")
        ;;
    *)
        echo "error: unknown argument: $1 (try --help)" >&2
        exit 2
        ;;
esac

# Run from the directory containing this script, wherever it was called from.
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
    echo "error: python3 not found. Install Python >= 3.10 first." >&2
    exit 1
fi

if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "error: FreeAgent6 needs Python >= 3.10; found:" >&2
    python3 --version >&2
    exit 1
fi

if command -v pipx >/dev/null 2>&1; then
    echo "Installing FreeAgent6 with pipx (isolated environment)..."
    pipx install --force .
else
    echo "pipx not found; installing with pip --user..."
    python3 -m pip install --user .
fi

echo ""
echo "Installed. Next steps:"
echo "  freeagent6 doctor   # check free routes"
echo "  freeagent6 setup    # guided legitimate free signups"
echo "  freeagent6 demo     # offline demo, no key needed"
