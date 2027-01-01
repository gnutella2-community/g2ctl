#!/usr/bin/env bash
# Builds the loopback experiment and runs it: one leaf and one test hub, two
# processes on this computer, over TCP on 127.0.0.1. Only this script,
# bind-first.sh, udp-gnd.sh, udp-send.sh, udp-zlib.sh, gwc-http.sh and
# gwc-discovery.sh open connections, and scripts/verify.sh and CI run none of them.
set -euo pipefail
cd "$(dirname "$0")/.."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

scripts/build-leaf.sh loopback "$work/leaf"
echo "== loopback/hub.py"
python3 -I loopback/hub.py "$work/leaf" "$@"
