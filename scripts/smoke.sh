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
       g2ctl packet decode HEX

Commands:
  packet decode HEX  Read one empty ping (/PI) or pong (/PO), show how it is
                     encoded and rebuild its bytes. HEX is one argument, with
                     one space between the pairs: \"08 50 49\"

Options:
  --help     Show this help
  --version  Show the name and the project status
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

# The four forms: gnutella2-spec, commit 12672e51, tests/framing.json.
expect "F2-PI" 0 "name=/PI length_octets=0 payload_length=0 reencoded=08 50 49
" "" packet decode "08 50 49"
expect "F3-PI" 0 "name=/PI length_octets=1 payload_length=0 reencoded=48 00 50 49
" "" packet decode "48 00 50 49"
expect "F2-PO" 0 "name=/PO length_octets=0 payload_length=0 reencoded=08 50 4F
" "" packet decode "08 50 4F"
expect "F3-PO, lower case" 0 "name=/PO length_octets=1 payload_length=0 reencoded=48 00 50 4F
" "" packet decode "48 00 50 4f"

expect "truncated packet" 2 "" "g2ctl: invalid G2 packet: it ends before its header does
" packet decode "48 00 50"
expect "zero byte in the name" 2 "" "g2ctl: invalid G2 packet: its name has a zero byte
" packet decode "08 50 00"
expect "body, tests/khl.json V1 cut short" 2 "" "g2ctl: outside this experiment: the packet declares a body of 4 bytes
" packet decode "48 04 54 53"
expect "flag, tests/ping-pong.json V1 cut short" 2 "" "g2ctl: outside this experiment: the control byte has a flag set
" packet decode "4C 0B 50 49"
expect "two packets" 2 "" "g2ctl: outside this experiment: the hex text is longer than 11 characters
" packet decode "08 50 49 08 50 4F"
expect "huge argument" 2 "" "g2ctl: outside this experiment: the hex text is longer than 11 characters
" packet decode "$(printf '%0100000d' 0)"
expect "empty text" 2 "" "g2ctl: the hex text is empty
" packet decode ""
expect "incomplete pair" 2 "" "g2ctl: invalid hex text: write pairs with one space between them, such as \"08 50 49\"
" packet decode "08 5"
expect "no HEX" 2 "" "g2ctl: missing argument after 'decode'
$hint" packet decode
expect "HEX without quotes" 2 "" "g2ctl: unexpected extra argument: 50
$hint" packet decode 08 50 49

exit "$failed"
