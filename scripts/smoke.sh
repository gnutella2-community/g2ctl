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

# What the next invocations read from standard input.
input=/dev/null

# expect NAME EXIT_CODE STDOUT STDERR [ARGUMENT...]
expect() {
  local name="$1" want_code="$2" code=0
  printf '%s' "$3" >"$dir/want_out"
  printf '%s' "$4" >"$dir/want_err"
  shift 4
  "$bin" "$@" >"$dir/out" 2>"$dir/err" <"$input" || code=$?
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
       g2ctl packet inspect HEX
       g2ctl packet tree HEX
       g2ctl gwc inspect

Commands:
  packet decode HEX   Read one empty ping (/PI) or pong (/PO), show how it is
                      encoded and rebuild its bytes
  packet inspect HEX  Read the frame of any one whole packet, show its fields
                      and rebuild its bytes. The body is not interpreted
  packet tree HEX     Read a whole packet and the packets inside it, show one
                      line for each and rebuild the bytes
  gwc inspect         Read the body of one GWebCache answer for Gnutella2 from
                      standard input and list its hosts, each address once.
                      It contacts nobody

HEX is one argument, with one space between the pairs: \"08 50 49\"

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

# V1 to V6: gnutella2-spec, commit 12672e51, tests/packet-structure.json.
# inspect_ok NAME HEX FIELDS
inspect_ok() {
  expect "inspect $1" 0 "$3 reencoded=$2
" "" packet inspect "$2"
}
inspect_ok "V1" "40 02 41 01 02" \
  "name_hex=41 length_octets=1 byte_order=little compound=false header_length=3 body_length=2"
inspect_ok "V2" "44 05 58 40 02 41 01 02" \
  "name_hex=58 length_octets=1 byte_order=little compound=true header_length=3 body_length=5"
inspect_ok "V3" "44 08 58 40 02 41 01 02 00 03 04" \
  "name_hex=58 length_octets=1 byte_order=little compound=true header_length=3 body_length=8"
inspect_ok "V4" "04 41" \
  "name_hex=41 length_octets=0 byte_order=little compound=true header_length=2 body_length=0"
inspect_ok "V5" "44 0E 58 44 06 42 40 01 43 05 00 06 40 02 41 01 02" \
  "name_hex=58 length_octets=1 byte_order=little compound=true header_length=3 body_length=14"
# The outer length gives the end of a packet, whatever its body holds.
inspect_ok "compound flag, body without a whole child" "44 01 58 FF" \
  "name_hex=58 length_octets=1 byte_order=little compound=true header_length=3 body_length=1"
inspect_ok "F2-PI" "08 50 49" \
  "name_hex=5049 length_octets=0 byte_order=little compound=false header_length=3 body_length=0"
inspect_ok "F3-PI" "48 00 50 49" \
  "name_hex=5049 length_octets=1 byte_order=little compound=false header_length=4 body_length=0"
inspect_ok "F2-PO" "08 50 4F" \
  "name_hex=504F length_octets=0 byte_order=little compound=false header_length=3 body_length=0"
inspect_ok "F3-PO" "48 00 50 4F" \
  "name_hex=504F length_octets=1 byte_order=little compound=false header_length=4 body_length=0"
# The session of the experimental leaf takes these for a ping and a pong. The commands
# keep the bytes and the flag, and `packet decode` still takes four forms only.
inspect_ok "F3-PI with the compound flag" "4C 00 50 49" \
  "name_hex=5049 length_octets=1 byte_order=little compound=true header_length=4 body_length=0"
inspect_ok "F2-PO with the compound flag" "0C 50 4F" \
  "name_hex=504F length_octets=0 byte_order=little compound=true header_length=3 body_length=0"
expect "decode, F3-PI with the compound flag" 2 "" "g2ctl: outside this experiment: the control byte has a flag set
" packet decode "4C 00 50 49"

# A body of 300 bytes, in both byte orders, built here.
zeros="$(printf '00 %.0s' $(seq 299))"
inspect_ok "V6 with its body" "80 2C 01 41 ${zeros}07" \
  "name_hex=41 length_octets=2 byte_order=little compound=false header_length=4 body_length=300"
inspect_ok "V6 with its body, big-endian" "82 01 2C 41 ${zeros}07" \
  "name_hex=41 length_octets=2 byte_order=big compound=false header_length=4 body_length=300"

# inspect_error NAME HEX PROBLEM
inspect_error() {
  expect "inspect $1" 2 "" "g2ctl: $3
" packet inspect "$2"
}
inspect_error "V6, header only" "80 2C 01 41" "incomplete G2 packet: bytes missing from its body: 300"
inspect_error "V6, 299 bytes" "80 2C 01 41 ${zeros% }" "incomplete G2 packet: bytes missing from its body: 1"
inspect_error "V6, 301 bytes" "80 2C 01 41 ${zeros}07 08" "not one exact packet: bytes after its end: 1"
inspect_error "header cut short" "80 2C 01" "incomplete G2 packet: it ends before its header does"
inspect_error "zero control byte" "00 41" "invalid G2 packet: its control byte is zero"
inspect_error "zero byte in the name" "04 00" "invalid G2 packet: its name has a zero byte"
inspect_error "reserved bit" "41 02 41 01 02" "outside this experiment: the reserved bit of the control byte is set"
inspect_error "body over the limit" "C0 FF FF FF 41" "outside this experiment: the packet declares a body of 16777215 bytes, and the limit is 65536"
inspect_error "incomplete pair" "40 0" "invalid hex text: write pairs with one space between them, such as \"08 50 49\""
inspect_error "4097 bytes" "$(printf '00 %.0s' $(seq 4096))00" "outside this experiment: the hex text is longer than 12287 characters"
expect "inspect without HEX" 2 "" "g2ctl: missing argument after 'inspect'
$hint" packet inspect
expect "inspect, HEX without quotes" 2 "" "g2ctl: 'packet inspect' takes one argument: put the pairs in quotes
$hint" packet inspect 04 41

# tree_ok NAME HEX LINES
tree_ok() {
  expect "tree $1" 0 "$3
reencoded=$2
" "" packet tree "$2"
}
# tree_error NAME HEX PROBLEM
tree_error() {
  expect "tree $1" 2 "" "g2ctl: $3
" packet tree "$2"
}
tree_ok "V1" "40 02 41 01 02" \
  "depth=0 offset=0 name_hex=41 children=0 terminator=false payload_length=2"
tree_ok "V2" "44 05 58 40 02 41 01 02" \
  "depth=0 offset=0 name_hex=58 children=1 terminator=false payload_length=0
depth=1 offset=3 name_hex=41 children=0 terminator=false payload_length=2"
tree_ok "V3" "44 08 58 40 02 41 01 02 00 03 04" \
  "depth=0 offset=0 name_hex=58 children=1 terminator=true payload_length=2
depth=1 offset=3 name_hex=41 children=0 terminator=false payload_length=2"
tree_ok "V4" "04 41" \
  "depth=0 offset=0 name_hex=41 children=0 terminator=false payload_length=0"
tree_ok "V5" "44 0E 58 44 06 42 40 01 43 05 00 06 40 02 41 01 02" \
  "depth=0 offset=0 name_hex=58 children=2 terminator=false payload_length=0
depth=1 offset=3 name_hex=42 children=1 terminator=true payload_length=1
depth=2 offset=6 name_hex=43 children=0 terminator=false payload_length=1
depth=1 offset=12 name_hex=41 children=0 terminator=false payload_length=2"
tree_ok "F3-PI" "48 00 50 49" \
  "depth=0 offset=0 name_hex=5049 children=0 terminator=false payload_length=0"
tree_ok "F3-PI with the compound flag" "4C 00 50 49" \
  "depth=0 offset=0 name_hex=5049 children=0 terminator=false payload_length=0"
tree_ok "zero byte after the last child" "44 06 58 40 02 41 01 02 00" \
  "depth=0 offset=0 name_hex=58 children=1 terminator=true payload_length=0
depth=1 offset=3 name_hex=41 children=0 terminator=false payload_length=2"
tree_ok "big-endian root" "46 05 58 80 00 01 41 AA" \
  "depth=0 offset=0 name_hex=58 children=1 terminator=false payload_length=0
depth=1 offset=3 name_hex=41 children=0 terminator=false payload_length=1"
tree_ok "little-endian root" "44 05 58 82 01 00 41 AA" \
  "depth=0 offset=0 name_hex=58 children=1 terminator=false payload_length=0
depth=1 offset=3 name_hex=41 children=0 terminator=false payload_length=1"

# Whole frames for inspect, with a body that is wrong.
inspect_ok "zero byte in place of a child" "44 01 58 00" \
  "name_hex=58 length_octets=1 byte_order=little compound=true header_length=3 body_length=1"
tree_error "zero byte in place of a child" "44 01 58 00" \
  "invalid G2 packet: a compound body starts with a zero byte, not a child (offset 3)"
inspect_ok "child past the end of its parent" "44 08 58 44 03 42 40 01 43 04 41" \
  "name_hex=58 length_octets=1 byte_order=little compound=true header_length=3 body_length=8"
tree_error "child past the end of its parent" "44 08 58 44 03 42 40 01 43 04 41" \
  "in a child: incomplete G2 packet: bytes missing from its body: 1 (offset 6)"

# A root with 1024 children, 2048 bytes: one packet too many.
children="$(printf ' 04 41%.0s' $(seq 1023))"
tree_error "1025 packets" "84 00 08 58$children 04 41" \
  "outside this experiment: there are more than 1024 packets, the root included (offset 2050)"
# Seventeen compound packets, one in the other, and 04 41 in the last.
levels=""
for left in $(seq 16 -1 0); do levels+="$(printf '44 %02X 58 ' $((2 + 3 * left)))"; done
tree_error "17 levels" "${levels}04 41" \
  "outside this experiment: a packet is more than 16 levels under the root (offset 51)"
tree_error "bytes after the packet" "04 41 04" "not one exact packet: bytes after its end: 1 (offset 2)"
tree_error "incomplete pair" "40 0" "invalid hex text: write pairs with one space between them, such as \"08 50 49\""
expect "tree without HEX" 2 "" "g2ctl: missing argument after 'tree'
$hint" packet tree
expect "tree, HEX without quotes" 2 "" "g2ctl: 'packet tree' takes one argument: put the pairs in quotes
$hint" packet tree 04 41

# V1 is not a packet for decode.
expect "decode V1" 2 "" "g2ctl: outside this experiment: the hex text is longer than 11 characters
" packet decode "40 02 41 01 02"

# Answers of a web cache, from standard input. printf writes the line ends of the body.
# gwc_ok NAME BODY STDOUT and gwc_error NAME BODY PROBLEM
gwc_ok() {
  input="$dir/body"
  printf "$2" >"$input"
  expect "gwc $1" 0 "$3
" "" gwc inspect
  input=/dev/null
}
gwc_error() {
  input="$dir/body"
  printf "$2" >"$input"
  expect "gwc $1" 2 "" "g2ctl: $3
" gwc inspect
  input=/dev/null
}

answer='i|pong|lab|gnutella2\nh|192.0.2.10:6346|90\nh|192.0.2.10:6346|12\nh|192.0.2.10:6347|30\nh|198.51.100.8:6346|7\nu|http://cache.invalid/|0\n'
found="network=gnutella2 hosts=4 duplicates=1 candidates=3 caches=1 other=0
candidate=192.0.2.10:6346 lowest_age=12
candidate=192.0.2.10:6347 lowest_age=30
candidate=198.51.100.8:6346 lowest_age=7"
gwc_ok "main answer" "$answer" "$found"
gwc_ok "main answer with CRLF" "${answer//'\n'/'\r\n'}" "$found"
gwc_ok "no host" 'i|pong|lab|gnutella2\nu|http://cache.invalid/|0\n' \
  "network=gnutella2 hosts=0 duplicates=0 candidates=0 caches=1 other=0"
gwc_ok "no network in the pong" 'I|pong|lab\n' "network=unstated hosts=0 duplicates=0 candidates=0 caches=0 other=0"
gwc_error "bad last line" "${answer}h|203.0.113.5:65536|1\n" "invalid GWC answer: the port in line 7 is not a number from 1 to 65535"
gwc_error "another network" "${answer/gnutella2/gnutella}" "another network: line 1 says that the cache does not serve gnutella2"
gwc_error "another network after the hosts" "${answer}i|nets|gnutella\n" "another network: line 7 says that the cache does not serve gnutella2"
gwc_error "hosts without a pong" 'h|192.0.2.10:6346|12\n' "invalid GWC answer: it has no pong, and the request asks for one"
gwc_error "error of the cache" 'ERROR private-text\n' "the cache reports an error in line 1"
gwc_error "headers too" "HTTP/1.1 200 OK\r\nX-Text: private-text\r\n\r\n$answer" "invalid GWC answer: line 1 does not start with a letter or digit and a bar"
gwc_error "no line end at the end" "${answer}h|203.0.113.5:6346|1" "invalid GWC answer: line 7 has no line end, so it may be cut short"
gwc_error "NUL" 'i|pong|lab\0|gnutella2\n' "invalid GWC answer: line 1 has a control byte"
gwc_error "nothing" "" "invalid GWC answer: it has no line with text"

# The program reads 4096 bytes at a time. Here the CR of a line end is the last byte of the
# first piece, and the next line is the last one that it must not lose.
long="$(printf 'x%.0s' $(seq 1000))"
gwc_ok "CRLF between two reads" "i|pong|lab|gnutella2\r\nx|$long\r\nx|$long\r\nx|$long\r\nx|$long\r\nx|${long:0:55}\r\nh|192.0.2.10:6346|5\r\n" \
  "network=gnutella2 hosts=1 duplicates=0 candidates=1 caches=0 other=5
candidate=192.0.2.10:6346 lowest_age=5"
[ "$(head -c 4096 "$dir/body" | tail -c 1 | od -An -tx1 | tr -d ' ')" = 0d ] || { echo "FAIL  the CR is not byte 4096"; failed=1; }

# A body that comes slowly through a pipe, cut inside a line, is still read to its end.
input="$dir/pipe"
mkfifo "$input"
{ printf 'i|pong|lab|gnutella2\nh|192.0.2.1'; sleep 0.2; printf '0:6346|5\n'; } >"$input" &
expect "gwc slow pipe" 0 "network=gnutella2 hosts=1 duplicates=0 candidates=1 caches=0 other=0
candidate=192.0.2.10:6346 lowest_age=5
" "" gwc inspect
wait

# The limits, with the last bytes in a later read, and input without an end.
hosts="$(for i in $(seq 0 63); do printf 'h|203.0.113.%d:6346|50\\n' "$i"; done)"
gwc_error "late error after many hosts" "i|pong|lab|gnutella2\n$hosts$hosts${hosts}h|203.0.113.5:0|1\n" "invalid GWC answer: the port in line 194 is not a number from 1 to 65535"
gwc_error "65 candidates" "i|pong|lab|gnutella2\n${hosts}h|203.0.113.64:6346|50\n" \
  "outside this experiment: there are more than 64 different hosts, from line 66 on"
gwc_error "1025 bytes in a line" "i|pong|lab|gnutella2\nx|$long${long:0:23}" "outside this experiment: line 2 is longer than 1024 bytes"
blank="$(printf '\\n%.0s' $(seq 255))"
gwc_ok "256 lines" "i|pong|lab\n$blank" "network=unstated hosts=0 duplicates=0 candidates=0 caches=0 other=0"
gwc_error "257 lines" "i|pong|lab\n$blank\n" "outside this experiment: there are more than 256 lines"
# 11 bytes, then 65 lines of 1003 bytes and one of 330: 65536 in all.
lines="$(printf "x|$long\\\\n%.0s" $(seq 65))"
gwc_ok "65536 bytes" "i|pong|lab\n${lines}x|${long:0:327}\n" "network=unstated hosts=0 duplicates=0 candidates=0 caches=0 other=66"
gwc_error "65537 bytes" "i|pong|lab\n${lines}x|${long:0:328}\n" "outside this experiment: the answer is longer than 65536 bytes"
input=/dev/zero
expect "gwc input without an end" 2 "" "g2ctl: invalid GWC answer: line 1 has a control byte
" gwc inspect
input=/
expect "gwc input that cannot be read" 1 "" "g2ctl: cannot read standard input
" gwc inspect
input=/dev/null
expect "gwc without a command" 2 "" "g2ctl: missing argument after 'gwc'
$hint" gwc
expect "gwc inspect with an address" 2 "" "g2ctl: unexpected extra argument: http://cache.invalid/
$hint" gwc inspect http://cache.invalid/

exit "$failed"
