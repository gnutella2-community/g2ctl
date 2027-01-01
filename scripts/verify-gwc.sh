#!/usr/bin/env bash
# Checks the four experimental clients of a web cache. CI runs the first part, and the second one
# runs by hand, because the hosted runner lets no user make a network namespace.
#
#   scripts/verify-gwc.sh offline     builds the clients and runs their tests without a connection
#   scripts/verify-gwc.sh [loopback]  does that, and runs the clients against their test servers
#
# The second part runs in network namespaces that have only the loopback interface. Without them
# it fails before it starts anything.
set -euo pipefail
cd "$(dirname "$0")/.."

part=${1-loopback}
case $part in
  offline) limit=300 option=--offline ;;
  loopback) limit=600 option= ;;
  *) echo "usage: scripts/verify-gwc.sh [offline|loopback]" >&2; exit 2 ;;
esac
# `timeout` also passes a signal on to everything that runs under it.
[[ ${2-} == --limited ]] || exec timeout --kill-after=10 "$limit" "$0" "$part" --limited

# Everything temporary is in here, the keys of the test certificates too.
TMPDIR=$(mktemp -d)
export TMPDIR
trap 'rm -rf "$TMPDIR"' EXIT

echo "== $(mise exec -- blood --version), $(python3 -c 'import platform, ssl; print("Python", platform.python_version(), "with", ssl.OPENSSL_VERSION)'), $(unshare --version), Linux $(uname -r)"
[[ $part == offline ]] || scripts/alone.sh true

# The last line of each part of a script. One that is missing is a part that did not run.
blood_end="all-tests: all [1-9][0-9]* Blood tests ran"
python_end="channel_tests: all [1-9][0-9]* tests ran"
scenarios_end="\([1-9][0-9]*\) of \1 scenarios passed.*"
summary=
for client in http discovery second-hub https; do
  echo "== scripts/gwc-$client.sh $option"
  # shellcheck disable=SC2086 # No option is no argument.
  scripts/gwc-$client.sh $option 2>&1 | tee "$TMPDIR/log"
  ends=("$blood_end")
  [[ $client != https ]] || ends+=("$python_end")
  [[ $part == offline ]] || ends+=("$scenarios_end")
  for end in "${ends[@]}"; do
    line=$(grep -x "$end" "$TMPDIR/log") || { echo "verify-gwc: gwc-$client.sh did not say: $end" >&2; exit 1; }
    summary+="gwc-$client: $line"$'\n'
  done
done
echo "== verify-gwc $part: all passed"
echo -n "$summary"
