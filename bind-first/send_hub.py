"""The test hub of the experiment with a packet that the leaf sends in parts.

usage: python3 -I bind-first/send_hub.py LEAF [RUNS]
       python3 -I bind-first/send_hub.py --self-test

It starts the leaf of the bind-first experiment with the port of a UDP socket of this
program, a sequence and one packet. It takes the parts from that socket, decides which of
them it uses and which acknowledgements it sends, and writes down each part with its time.
Nothing is lost on the way here: this program leaves out on purpose what a run calls lost.

The times are the real ones, so a run with a second attempt takes more than 20 s, and one
that goes past the end more than 30 s. The runs go at the same time, each with a leaf of its
own. RUNS is how often each scenario runs, 1 if it is not given.

The bytes of the datagrams, and the receiver that joins the parts, are written here apart
from the leaf. The rest is that of gnd_hub.py and hub.py.
"""

import concurrent.futures
import importlib.util
import pathlib
import re
import select
import socket
import struct
import sys
import time

spec = importlib.util.spec_from_file_location("gnd_hub", pathlib.Path(__file__).resolve().parent / "gnd_hub.py")
sys.dont_write_bytecode = True
gnd_hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gnd_hub)
hub, gnd, ack = gnd_hub.hub, gnd_hub.gnd, gnd_hub.ack
Failure, Watchdog, expect = hub.Failure, hub.Watchdog, hub.expect
HERE, CLOSED = hub.HERE, hub.CLOSED
# The ping without a length field.
PING = b"\x08PI"

SEQUENCE = 0x12A7
# The packet /A of 953 bytes, and its three datagrams.
PACKET = b"\x80\xB5\x03A" + bytes(i % 251 for i in range(949))
CUTS = {1: (0, 476), 2: (476, 952), 3: (952, 953)}
PARTS = {part: b"GND\x02\x12\xA7" + bytes([part, 3]) + PACKET[start:end] for part, (start, end) in CUTS.items()}
# The times of the leaf, in seconds.
AGAIN, GIVE_UP = 10.0, 26.0
# The leaf counts whole milliseconds, so an attempt can look early by almost one. It can be
# late when this computer is busy.
EARLY, LATE = 0.002, 1.5
# Linux: the kernel gives the time when a datagram came. Python has no name for it.
SO_TIMESTAMPNS = 35
# This ends a run that hangs. It is longer than GIVE_UP by far and is no time of the leaf.
WATCHDOG = 60.0
SENDING = re.compile(
    r"(.*) sending=SendReport \{ delivery: Delivery\.(\w+), sequence: \[(\d+), (\d+)\], datagrams: (\d+),"
    r" bytes: (\d+), tries: \[(.*?)\], unconfirmed: \[(.*?)\], compressed: (true|false) \}\n"
)


def numbers(text):
    return [int(one) for one in text.split(", ")] if text else []


class Run(gnd_hub.Run):
    """A leaf that sends a packet, PACKET if no other is given, and the receiver that it
    sends it to. `more` are the arguments of the leaf after the packet."""

    def __init__(self, leaf_path, packet=PACKET, more=()):
        super().__init__(leaf_path, more=(f"{SEQUENCE:04x}", packet.hex(), *more), watchdog=WATCHDOG)
        self.came, self.used, self.handed, self.sending = [], {}, [], None
        self.sender.setsockopt(socket.SOL_SOCKET, SO_TIMESTAMPNS, 1)

    def take(self):
        """Reads one datagram from the leaf. The time is when it came, and not when this
        busy program reads it. The kernel has it on another clock, so only its age counts."""
        datagram, notes, _, source = self.sender.recvmsg(2048, 64)
        expect("source of a part", source, (HERE, self.port))
        stamps = [struct.unpack("qq", data) for level, kind, data in notes if (level, kind) == (socket.SOL_SOCKET, SO_TIMESTAMPNS)]
        expect("times of a datagram", len(stamps), 1)
        age = time.time_ns() - (stamps[0][0] * 10**9 + stamps[0][1])
        return datagram, time.monotonic() - age / 1e9

    def part(self, want, use=True):
        """Reads the next datagram. It has to be this part, from the port that the leaf
        declared. With `use` the receiver keeps it, and hands the packet on when it has
        all parts for the first time."""
        if not select.select([self.sender], [], [], self.left())[0]:
            raise Watchdog(f"no part {want}")
        datagram, moment = self.take()
        self.came.append((moment, want))
        expect("part", datagram, PARTS[want])
        if use:
            self.used[want] = datagram[8:]
            if len(self.used) == 3 and not self.handed:
                self.handed.append(b"".join(self.used[part] for part in (1, 2, 3)))

    def first_three(self, lost=()):
        """The first attempt of each part. UDP does not promise an order, so they are put
        in the order of their numbers, and this says nothing about the order of sending."""
        waiting = {}
        while len(waiting) < 3:
            if not select.select([self.sender], [], [], self.left())[0]:
                raise Watchdog("fewer than three parts")
            datagram, moment = self.take()
            number = datagram[6] if len(datagram) > 8 else 0
            if number in waiting or PARTS.get(number) != datagram:
                raise Failure(f"part: {datagram.hex(' ')}")
            waiting[number] = datagram
            self.came.append((moment, number))
        for number in (1, 2, 3):
            if number not in lost:
                self.used[number] = waiting[number][8:]
        if len(self.used) == 3:
            self.handed.append(b"".join(self.used[part] for part in (1, 2, 3)))

    def silent_until(self, moment):
        """Sees no datagram until then. The TCP session answers a ping every second."""
        while (left := moment - time.monotonic()) > 0:
            if select.select([self.sender], [], [], min(left, 1.0))[0]:
                raise Failure(f"one more datagram: {self.sender.recvfrom(2048)}")
            self.count_ping()

    pings = 0

    def count_ping(self):
        self.ping(PING)
        self.pings += 1

    def start(self):
        """When the first of the parts came."""
        return self.came[0][0]

    def spaced(self, part, count):
        """Checks the time between the attempts of a part, and returns it as text."""
        times = [at for at, number in self.came if number == part]
        expect(f"attempts of part {part} that came", len(times), count)
        waits = [after - before for before, after in zip(times, times[1:])]
        if not all(AGAIN - EARLY <= wait <= AGAIN + LATE for wait in waits):
            raise Failure(f"part {part} came again after {waits} s")
        return " and ".join(f"{wait:.3f} s" for wait in waits)

    def both_ways(self, sequence):
        """While the leaf sends, it takes a packet from here."""
        self.send(gnd(sequence))
        self.acked(ack(sequence))

    @property
    def most_waits(self):
        """A leaf that asks again and again waits thousands of times. A ping needs two waits,
        and a datagram one in each direction."""
        return 30 + 2 * self.pings

    def report(self):
        """Takes the part about the packet out of the report, and leaves the rest to
        gnd_hub.py."""
        text = hub.Run.report(self)
        found = SENDING.fullmatch(text)
        if not found:
            raise Failure(f"report: {text!r}")
        self.sending = {
            "delivery": found[2], "sequence": int(found[3]) * 256 + int(found[4]), "datagrams": int(found[5]),
            "bytes": int(found[6]), "tries": numbers(found[7]), "unconfirmed": numbers(found[8]),
            "compressed": found[9] == "true",
        }
        return self.read_report(found[1] + "\n")

    def sent(self, delivery, tries, unconfirmed):
        """Compares what the leaf says that it sent with what came here."""
        sizes = [len(PARTS[part]) for part in (1, 2, 3)]
        want = {
            "delivery": delivery, "sequence": SEQUENCE, "datagrams": sum(tries),
            "bytes": sum(size * count for size, count in zip(sizes, tries)), "tries": tries, "unconfirmed": unconfirmed,
            "compressed": False,
        }
        expect("delivery", self.sending, want)
        expect("parts that came", [sum(number == part for _, number in self.came) for part in (1, 2, 3)], tries)


def repeated(leaf_path, lost):
    """The two decisive cases. The leaf gets the same acknowledgements in both. In one the
    receiver never used the first part 2, in the other it only did not say so."""
    with Run(leaf_path) as run:
        run.active()
        run.first_three(lost=(2,) if lost else ())
        run.send(ack(SEQUENCE, 1))
        run.send(ack(SEQUENCE, 3))
        before = len(run.handed)
        run.both_ways(0x0300)
        # The same sequence in the other direction is another packet.
        run.both_ways(SEQUENCE)
        run.silent_until(run.start() + AGAIN - 1)
        run.part(2)
        run.send(ack(SEQUENCE, 2))
        expect("packets handed on before the second attempt and after it", (before, run.handed), (0 if lost else 1, [PACKET]))
        run.silent_until(run.came[-1][0] + AGAIN + LATE)
        run.both_ways(0x0301)
        run.count_ping()
        run.finish(run.pings)
        again = run.spaced(2, 2)
        run.check([(0x0300, gnd_hub.PACKET), (SEQUENCE, gnd_hub.PACKET), (0x0301, gnd_hub.PACKET)], data=3, acks=3, acks_sent=3)
        run.sent("Confirmed", [1, 2, 1], [])
        expect("bytes", run.sending["bytes"], 1461)
    return f"4 datagrams, 1461 bytes, {before} packets handed on before the second attempt and 1 at the end. Part 2 came again after {again}"


def data_lost(leaf_path):
    return repeated(leaf_path, True)


def ack_lost(leaf_path):
    return repeated(leaf_path, False)


def never_confirmed(leaf_path):
    """Part 2 comes each time and is never acknowledged by the one who may. A stranger does
    it, and so do forms that do not count. After the end of the time, the right one is late."""
    with Run(leaf_path) as run:
        run.active()
        run.first_three()
        run.send(ack(SEQUENCE, 1))
        run.send(ack(SEQUENCE, 3))
        for bad in (gnd(SEQUENCE, b"", flags=0x10, part=2, count=0), ack(SEQUENCE - 1, 2), ack(SEQUENCE, 4), ack(SEQUENCE, 2)[:7]):
            run.send(bad)
        for attempt in (1, 2):
            run.send(ack(SEQUENCE, 2), run.stranger)
            run.silent_until(run.start() + attempt * AGAIN - 1)
            run.part(2)
        run.send(ack(SEQUENCE, 2), run.stranger)
        run.silent_until(run.start() + GIVE_UP + LATE)
        run.send(ack(SEQUENCE, 2))
        run.silent_until(run.start() + 3 * AGAIN + LATE)
        run.both_ways(0x0300)
        run.count_ping()
        run.finish(run.pings)
        again = run.spaced(2, 3)
        run.check([(0x0300, gnd_hub.PACKET)], data=1, acks=5, extended_acks=1, short=1, strangers=3, acks_sent=1)
        expect("packets handed on", run.handed, [PACKET])
        run.sent("TimedOut", [1, 3, 1], [2])
    return f"part 2 came three times, again after {again}. The packet was handed on once, and the leaf cannot know it"


def cancelled(leaf_path):
    """Stops the leaf while it waits for the acknowledgement of part 2."""
    with Run(leaf_path) as run:
        peer = run.active()
        run.first_three()
        run.send(ack(SEQUENCE, 1))
        run.both_ways(0x0300)
        run.stop()
        expect("bytes after the /LNI", peer.rest(), b"")
        run.over("nothing", "nothing", 0, hub.loopback.over("Cancelled"), 1, 1)
        run.nothing_more()
        run.check([(0x0300, gnd_hub.PACKET)], data=1, acks=1, acks_sent=1)
        run.sent("Cancelled", [1, 1, 1], [2, 3])
    return "both sockets closed"


SCENARIOS = (data_lost, ack_lost, never_confirmed, cancelled)


def self_test():
    """Checks the bytes of this file, and the reader of the report."""
    expect("sizes", [len(PARTS[part]) for part in (1, 2, 3)], [484, 484, 9])
    expect("the last part", PARTS[3], bytes.fromhex("47 4E 44 02 12 A7 03 03 C3"))
    expect("heads", [PARTS[part][:8] for part in (1, 2)], [bytes.fromhex(f"47 4E 44 02 12 A7 0{part} 03") for part in (1, 2)])
    expect("the whole packet", (len(PACKET), b"".join(PARTS[part][8:] for part in (1, 2, 3))), (953, PACKET))
    expect("acknowledgement", ack(SEQUENCE, 2), bytes.fromhex("47 4E 44 00 12 A7 02 00"))
    line = "x sending=SendReport { delivery: Delivery.Confirmed, sequence: [18, 167], datagrams: 4, bytes: 1461, tries: [1, 2, 1], unconfirmed: [], compressed: false }\n"
    expect("report", SENDING.fullmatch(line).groups(), ("x", "Confirmed", "18", "167", "4", "1461", "1, 2, 1", "", "false"))
    print("bind-first/send_hub.py: self-test passed")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    runs = int(sys.argv[2]) if len(sys.argv) == 3 else 1
    jobs = [scenario for scenario in SCENARIOS for _ in range(runs)]
    # The runs mostly wait. More at a time would make each other late.
    with concurrent.futures.ThreadPoolExecutor(24) as pool:
        notes = list(pool.map(lambda scenario: hub.attempt(scenario, sys.argv[1]), jobs))
    failures = 0
    for scenario in SCENARIOS:
        good = [note for job, note in zip(jobs, notes) if job is scenario and note is not None]
        failures += runs - len(good)
        if good:
            print(f"{scenario.__name__}: {len(good)} of {runs} passed")
            print(*(f"  {note}" for note in good), sep="\n")
    print("udp-send: all runs passed" if not failures else f"udp-send: {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
