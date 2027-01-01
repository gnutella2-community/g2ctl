#!/usr/bin/env bash
# Builds the experiment with a web cache over HTTP and runs it: one client and one test server,
# two processes over TCP on 127.0.0.1, in a network namespace that has only the loopback interface.
# With --offline it ends before that, after the tests without a connection. A number instead says
# how often the mixed answers run. scripts/verify.sh does not run it, and scripts/verify-gwc.sh does.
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
here=$PWD
cd "$work/src"
step "$blood" check
step "$blood" lint
step "$here/scripts/all-tests.sh" "$blood"
step "$blood" build -o "$work/client"
cd "$here"
[[ ${1-} == --offline ]] && exit
echo "== gwc-http/cache.py"
scripts/alone.sh python3 -I gwc-http/cache.py "$work/client" "$work/g2ctl" "$@"
