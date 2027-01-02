#!/usr/bin/env bash
# Builds the client of scripts/gwc-second-hub.sh, and runs it in pairs: once with a stop between the
# first hub and the second, and once without.
#
#   scripts/second-hub-stop.sh [PAIRS]
#
# Without a number there are ten pairs. Both programs run in a network namespace of their own, which
# has only the loopback interface. Neither scripts/verify.sh nor scripts/verify-gwc.sh runs this.
set -euo pipefail
cd "$(dirname "$0")/.."

pairs=${1:-10}
[[ $pairs =~ ^[1-9][0-9]{0,2}$ ]] || { echo "usage: $0 [PAIRS], from 1 to 999" >&2; exit 2; }
# Each run has a limit of 15 seconds in the program. This one is longer than all of them together.
[[ ${2-} == --limited ]] || exec timeout --kill-after=10 $((120 + 40 * pairs)) scripts/second-hub-stop.sh "$pairs" --limited

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
scripts/gwc-second-hub.sh --build "$work/client"
echo "== second-hub/stop.py"
scripts/alone.sh python3 -I second-hub/stop.py "$work/client" "$pairs"
