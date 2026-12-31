#!/usr/bin/env bash
# Checks, tests and builds the experimental leaf. It opens no connection.
#
#   scripts/build-leaf.sh loopback|interop OUT
#
# The first argument says whose identity.blood the leaf has. The leaf has a manifest of
# its own, because it needs capabilities that the command line must not have. Blood
# reads one directory for each package and no links out of it, so the shared sources
# are copied to a temporary directory for the build.
set -euo pipefail
[[ $# -eq 2 && ( $1 == loopback || $1 == interop ) ]] || { echo "usage: $0 loopback|interop OUT" >&2; exit 2; }
out=$(realpath "$2")
identity=$1/identity.blood
cd "$(dirname "$0")/.."

export BLOOD_NO_VERDICT_CACHE=1
blood=$(mise which blood)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

step() {
  echo "== $*"
  "$@"
}

cp session.blood handshake.blood node_information.blood frame.blood tree.blood packet.blood loopback/*.blood "$work"
cp "$identity" "$work/identity.blood"
cd "$work"
step "$blood" --version
step "$blood" check
step "$blood" lint
step "$blood" test
step "$blood" build -o "$out"
