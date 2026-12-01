#!/bin/sh
set -eu

SELF=$(readlink -f "$0" 2>/dev/null || echo "$0")
REPO=$(cd "$(dirname "$SELF")" && pwd)
CFG="${XDG_CONFIG_HOME:-$HOME/.config}/opencode"

mkdir -p "$CFG/agent" "$CFG/command" "$HOME/.local/bin"
chmod +x "$REPO/bin/scrape" "$REPO/scrape_cli.py"

ln -sfn "$REPO/agent/scrape.md" "$CFG/agent/scrape.md"
ln -sfn "$REPO/command/scrape.md" "$CFG/command/scrape.md"
ln -sfn "$REPO/bin/scrape" "$HOME/.local/bin/scrape"

if [ -n "${PREFIX:-}" ] && [ -d "$PREFIX/bin" ] && [ -w "$PREFIX/bin" ]; then
  ln -sfn "$REPO/bin/scrape" "$PREFIX/bin/scrape"
fi

echo "Installed:"
echo "  $CFG/agent/scrape.md"
echo "  $CFG/command/scrape.md"
echo "  $HOME/.local/bin/scrape"
echo
echo "Restart opencode to load the agent, then run: scrape selftest"
