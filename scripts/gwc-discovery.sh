#!/usr/bin/env bash
# Builds the experiment that goes from the answer of a web cache to a Gnutella2 session, and runs
# it: one client, and one program that plays the cache, two hubs and a listener that nobody may
# contact. Both run in a network namespace of their own, which has only the loopback interface.
# scripts/verify.sh and CI do not run it.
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
cp discovery.blood gwc.blood gwc_http.blood session.blood handshake.blood node_information.blood gnd.blood gnd_out.blood frame.blood tree.blood packet.blood "$work"
cp loopback/{link,door,mail,port,wire_tests}.blood bind-first/{bound,main,identity}.blood discovery/*.blood "$work"
cp gwc-http/link.blood "$work/http_link.blood"
here=$PWD
cd "$work"
step "$blood" check
step "$blood" lint
step "$blood" test
step "$blood" build -o "$work/client"
cd "$here"
[[ ${1-} == --build ]] && { cp "$work/client" "$2"; exit; }
echo "== discovery/network.py"
unshare --user --map-root-user --net python3 -I discovery/network.py "$work/client"
