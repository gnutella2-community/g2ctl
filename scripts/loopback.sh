#!/usr/bin/env bash
# Builds the loopback experiment and runs it: one leaf and one test hub, two
# processes on this computer, over TCP on 127.0.0.1. It is the only thing here that
# opens a connection, so scripts/verify.sh and CI do not run it.
#
# The leaf has a manifest of its own, because it needs capabilities that the command
# line must not have. Blood reads one directory for each package and no links out of
# it, so the shared sources are copied to a temporary directory for the build.
set -euo pipefail
cd "$(dirname "$0")/.."

export BLOOD_NO_VERDICT_CACHE=1
root=$PWD
blood=$(mise which blood)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

step() {
  echo "== $*"
  "$@"
}

cp session.blood handshake.blood frame.blood packet.blood loopback/*.blood "$work"
cd "$work"
step "$blood" --version
step "$blood" check
step "$blood" lint
step "$blood" test
step "$blood" build -o ./leaf
step python3 -I "$root/loopback/hub.py" ./leaf "$@"
