#!/usr/bin/env bash
# Builds the experiment with a web cache over HTTPS and runs it: one client of two processes, and
# one test server with certificates that are made for this run. All of it runs in a network
# namespace of its own, which has only the loopback interface. scripts/verify.sh and CI do not run it.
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
alone() { step unshare --user --map-root-user --net python3 -I "$@"; }

# The engine has a manifest of its own, because it needs capabilities that the command line must
# not have. Blood reads one directory for each package, so the shared sources are copied.
step "$blood" build -o "$work/g2ctl"
mkdir "$work/src"
cp gwc.blood gwc_http.blood loopback/wire_tests.blood gwc-https/*.blood "$work/src"
here=$PWD
cd "$work/src"
step "$blood" check
step "$blood" lint
step "$blood" test
step "$blood" build -o "$work/engine"
cd "$here"
python3 -c 'import ssl, sys; print("== Python", sys.version.split()[0], "with", ssl.OPENSSL_VERSION)'
alone gwc-https/channel_tests.py
alone gwc-https/lab.py "$work/engine" "$work/g2ctl"
