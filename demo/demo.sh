#!/usr/bin/env bash
# kpin terminal demo: provision a vault, add a secret via stdin, and inject it
# into one child process without printing the value.
#
# Runs entirely inside a throwaway HOME under mktemp; nothing real is touched.
set -euo pipefail

# Resolve kpin before overriding HOME so the real ~/.kpin is never used.
KPIN_BIN="$(command -v kpin)"

DEMO_ROOT="$(mktemp -d)"
DEMO_HOME="$DEMO_ROOT/user"
DEMO_PROJECT="$DEMO_ROOT/demo-app"
cleanup() { rm -rf "$DEMO_ROOT"; }
trap cleanup EXIT

mkdir -p "$DEMO_HOME" "$DEMO_PROJECT"
export HOME="$DEMO_HOME"
export XDG_CONFIG_HOME="$DEMO_HOME/.config"
unset KPIN_CONFIG
cd "$DEMO_PROJECT"

TYPE_DELAY="${TYPE_DELAY:-0.025}"
STEP_PAUSE="${STEP_PAUSE:-0.7}"

type_line() {
  local text="$1" index
  for ((index = 0; index < ${#text}; index++)); do
    printf '%s' "${text:index:1}"
    sleep "$TYPE_DELAY"
  done
  printf '\n'
}

sleep 0.4

type_line '# 1. Create a per-project vault + 0600 keyfile'
type_line '$ kpin init --project demo-app'
"$KPIN_BIN" init --project demo-app
sleep "$STEP_PAUSE"

type_line "# 2. Store a secret (value never echoed back)"
type_line "\$ printf %s 'MOCK_API_KEY_9f8e7d' | kpin add attribute MOCK_API_KEY --stdin"
printf %s 'MOCK_API_KEY_9f8e7d' | "$KPIN_BIN" add attribute MOCK_API_KEY --stdin
sleep "$STEP_PAUSE"

type_line '# 3. Agent-safe inspection: names and presence only'
type_line '$ kpin list attributes'
"$KPIN_BIN" list attributes
type_line '$ kpin validate MOCK_API_KEY'
"$KPIN_BIN" validate MOCK_API_KEY
sleep "$STEP_PAUSE"

type_line '# 4. Inject into one child process — shell stays clean'
type_line '$ echo "shell: ${MOCK_API_KEY:-<unset>}"'
echo "shell: ${MOCK_API_KEY:-<unset>}"
type_line "\$ kpin run -- sh -c 'echo \"child: got \${#MOCK_API_KEY}-char secret\"'"
"$KPIN_BIN" run -- sh -c 'echo "child: got ${#MOCK_API_KEY}-char secret"'
sleep 1.5
printf '\n'
