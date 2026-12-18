#!/usr/bin/env bash
set -euo pipefail

# Usage: install-agents.sh <claude|codex|grok|qwen|pi> <agents-directory> <copy|link> [agent names...]
repo="$(cd "$(dirname "$0")/.." && pwd)"
provider="$1"
destination="$2"
mode="$3"
shift 3

case "$provider" in
  claude) source_dir="$repo/agents"; extension=md ;;
  codex) source_dir="$repo/agents/codex"; extension=toml ;;
  grok|qwen|pi) source_dir="$repo/agents/$provider"; extension=md ;;
  *) echo "Unknown agent provider: $provider" >&2; exit 1 ;;
esac
case "$mode" in
  copy|link) ;;
  *) echo "Unknown installation mode: $mode" >&2; exit 1 ;;
esac

if [[ $# -eq 0 ]]; then
  for source in "$source_dir"/phoenix-*."$extension"; do
    name="$(basename "$source" ".${extension}")"
    set -- "$@" "$name"
  done
fi

mkdir -p "$destination"
status=0
for name in "$@"; do
  if [[ ! "$name" =~ ^phoenix-[a-z-]+$ ]]; then
    echo "Invalid agent name: $name" >&2
    status=1
    continue
  fi
  source="$source_dir/$name.$extension"
  target="$destination/$name.$extension"
  if [[ ! -f "$source" ]]; then
    echo "Missing agent definition: $source" >&2
    status=1
    continue
  fi
  if [[ "$target" -ef "$source" ]]; then
    continue
  fi
  if [[ -L "$target" ]] || { [[ -e "$target" ]] && ! grep -Fq '<!-- PhoenixTW managed agent -->' "$target"; }; then
    echo "Preserved existing agent: $target" >&2
    status=1
    continue
  fi
  if [[ "$mode" == copy ]]; then
    cp "$source" "$target"
  else
    ln -sfn "$source" "$target"
  fi
  echo "Installed agent: $target"
done
exit "$status"
