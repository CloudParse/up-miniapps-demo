#!/usr/bin/env bash
# minimal/apply.sh <target>: turns a copy of this template into the minimal base: the mini-app only, one empty screen, no backend,
# no plugin. <target> is the root of a copy of the template (a checkout without .git is fine). The steps:
#   1. delete every path of minimal/remove.txt (the line "minimal" removes this folder from the copy, so the project has no trace of it),
#   2. copy the files of minimal/overlay/ over the copy (same relative paths).
# Idempotent only on a fresh copy. Needs bash, cp, rm. No network.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
target="${1:?usage: minimal/apply.sh <target>}"
[ -d "$target" ] && [ -f "$target/miniapp.yaml" ] || { echo "apply.sh: $target is not a copy of the template" >&2; exit 1; }
target="$(cd "$target" && pwd)"
[ "$target" != "$here/.." ] || [ -n "${UP_MINIMAL_IN_PLACE:-}" ] || { echo "apply.sh: refusing to change the template itself (set UP_MINIMAL_IN_PLACE=1 to force)" >&2; exit 1; }
overlay="$here/overlay"
list="$(grep -vE '^[[:space:]]*(#|$)' "$here/remove.txt")"
[ -d "$overlay" ] || { echo "apply.sh: overlay folder is missing" >&2; exit 1; }
tmp_overlay="$(mktemp -d)"; trap 'rm -rf "$tmp_overlay"' EXIT
cp -R "$overlay/." "$tmp_overlay/"      # step 1 may remove minimal/ itself, which holds the overlay
while IFS= read -r p; do
  case "$p" in /*|*..*) echo "apply.sh: bad path in remove.txt: $p" >&2; exit 1 ;; esac
  rm -rf "${target:?}/$p"
done <<<"$list"
cp -R "$tmp_overlay/." "$target/"
echo "minimal base written in $target"
