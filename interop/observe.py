"""Reads the record of one connection between the leaf and a hub, and says what is in it.

    observe.py RECORD       a report without addresses, header values or payloads
    observe.py --self-test  checks the reader on synthetic records

The record comes from a relay between the two programs, apart from both. It has one JSON
object on each line: "t", the seconds since the connection opened on a monotonic clock,
"dir", "leaf>hub" or "hub>leaf", and one of these: "hex", the bytes that arrived at the
relay, "end", how that direction ended, or "lost", if the relay could not pass bytes on.

The reader first takes the three text blocks, and then goes from packet to packet by the
lengths in their headers. It does not search for bytes, so a ping inside another packet is
not a ping. It shares no code with g2ctl. A pong that it sees reached the relay: that the hub
read it is another question.
"""
import json
import re
import sys

LEAF, HUB = "leaf>hub", "hub>leaf"
END = b"\r\n\r\n"
GNUTELLA2 = "application/x-gnutella2"
# Header values that say nothing about a computer or a person.
SHOWN = {"accept", "content-type", "accept-encoding", "content-encoding", "x-hub", "x-hub-needed", "x-ultrapeer", "x-ultrapeer-needed"}
EMPTY = {"4800": "F3", "08": "F2", "4c00": "F3 with the compound flag"}


class Stream:
    """The bytes of one direction, with the time when each arrived."""

    def __init__(self, records, direction):
        self.data, self.marks, self.end, self.at = b"", [], None, 0
        for record in records:
            if record["dir"] != direction:
                continue
            if "hex" in record:
                self.marks.append((len(self.data), record["t"]))
                self.data += bytes.fromhex(record["hex"])
            elif "end" in record:
                self.end = (record["t"], record["end"])

    def time(self, offset):
        return [t for start, t in self.marks if start <= offset][-1]

    def block(self):
        """The next text block as (time of its last byte, first line, headers), or None."""
        end = self.data.find(END, self.at)
        if end < 0:
            return None
        first, *lines = self.data[self.at:end].decode("latin-1").split("\r\n")
        self.at = end + len(END)
        headers = [(name.strip().lower(), value.strip()) for name, _, value in (line.partition(":") for line in lines)]
        return self.time(self.at - 1), first, headers

    def packets(self):
        """The rest as (time of the last byte, name, size, form) for each packet, and what is left over."""
        found = []
        while self.at < len(self.data):
            control = self.data[self.at]
            if control == 0:
                return found, "a zero control byte"
            lengths, names = control >> 6, (control >> 3 & 7) + 1
            body = self.at + 1 + lengths + names
            size = int.from_bytes(self.data[self.at + 1:self.at + 1 + lengths], "big" if control & 2 else "little")
            if body + size > len(self.data):
                return found, f"{len(self.data) - self.at} bytes of a packet that is not whole"
            name = self.data[body - names:body].decode("ascii", "backslashreplace")
            head = self.data[self.at:body - names].hex()
            form = EMPTY.get(head, "another empty form") if size == 0 and name in ("PI", "PO") else ""
            found.append((self.time(body + size - 1), name, size, form))
            self.at = body + size
        return found, ""


def is_true(headers, *names):
    return any(value.lower() == "true" for name, value in headers if name in names)


def media(headers, name):
    return [item.strip().lower() for key, value in headers if key == name for item in value.split(",")]


def observe(records):
    leaf, hub = Stream(records, LEAF), Stream(records, HUB)
    blocks = [leaf.block(), hub.block(), leaf.block()]
    seen = {"blocks": blocks, "ends": {LEAF: leaf.end, HUB: hub.end}, "handshake": False, "packets": [], "left": {}, "lost": sum("lost" in record for record in records)}
    if None in blocks:
        return seen
    (_, first, offer), (answered, second, answer), (confirmed, third, confirmation) = blocks
    seen["handshake"] = (
        first == "GNUTELLA CONNECT/0.6"
        and re.match(r"GNUTELLA/0\.6 200( |$)", second) is not None
        and re.match(r"GNUTELLA/0\.6 200( |$)", third) is not None
        and GNUTELLA2 in media(offer, "accept") and GNUTELLA2 in media(answer, "accept")
        and GNUTELLA2 in media(answer, "content-type") and GNUTELLA2 in media(confirmation, "content-type")
        and is_true(answer, "x-hub", "x-ultrapeer") and not is_true(offer + confirmation, "x-hub", "x-ultrapeer")
        and not media(answer, "content-encoding") and not media(confirmation, "content-encoding")
        and answered <= confirmed
    )
    seen["confirmed"] = confirmed
    if not seen["handshake"]:
        return seen
    for direction, stream in ((LEAF, leaf), (HUB, hub)):
        packets, seen["left"][direction] = stream.packets()
        seen["packets"] += [(t, direction, name, size, form) for t, name, size, form in packets]
    seen["packets"].sort(key=lambda packet: packet[0])
    return seen


def exchanges(packets):
    """Pairs each plain empty ping of the hub with the next pong of the leaf. A pair counts only
    if no other ping came between the two and no plain ping before it still waits, else it is
    not known which ping the pong answers. Gives the pairs, the number of pongs in no pair, and
    the number of plain pings after the last pong."""
    pairs, unclear, waiting, blurred = [], 0, [], False
    for t, direction, name, _, form in packets:
        if direction == HUB and name == "PI":
            if form in ("F2", "F3"):
                waiting.append((t, form))
            else:
                blurred = blurred or len(waiting) > 0
        elif direction == LEAF and name == "PO" and form:
            if len(waiting) == 1 and not blurred:
                pairs.append((*waiting[0], t, form))
            else:
                unclear += 1
            waiting, blurred = [], False
    return pairs, unclear, len(waiting)


def report(seen):
    for number, block in enumerate(seen["blocks"], 1):
        if block is None:
            print(f"block {number}: absent or not whole")
            continue
        t, first, headers = block
        print(f"block {number} at {t:.3f} s: {first}")
        for name, value in headers:
            print(f"  {name}: {value if name in SHOWN else '(not shown)'}")
    print(f"handshake: {'complete' if seen['handshake'] else 'NOT complete'}")
    if seen["handshake"]:
        zero = seen["confirmed"]
        for t, direction, name, size, form in seen["packets"]:
            print(f"{t - zero:9.3f} s {direction} /{name} {size} bytes{', ' + form if form else ''}")
        pairs, unclear, open_pings = exchanges(seen["packets"])
        for ping, ping_form, pong, pong_form in pairs:
            print(f"exchange: ping {ping_form} at {ping - zero:.3f} s, pong {pong_form} {1000 * (pong - ping):.1f} ms later")
        accepted = [t for t, direction, *_ in seen["packets"] if direction == HUB and t >= zero]
        print(f"first packet of the hub after the confirmation: {f'{accepted[0] - zero:.3f} s' if accepted else 'none'}")
        print(f"exchanges: {len(pairs)}, unclear pongs: {unclear}, plain pings after the last pong: {open_pings}")
        others = sum(direction == HUB and name == "PI" and form not in ("F2", "F3") for _, direction, name, _, form in seen["packets"])
        print(f"other pings of the hub: {others}")
        for direction, left in seen["left"].items():
            print(f"left over {direction}: {left or 'nothing'}")
    print(f"times that the relay lost bytes: {seen['lost']}")
    for direction, end in seen["ends"].items():
        print(f"end of {direction}: {end[1]} at {end[0]:.3f} s" if end else f"end of {direction}: not seen")


REQUEST = b"GNUTELLA CONNECT/0.6\r\nRemote-IP: 198.51.100.2\r\nAccept: application/x-gnutella2\r\nX-Hub: False" + END
ANSWER = b"GNUTELLA/0.6 200 OK\r\nAccept: application/x-gnutella2\r\nContent-Type: application/x-gnutella2\r\nX-Ultrapeer: True" + END
CONFIRMATION = b"GNUTELLA/0.6 200 OK\r\nContent-Type: application/x-gnutella2\r\nX-Hub: False" + END


def self_test():
    ping, pong = bytes.fromhex("48005049"), bytes.fromhex("08504f")
    hides_ping = bytes([0x40, len(ping)]) + b"X" + ping

    def record(*parts):
        return [{"t": float(t), "dir": direction, "hex": data.hex()} for t, (direction, data) in enumerate(parts)]

    def names(seen):
        return [(direction, name, form) for _, direction, name, _, form in seen["packets"]]

    opening = [(LEAF, REQUEST), (HUB, ANSWER), (LEAF, CONFIRMATION)]
    whole = observe(record(*opening, (HUB, ping), (LEAF, pong)))
    assert whole["handshake"] and exchanges(whole["packets"]) == ([(3.0, "F3", 4.0, "F2")], 0, 0)

    # Each byte in a chunk of its own, and all bytes of a direction in one chunk.
    single = observe(record(*[(d, bytes([b])) for d, data in [*opening, (HUB, hides_ping + ping), (LEAF, pong)] for b in data]))
    assert single["handshake"] and names(single) == [(HUB, "X", ""), (HUB, "PI", "F3"), (LEAF, "PO", "F2")]
    joined = observe(record((LEAF, REQUEST), (HUB, ANSWER), (LEAF, CONFIRMATION + pong + pong), (HUB, ping + ping)))
    assert names(joined) == [(LEAF, "PO", "F2")] * 2 + [(HUB, "PI", "F3")] * 2 and exchanges(joined["packets"]) == ([], 2, 2)

    # The bytes of a ping inside another packet, and a ping that is not plain, are no exchange.
    hidden = observe(record(*opening, (HUB, hides_ping), (LEAF, pong)))
    assert names(hidden)[0] == (HUB, "X", "") and exchanges(hidden["packets"]) == ([], 1, 0)
    compound = observe(record(*opening, (HUB, bytes.fromhex("4c005049")), (LEAF, pong)))
    assert names(compound)[0] == (HUB, "PI", "F3 with the compound flag") and exchanges(compound["packets"]) == ([], 1, 0)
    # Another kind of ping between the two, or before the plain one.
    blurred = observe(record(*opening, (HUB, ping), (HUB, bytes.fromhex("4c005049")), (LEAF, pong)))
    assert exchanges(blurred["packets"]) == ([], 1, 0)
    earlier = observe(record(*opening, (HUB, bytes.fromhex("4c005049")), (HUB, ping), (LEAF, pong)))
    assert len(exchanges(earlier["packets"])[0]) == 1
    assert observe(record(*opening) + [{"t": 9.0, "dir": HUB, "lost": "BrokenPipeError"}])["lost"] == 1
    # A pong before the ping, and two pings before one pong.
    assert exchanges(observe(record(*opening, (LEAF, pong), (HUB, ping)))["packets"]) == ([], 1, 1)
    assert exchanges(observe(record(*opening, (HUB, ping), (HUB, ping), (LEAF, pong)))["packets"]) == ([], 1, 0)

    cut = observe(record(*opening, (HUB, ping + ping[:3])))
    assert cut["left"] == {LEAF: "", HUB: "3 bytes of a packet that is not whole"} and len(cut["packets"]) == 1
    for changed in (ANSWER.replace(b"200 OK", b"503 Full"), ANSWER.replace(b"Ultrapeer: True", b"Ultrapeer: False"), ANSWER.replace(END, b"\r\nContent-Encoding: deflate" + END)):
        assert not observe(record((LEAF, REQUEST), (HUB, changed), (LEAF, CONFIRMATION)))["handshake"]
    refused = observe(record((LEAF, REQUEST), (HUB, ANSWER.replace(b"200 OK", b"503 Full"))))
    assert refused["blocks"][2] is None and not refused["handshake"]
    print("observe.py: self-test passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif len(sys.argv) == 2:
        with open(sys.argv[1], encoding="ascii") as lines:
            report(observe([json.loads(line) for line in lines]))
    else:
        sys.exit(__doc__)
