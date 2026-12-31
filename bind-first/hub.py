"""The test hub of the bind-first experiment.

usage: python3 -I bind-first/hub.py LEAF [RUNS]
       python3 -I bind-first/hub.py --self-test

It starts the leaf for each run, on 127.0.0.1 only, and plays the hub. Before it contacts
the leaf it asks the kernel which sockets that process holds, and compares them with what
the leaf says in Listen-IP and in /LNI/NA. It connects and sends a datagram only to a port
that all three name. A token of each run shows that the bytes arrived in the leaf.

The decoder of /LNI is written apart from the leaf's writer. The blocks and the reader of
the stream are those of ../loopback/hub.py. Only the standard library is used, and
/proc, so it runs on Linux.

A run can end in three other ways than a pass: `Failure`, the leaf did not do what it
should; `Watchdog`, something did not happen in time; `LabError`, this program could not
do its own part.
"""

import concurrent.futures
import importlib.util
import os
import pathlib
import re
import select
import socket
import struct
import subprocess
import sys
import time

HERE = "127.0.0.1"
WATCHDOG = 30.0
RUNS = 24
MAX_QUIET_WAITS = 20
GUID = bytes(range(0xB0, 0xC0))
COMPOUND_PING = b"\x4c\x00\x50\x49"

spec = importlib.util.spec_from_file_location(
    "loopback_hub", pathlib.Path(__file__).resolve().parent.parent / "loopback" / "hub.py"
)
loopback = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(loopback)
Failure, expect = loopback.Failure, loopback.expect
ANSWER, CONFIRMATION = loopback.ANSWER, loopback.CONFIRMATION
PING, PONG = loopback.PING, loopback.PONG

REQUEST = re.compile(
    rb"GNUTELLA CONNECT/0\.6\r\n"
    rb"Listen-IP: 127\.0\.0\.1:([1-9][0-9]{0,4})\r\n"
    rb"Remote-IP: 127\.0\.0\.1\r\n"
    rb"User-Agent: g2ctl \(alpha, unreleased\)\r\n"
    rb"Accept: application/x-gnutella2\r\n"
    rb"X-Hub: False\r\n"
    rb"X-Hub-Needed: True\r\n"
    rb"\r\n"
)


class Watchdog(Failure):
    pass


class LabError(Exception):
    pass


# The decoder.


def packets(data, start, end):
    """Reads the packets that fill data[start:end]: (name, children, payload, big)."""
    found = []
    while start < end:
        control = data[start]
        if control == 0:
            raise Failure("an end marker where a packet should start")
        sizes, name_size = control >> 6, (control >> 3 & 7) + 1
        big = bool(control & 2)
        name_at = start + 1 + sizes
        body = name_at + name_size
        size = int.from_bytes(data[start + 1 : name_at], "big" if big else "little")
        if body + size > end:
            raise Failure("a packet passes the end of the one around it")
        children, payload = [], data[body : body + size]
        if control & 4:
            at = body
            while at < body + size and data[at]:
                child_control = data[at]
                child_sizes = child_control >> 6
                order = "big" if child_control & 2 else "little"
                child_size = int.from_bytes(data[at + 1 : at + 1 + child_sizes], order)
                after = at + 1 + child_sizes + (child_control >> 3 & 7) + 1 + child_size
                children += packets(data, at, min(after, body + size))
                if after > body + size:
                    raise Failure("a child passes the end of its parent")
                at = after
            payload = data[at + 1 : body + size]
        found.append((data[name_at:body].decode("ascii"), children, payload, big))
        start = body + size
    return found


def described(data):
    """Reads one /LNI with NA and GU and nothing else. Returns the address and the GUID."""
    found = packets(data, 0, len(data))
    expect("packets", len(found), 1)
    name, children, payload, big = found[0]
    expect("name", name, "LNI")
    expect("payload of the /LNI", payload, b"")
    expect("children", sorted(child[0] for child in children), ["GU", "NA"])
    parts = {child[0]: child[2] for child in children}
    expect("size of NA", len(parts["NA"]), 6)
    expect("size of GU", len(parts["GU"]), 16)
    address = socket.inet_ntoa(parts["NA"][:4])
    return (address, struct.unpack(">H" if big else "<H", parts["NA"][4:])[0]), parts["GU"]


# What the kernel knows.


def table(name):
    """The sockets of this network namespace: a dictionary for each row."""
    rows = []
    for line in pathlib.Path(f"/proc/self/net/{name}").read_text().splitlines()[1:]:
        part = line.split()
        local, remote = (
            (socket.inet_ntoa(struct.pack("=I", int(address, 16))), int(port, 16))
            for address, port in (end.split(":") for end in part[1:3])
        )
        rows.append(
            {
                "kind": name,
                "local": local,
                "remote": remote,
                "state": int(part[3], 16),
                "queued": int(part[4].split(":")[1], 16),
                "inode": part[9],
                "drops": int(part[12]) if name == "udp" else 0,
            }
        )
    return rows


LISTEN, TIME_WAIT = 10, 6


def held(pid):
    """The IPv4 sockets that this process has open, and how many it has of any kind."""
    if os.readlink(f"/proc/{pid}/ns/net") != os.readlink("/proc/self/ns/net"):
        raise LabError("the leaf is in another network namespace")
    inodes = set()
    for entry in os.scandir(f"/proc/{pid}/fd"):
        try:
            target = os.readlink(entry.path)
        except FileNotFoundError:
            continue
        if target.startswith("socket:["):
            inodes.add(target[8:-1])
    # When other processes open or close sockets during a read, the kernel can list a socket
    # twice or leave it out. One that is still missing after a few reads counts as not there.
    rows = {}
    for _ in range(5):
        rows.update((row["inode"], row) for row in table("tcp") + table("udp") if row["inode"] in inodes)
        if len(rows) == len(inodes):
            break
    return list(rows.values()), len(inodes)


def reachable(pid):
    """Where this process really listens: one address for both sockets, on loopback."""
    rows, _ = held(pid)
    tcp = [row["local"] for row in rows if row["kind"] == "tcp" and row["state"] == LISTEN]
    udp = [row["local"] for row in rows if row["kind"] == "udp"]
    if len(tcp) != 1 or tcp != udp or tcp[0][0] != HERE:
        raise Failure(f"no pair of sockets: TCP {tcp}, UDP {udp}")
    return tcp[0]


# One run.


class Peer(loopback.Peer):
    def left(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Watchdog("watchdog")
        return left


class Run:
    """The leaf of one run, and the listener that it connects to."""

    most_waits = MAX_QUIET_WAITS

    def __init__(self, leaf_path, listen_port=0, watchdog=WATCHDOG, answers=True, more_ports=()):
        self.deadline = time.monotonic() + watchdog
        self.listener = socket.socket()
        self.listener.bind((HERE, 0))
        if answers:
            self.listener.listen(2)
        self.hub_port = self.listener.getsockname()[1]
        self.peer = None
        self.port = None
        self.output = b""
        pipe = subprocess.PIPE
        self.leaf = subprocess.Popen(
            [leaf_path, *map(str, (self.hub_port, listen_port, *more_ports))], stdin=pipe, stdout=pipe, stderr=pipe
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.peer:
            self.peer.socket.close()
        self.listener.close()
        loopback.finish(self.leaf)

    def left(self):
        return Peer.left(self)

    def connected(self):
        """Takes the connection and the first block, and checks where the leaf says it is."""
        ready = select.select([self.listener, self.leaf.stdout], [], [], self.left())[0]
        if not ready:
            raise Watchdog("no connection")
        if self.listener not in ready:
            raise Failure(f"no connection, but a report or an end: {os.read(self.leaf.stdout.fileno(), 4096)!r}")
        self.peer = Peer(self.leaf, self.listener, self.deadline)
        block = self.peer.block()
        match = REQUEST.fullmatch(block)
        if not match:
            raise Failure(f"first block: {block!r}")
        real = reachable(self.leaf.pid)
        expect("Listen-IP", (HERE, int(match[1])), real)
        self.port = real[1]
        source = self.peer.socket.getpeername()[1]
        expect("different ports", len({self.hub_port, source, self.port}), 3)
        return self.peer

    def active(self):
        """Goes on to the end of the /LNI."""
        peer = self.connected()
        peer.send(ANSWER)
        expect("third block", peer.block(), CONFIRMATION)
        address, guid = described(peer.exactly(35))
        expect("NA", address, reachable(self.leaf.pid))
        expect("GU", guid, GUID)
        return peer

    def ping(self, ping):
        self.peer.send(ping)
        expect("pong", self.peer.exactly(len(PONG)), PONG)

    def visit(self, token):
        """Connects, and answers a ping while the connection is open. The leaf ends it when
        it has read all: a connection that only the kernel took would stay open."""
        with socket.create_connection((HERE, self.port), self.left()) as visitor:
            visitor.sendall(token[:5])
            self.ping(PING)
            visitor.sendall(token[5:])
            visitor.shutdown(socket.SHUT_WR)
            visitor.settimeout(self.left())
            expect("bytes of the leaf to the visitor", visitor.recv(1), b"")

    def datagram(self, token):
        """Sends one, and waits until the leaf has taken it from its socket."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.bind((HERE, 0))
            sender.sendto(token, (HERE, self.port))
        while True:
            row = [row for row in held(self.leaf.pid)[0] if row["kind"] == "udp"]
            if len(row) != 1 or row[0]["drops"]:
                raise Failure(f"the UDP socket of the leaf: {row}")
            if not row[0]["queued"]:
                return
            self.left()
            time.sleep(0.001)

    def stop(self):
        """Stops the session. The input stays open, so the leaf stays after its report."""
        self.leaf.stdin.write(b"x")
        self.leaf.stdin.flush()

    def report(self):
        """Reads the one line that the leaf writes at its end. It closed its sockets before
        that, and stays until its input ends, so the kernel can be asked."""
        while not self.output.endswith(b"\n"):
            if not select.select([self.leaf.stdout], [], [], self.left())[0]:
                raise Watchdog("no report")
            data = os.read(self.leaf.stdout.fileno(), 4096)
            if not data:
                raise Failure(f"no report: {self.output!r}, {self.leaf.stderr.read()!r}")
            self.output += data
        rows, sockets = held(self.leaf.pid)
        expect("the leaf is alive", self.leaf.poll(), None)
        expect("sockets of the leaf after its report", (rows, sockets), ([], 0))
        return self.output.decode()

    def over(self, tcp, udp, pings, outcome, connected=1, code=0):
        """Checks the report and the exit code of a leaf that had its two sockets."""
        text = self.report()
        found = re.fullmatch(r"port=(\d+) tries=(\d+) (.*) waits=(\d+) (outcome=.*)\n", text)
        if not found:
            raise Failure(f"report: {text!r}")
        if self.port:
            expect("port in the report", int(found[1]), self.port)
        expect("report", f"{found[3]} {found[5]}", f"tcp={tcp} udp={udp} connected={connected} pings={pings} pongs=0 others=0 held=0 outcome={outcome}")
        if int(found[4]) > self.most_waits:
            raise Failure(f"the leaf waited {found[4]} times")
        self.exits(code)
        self.no_more_connections()
        return int(found[2])

    def exits(self, code):
        if not self.leaf.stdin.closed:
            self.leaf.stdin.close()
        try:
            expect("exit code", self.leaf.wait(self.left()), code)
        except subprocess.TimeoutExpired as error:
            raise Watchdog("the leaf does not exit") from error
        expect("errors of the leaf", self.leaf.stderr.read(), b"")

    def no_more_connections(self):
        """A connection waits in the listener, even if the leaf has already closed it."""
        self.listener.settimeout(0)
        try:
            self.listener.accept()
        except BlockingIOError:
            return
        raise Failure("the leaf connected to the hub, or connected twice")


CLOSED = loopback.over("Closed")


def whole(token):
    return f"whole:{token.hex()}"


def tokens():
    return tuple(f"{kind} {os.urandom(8).hex()}".encode() for kind in ("tcp", "udp"))


def full(leaf_path, udp_first):
    """The whole path. Returns the attempts of the leaf to open its pair, and how many
    connections with its port the system still remembers after its end. Those are in
    TIME_WAIT, belong to no process, and are not sockets that the leaf left open."""
    tcp, udp = tokens()
    with Run(leaf_path) as run:
        peer = run.active()
        run.ping(COMPOUND_PING)
        for check in ((run.datagram, udp), (run.visit, tcp))[:: 1 if udp_first else -1]:
            check[0](check[1])
        expect("sockets after the checks", reachable(run.leaf.pid), (HERE, run.port))
        run.ping(PING)
        peer.end()
        expect("bytes after the pongs", peer.rest(), b"")
        tries = run.over(whole(tcp), whole(udp), 3, CLOSED)
        rows = [row for row in table("tcp") + table("udp") if run.port in (row["local"][1], row["remote"][1])]
        if any(row["state"] != TIME_WAIT for row in rows):
            raise Failure(f"sockets at the port of the leaf after its end: {rows}")
        return tries, len(rows)


# The other scenarios return a note.


def reserve(kind, other):
    """Takes a port for one transport, and checks that it is free for the other."""
    for _ in range(10):
        taken = socket.socket(socket.AF_INET, kind)
        taken.bind((HERE, 0))
        try:
            with socket.socket(socket.AF_INET, other) as probe:
                probe.bind(taken.getsockname())
        except OSError:
            taken.close()
            continue
        if kind == socket.SOCK_STREAM:
            taken.listen(1)
        return taken
    raise LabError("no port that is free for only one transport")


def busy(leaf_path, kind, other, name):
    with reserve(kind, other) as taken, Run(leaf_path, taken.getsockname()[1]) as run:
        expect("report", run.report(), f"unbound=Transport.{name} tries=1 reason=Address already in use\n")
        run.exits(1)
        run.no_more_connections()
    return "no connection to the hub"


def udp_busy(leaf_path):
    return busy(leaf_path, socket.SOCK_DGRAM, socket.SOCK_STREAM, "Udp")


def tcp_busy(leaf_path):
    return busy(leaf_path, socket.SOCK_STREAM, socket.SOCK_DGRAM, "Tcp")


def refusal(leaf_path):
    with Run(leaf_path) as run:
        peer = run.connected()
        peer.send(b"GNUTELLA/0.6 503 Busy\r\n\r\n")
        expect("bytes after the first block", peer.rest(), b"")
        run.over("nothing", "nothing", 0, loopback.over("Refused { code: 503 }"), 0, 1)
    return "no /LNI"


def early_end(leaf_path):
    with Run(leaf_path) as run:
        peer = run.connected()
        peer.end()
        expect("bytes after the first block", peer.rest(), b"")
        run.over("nothing", "nothing", 0, loopback.over("CutShort"), 0, 1)
    return "no /LNI"


def silence(leaf_path):
    with Run(leaf_path) as run:
        expect("bytes after the first block", run.connected().rest(), b"")
        run.over("nothing", "nothing", 0, loopback.over("TimedOut { on: Timeout.Answer }"), 0, 1)
    return "no /LNI"


def no_hub(leaf_path):
    with Run(leaf_path, answers=False) as run:
        text = run.report()
        if "tcp=nothing udp=nothing connected=0" not in text or "NotConnected { reason: Connection refused }" not in text:
            raise Failure(f"report: {text!r}")
        run.exits(1)
    return ""


def one_check(leaf_path, kind):
    """Leaves one of the two checks out. The session ends well all the same, so only the
    report of the leaf says that the check is missing."""
    tcp, udp = tokens()
    with Run(leaf_path) as run:
        peer = run.active()
        if kind == "tcp":
            run.visit(tcp)
        else:
            run.datagram(udp)
            run.ping(PING)
        peer.end()
        expect("bytes after the pong", peer.rest(), b"")
        run.over(whole(tcp) if kind == "tcp" else "nothing", whole(udp) if kind == "udp" else "nothing", 1, CLOSED)
    return "the session ended well, and the report has the missing check"


def no_datagram(leaf_path):
    return one_check(leaf_path, "tcp")


def no_visit(leaf_path):
    return one_check(leaf_path, "udp")


def cancelled(leaf_path):
    """Stops the leaf while it has all four sockets."""
    with Run(leaf_path) as run:
        peer = run.active()
        run.ping(PING)
        with socket.create_connection((HERE, run.port), run.left()):
            while held(run.leaf.pid)[1] != 4:
                run.left()
                time.sleep(0.001)
            run.stop()
            expect("bytes after the pong", peer.rest(), b"")
            run.over("open", "nothing", 1, loopback.over("Cancelled"), 1, 1)
    return "with four sockets open"


def stuck_lab(leaf_path):
    """A hub that forgets to go on. The watchdog ends the run and not the leaf, whose
    session is still good and ends only when it is stopped."""
    with Run(leaf_path, watchdog=1.0) as run:
        peer = run.active()
        try:
            peer.exactly(1)
        except (Watchdog, TimeoutError):
            pass
        else:
            raise Failure("bytes from a leaf that has nothing to say")
        run.deadline = peer.deadline = time.monotonic() + WATCHDOG
        run.ping(PING)
        run.stop()
        expect("bytes after the pong", peer.rest(), b"")
        run.over("nothing", "nothing", 1, loopback.over("Cancelled"), 1, 1)
    return "the watchdog is told apart from the end of the session"


def attempt(what, *arguments):
    """Runs one scenario. Returns its result, or prints why there is none."""
    try:
        return what(*arguments)
    except TimeoutError as error:
        print(f"FAIL {what.__name__}: Watchdog: {error}", flush=True)
    except (Failure, LabError, OSError) as error:
        print(f"FAIL {what.__name__}: {type(error).__name__}: {error}", flush=True)
    return None


def self_test():
    """Checks the decoder and the two guards. It opens no socket."""
    little = bytes.fromhex("541E4C4E49 48064E41 7F0000013412 48104755") + GUID
    big = bytes.fromhex("561E4C4E49 4A064E41 7F0000011234 4A104755") + GUID
    for name, data in (("little-endian", little), ("big-endian", big)):
        expect(name, described(data), ((HERE, 4660), GUID))
    swapped = little.replace(b"\x34\x12", b"\x12\x34")
    expect("swapped port", described(swapped)[0], (HERE, 0x3412))
    for name, data in (
        ("cut short", little[:-1]),
        ("a third child", b"\x54\x21" + little[2:] + b"\x08FW"),
        ("two packets", little + PONG),
        ("no NA", bytes.fromhex("54144C4E49 48104755") + GUID),
        ("a payload", b"\x54\x20" + little[2:] + b"\x00x"),
    ):
        try:
            described(data)
        except Failure:
            continue
        raise Failure(f"{name}: taken")
    block = b"GNUTELLA CONNECT/0.6\r\nListen-IP: %s\r\nRemote-IP: 127.0.0.1\r\nUser-Agent: g2ctl (alpha, unreleased)\r\nAccept: application/x-gnutella2\r\nX-Hub: False\r\nX-Hub-Needed: True\r\n\r\n"
    expect("a loopback address", REQUEST.fullmatch(block % b"127.0.0.1:4660")[1], b"4660")
    for address in (b"127.0.0.1:0", b"127.0.0.2:4660", b"0.0.0.0:4660", b"192.0.2.1:4660", b"127.0.0.1"):
        expect(f"{address}", REQUEST.fullmatch(block % address), None)
    print("bind-first/hub.py: self-test passed")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    leaf_path = sys.argv[1]
    runs = int(sys.argv[2]) if len(sys.argv) == 3 else RUNS
    if runs < 2:
        sys.exit("RUNS must be 2 or more, for both orders")
    # One scenario waits ten seconds for the leaf to give up. It runs beside the others.
    pool = concurrent.futures.ThreadPoolExecutor(1)
    silent = pool.submit(attempt, silence, leaf_path)
    failures = 0
    results = {0: [], 1: []}
    for number in range(runs):
        result = attempt(full, leaf_path, number % 2 == 1)
        failures += result is None
        results[number % 2].append(result)
    for order, name in ((0, "TCP first"), (1, "UDP first")):
        good = [result for result in results[order] if result]
        tries, remembered = sum(r[0] for r in good), sum(r[1] for r in good)
        print(f"full path, {name}: {len(good)} of {len(results[order])} passed. {tries} attempts to open a pair, {remembered} connections left in TIME_WAIT")
    for scenario in (udp_busy, tcp_busy, refusal, early_end, no_hub, no_datagram, no_visit, cancelled, stuck_lab, silence):
        note = silent.result() if scenario is silence else attempt(scenario, leaf_path)
        failures += note is None
        if note is not None:
            print(f"{scenario.__name__}: passed" + (f", {note}" if note else ""), flush=True)
    print("bind-first: all runs passed" if not failures else f"bind-first: {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
