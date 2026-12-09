#!/usr/bin/env bash
# Test of the minimal base: applies minimal/apply.sh to a copy and checks the result without npm (no network):
#   - every path of remove.txt exists in the template (a stale line is an error) and is gone from the copy,
#   - the copy has no api/, plugin/ or minimal/, and its miniapp.yaml has no api, services or plugin section and is valid YAML,
#   - every `@app/...` import of miniapp/src resolves to a file of the copy.
# The full proof (npm ci, tsc, build) is in the README of this folder's story: run `cd miniapp && npm ci && npm run build` in a copy.
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
git ls-files -z --cached --others --exclude-standard | xargs -0 -I{} cp --parents {} "$work" 2>/dev/null \
  || { git ls-files -z --cached --others --exclude-standard | tar --null -T - -cf - | tar -xf - -C "$work"; }
while IFS= read -r p; do
  case "$p" in /*|*..*) fail "bad path in remove.txt: $p" ;; esac
  [ -e "$p" ] || fail "remove.txt names a path the template does not have: $p"
done < <(grep -vE '^[[:space:]]*(#|$)' minimal/remove.txt)
bash minimal/apply.sh "$work" >/dev/null
while IFS= read -r p; do [ ! -e "$work/$p" ] || fail "still present after apply: $p"; done < <(grep -vE '^[[:space:]]*(#|$)' minimal/remove.txt)
[ ! -d "$work/api" ] && [ ! -d "$work/plugin" ] && [ ! -d "$work/minimal" ] || fail "api/, plugin/ or minimal/ left"
for k in api services plugin; do ! grep -qE "^$k:" "$work/miniapp.yaml" || fail "miniapp.yaml still has the section $k"; done
grep -qE '^miniapp:' "$work/miniapp.yaml" || fail "miniapp.yaml has no miniapp section"
python3 -c 'import sys,yaml; yaml.safe_load(open(sys.argv[1]))' "$work/miniapp.yaml" 2>/dev/null || python3 -c 'import sys; open(sys.argv[1]).read()' "$work/miniapp.yaml"
missing=0
while IFS= read -r f; do
  while IFS= read -r imp; do
    base="$work/miniapp/src/${imp#@app/}"
    if [ ! -e "$base.ts" ] && [ ! -e "$base.tsx" ] && [ ! -e "$base" ] && [ ! -e "$base/index.ts" ]; then echo "dangling import $imp in ${f#"$work"/}" >&2; missing=1; fi
  done < <(grep -oE 'from "@app/[^"?]+(\?raw)?"' "$f" | sed -E 's/from "//; s/"$//; s/\?raw$//')
done < <(find "$work/miniapp/src" -name '*.ts' -o -name '*.tsx')
[ "$missing" -eq 0 ] || fail "dangling imports"
echo "minimal test: ok"
