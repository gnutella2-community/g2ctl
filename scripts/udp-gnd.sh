#!/usr/bin/env bash
# Builds the leaf of the bind-first experiment and runs it with a test hub that sends it
# Gnutella2 datagrams: two processes on this computer, over TCP and UDP on 127.0.0.1.
# scripts/verify.sh and CI do not run it.
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "== bind-first/gnd_hub.py --self-test"
python3 -I bind-first/gnd_hub.py --self-test
scripts/build-leaf.sh bind-first "$work/leaf"
echo "== bind-first/gnd_hub.py"
python3 -I bind-first/gnd_hub.py "$work/leaf" "$@"
