#!/usr/bin/env bash
# Runs the Blood tests of the package in this directory with the compiler BLOOD, and fails if one
# that is written here did not run.
#
#   scripts/all-tests.sh BLOOD
set -euo pipefail

written=$(cat ./*.blood | grep -c '^test "')
report=$("$1" test 2>&1) || { echo "$report"; exit 1; }
echo "$report"
ran=$(sed -n 's/^ok .* executed=\([0-9]*\) .*/\1/p' <<<"$report")
[[ $ran == "$written" ]] || { echo "all-tests: $written Blood tests are written here, and ${ran:-none} ran" >&2; exit 1; }
echo "all-tests: all $written Blood tests ran"
