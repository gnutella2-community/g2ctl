#!/usr/bin/env bash
# Builds the bind-first experiment and runs it: one leaf and one test hub, two processes
# on this computer, over TCP and UDP on 127.0.0.1. scripts/verify.sh and CI do not run it.
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "== bind-first/hub.py --self-test"
python3 -I bind-first/hub.py --self-test
scripts/build-leaf.sh bind-first "$work/leaf"
echo "== bind-first/hub.py"
python3 -I bind-first/hub.py "$work/leaf" "$@"
