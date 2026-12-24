#!/bin/sh
# Install the secret-scanner pre-commit hook.
set -e
mkdir -p .git/hooks
cat > .git/hooks/pre-commit <<'HOOK'
#!/bin/sh
python3 -m freeagent6 scan-secrets . || {
  echo "Commit blocked: possible secret found. Remove it; keys belong in env vars."
  exit 1
}
HOOK
chmod +x .git/hooks/pre-commit
echo "pre-commit secret-scan hook installed"
