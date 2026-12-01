#!/bin/sh
set -eu

CFG="${XDG_CONFIG_HOME:-$HOME/.config}/opencode"

for p in "$CFG/agent/scrape.md" "$CFG/command/scrape.md" "$HOME/.local/bin/scrape"; do
  if [ -L "$p" ]; then
    rm -f "$p"
    echo "removed $p"
  fi
done

if [ -n "${PREFIX:-}" ] && [ -L "$PREFIX/bin/scrape" ]; then
  rm -f "$PREFIX/bin/scrape"
  echo "removed $PREFIX/bin/scrape"
fi

echo "Uninstalled. Restart opencode."
