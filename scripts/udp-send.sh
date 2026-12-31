#!/usr/bin/env bash
# Builds the leaf of the bind-first experiment and lets it send one packet in parts to a test
# hub, with the real times: about 36 seconds with the build. Two processes on this computer for each run, over
# TCP and UDP on 127.0.0.1. scripts/verify.sh and CI do not run it.
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "== bind-first/send_hub.py --self-test"
python3 -I bind-first/send_hub.py --self-test
scripts/build-leaf.sh bind-first "$work/leaf"
echo "== bind-first/send_hub.py"
python3 -I bind-first/send_hub.py "$work/leaf" "$@"
