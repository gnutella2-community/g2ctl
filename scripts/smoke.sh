#!/usr/bin/env bash
# Runs the built g2ctl and compares its complete output, on both streams, and
# its exit code with what each invocation should give.
# Usage: scripts/smoke.sh [PATH_TO_G2CTL]
set -euo pipefail

bin="${1:-$(dirname "$0")/../g2ctl}"
[ -x "$bin" ] || { echo "smoke: no executable at $bin; run 'blood build' first" >&2; exit 1; }

dir="$(mktemp -d)"
trap 'rm -rf "$dir"' EXIT
failed=0

# expect NAME EXIT_CODE STDOUT STDERR [ARGUMENT...]
expect() {
  local name="$1" want_code="$2" code=0
  printf '%s' "$3" >"$dir/want_out"
  printf '%s' "$4" >"$dir/want_err"
  shift 4
  "$bin" "$@" >"$dir/out" 2>"$dir/err" </dev/null || code=$?
  if [ "$code" -eq "$want_code" ] && cmp -s "$dir/want_out" "$dir/out" && cmp -s "$dir/want_err" "$dir/err"; then
    echo "ok    $name"
  else
    echo "FAIL  $name: exit code $code, expected $want_code"
    diff -u --label "expected stdout" --label "stdout" "$dir/want_out" "$dir/out" || true
    diff -u --label "expected stderr" --label "stderr" "$dir/want_err" "$dir/err" || true
    failed=1
  fi
}

help="g2ctl - study Gnutella2 packet encoding and evaluate the Blood toolchain, offline

ALPHA · EXPERIMENTAL RESEARCH SOFTWARE
Not for production use. Do not connect it to public peers.

Usage: g2ctl [--help | --version]

Options:
  --help     Show this help
  --version  Show the name and the project status

This version has no Gnutella2 command.
"
version="g2ctl (alpha, unreleased)
ALPHA · EXPERIMENTAL RESEARCH SOFTWARE
"
hint="Run 'g2ctl --help' for the available options.
"

expect "no argument"    0 "$help" ""
expect "--help"         0 "$help" "" --help
expect "--version"      0 "$version" "" --version
expect "unknown option" 2 "" "g2ctl: unknown argument: --bogus
$hint" --bogus
expect "extra argument" 2 "" "g2ctl: unexpected extra argument: --bogus
$hint" --help --bogus

exit "$failed"
