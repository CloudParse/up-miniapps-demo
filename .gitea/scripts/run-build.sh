#!/usr/bin/env bash
# Run the build command of a miniapp.yaml section (miniapp, plugin or widgets) in its folder, with a scrubbed environment.
#
# `env -i` keeps the runner's variables (CI_*, the Gitea token, anything a step exported) away from the build command, and a
# fresh HOME keeps it away from the runner's home. This is hygiene, NOT a security boundary: the repository's own workflow
# and scripts decide what runs, and a writer of the repository can change them (docs/deploy.md, "Security model").
# The miniapp build also gets UP_DEPLOY_MODE (url or gz, read from the platform by the workflow, story 095): `up-sdk build` reads it.
# Usage: run-build.sh miniapp|plugin|widgets
set -euo pipefail

section="${1:?usage: run-build.sh miniapp|plugin|widgets}"
case "$section" in miniapp | plugin | widgets) ;; *) echo "run-build: unknown section '$section'" >&2; exit 1 ;; esac

here="$(cd "$(dirname "$0")" && pwd)"
config="python3 $here/miniapp_config.py"
dir="$($config get "$section.dir")"
build="$($config get "$section.build")"
if [[ -z "$dir" || -z "$build" ]]; then
  echo "run-build: miniapp.yaml has no $section build" >&2
  exit 1
fi

home="$(mktemp -d)"
trap 'rm -rf "$home"' EXIT
# The whole environment of the build: never empty, so "${build_env[@]}" is safe under `set -u` on bash 3.2 too.
build_env=(PATH="$PATH" HOME="$home" TMPDIR="$home" CI=true)
if [[ "$section" == miniapp && -n "${UP_DEPLOY_MODE:-}" ]]; then
  case "$UP_DEPLOY_MODE" in url | gz) ;; *) echo "run-build: UP_DEPLOY_MODE must be url or gz" >&2; exit 1 ;; esac
  build_env+=(UP_DEPLOY_MODE="$UP_DEPLOY_MODE")
  echo "run-build: deployment mode $UP_DEPLOY_MODE"
fi

cd "$dir"
echo "run-build: $section: $build"
env -i "${build_env[@]}" sh -c "$build"
