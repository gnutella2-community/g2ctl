#!/usr/bin/env bash
# Builds the experiment with a web cache over HTTP and runs it: one client and one test server,
# two processes on this computer, over TCP on 127.0.0.1. scripts/verify.sh and CI do not run it.
set -euo pipefail
cd "$(dirname "$0")/.."

export BLOOD_NO_VERDICT_CACHE=1
blood=$(mise which blood)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

step() {
  echo "== $*"
  "$@"
}

# The client has a manifest of its own, because it needs capabilities that the command line must
# not have. Blood reads one directory for each package, so the shared sources are copied. The
# command line is among them for the functions that print an answer.
step "$blood" build -o "$work/g2ctl"
mkdir "$work/src"
cp gwc.blood gwc_http.blood main.blood hex.blood packet.blood frame.blood tree.blood loopback/wire_tests.blood gwc-http/*.blood "$work/src"
cd "$work/src"
step "$blood" check
step "$blood" lint
step "$blood" test
step "$blood" build -o "$work/client"
cd "$OLDPWD"
echo "== gwc-http/cache.py"
python3 -I gwc-http/cache.py "$work/client" "$work/g2ctl" "$@"
