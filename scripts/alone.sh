#!/usr/bin/env bash
# Runs a command in a network namespace of its own, which has only the loopback interface.
#
#   scripts/alone.sh COMMAND [ARGUMENT...]
#
# It shows that first. If the namespace cannot be made, or has another interface or a route to
# anywhere else, it says so and does not start the command. It tries no connection to find out.
# This is about IP: a socket with a path in the file system can still be reached.
set -euo pipefail

refuse() {
  echo "alone: $*. The command was not started." >&2
  exit 3
}

[[ $# -gt 0 && $* != --inside ]] || refuse "there is no command"
if [[ $1 != --inside ]]; then
  unshare --user --map-root-user --net true || refuse "this system does not let a user make a network namespace"
  exec unshare --user --map-root-user --net "$0" --inside "$@"
fi
shift

interfaces=$(tail -n +3 /proc/self/net/dev | cut -d: -f1 | xargs)
[[ $interfaces == lo ]] || refuse "there are other interfaces than loopback: $interfaces"
ip link set lo up || refuse "the loopback interface cannot be used"
# The kernel keeps its own routes to loopback for IPv6 in this list, and none for IPv4.
routes=$(tail -n +2 /proc/self/net/route) || refuse "the routes cannot be read"
routes6=$(sed '/ lo$/d' /proc/self/net/ipv6_route) || refuse "the IPv6 routes cannot be read"
[[ -z $routes$routes6 ]] || refuse "there are routes to other places"
echo "alone: the only interface is loopback, and there is no route to anywhere else"
exec "$@"
