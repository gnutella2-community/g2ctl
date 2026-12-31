"""The test hub of the experiment with datagrams.

usage: python3 -I bind-first/gnd_hub.py LEAF [RUNS]
       python3 -I bind-first/gnd_hub.py --self-test

It starts the leaf of the bind-first experiment with a third port, that of a UDP socket
which this program has open. While the TCP session runs, it sends Gnutella2 datagrams from
that socket to the port that the leaf declared and that the kernel shows. It checks each
acknowledgement byte by byte, with the address that it came from. Some packets go in parts,
and this program decides the order of the parts and which are left out.

An acknowledgement does not show how often a packet was handed on. The leaf's consumer
writes down each packet that it gets, and the list is compared with what was sent.

The runs, the checks of the kernel and the reader of the stream are those of hub.py. The
bytes of the datagrams are written here apart from the leaf.
"""

import importlib.util
import pathlib
import random
import re
import select
import socket
import sys
import zlib

spec = importlib.util.spec_from_file_location("bind_first_hub", pathlib.Path(__file__).resolve().parent / "hub.py")
sys.dont_write_bytecode = True
hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hub)
Failure, LabError, Watchdog, expect = hub.Failure, hub.LabError, hub.Watchdog, hub.expect
HERE, PING, PONG, COMPOUND_PING, CLOSED = hub.HERE, hub.PING, hub.PONG, hub.COMPOUND_PING, hub.CLOSED

RUNS = 24
PACKET = bytes.fromhex("40 02 41 01 02")
V1 = bytes.fromhex("47 4E 44 00 00 01 01 01 40 02 41 01 02")
V2 = bytes.fromhex("47 4E 44 02 00 02 01 01 40 02 41 01 02")
V3 = bytes.fromhex("47 4E 44 00 00 02 01 00")
UNEVEN = bytes.fromhex("47 4E 44 02 12 A7 01 01 40 02 41 01 02")
UNEVEN_ACK = bytes.fromhex("47 4E 44 00 12 A7 01 00")
# The packet /A as three parts of the sequence 12 A7.
PART_1 = bytes.fromhex("47 4E 44 02 12 A7 01 03 40")
PART_2 = bytes.fromhex("47 4E 44 02 12 A7 02 03 02 41")
PART_3 = bytes.fromhex("47 4E 44 02 12 A7 03 03 01 02")
A_PARTS = (PACKET[:1], PACKET[1:3], PACKET[3:])
# How long to wait for an acknowledgement, in seconds. It is no time limit of the protocol.
ACK_WAIT = 5.0
REPORT = re.compile(
    r"(.*) consumed=(\d+)((?: [0-9a-f]{4}:[0-9a-f]*)*) strangers=(\d+) acks_sent=(\d+)"
    r" acks_failed=(\d+) unfinished=(\d+) failed=Option\.None tally=Tally \{ (.*) \}\n"
)


def gnd(sequence, payload=PACKET, flags=2, part=1, count=1):
    return b"GND" + bytes([flags]) + sequence.to_bytes(2, "big") + bytes([part, count]) + payload


def ack(sequence, part=1):
    return b"GND\x00" + sequence.to_bytes(2, "big") + bytes([part, 0])


def divided(sequence, *payloads):
    """The datagrams of one packet, by the number of the part. Each asks for an answer."""
    return {part: gnd(sequence, payload, part=part, count=len(payloads)) for part, payload in enumerate(payloads, 1)}


def packet_of(size):
    """One whole packet /A of this many bytes, with a length field of two."""
    return b"\x80" + (size - 4).to_bytes(2, "little") + b"A" + b"\x55" * (size - 4)


class Run(hub.Run):
    """A run with two UDP sockets: the sender that the leaf knows, and a stranger."""

    most_waits = 60

    def __init__(self, leaf_path, more=(), watchdog=hub.WATCHDOG):
        self.sender, self.stranger = (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2))
        for one in (self.sender, self.stranger):
            one.bind((HERE, 0))
        self.consumed, self.tally = None, None
        super().__init__(leaf_path, watchdog=watchdog, more=(self.sender.getsockname()[1], *more))

    def __exit__(self, *problem):
        super().__exit__(*problem)
        self.sender.close()
        self.stranger.close()

    def send(self, datagram, sender=None):
        (sender or self.sender).sendto(datagram, (HERE, self.port))

    def acked(self, want):
        """Reads one acknowledgement, from the port that the leaf declared."""
        if not select.select([self.sender], [], [], min(ACK_WAIT, self.left()))[0]:
            raise Watchdog(f"no acknowledgement {want.hex(' ')}")
        expect("acknowledgement", self.sender.recvfrom(2048), (want, (HERE, self.port)))

    def nothing_more(self):
        """The leaf has closed its sockets. All that it sent on loopback is already here."""
        for name, one in (("sender", self.sender), ("stranger", self.stranger)):
            if select.select([one], [], [], 0)[0]:
                raise Failure(f"one more datagram for the {name}: {one.recvfrom(2048)}")

    def finish(self, pings):
        """Ends the session and checks that nothing is left to read. The kernel must not have
        dropped a datagram on its own."""
        row = [row for row in hub.held(self.leaf.pid)[0] if row["kind"] == "udp"]
        expect("datagrams that the kernel dropped", [one["drops"] for one in row], [0])
        self.peer.end()
        expect("bytes after the pongs", self.peer.rest(), b"")
        self.over("nothing", "nothing", pings, CLOSED)
        self.nothing_more()

    def report(self):
        """Reads the report, and takes the part about datagrams out of it."""
        return self.read_report(super().report())

    def read_report(self, text):
        found = REPORT.fullmatch(text)
        if not found:
            raise Failure(f"report: {text!r}")
        self.consumed = [(int(one[:4], 16), bytes.fromhex(one[5:])) for one in found[3].split()]
        expect("packets that the consumer counted", int(found[2]), len(self.consumed))
        self.tally = {name: int(count) for name, count in (pair.split(": ") for pair in found[8].split(", "))}
        self.tally.update(strangers=int(found[4]), acks_sent=int(found[5]), acks_failed=int(found[6]), unfinished=int(found[7]))
        self.tally = {name: count for name, count in self.tally.items() if count}
        return found[1] + "\n"

    def check(self, consumed, **tally):
        expect("packets at the consumer", self.consumed, consumed)
        expect("counts of the leaf", self.tally, tally)


def full(leaf_path, number):
    """The whole path, in an order that depends on the number of the run. Every run has a
    compound ping before the datagrams, plain pings among and after them, V1, V2 twice, V3, an
    uneven sequence, and a stranger who uses a sequence before the sender does."""
    shuffled = random.Random(number)
    steps = ["V1", "V2", "V2", "V3", "uneven", "ping", "ping", "stranger", "after stranger"]
    shuffled.shuffle(steps)
    # The sender uses the sequence of the stranger after the stranger did.
    first, second = sorted((steps.index("stranger"), steps.index("after stranger")))
    steps[first], steps[second] = "stranger", "after stranger"
    # Half of the runs wait for each answer. The others send all, and then read the answers.
    waits = number % 2 == 0
    datagrams = {"V1": (V1, None), "V2": (V2, V3), "V3": (V3, None), "uneven": (UNEVEN, UNEVEN_ACK), "after stranger": (gnd(0x0300), ack(0x0300))}
    with Run(leaf_path) as run:
        peer = run.active()
        run.ping(COMPOUND_PING)
        acks, consumed, pongs = [], [], 0
        for step in steps:
            if step == "ping":
                peer.send(PING)
                pongs += 1
            elif step == "stranger":
                run.send(gnd(0x0300), run.stranger)
            else:
                datagram, answer = datagrams[step]
                run.send(datagram)
                if answer:
                    # The first answer to V2 is written down, and V2 is sent again all the same.
                    acks.append(answer)
                entry = (int.from_bytes(datagram[4:6], "big"), PACKET)
                if step != "V3" and entry not in consumed:
                    consumed.append(entry)
            if waits:
                while acks:
                    run.acked(acks.pop(0))
                while pongs:
                    expect("pong", peer.exactly(len(PONG)), PONG)
                    pongs -= 1
        for answer in acks:
            run.acked(answer)
        expect("pongs", peer.exactly(pongs * len(PONG)), pongs * PONG)
        expect("sockets after the datagrams", hub.reachable(run.leaf.pid), (HERE, run.port))
        run.ping(PING)
        run.finish(4)
        run.check(consumed, data=5, copies=1, acks=1, strangers=1, acks_sent=4)
    return True


# The other scenarios return a note.


def lost_ack(leaf_path):
    """The case that the experiment is about, alone: V2, its answer, V2 again."""
    with Run(leaf_path) as run:
        run.active()
        run.send(V2)
        run.acked(V3)
        run.ping(PING)
        run.send(V2)
        run.acked(V3)
        run.ping(PING)
        run.finish(2)
        run.check([(2, PACKET)], data=2, copies=1, acks_sent=2)
    return "two acknowledgements, one packet at the consumer"


def outside(leaf_path):
    """Datagrams that the leaf does not take. After each one it still answers a good one."""
    kinds = (
        ("short", b""), ("short", b"G"), ("short", V2[:7]),
        ("no_tag", b"GNE" + V2[3:]),
        ("unknown_flags", gnd(9, flags=6)), ("unknown_flags", gnd(9, flags=10)),
        ("bad_parts", gnd(9, part=0)), ("bad_parts", gnd(9, part=2)),
        ("too_many_parts", gnd(9, part=1, count=17)), ("too_many_parts", gnd(9, part=17, count=17)),
        ("empty_parts", gnd(9, b"", part=1, count=2)),
        ("compressed", gnd(9, zlib.compress(PACKET), flags=3)),
        ("extended_acks", gnd(9, b"", flags=0x10, count=0)),
        ("extended_acks", gnd(9, b"\x48\x00PI", flags=0x20, count=0)),
        ("bad_acks", gnd(9, count=0)),
    )
    counts = {}
    with Run(leaf_path) as run:
        run.active()
        for number, (kind, datagram) in enumerate(kinds):
            counts[kind] = counts.get(kind, 0) + 1
            run.send(datagram)
            run.send(gnd(0x0400 + number))
            run.acked(ack(0x0400 + number))
        run.ping(PING)
        run.finish(1)
        run.check([(0x0400 + number, PACKET) for number in range(len(kinds))], data=len(kinds), acks_sent=len(kinds), **counts)
    return f"{len(kinds)} datagrams, no answer to any"


def sizes(leaf_path):
    """The largest datagram, and one more byte after the same good start."""
    largest = packet_of(476)
    with Run(leaf_path) as run:
        run.active()
        run.send(gnd(7, largest) + b"\x55")
        run.send(gnd(8, packet_of(1400)))
        run.send(gnd(7, largest))
        run.acked(ack(7))
        run.ping(PING)
        run.finish(1)
        run.check([(7, largest)], data=1, too_long=2, acks_sent=1)
    return "484 bytes taken, 485 and 1408 lost whole"


def bad_packets(leaf_path):
    """A good header around something else than one whole packet."""
    inside = (b"", PACKET[:-1], PACKET + PACKET, b"\x00")
    with Run(leaf_path) as run:
        run.active()
        for number, payload in enumerate(inside):
            for _ in range(2):
                run.send(gnd(0x0500 + number, payload))
                run.acked(ack(0x0500 + number))
        run.ping(PING)
        run.finish(1)
        run.check([], data=8, bad_packets=4, copies=4, acks_sent=8)
    return "acknowledged, and nothing at the consumer"


def reused(leaf_path):
    """The same sequence with other bytes, while the first packet is remembered."""
    with Run(leaf_path) as run:
        run.active()
        run.send(V2)
        run.acked(V3)
        run.send(gnd(2, PACKET[:-1] + b"\x03"))
        run.send(V2)
        run.acked(V3)
        run.ping(PING)
        run.finish(1)
        run.check([(2, PACKET)], data=3, conflicts=1, copies=1, acks_sent=2)
    return "no answer to the other bytes"


def saturated(leaf_path):
    """More packets than the leaf remembers, one by one."""
    with Run(leaf_path) as run:
        run.most_waits = 200
        run.active()
        for number in range(64):
            run.send(gnd(0x0600 + number))
            run.acked(ack(0x0600 + number))
        run.send(gnd(0x0700))
        run.send(gnd(0x0600))
        run.acked(ack(0x0600))
        run.ping(PING)
        run.finish(1)
        run.check([(0x0600 + number, PACKET) for number in range(64)], data=66, full=1, copies=1, acks_sent=65)
    return "64 packets taken, no answer to the next one"


def cancelled(leaf_path):
    """Stops the leaf after a datagram, with its session open."""
    with Run(leaf_path) as run:
        peer = run.active()
        run.send(V2)
        run.acked(V3)
        run.stop()
        expect("bytes after the /LNI", peer.rest(), b"")
        run.over("nothing", "nothing", 0, hub.loopback.over("Cancelled"), 1, 1)
        run.nothing_more()
        run.check([(2, PACKET)], data=1, acks_sent=1)
    return "both sockets closed"


def out_of_order(leaf_path):
    """The case that the parts are about: 3, 1, 3 again, 2, 2 again. The answer to each is
    read before the next is sent, with a ping while part 2 is missing and one after it."""
    with Run(leaf_path) as run:
        run.active()
        for datagram, part in ((PART_3, 3), (PART_1, 1), (PART_3, 3)):
            run.send(datagram)
            run.acked(ack(0x12A7, part))
        run.ping(PING)
        for _ in range(2):
            run.send(PART_2)
            run.acked(ack(0x12A7, 2))
        run.ping(PING)
        run.finish(2)
        run.check([(0x12A7, PACKET)], data=5, copies=2, acks_sent=5)
    return "five acknowledgements, one packet at the consumer"


def interleaved(leaf_path):
    """Two packets between each other, with the same numbers. The second one ends first."""
    other = bytes.fromhex("40 02 42 03 04")
    a, b = divided(0x0102, *A_PARTS), divided(0x0201, other[:1], other[1:3], other[3:])
    with Run(leaf_path) as run:
        run.active()
        for name, part in (("a", 2), ("b", 2), ("b", 1), ("a", 3), ("b", 3)):
            run.send((a if name == "a" else b)[part])
            run.acked(ack(0x0102 if name == "a" else 0x0201, part))
        run.ping(PING)
        run.send(a[1])
        run.acked(ack(0x0102, 1))
        run.ping(PING)
        run.finish(2)
        run.check([(0x0201, other), (0x0102, PACKET)], data=6, acks_sent=6)
    return "two packets, each with its own bytes"


def not_completed(leaf_path):
    """This hub never sends part 2. A stranger does, and so does the sender with other bytes
    for part 1 and with another count. None of them ends the packet."""
    with Run(leaf_path) as run:
        run.active()
        run.send(PART_1)
        run.acked(ack(0x12A7, 1))
        run.send(PART_3)
        run.acked(ack(0x12A7, 3))
        run.send(PART_2, run.stranger)
        run.send(gnd(0x12A7, b"\x41", part=1, count=3))
        run.send(gnd(0x12A7, PACKET[1:3], part=2, count=4))
        run.send(PART_1)
        run.acked(ack(0x12A7, 1))
        run.ping(PING)
        run.finish(1)
        run.check([], data=5, copies=1, conflicts=2, strangers=1, acks_sent=3, unfinished=1)
    return "nothing at the consumer, no answer to the stranger or to a conflict"


def conflict_first(leaf_path):
    """Other bytes for a part that is there, and then the right ones for the missing parts."""
    with Run(leaf_path) as run:
        run.active()
        run.send(PART_3)
        run.acked(ack(0x12A7, 3))
        run.send(gnd(0x12A7, b"\x01\x03", part=3, count=3))
        for datagram, part in ((PART_1, 1), (PART_2, 2)):
            run.send(datagram)
            run.acked(ack(0x12A7, part))
        run.ping(PING)
        run.finish(1)
        run.check([(0x12A7, PACKET)], data=4, conflicts=1, acks_sent=3)
    return "the first bytes stay, and the packet ends"


def all_places(leaf_path):
    """Four packets of 16 parts of 476 bytes take all places. A fifth packet finds none, and
    the first can still be finished."""
    largest = packet_of(7616)
    parts = [largest[at:at + 476] for at in range(0, 7616, 476)]
    with Run(leaf_path) as run:
        run.most_waits = 200
        run.active()
        for number in range(4):
            run.send(divided(0x0800 + number, *parts)[16])
            run.acked(ack(0x0800 + number, 16))
        run.send(gnd(0x0900))
        run.ping(PING)
        for part in range(1, 16):
            run.send(divided(0x0800, *parts)[part])
            run.acked(ack(0x0800, part))
        run.send(gnd(0x0900))
        run.send(divided(0x0800, *parts)[1])
        run.acked(ack(0x0800, 1))
        run.ping(PING)
        run.finish(2)
        run.check([(0x0800, largest)], data=22, full=2, copies=1, acks_sent=20, unfinished=3)
    return "7616 bytes in 16 parts, no answer to a fifth packet"


def cancelled_between(leaf_path):
    """Stops the leaf while part 2 is missing."""
    with Run(leaf_path) as run:
        peer = run.active()
        run.send(PART_1)
        run.acked(ack(0x12A7, 1))
        run.stop()
        expect("bytes after the /LNI", peer.rest(), b"")
        run.over("nothing", "nothing", 0, hub.loopback.over("Cancelled"), 1, 1)
        run.nothing_more()
        run.check([], data=1, acks_sent=1, unfinished=1)
    return "both sockets closed, nothing at the consumer"


def self_test():
    """Checks the bytes of this file against each other, and the reader of the report."""
    expect("V2", gnd(2), V2)
    expect("V1", gnd(1, flags=0), V1)
    expect("V3", ack(2), V3)
    expect("uneven", (gnd(0x12A7), ack(0x12A7)), (UNEVEN, UNEVEN_ACK))
    expect("parts", [divided(0x12A7, *A_PARTS)[part] for part in (1, 2, 3)], [PART_1, PART_2, PART_3])
    expect("largest", (len(gnd(1, packet_of(476))), packet_of(476)[:4]), (484, b"\x80\xD8\x01A"))
    line = "port=1 outcome=x consumed=2 0001:4002410102 12a7:40 strangers=0 acks_sent=1 acks_failed=0 unfinished=0 failed=Option.None tally=Tally { data: 2, copies: 0 }\n"
    expect("report", REPORT.fullmatch(line).groups()[1:3], ("2", " 0001:4002410102 12a7:40"))
    expect("a failed socket", REPORT.fullmatch(line.replace("Option.None", "Option.Some")), None)
    print("bind-first/gnd_hub.py: self-test passed")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    leaf_path = sys.argv[1]
    runs = int(sys.argv[2]) if len(sys.argv) == 3 else RUNS
    good = sum(hub.attempt(full, leaf_path, number) is not None for number in range(runs))
    print(f"full path: {good} of {runs} passed")
    failures = runs - good
    scenarios = (
        lost_ack, outside, sizes, bad_packets, reused, saturated, cancelled,
        out_of_order, interleaved, not_completed, conflict_first, all_places, cancelled_between,
    )
    for scenario in scenarios:
        note = hub.attempt(scenario, leaf_path)
        failures += note is None
        if note is not None:
            print(f"{scenario.__name__}: passed, {note}", flush=True)
    print("udp-gnd: all runs passed" if not failures else f"udp-gnd: {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
