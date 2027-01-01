"""The test network of the experiment that goes from the answer of a web cache to a session.

usage: unshare --user --map-root-user --net python3 -I discovery/network.py CLIENT

It plays a web cache C, two Gnutella2 hubs A and B, and a listener S that nobody may contact, all
on 127.0.0.1. It starts the client once for each run, with the port of C and the ports of A and B,
and never says which of the two to take. It works only in a network namespace that has nothing but
the loopback interface. The kernel counts there how many connections were started, to any address,
so that an attempt counts also when no listener here sees it. The runs follow one another, because
these counts belong to the whole namespace.

The HTTP half is that of ../gwc-http/cache.py, and the Gnutella2 half that of ../bind-first/hub.py.
It shares no code with the client. Only the standard library is used, and /proc, so it runs on
Linux.
"""

import fcntl
import importlib.util
import os
import pathlib
import re
import signal
import socket
import statistics
import struct
import subprocess
import sys
import time

sys.dont_write_bytecode = True


def load(name, *parts):
    spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).resolve().parent.parent.joinpath(*parts))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


web, leaf = load("web_cache", "gwc-http", "cache.py"), load("bind_first_hub", "bind-first", "hub.py")
HERE, Failure, LabError, expect = "127.0.0.1", leaf.Failure, leaf.LabError, leaf.expect
WATCHDOG, QUIET = 15.0, 0.15
PONG_LINE = b"i|pong|lab|gnutella2\n"
CLOSED = "Outcome.Over { end: End { reason: Reason.Closed, unread: 0, unsent: 0 } }"


def prepare():
    """Brings up the loopback interface, and refuses a namespace that has any other."""
    names = [line.split(":")[0].strip() for line in pathlib.Path("/proc/self/net/dev").read_text().splitlines()[2:]]
    routes = pathlib.Path("/proc/self/net/route").read_text().splitlines()[1:]
    if names != ["lo"] or routes:
        sys.exit(f"this is no empty network namespace: interfaces {names}, {len(routes)} routes")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as any_socket:
        fcntl.ioctl(any_socket, 0x8914, struct.pack("16sh14x", b"lo", 0x1 | 0x40))  # SIOCSIFFLAGS, up and running


def counts():
    """What this namespace has done so far, over IPv4 and IPv6: connections started, attempts
    without a route, and datagrams sent."""
    rows = [line.split() for line in pathlib.Path("/proc/self/net/snmp").read_text().splitlines()]
    all_of = {(names[0], name): int(value) for names, values in zip(rows[::2], rows[1::2]) for name, value in zip(names[1:], values[1:])}
    six = dict(line.split() for line in pathlib.Path("/proc/self/net/snmp6").read_text().splitlines())
    lost, sent = int(six["Ip6OutNoRoutes"]), int(six["Udp6OutDatagrams"])
    return all_of["Tcp:", "ActiveOpens"], all_of["Ip:", "OutNoRoutes"] + lost, all_of["Udp:", "OutDatagrams"] + sent


def check_counts():
    """Shows that each count moves. Without a route, `connect` on a UDP socket fails and sends
    nothing. The addresses are for documentation."""
    def change(act):
        before = counts()
        act()
        return tuple(after - first for after, first in zip(counts(), before))

    def no_route(family, address):
        with socket.socket(family, socket.SOCK_DGRAM) as one:
            try:
                one.connect((address, 9))
            except OSError:
                return
            raise LabError(f"there is a route to {address}")

    def datagram(family, address):
        with socket.socket(family, socket.SOCK_DGRAM) as one, socket.socket(family, socket.SOCK_DGRAM) as other:
            one.bind((address, 0))
            other.sendto(b"x", one.getsockname())

    def connection():
        with socket.create_server((HERE, 0)) as one, socket.create_connection(one.getsockname()):
            pass

    expect("count of a connection", change(connection), (1, 0, 0))
    for family, away, here in ((socket.AF_INET, "192.0.2.1", HERE), (socket.AF_INET6, "2001:db8::1", "::1")):
        expect(f"count without a route to {away}", change(lambda: no_route(family, away)), (0, 1, 0))
        expect(f"count of a datagram to {here}", change(lambda: datagram(family, here)), (0, 0, 1))


class Net:
    """The four ports, held for as long as the object lives. A deaf hub has its port and does
    not listen on it."""

    def __init__(self, deaf=""):
        self.sockets = {}
        for name in "CABS":
            one = socket.socket()
            one.bind((HERE, 0))
            if name not in deaf:
                one.listen(5)
            self.sockets[name] = one
        self.ports = {name: one.getsockname()[1] for name, one in self.sockets.items()}

    def line(self, name, age, address=HERE):
        return b"h|%s:%d|%s\n" % (address.encode(), self.ports[name], str(age).encode())

    def waiting(self):
        """The names of the listeners with a connection that nobody has taken yet."""
        found = []
        for name, one in self.sockets.items():
            one.setblocking(False)
            try:
                one.accept()[0].close()
                found.append(name)
            except OSError:
                pass
        return found


class Run(leaf.Run):
    """One client. The checks of a session are those of the bind-first experiment."""

    def __init__(self, client, net, hubs="AB", listen=0):
        self.net, self.peer, self.port, self.output, self.cache = net, None, None, b"", None
        self.deadline = time.monotonic() + WATCHDOG
        self.before, self.marks = counts(), {}
        trap = f"http://{HERE}:{net.ports['S']}/"
        pipe = subprocess.PIPE
        self.marks["start"] = time.monotonic()
        self.leaf = subprocess.Popen(
            [client, *map(str, (net.ports["C"], listen, *(net.ports[name] for name in hubs)))], stdin=pipe, stdout=pipe, stderr=pipe,
            env=dict.fromkeys(("http_proxy", "HTTP_PROXY", "https_proxy", "all_proxy", "ALL_PROXY"), trap),
        )

    def __exit__(self, *_):
        for one in (self.peer and self.peer.socket, self.cache):
            if one:
                one.close()
        leaf.loopback.finish(self.leaf)

    def mark(self, name):
        self.marks[name] = time.monotonic()

    def asked(self):
        """Takes the one request at C, and checks all of it."""
        here = self.net.sockets["C"]
        here.settimeout(self.left())
        self.cache, self.cache_peer = here.accept()
        self.cache.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        data = b""
        while not data.endswith(b"\r\n\r\n"):
            self.cache.settimeout(self.left())
            piece = self.cache.recv(4096)
            if not piece:
                raise Failure(f"the client closed after {data!r}")
            data += piece
        web.check_request(data, b"%s:%d" % (HERE.encode(), self.net.ports["C"]))
        self.mark("asked")

    def say(self, data):
        self.cache.settimeout(self.left())
        self.cache.sendall(data)
        self.mark("answered")

    def until_read(self):
        """Waits until the client has read all that C sent, or has closed."""
        here, seen = (HERE, self.net.ports["C"]), 0
        while seen < 2:
            rows = web.tcp_rows(self.net.ports["C"])
            ours, theirs = rows.get((here, self.cache_peer)), rows.get((self.cache_peer, here))
            done = theirs is None or theirs[2] == "0" or (ours and ours[0] == 0 and theirs[1] == 0)
            seen = seen + 1 if done else 0
            self.left()
            time.sleep(0.0002)

    def quiet(self):
        """The client has read all so far, and has done nothing with it that anybody can see."""
        self.until_read()
        expect("the client runs", self.leaf.poll(), None)
        os.set_blocking(self.leaf.stdout.fileno(), False)
        expect("report so far", self.leaf.stdout.read(), None)
        os.set_blocking(self.leaf.stdout.fileno(), True)
        rows, sockets = leaf.held(self.leaf.pid)
        expect("sockets of the client", (len(rows), sockets, rows[0]["remote"]), (1, 1, (HERE, self.net.ports["C"])))
        expect("connections that wait", self.net.waiting(), [])
        self.attempts(1)

    def attempts(self, connections):
        now = counts()
        got = tuple(after - before for after, before in zip(now, self.before))
        expect("connections started, attempts without a route, datagrams", got, (connections, 0, 0))

    def cache_closed(self):
        """Waits for the client to close the connection to C. It may not have sent more there."""
        self.cache.settimeout(self.left())
        try:
            expect("bytes at C after the request", self.cache.recv(4096), b"")
        except ConnectionResetError:
            pass  # It closed with bytes in its queue that it never read.
        self.mark("cache closed")

    def hub(self, name):
        """From now on this hub is the one that the session has to reach."""
        self.listener, self.hub_port = self.net.sockets[name], self.net.ports[name]

    def connected(self):
        peer = super().connected()
        self.mark("first block")
        # The client has one connection when the hub hears from it: that to the hub.
        remotes = [row["remote"][1] for row in leaf.held(self.leaf.pid)[0] if row["kind"] == "tcp" and row["state"] == 1]
        expect("connections of the client", remotes, [self.hub_port])
        return peer

    def full(self, name):
        """The whole session with this hub, which ends it after the pong."""
        self.hub(name)
        peer = self.active()
        self.mark("lni")
        self.ping(leaf.PING)
        self.mark("pong")
        peer.end()
        expect("bytes after the pong", peer.rest(), b"")
        self.mark("session closed")

    def ends(self, text, code, connections):
        """Compares the report with what this network saw, and looks for anything left over."""
        got = self.report()
        self.mark("report")
        # The sockets are checked by now. What is left is the three streams, and the queue with
        # which the client waits for the end of its input.
        kinds = [os.readlink(one.path) for one in os.scandir(f"/proc/{self.leaf.pid}/fd") if int(one.name) > 2]
        expect("descriptors after the report", kinds in ([], ["anon_inode:[eventpoll]"]), True)
        want = text.replace("@LEAF@", str(self.port))
        expect("report", got, want + "\n")
        self.exits(code)
        expect("connections that wait", self.net.waiting(), [])
        self.attempts(connections)


class Lab:
    def __init__(self, client):
        self.client, self.net, self.deaf = client, Net(), Net(deaf="A")
        self.times, self.runs = {}, 0

    def run(self, net=None, **more):
        self.runs += 1
        return Run(self.client, net or self.net, **more)

    def prefix(self, order="AB", net=None):
        net = net or self.net
        ages = {"A": 90, "B": 30}
        return PONG_LINE + net.line("S", 1) + b"".join(net.line(name, ages[name]) for name in order)

    def heard(self, hosts, candidates, name=None, age=None, net=None, network="gnutella2"):
        text = f"cache=answer network={network} hosts={hosts} candidates={candidates}"
        return text if name is None else f"{text} hub={HERE}:{(net or self.net).ports[name]} age={age}"

    def session_text(self, chosen, outcome, tcp="open", negotiated=0, pings=0, port="@LEAF@"):
        return f"{chosen} leaf={HERE}:{port} tries=1 tcp={tcp} negotiated={negotiated} pings={pings} pongs=0 others=0 held=0 outcome={outcome}"

    def keep_times(self, run):
        names = list(run.marks)
        for first, second in zip(names, names[1:]):
            self.times.setdefault(f"{first} to {second}", []).append(run.marks[second] - run.marks[first])

    # The decisive answer.

    def decisive(self, order, hubs, by_chunks=False):
        """With chunks the body is there before the pause, and only the empty line comes after it."""
        tie = order[0]
        for last, name, age in ((12, "A", 12), (99, "B", 30), (30, tie, 30), ("xx", None, None)):
            tail = self.net.line("A", last)
            body = self.prefix(order) + tail
            with self.run(hubs=hubs) as run:
                run.asked()
                first, rest = web.head(len(body)) + body[: -len(tail)], tail
                if by_chunks:
                    first, rest = web.chunks(body[:30], body[30:-4], body[-4:]), b"\r\n"
                run.say(first)
                run.quiet()
                time.sleep(QUIET)
                run.quiet()
                run.say(rest)
                run.cache_closed()
                if name is None:
                    run.ends("cache=Outcome.Refused { problem: Problem { reason: Reason.BadAge, line: 5 } }", 1, 1)
                    continue
                run.full(name)
                run.ends(self.session_text(self.heard(4, 3, name, age), CLOSED, negotiated=1, pings=1), 0, 2)
                if not by_chunks:
                    self.keep_times(run)

    def texts(self):
        """The decisive answer with a length, and in chunks that divide its lines."""
        body = self.prefix() + self.net.line("A", 12)
        return web.whole(body), web.chunks(*web.divided(body, 37)) + b"\r\n"

    def cuts(self, by_chunks, first, step):
        """Cuts the decisive answer in two at every place. The client reads each part alone."""
        text = self.texts()[by_chunks]
        for cut in range(first, len(text), step):
            self.pieces(text[:cut], text[cut:])

    def byte_by_byte(self, by_chunks):
        self.pieces(*(bytes([byte]) for byte in self.texts()[by_chunks]))

    def pieces(self, *pieces):
        with self.run() as run:
            run.asked()
            for piece in pieces:
                expect("connections before the last byte", self.net.waiting(), [])
                run.say(piece)
                if piece is not pieces[-1]:
                    run.until_read()
            run.full("A")
            run.ends(self.session_text(self.heard(4, 3, "A", 12), CLOSED, negotiated=1, pings=1), 0, 2)

    def one_session(self, body, text, name):
        with self.run() as run:
            run.asked()
            run.say(web.whole(body))
            run.full(name)
            run.ends(self.session_text(text, CLOSED, negotiated=1, pings=1), 0, 2)

    def no_session(self, text, answer, then=None, connections=1):
        with self.run() as run:
            run.asked()
            run.say(answer)
            if then:
                then(run)
            run.cache_closed()
            run.ends(text, 1, connections)

    def timeout(self, start):
        with self.run() as run:
            run.asked()
            run.say(start)
            run.cache_closed()
            if run.marks["cache closed"] - run.marks["start"] < web.DEADLINE:
                raise Failure("the client gave up too early")
            run.ends("cache=Outcome.TimedOut", 1, 1)

    # After the choice. A is chosen in all of these, and B listens.

    def chosen(self, run, net=None):
        """Answers so that A is chosen, and returns what the report says up to there."""
        net = net or self.net
        run.asked()
        run.say(web.whole(self.prefix(net=net) + net.line("A", 12)))
        run.hub("A")
        return self.heard(4, 3, "A", 12, net)

    def hub_refuses(self):
        with self.run() as run:
            text = self.chosen(run)
            peer = run.connected()
            # The refusal names B, in the header that Gnutella2 has for that.
            peer.send(b"GNUTELLA/0.6 503 Busy\r\nX-Try-Hubs: %s:%d 2027-01-01T00:00Z\r\n\r\n" % (HERE.encode(), self.net.ports["B"]))
            expect("bytes after the first block", peer.rest(), b"")
            run.ends(self.session_text(text, leaf.loopback.over("Refused { code: 503 }")), 1, 2)

    def hub_breaks_off(self):
        with self.run() as run:
            text = self.chosen(run)
            peer = run.connected()
            peer.send(leaf.ANSWER[:100])
            peer.end()
            expect("bytes after the first block", peer.rest(), b"")
            run.ends(self.session_text(text, leaf.loopback.over("CutShort", unread=100)), 1, 2)

    def hub_is_deaf(self):
        with self.run(self.deaf) as run:
            text = self.chosen(run, self.deaf)
            got = run.report()
            port = re.search(r" leaf=127\.0\.0\.1:(\d+) ", got)
            run.port = port and port[1]
            run.ends(self.session_text(text, "Outcome.NotConnected { reason: Connection refused }", tcp="failed"), 1, 2)

    def hub_says_no_ping(self):
        with self.run() as run:
            text = self.chosen(run)
            peer = run.active()
            peer.end()
            expect("bytes after the /LNI", peer.rest(), b"")
            run.ends(self.session_text(text, CLOSED, negotiated=1), 1, 2)

    def port_in_use(self, kind, other, name):
        with leaf.reserve(kind, other) as taken, self.run(listen=taken.getsockname()[1]) as run:
            text = self.chosen(run)
            run.ends(f"{text} tcp=none reason=unbound on=Transport.{name} tries=1 error=Address already in use", 1, 1)

    # The stop signal.

    def stop_in_pause(self, start):
        with self.run() as run:
            run.asked()
            run.say(start)
            run.quiet()
            run.stop()
            run.cache_closed()
            run.ends("cache=Outcome.Cancelled", 1, 1)

    def stop_with_last_line(self):
        """The client sleeps while the last line and the signal come, and finds both at once."""
        tail = self.net.line("A", 12)
        body = self.prefix() + tail
        with self.run() as run:
            run.asked()
            run.say(web.head(len(body)) + self.prefix())
            run.quiet()
            run.leaf.send_signal(signal.SIGSTOP)
            while pathlib.Path(f"/proc/{run.leaf.pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "T":
                run.left()
                time.sleep(0.0005)
            run.say(tail)
            run.stop()
            run.leaf.send_signal(signal.SIGCONT)
            run.cache_closed()
            run.ends("cache=Outcome.Cancelled", 1, 1)

    def stop_in_handshake(self):
        with self.run() as run:
            text = self.chosen(run)
            peer = run.connected()
            run.stop()
            expect("bytes after the first block", peer.rest(), b"")
            run.ends(self.session_text(text, leaf.loopback.over("Cancelled")), 1, 2)

    def stop_after_pong(self):
        with self.run() as run:
            text = self.chosen(run)
            peer = run.active()
            run.ping(leaf.PING)
            run.stop()
            expect("bytes after the pong", peer.rest(), b"")
            run.ends(self.session_text(text, leaf.loopback.over("Cancelled"), negotiated=1, pings=1), 1, 2)

    # No run at all.

    def bad_arguments(self):
        c, a, b = (str(self.net.ports[name]) for name in "CAB")
        for arguments in ([c, "0", a, a], [c, "0", c, b], [c, a, a, b], [c, c, a, b], [c, "0", a], ["0", "0", a, b]):
            before = counts()
            done = subprocess.run([self.client, *arguments], stdin=subprocess.DEVNULL, capture_output=True, timeout=WATCHDOG, check=False)
            expect("exit code and stdout", (done.returncode, done.stdout, done.stderr[:5]), (2, b"", b"ALPHA"))
            expect("counts", counts(), before)
            self.runs += 1

    def no_stdin(self):
        before = counts()
        done = subprocess.run([self.client, *(str(self.net.ports[name]) if name != "0" else name for name in "C0AB")], stdin=subprocess.DEVNULL, capture_output=True, timeout=WATCHDOG, check=False)
        expect("exit code, stdout, stderr", (done.returncode, done.stdout, done.stderr), (1, b"", b"g2ctl-discovery: the system cannot wait for the sockets and standard input\n"))
        expect("counts", counts(), before)
        self.runs += 1


def scenarios(lab):
    net = lab.net
    prefix, tail = lab.prefix(), net.line("A", 12)
    body = prefix + tail
    size = len(body)
    line_end = "cache=Outcome.Refused { problem: Problem { reason: Reason.NoLineEnd, line: 5 } }"
    late = "cache=Outcome.Refused { problem: Problem { reason: Reason.WrongNetwork, line: 6 } }"
    away = b"302 Found", b"Location: http://127.0.0.1:%d/\r\n" % net.ports["S"]
    others = PONG_LINE + net.line("A", 1, "192.0.2.10") + net.line("S", 1) + net.line("C", 1)
    in_chunks = web.chunks(body[:30], body[30:-4], body[-4:])
    no_end = "cache=Outcome.ChunksCutShort"
    stream, datagram = socket.SOCK_STREAM, socket.SOCK_DGRAM
    return [
        *((f"the four last lines, {order[0]} before {order[1]}, set given as {hubs}", lambda order=order, hubs=hubs: lab.decisive(order, hubs)) for order in ("AB", "BA") for hubs in ("AB", "BA")),
        *((f"the four last lines in chunks, {order[0]} before {order[1]}", lambda order=order: lab.decisive(order, "AB", by_chunks=True)) for order in ("AB", "BA")),
        *((f"{name}cut in two at every place, {i + 1} of 4", lambda k=k, i=i: lab.cuts(k, i + 1, 4)) for k, name in enumerate(("", "chunks ")) for i in range(4)),
        ("one byte at a time", lambda: lab.byte_by_byte(0)),
        ("chunks, one byte at a time", lambda: lab.byte_by_byte(1)),
        ("only B is named", lambda: lab.one_session(PONG_LINE + net.line("B", 30), lab.heard(1, 1, "B", 30), "B")),
        ("another address with the port of A", lambda: lab.one_session(PONG_LINE + net.line("A", 1, "192.0.2.10") + net.line("B", 30), lab.heard(2, 2, "B", 30), "B")),
        ("a pong without networks", lambda: lab.one_session(b"i|pong|lab\n" + net.line("A", 5), lab.heard(1, 1, "A", 5, network="unstated"), "A")),
        ("the cache ends early", lambda: lab.no_session(f"cache=Outcome.CutShort {{ missing: {len(tail)} }}", web.head(size) + prefix, then=lambda run: run.cache.shutdown(socket.SHUT_WR))),
        ("the cache stops sending", lambda: lab.timeout(web.head(size) + prefix)),
        ("chunks, end before the empty line", lambda: lab.no_session(no_end, in_chunks, then=lambda run: run.cache.shutdown(socket.SHUT_WR))),
        ("chunks, end in the empty line", lambda: lab.no_session(no_end, in_chunks + b"\r", then=lambda run: run.cache.shutdown(socket.SHUT_WR))),
        ("chunks, silence before the empty line", lambda: lab.timeout(in_chunks)),
        ("chunks, stopped before the empty line", lambda: lab.stop_in_pause(in_chunks)),
        ("chunks without the last line end of the body", lambda: lab.no_session(line_end, web.chunks(body[:30], body[30:-1]) + b"\r\n")),
        ("chunks and a trailer field", lambda: lab.no_session("cache=Outcome.Framing { fault: Fault.Trailer }", in_chunks + b"X: y\r\n\r\n")),
        ("chunks and a length", lambda: lab.no_session("cache=Outcome.Framing { fault: Fault.LengthAndChunks }", in_chunks.replace(b"chunked\r\n", b"chunked\r\nContent-Length: %d\r\n" % size) + b"\r\n")),
        ("no last line end", lambda: lab.no_session(line_end, web.whole(body[:-1]))),
        ("another network in the last line", lambda: lab.no_session(late, web.whole(body + b"i|networks|gnutella\n"))),
        ("302 to S", lambda: lab.no_session("cache=Outcome.Status { code: 302 }", web.head(size, *away) + body)),
        ("503 of the cache", lambda: lab.no_session("cache=Outcome.Status { code: 503 }", web.head(size, b"503 Service Unavailable") + body)),
        ("a cache and no host", lambda: lab.no_session(f"{lab.heard(0, 0)} hub=none reason=no-host", web.whole(PONG_LINE + b"u|http://cache.example.net/|1\n"))),
        ("only hosts outside the set", lambda: lab.no_session(f"{lab.heard(3, 3)} hub=none reason=none-allowed", web.whole(others))),
        ("503 of the chosen hub, which names B", lab.hub_refuses),
        ("the chosen hub breaks off", lab.hub_breaks_off),
        ("the chosen hub does not listen", lab.hub_is_deaf),
        ("the chosen hub ends without a ping", lab.hub_says_no_ping),
        ("the TCP port of the leaf is in use", lambda: lab.port_in_use(stream, datagram, "Tcp")),
        ("the UDP port of the leaf is in use", lambda: lab.port_in_use(datagram, stream, "Udp")),
        ("stopped in the pause", lambda: lab.stop_in_pause(web.head(size) + prefix)),
        ("stopped together with the last line", lab.stop_with_last_line),
        ("stopped in the handshake", lab.stop_in_handshake),
        ("stopped after the pong", lab.stop_after_pong),
        ("ports that are zero or the same", lab.bad_arguments),
        ("standard input is /dev/null", lab.no_stdin),
    ]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.split("\n\n")[1])
    prepare()
    check_counts()
    lab, failed = Lab(os.path.abspath(sys.argv[1])), 0
    todo = scenarios(lab)
    for name, act in todo:
        try:
            act()
        except (Failure, LabError, OSError, subprocess.TimeoutExpired) as error:
            failed += 1
            print(f"FAIL  {name}: {type(error).__name__}: {error}", flush=True)
            for net in (lab.net, lab.deaf):
                net.waiting()
        else:
            print(f"ok    {name}", flush=True)
    for name, values in lab.times.items():
        print(f"time  {name}: median {statistics.median(values) * 1000:.1f} ms, longest {max(values) * 1000:.1f} ms, of {len(values)}")
    print(f"{len(todo) - failed} of {len(todo)} scenarios passed, in {lab.runs} runs of the client")
    return failed > 0


if __name__ == "__main__":
    sys.exit(main())
