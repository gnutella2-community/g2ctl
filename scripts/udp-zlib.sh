#!/usr/bin/env bash
# Builds the leaf of the bind-first experiment and lets it exchange compressed packets with a
# test hub that has Python's zlib: about 25 seconds with the build. Two processes on this
# computer for each run, over TCP and UDP on 127.0.0.1. scripts/verify.sh and CI do not run it.
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "== bind-first/zlib_hub.py --self-test"
python3 -I bind-first/zlib_hub.py --self-test
scripts/build-leaf.sh bind-first "$work/leaf"
echo "== bind-first/zlib_hub.py"
python3 -I bind-first/zlib_hub.py "$work/leaf" "$@"
