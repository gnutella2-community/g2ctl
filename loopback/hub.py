"""The test hub of the loopback experiment.

usage: python3 -I loopback/hub.py LEAF [REPEATS]

It starts the leaf for each scenario, takes one connection from it on 127.0.0.1, and
compares every byte with the literals below. It shares no code with the leaf. The
blocks are invented, with documentation addresses. The ping and the pong are forms F3
and F2 of gnutella2-spec, commit 12672e51, specifications/framing.md.

Only the standard library is used. Nothing here connects to another address or waits
for a fixed time: each step waits for bytes, for the end of the stream or for the end
of the leaf. A scenario that takes longer than WATCHDOG seconds has failed.
"""

import re
import socket
import struct
import subprocess
import sys
import time

WATCHDOG = 30.0
MAX_BLOCK = 4096
MAX_STREAM = 65536
# The most waits of a leaf that has almost nothing to do. One that spins has many more.
MAX_QUIET_WAITS = 20

REQUEST = (
    b"GNUTELLA CONNECT/0.6\r\n"
    b"Listen-IP: 192.0.2.1:6346\r\n"
    b"Remote-IP: 198.51.100.2\r\n"
    b"User-Agent: ExampleLeaf 1.0\r\n"
    b"Accept: application/x-gnutella2\r\n"
    b"X-Hub: False\r\n"
    b"X-Hub-Needed: True\r\n"
    b"\r\n"
)
ANSWER = (
    b"GNUTELLA/0.6 200 OK\r\n"
    b"Listen-IP: 198.51.100.2:6346\r\n"
    b"Remote-IP: 192.0.2.1\r\n"
    b"User-Agent: ExampleHub 1.0\r\n"
    b"Accept: application/x-gnutella2\r\n"
    b"Content-Type: application/x-gnutella2\r\n"
    b"X-Hub: True\r\n"
    b"X-Hub-Needed: False\r\n"
    b"\r\n"
)
CONFIRMATION = (
    b"GNUTELLA/0.6 200 OK\r\n"
    b"Content-Type: application/x-gnutella2\r\n"
    b"X-Hub: False\r\n"
    b"\r\n"
)
PING = b"\x48\x00\x50\x49"
PONG = b"\x08\x50\x4f"


class Failure(Exception):
    pass


def expect(what, got, want):
    if got != want:
        raise Failure(f"{what}: got {got!r}, want {want!r}")


class Peer:
    """The hub's end of one connection, and the leaf at the other end."""

    def __init__(self, leaf, listener, deadline):
        self.leaf = leaf
        self.deadline = deadline
        listener.settimeout(self.left())
        self.socket, address = listener.accept()
        expect("address of the leaf", address[0], "127.0.0.1")
        self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.unread = b""

    def left(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Failure("watchdog")
        return left

    def receive(self):
        self.socket.settimeout(self.left())
        return self.socket.recv(4096)

    def block(self):
        """Reads one text block. What came after it stays in `unread`."""
        while b"\r\n\r\n" not in self.unread:
            if len(self.unread) > MAX_BLOCK:
                raise Failure("a block is too long")
            data = self.receive()
            if not data:
                raise Failure(f"the leaf closed inside a block, after {self.unread!r}")
            self.unread += data
        end = self.unread.index(b"\r\n\r\n") + 4
        block, self.unread = self.unread[:end], self.unread[end:]
        return block

    def exactly(self, size):
        while len(self.unread) < size:
            data = self.receive()
            if not data:
                raise Failure(f"the leaf closed after {self.unread!r}")
            self.unread += data
        data, self.unread = self.unread[:size], self.unread[size:]
        return data

    def rest(self):
        """Reads until the leaf closes."""
        while data := self.receive():
            self.unread += data
            if len(self.unread) > MAX_STREAM:
                raise Failure("the leaf sends too much")
        data, self.unread = self.unread, b""
        return data

    def send(self, data):
        self.socket.settimeout(self.left())
        self.socket.sendall(data)

    def end(self):
        self.socket.shutdown(socket.SHUT_WR)

    def request(self):
        # The literal has what the leaf offers, its role and what it looks for.
        expect("first block", self.block(), REQUEST)
        expect("bytes after the first block", self.unread, b"")

    def open(self):
        self.request()
        self.send(ANSWER)
        expect("third block", self.block(), CONFIRMATION)
        expect("bytes after the third block", self.unread, b"")


def over(reason, unread=0, unsent=0):
    return f"Outcome.Over {{ end: End {{ reason: Reason.{reason}, unread: {unread}, unsent: {unsent} }} }}"


def said(connected, pings, outcome):
    return f"connected={connected} pings={pings} pongs=0 others=0 held=0 outcome={outcome}"


# Each scenario plays the hub and returns what the leaf has to say at the end.


def five_pings(peer):
    peer.open()
    peer.send(PING * 5)
    peer.end()
    expect("pongs", peer.rest(), PONG * 5)
    return said(1, 5, over("Closed"))


def five_pings_in_bytes(peer):
    peer.open()
    for _ in range(5):
        for byte in PING:
            peer.send(bytes([byte]))
        expect("pong", peer.exactly(3), PONG)
    peer.end()
    expect("bytes after the pongs", peer.rest(), b"")
    return said(1, 5, over("Closed"))


def many_pings(peer):
    peer.open()
    peer.send(PING * 5000)
    peer.end()
    expect("pongs", peer.rest(), PONG * 5000)
    return said(1, 5000, over("Closed"))


def refusal(peer):
    peer.request()
    peer.send(b"GNUTELLA/0.6 503 Busy\r\n\r\n")
    expect("bytes after the first block", peer.rest(), b"")
    return said(0, 0, over("Refused { code: 503 }"))


def another_protocol(peer):
    peer.request()
    peer.send(ANSWER.replace(b"x-gnutella2", b"x-other"))
    expect("bytes after the first block", peer.rest(), b"")
    return said(0, 0, over("BadAnswer { problem: Problem.Protocol }"))


def cut_answer(peer):
    peer.request()
    peer.send(ANSWER[:100])
    peer.end()
    expect("bytes after the first block", peer.rest(), b"")
    return said(0, 0, over("CutShort", unread=100))


def cut_packet(peer):
    peer.open()
    peer.send(PING + PING[:3])
    peer.end()
    expect("pong", peer.rest(), PONG)
    return said(1, 1, over("CutShort", unread=3))


def stopped(peer):
    peer.open()
    peer.send(PING)
    expect("pong", peer.exactly(3), PONG)
    peer.leaf.stdin.close()
    expect("bytes after the pong", peer.rest(), b"")
    return said(1, 1, over("Cancelled"))


def reset(peer):
    peer.open()
    peer.send(PING)
    expect("pong", peer.exactly(3), PONG)
    # With this option, closing resets the connection.
    peer.socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    peer.socket.close()
    return said(1, 1, over("Failed"))


def silent(peer):
    peer.request()
    start = time.monotonic()
    expect("bytes after the first block", peer.rest(), b"")
    took = time.monotonic() - start
    # The leaf counts 10 s from its last write, a little before the hub has it all.
    if not 9.9 <= took <= 11.0:
        raise Failure(f"the leaf gave up after {took:.3f} s, want 9.9 to 11.0 s")
    peer.note = f"gave up after {took:.3f} s"
    return said(0, 0, over("TimedOut { on: Timeout.Answer }"))


def start(leaf_path, port):
    """Starts a leaf. It stops early if its input is closed."""
    pipe = subprocess.PIPE
    return subprocess.Popen(
        [leaf_path, str(port)], stdin=pipe, stdout=pipe, stderr=pipe, text=True
    )


def finish(leaf):
    """Ends a leaf, whatever it is doing."""
    leaf.kill()
    leaf.wait()
    for stream in (leaf.stdin, leaf.stdout, leaf.stderr):
        stream.close()


def run(leaf_path, scenario):
    """Runs one scenario. Returns how often the leaf waited, and a note."""
    deadline = time.monotonic() + WATCHDOG
    leaf = peer = None
    with socket.create_server(("127.0.0.1", 0), backlog=1) as listener:
        port = listener.getsockname()[1]
        try:
            leaf = start(leaf_path, port)
            peer = Peer(leaf, listener, deadline)
            want = scenario(peer)
            code = leaf.wait(peer.left())
            output = leaf.stdout.read()
            expect("errors of the leaf", leaf.stderr.read(), "")
            waits = re.search(r" waits=(\d+)", output)
            if not waits:
                raise Failure(f"no report: {output!r}")
            expect("report", output.replace(waits[0], ""), want + "\n")
            expect("exit code", code, 0 if "Reason.Closed" in want else 1)
            if scenario in (silent, stopped) and int(waits[1]) > MAX_QUIET_WAITS:
                raise Failure(f"the leaf waited {waits[1]} times")
            listener.settimeout(0)
            try:
                listener.accept()
            except BlockingIOError:
                pass
            else:
                raise Failure("the leaf connected twice")
            return int(waits[1]), getattr(peer, "note", "")
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Failure(f"{type(error).__name__}: {error}") from error
        finally:
            if peer:
                peer.socket.close()
            if leaf:
                finish(leaf)


def refused(leaf_path):
    """Gives the leaf a port that this process holds and does not listen on."""
    with socket.socket() as held:
        held.bind(("127.0.0.1", 0))
        try:
            leaf = start(leaf_path, held.getsockname()[1])
        except OSError as error:
            raise Failure(f"{type(error).__name__}: {error}") from error
        try:
            code = leaf.wait(WATCHDOG)
            output, errors = leaf.stdout.read(), leaf.stderr.read()
        except subprocess.TimeoutExpired as error:
            raise Failure("watchdog") from error
        finally:
            finish(leaf)
    outcome = "Outcome.NotConnected { reason: Connection refused }"
    expect("errors of the leaf", errors, "")
    expect("report", re.sub(r" waits=\d+", "", output), said(0, 0, outcome) + "\n")
    expect("exit code", code, 1)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    leaf_path = sys.argv[1]
    repeats = int(sys.argv[2]) if len(sys.argv) == 3 else 20
    if repeats < 1:
        sys.exit("REPEATS must be 1 or more")
    failures = 0
    for scenario, times in (
        (five_pings, repeats),
        (five_pings_in_bytes, repeats),
        (many_pings, 1),
        (refusal, 1),
        (another_protocol, 1),
        (cut_answer, 1),
        (cut_packet, 1),
        (stopped, 1),
        (reset, 1),
        (silent, 1),
    ):
        waits, note, passed = [], "", 0
        for turn in range(1, times + 1):
            try:
                count, note = run(leaf_path, scenario)
                waits.append(count)
                passed += 1
            except Failure as failure:
                failures += 1
                print(f"FAIL {scenario.__name__}, run {turn}: {failure}")
        if waits:
            note = f"{min(waits)} to {max(waits)} waits" + (f", {note}" if note else "")
        print(f"{scenario.__name__}: {passed} of {times} passed. {note}", flush=True)
    try:
        refused(leaf_path)
        print("refused: 1 of 1 passed.")
    except Failure as failure:
        failures += 1
        print(f"FAIL refused: {failure}")
    print("loopback: all scenarios passed" if not failures else f"loopback: {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
