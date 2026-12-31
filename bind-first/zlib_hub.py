"""The test hub of the experiment with compressed packets.

usage: python3 -I bind-first/zlib_hub.py LEAF [RUNS]
       python3 -I bind-first/zlib_hub.py --self-test

It starts the leaf of the bind-first experiment with the port of a UDP socket of this
program. In one direction this program compresses packets with Python's zlib, and the leaf
opens them. In the other the leaf compresses, and this program opens. So each end reads what
another implementation wrote. RUNS is how many runs of the corpus there are, 64 if it is not
given. The packets, streams and cuts of a run depend only on its number.

One scenario waits for the real 10 s of a second attempt. The bytes of the datagrams are
written here apart from the leaf. The rest is that of send_hub.py, gnd_hub.py and hub.py.
"""

import concurrent.futures
import importlib.util
import pathlib
import random
import select
import sys
import time
import zlib

spec = importlib.util.spec_from_file_location("send_hub", pathlib.Path(__file__).resolve().parent / "send_hub.py")
sys.dont_write_bytecode = True
send_hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(send_hub)
gnd_hub, hub = send_hub.gnd_hub, send_hub.hub
gnd, ack, expect, Failure, Watchdog = gnd_hub.gnd, gnd_hub.ack, hub.expect, hub.Failure, hub.Watchdog

RUNS = 64
SEQUENCE, PIECE, LIMIT = send_hub.SEQUENCE, 476, 7616
SMALL = gnd_hub.PACKET
# How many bytes shorter a stream of Python may be than a packet that the leaf did not compress.
MARGIN = 4


def frame(body):
    """One whole packet /A, with a length field of two bytes."""
    return b"\x80" + len(body).to_bytes(2, "little") + b"A" + body


def generated(count):
    """The bytes of a fixed generator. zlib cannot make them shorter."""
    x, out = 1, bytearray()
    for _ in range(count):
        x = (1664525 * x + 1013904223) & 0xFFFFFFFF
        out.append(x >> 24)
    return bytes(out)


LONG = send_hub.PACKET
BLOCK = frame(generated(1024) * 3)
NOISE = frame(generated(LIMIT - 4))


def zeros(size):
    return frame(bytes(size - 4))


def pieces(data, size=PIECE):
    return [data[at:at + size] for at in range(0, len(data), size)]


def compressed(sequence, parts):
    """The datagrams of a compressed packet, by the number of the part."""
    return {part: gnd(sequence, piece, flags=3, part=part, count=len(parts)) for part, piece in enumerate(parts, 1)}


def opened(stream):
    """Opens exactly one stream, and nothing after it."""
    decoder = zlib.decompressobj()
    try:
        data = decoder.decompress(stream, LIMIT + 1)
    except zlib.error as problem:
        raise Failure(f"no good stream: {problem}")
    if not decoder.eof or decoder.unused_data or len(data) > LIMIT:
        raise Failure(f"no good stream: {stream.hex(' ')}")
    return data


class Receiver:
    """Joins the parts of one packet, and hands it on when it has all of them for the first
    time. It keeps on taking datagrams after that."""

    def __init__(self):
        self.parts, self.handed = {}, []

    def take(self, datagram):
        self.parts[datagram[6]] = datagram[8:]
        if len(self.parts) == datagram[7] and not self.handed:
            joined = b"".join(self.parts[part] for part in range(1, datagram[7] + 1))
            self.handed.append(opened(joined) if datagram[3] & 1 else joined)


class Run(send_hub.Run):
    """A leaf that sends one packet and is asked to try zlib."""

    def __init__(self, leaf_path, packet=SMALL, more=("zlib",)):
        self.mails = 0
        super().__init__(leaf_path, packet, more)

    @property
    def most_waits(self):
        return 40 + 2 * self.pings + 2 * self.mails

    def send(self, datagram, sender=None):
        self.mails += 1
        super().send(datagram, sender)

    def asks(self, datagram, sequence, part=1):
        self.send(datagram)
        self.acked(ack(sequence, part))

    def parts(self, count, flags):
        """Reads the first attempt of each part, in any order, and returns the datagrams by
        their numbers. All parts have this count and these flags."""
        got = {}
        while len(got) < count:
            if not select.select([self.sender], [], [], self.left())[0]:
                raise Watchdog(f"{len(got)} of {count} parts")
            datagram, moment = self.take()
            self.mails += 1
            number = datagram[6]
            expect("header", datagram[:8], b"GND" + bytes([flags]) + SEQUENCE.to_bytes(2, "big") + bytes([number, count]))
            if number in got or not 1 <= number <= count:
                raise Failure(f"part {number} of {count}")
            expect("size of a full part", number == count or len(datagram) == 8 + PIECE, True)
            got[number] = datagram
            self.came.append((moment, number))
        return got

    def confirmed(self, count, flags):
        """Takes all parts, acknowledges them, and returns the bytes that they carry."""
        got = self.parts(count, flags)
        for number in got:
            self.send(ack(SEQUENCE, number))
        return b"".join(got[number][8:] for number in sorted(got))

    def small_first(self):
        """The packet that the leaf sends in the runs that are about the other direction. It
        is too small for zlib."""
        expect("packet of the leaf", self.confirmed(1, 2), SMALL)

    def end(self, consumed, **tally):
        self.count_ping()
        self.finish(self.pings)
        self.check(consumed, **tally)


def pair(leaf_path, good):
    """The two decisive cases: 3, 1, 3 again, 2, 2 again, each acknowledged. The streams
    differ in one bit of the checksum."""
    stream = zlib.compress(BLOCK, 6)
    if not good:
        stream = stream[:-1] + bytes([stream[-1] ^ 1])
    cut = pieces(stream)
    expect("parts", len(cut), 3)
    datagrams = compressed(0x0A01, cut)
    with Run(leaf_path) as run:
        run.active()
        run.small_first()
        for part in (3, 1, 3, 2, 2):
            run.asks(datagrams[part], 0x0A01, part)
        run.count_ping()
        run.asks(compressed(0x0A02, [zlib.compress(LONG)])[1], 0x0A02)
        rest = {"bad_streams": 1} if not good else {}
        run.end([(0x0A01, BLOCK)] * good + [(0x0A02, LONG)], data=6, copies=2, inflations=2, acks=1, acks_sent=6, **rest)
    return f"{[len(one) for one in cut]} bytes, five acknowledgements, {int(good)} packets of 3076 bytes at the consumer, and the next one"


def good_pair(leaf_path):
    return pair(leaf_path, True)


def bad_pair(leaf_path):
    return pair(leaf_path, False)


def sizes(leaf_path):
    """What comes out has 7615, 7616 and 7617 bytes, and each is one whole packet."""
    with Run(leaf_path) as run:
        run.active()
        run.small_first()
        for number, size in enumerate((7615, 7616, 7617)):
            run.asks(compressed(number, [zlib.compress(zeros(size), 6)])[1], number)
        run.end([(0, zeros(7615)), (1, zeros(7616))], data=3, inflations=3, too_large=1, acks=1, acks_sent=3)
    return "7615 and 7616 bytes taken, 7617 not"


def longer(leaf_path):
    """A stored stream is longer than its packet, and fills 16 parts."""
    packet = zeros(7605)
    stream = zlib.compress(packet, 0)
    expect("stream", len(stream), 7616)
    with Run(leaf_path) as run:
        run.active()
        run.small_first()
        for part, datagram in compressed(5, pieces(stream)).items():
            run.asks(datagram, 5, part)
        run.end([(5, packet)], data=16, inflations=1, acks=1, acks_sent=16)
    return "7616 bytes for a packet of 7605"


def raw(data, wbits, dictionary=None):
    encoder = zlib.compressobj(6, zlib.DEFLATED, wbits, 8, 0, *([dictionary] if dictionary else []))
    return encoder.compress(data) + encoder.flush()


def no_use(leaf_path):
    """Streams that do not open to one packet. After each one a good stream is taken."""
    good = zlib.compress(SMALL, 6)
    streams = [
        good[:-1] + bytes([good[-1] ^ 1]), good[:-1], good[:5], good[:1], b"", good + b"\0", good + good,
        raw(SMALL, -15), raw(SMALL, 31), raw(SMALL, 15, b"dict"), SMALL,
    ]
    no_packets = [zlib.compress(SMALL + SMALL), zlib.compress(b"")]
    with Run(leaf_path) as run:
        run.active()
        run.small_first()
        count = 0
        for stream in streams + no_packets:
            for _ in range(2):
                run.asks(gnd(count, stream, flags=3), count)
            run.asks(gnd(0x0100 + count, good, flags=3), 0x0100 + count)
            count += 1
        run.end(
            [(0x0100 + number, SMALL) for number in range(count)], data=3 * count, copies=count, inflations=2 * count,
            bad_streams=len(streams), bad_packets=len(no_packets), acks=1, acks_sent=3 * count,
        )
    return f"{count} streams acknowledged twice, opened once, nothing at the consumer"


def other_flag(leaf_path):
    """The same payload with the other flag gets no answer, before the end and after it. The
    flag that asks for one belongs to each datagram."""
    cut = pieces(zlib.compress(SMALL, 6), 5)
    datagrams = compressed(7, cut)
    other = {part: gnd(7, piece, flags=2, part=part, count=3) for part, piece in enumerate(cut, 1)}
    with Run(leaf_path) as run:
        run.active()
        run.small_first()
        run.asks(datagrams[3], 7, 3)
        run.send(other[3])
        run.send(other[1])
        run.send(gnd(7, cut[0], flags=1, part=1, count=3))
        run.asks(datagrams[1], 7, 1)
        run.asks(datagrams[2], 7, 2)
        run.send(other[2])
        run.asks(datagrams[2], 7, 2)
        run.end([(7, SMALL)], data=8, copies=2, conflicts=3, inflations=1, acks=1, acks_sent=4)
    return "three conflicts without an answer"


def between(leaf_path):
    """A compressed packet and an ordinary one between each other, both in three parts."""
    a, b = compressed(0x0102, pieces(zlib.compress(BLOCK, 6))), gnd_hub.divided(0x0201, *pieces(LONG))
    with Run(leaf_path) as run:
        run.active()
        run.small_first()
        for name, part in (("a", 3), ("b", 1), ("b", 3), ("a", 1), ("a", 2), ("b", 2)):
            run.asks((a if name == "a" else b)[part], 0x0102 if name == "a" else 0x0201, part)
        run.end([(0x0102, BLOCK), (0x0201, LONG)], data=6, inflations=1, acks=1, acks_sent=6)
    return "two packets, each with its own bytes"


def forms(leaf_path):
    """How four packets leave the leaf, with the word zlib and without it."""
    notes = []
    for name, packet, more, count, flags in (
        ("953 bytes", LONG, (), 3, 2), ("953 bytes, zlib", LONG, ("zlib",), 1, 3), ("3076 bytes", BLOCK, (), 7, 2),
        ("3076 bytes, zlib", BLOCK, ("zlib",), 3, 3), ("5 bytes, zlib", SMALL, ("zlib",), 1, 2), ("7616 bytes of noise, zlib", NOISE, ("zlib",), 16, 2),
    ):
        with Run(leaf_path, packet, more) as run:
            run.active()
            carried = run.confirmed(count, flags)
            expect("packet", opened(carried) if flags == 3 else carried, packet)
            run.end([], acks=count)
            total = len(carried) + 8 * count
            expect("delivery", run.sending, {
                "delivery": "Confirmed", "sequence": SEQUENCE, "datagrams": count, "bytes": total,
                "tries": [1] * count, "unconfirmed": [], "compressed": flags == 3,
            })
            notes.append(f"{name}: {count} parts, {total} bytes")
    return "; ".join(notes)


def again(leaf_path):
    """The packet that the leaf compresses, in three parts. This hub takes all of them and
    does not say so for part 2. The same bytes come again after 10 s, and nothing else."""
    with Run(leaf_path, BLOCK) as run:
        run.active()
        got = run.parts(3, 3)
        run.send(ack(SEQUENCE, 1))
        run.send(ack(SEQUENCE, 3))
        joined = b"".join(got[part][8:] for part in (1, 2, 3))
        receiver = Receiver()
        for datagram in got.values():
            receiver.take(datagram)
        before = len(receiver.handed)
        # While the leaf waits, it opens a packet from here with the same sequence.
        run.asks(compressed(SEQUENCE, [zlib.compress(LONG)])[1], SEQUENCE)
        run.silent_until(run.start() + send_hub.AGAIN - 1)
        datagram, moment = run.take()
        run.came.append((moment, 2))
        expect("part 2 again", datagram, got[2])
        receiver.take(datagram)
        run.send(ack(SEQUENCE, 2))
        run.silent_until(moment + send_hub.AGAIN + send_hub.LATE)
        run.end([(SEQUENCE, LONG)], data=1, inflations=1, acks=3, acks_sent=1)
        wait = run.spaced(2, 2)
        expect("packets handed on, before the second attempt and in all", (before, receiver.handed), (1, [BLOCK]))
        total = len(joined) + 24 + len(got[2])
        expect("delivery", run.sending, {
            "delivery": "Confirmed", "sequence": SEQUENCE, "datagrams": 4, "bytes": total,
            "tries": [1, 2, 1], "unconfirmed": [], "compressed": True,
        })
    return f"4 datagrams, {total} bytes for a packet of 3076, part 2 again after {wait}, {run.pings} pongs"


def draw_packet(draw):
    """A packet of 5 to 7616 bytes: zeros, a period, words or noise."""
    size = draw.choice((draw.randint(1, 60), draw.randint(1, 1500), draw.randint(1, LIMIT - 4)))
    kind = draw.randrange(4)
    if kind == 0:
        return frame(bytes(size))
    if kind == 1:
        period = draw.randbytes(draw.randint(1, 1200))
        return frame((period * (size // len(period) + 1))[:size])
    if kind == 2:
        return frame(b" ".join(draw.choice((b"leaf", b"hub", b"part", b"packet", b"query")) for _ in range(size))[:size])
    return frame(draw.randbytes(size))


def draw_stream(draw, packet):
    """A stream of Python's zlib with any level, window, memory and strategy."""
    encoder = zlib.compressobj(draw.randint(0, 9), zlib.DEFLATED, draw.randint(9, 15), draw.randint(1, 9), draw.randint(0, 4))
    cut = draw.randint(0, len(packet))
    stream = encoder.compress(packet[:cut])
    if draw.random() < 0.3:
        stream += encoder.flush(zlib.Z_FULL_FLUSH)
    stream += encoder.compress(packet[cut:]) + encoder.flush()
    expect("a stream of this program", opened(stream), packet)
    return stream


def corpus(leaf_path, number):
    """Some streams of Python for the leaf, and one packet that the leaf compresses."""
    draw = random.Random(number)
    own = draw_packet(draw)
    places, room, packets = 64, 30464, []
    for sequence in range(8):
        packet = draw_packet(draw)
        stream = draw_stream(draw, packet)
        cut = pieces(stream, draw.randint(max(1, -(-len(stream) // 16)), PIECE)) if len(stream) <= LIMIT else []
        if not cut or len(cut) > places or len(packet) > room:
            continue
        places, room = places - len(cut), room - len(packet)
        packets.append((sequence, packet, cut))
    with Run(leaf_path, own) as run:
        run.active()
        # Only the first part says how many there are, and it can have come at any place.
        if not select.select([run.sender], [], [], run.left())[0]:
            raise Watchdog("no part")
        first, _ = run.take()
        flags, count = first[3], first[7]
        got = {first[6]: first}
        while len(got) < count:
            if not select.select([run.sender], [], [], run.left())[0]:
                raise Watchdog("no part")
            datagram, _ = run.take()
            expect("header", datagram[:6] + datagram[7:8], first[:6] + first[7:8])
            if datagram[6] in got or not 1 <= datagram[6] <= count:
                raise Failure(f"part {datagram[6]} of {count}")
            got[datagram[6]] = datagram
        for part in range(1, count + 1):
            run.send(ack(SEQUENCE, part))
        carried = b"".join(got[part][8:] for part in range(1, count + 1))
        expect("flags", flags in (2, 3), True)
        expect("parts", count, len(pieces(carried)))
        expect("packet of the leaf", opened(carried) if flags == 3 else carried, own)
        # A stream that is used is shorter. One that is not used would not have saved much, as
        # Python's own stream shows. The two can differ by some bytes.
        other = len(zlib.compress(own, 6))
        if len(carried) >= len(own) if flags == 3 else other + MARGIN < len(own):
            raise Failure(f"flags {flags} for {len(own)} bytes, {len(carried)} sent, {other} in Python")
        parts = 0
        for sequence, _, cut in packets:
            order = list(compressed(sequence, cut).items())
            draw.shuffle(order)
            for part, datagram in order:
                run.asks(datagram, sequence, part)
                parts += 1
        rest = {"data": parts, "inflations": len(packets), "acks_sent": parts} if packets else {}
        run.end([(sequence, packet) for sequence, packet, _ in packets], acks=count, **rest)
        expect("delivery", (run.sending["delivery"], run.sending["compressed"]), ("Confirmed", flags == 3))
    return len(packets), flags == 3


SCENARIOS = (good_pair, bad_pair, sizes, longer, no_use, other_flag, between, forms, again)


def self_test():
    """Checks the bytes of this file against fixed ones. Only what comes out of a stream is
    fixed, since another zlib may write another stream."""
    expect("small", opened(bytes.fromhex("78 9C 73 60 72 64 64 02 00 02 14 00 87")), SMALL)
    expect("sizes", [len(one) for one in (LONG, BLOCK, NOISE)], [953, 3076, 7616])
    expect("generator", generated(4), bytes.fromhex("3C 5E 81 B4"))
    expect("zeros", opened(bytes.fromhex("789cedc1c10000000804b04482c9ecc0820ba3cfb66c4f01000000000000f0ee00c448019b")), zeros(7616))
    for bad in (zlib.compress(SMALL) + b"\0", zlib.compress(SMALL)[:-1] + b"\0", zlib.compress(SMALL)[:-1], zlib.compress(zeros(7617))):
        try:
            opened(bad)
        except Failure:
            continue
        raise Failure("a bad stream opens")
    print("bind-first/zlib_hub.py: self-test passed")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    leaf_path = sys.argv[1]
    runs = int(sys.argv[2]) if len(sys.argv) == 3 else RUNS
    print(f"Python's zlib {zlib.ZLIB_RUNTIME_VERSION}")
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        waiting = [pool.submit(hub.attempt, scenario, leaf_path) for scenario in SCENARIOS]
        turns = [pool.submit(hub.attempt, corpus, leaf_path, number) for number in range(runs)]
        notes, turns = [one.result() for one in waiting], [one.result() for one in turns]
    failures = 0
    for scenario, note in zip(SCENARIOS, notes):
        failures += note is None
        if note is not None:
            print(f"{scenario.__name__}: passed, {note}")
    good = [turn for turn in turns if turn is not None]
    failures += runs - len(good)
    print(f"corpus: {len(good)} of {runs} runs passed, {sum(turn[0] for turn in good)} streams of Python, {sum(turn[1] for turn in good)} of the leaf")
    print("udp-zlib: all runs passed" if not failures else f"udp-zlib: {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
