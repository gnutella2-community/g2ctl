#!/usr/bin/env bash
# Builds the experiment with a web cache over HTTPS and runs it: one client of two processes, and
# one test server with certificates that are made for this run. Both run in a network namespace of
# their own, which has only the loopback interface. With --offline it ends before that, after the
# tests without a connection. scripts/verify.sh does not run it, and scripts/verify-gwc.sh does.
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

# The engine has a manifest of its own, because it needs capabilities that the command line must
# not have. Blood reads one directory for each package, so the shared sources are copied.
step "$blood" build -o "$work/g2ctl"
mkdir "$work/src"
cp gwc.blood gwc_http.blood loopback/wire_tests.blood gwc-https/*.blood "$work/src"
here=$PWD
cd "$work/src"
step "$blood" check
step "$blood" lint
step "$here/scripts/all-tests.sh" "$blood"
step "$blood" build -o "$work/engine"
cd "$here"
python3 -c 'import ssl, sys; print("== Python", sys.version.split()[0], "with", ssl.OPENSSL_VERSION)'
[[ ${1-} == --offline ]] && { step python3 -I gwc-https/channel_tests.py; exit; }
step scripts/alone.sh python3 -I gwc-https/channel_tests.py
step scripts/alone.sh python3 -I gwc-https/lab.py "$work/engine" "$work/g2ctl"
