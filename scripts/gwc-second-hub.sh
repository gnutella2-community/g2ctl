#!/usr/bin/env bash
# Builds the experiments that go on to a second hub when the first one does not take the leaf, and
# runs them: one client, and one program that plays the web cache and the hubs. Both run in a network
# namespace of their own, which has only the loopback interface. With --offline it ends before that,
# after the tests without a connection. scripts/verify.sh does not run it, and scripts/verify-gwc.sh
# does.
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
# not have. Blood reads one directory for each package, so the shared sources are copied, and the
# two files named link.blood get different names.
cp hub_plan.blood gwc.blood gwc_http.blood session.blood handshake.blood node_information.blood gnd.blood gnd_out.blood frame.blood tree.blood packet.blood "$work"
cp loopback/{link,door,mail,port,wire_tests}.blood bind-first/{bound,main,identity}.blood discovery/{stay,trip_tests}.blood second-hub/*.blood "$work"
cp gwc-http/link.blood "$work/http_link.blood"
here=$PWD
cd "$work"
step "$blood" check
step "$blood" lint
step "$here/scripts/all-tests.sh" "$blood"
step "$blood" build -o "$work/client"
cd "$here"
[[ ${1-} == --offline ]] && exit
[[ ${1-} == --build ]] && { cp "$work/client" "$2"; exit; }
echo "== second-hub/network.py"
scripts/alone.sh python3 -I second-hub/network.py "$work/client"
