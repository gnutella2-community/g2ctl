"""The test network of the experiments that go on to a second hub.

usage: unshare --user --map-root-user --net python3 -I second-hub/network.py CLIENT [RUNS [CASE]]

It plays a web cache and three Gnutella2 hubs, all on 127.0.0.1. There are three cases:

  tcp  Nobody listens at the port of A, so the kernel refuses a connection there. B takes the session.
  503  A reads the first block and answers with the code 503 and the address of C. B takes the session.
  cut  A sends the same answer without its last two bytes, and ends. Nobody gets a session.

In each case C listens from before the client starts until after it has ended, and nobody may come.
The first two cases run RUNS times and the last one once, or only CASE runs, RUNS times. Each run has
a new client and new ports. It works only in a network namespace that has nothing but the loopback
interface.

Three sources say where the client went. The kernel counts the connections that this namespace
starts, opens and refuses, to any address, but not where they go. trace.py writes down the calls of
the client alone, with each address. And each listener here knows who came. Before the first run the
first two are tried on connections that are known. The report names the hubs and no port.

The HTTP half and the counts are those of ../discovery/network.py, and the Gnutella2 half is that of
../bind-first/hub.py. It shares no code with the client. Only the standard library is used, and
/proc and ptrace, so it runs on Linux on x86-64.
"""

import errno
import importlib.util
import json
import os
import pathlib
import re
import select
import socket
import statistics
import subprocess
import sys
import time
import types

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("discovery_network", ROOT / "discovery" / "network.py")
first = importlib.util.module_from_spec(spec)
spec.loader.exec_module(first)
web, leaf, HERE, expect = first.web, first.leaf, first.HERE, first.expect
Failure, LabError = first.Failure, first.LabError

RUNS = 10
CASES = ("tcp", "503", "cut")
OPENED, IN_PROGRESS = 0, -errno.EINPROGRESS
# Waits for the tracer, closes that pipe, and becomes the client, with the same process identifier.
LAUNCHER = "import os, sys; gate = int(sys.argv[1]); os.read(gate, 1); os.close(gate); os.execv(sys.argv[2], sys.argv[2:])"
# Makes two connections as the client does, to try the tracer.
KNOWN = """
import select, socket, sys
for port in map(int, sys.argv[1:]):
    one = socket.socket()
    one.setblocking(False)
    one.connect_ex(("127.0.0.1", port))
    select.select([], [one], [])
    one.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
    one.close()
"""


def tcp_counts():
    """Connections started, connections taken by a listener and attempts that failed, over IPv4 and
    IPv6, and segments sent again: first requests for a connection, and then all others."""
    row = {}
    for name in ("snmp", "netstat"):
        lines = [line.split() for line in pathlib.Path(f"/proc/self/net/{name}").read_text().splitlines()]
        for names, values in zip(lines[::2], lines[1::2]):
            row.update((names[0] + key, int(value)) for key, value in zip(names[1:], values[1:]))
    again = row["TcpExt:TCPSynRetrans"]
    return row["Tcp:ActiveOpens"], row["Tcp:PassiveOpens"], row["Tcp:AttemptFails"], again, row["Tcp:RetransSegs"] - again


def since(before):
    return tuple(now - then for now, then in zip(tcp_counts(), before))


class Net:
    """The four ports of one run, held for as long as the object lives. A deaf hub has its port and
    does not listen on it."""

    def __init__(self, deaf="A"):
        self.sockets, self.deaf = {}, deaf
        for name in ("cache", "A", "B", "C"):
            one = socket.socket()
            one.bind((HERE, 0))
            if name not in deaf:
                one.listen(5)
            self.sockets[name] = one
        self.ports = {name: one.getsockname()[1] for name, one in self.sockets.items()}
        self.names = {port: name for name, port in self.ports.items()}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for one in self.sockets.values():
            one.close()

    def check_a(self):
        """The port of a deaf A is taken, and the kernel refuses a connection to it."""
        if "A" not in self.deaf:
            return
        address = HERE, self.ports["A"]
        with socket.socket() as other, socket.socket() as visitor:
            expect("somebody else at the port of A", bind_error(other, address), errno.EADDRINUSE)
            expect("a connection to A", visitor.connect_ex(address), errno.ECONNREFUSED)

    def waiting(self):
        """The names of the listeners with a connection that nobody has taken, even a closed one."""
        found = []
        for name, one in self.sockets.items():
            one.setblocking(False)
            try:
                one.accept()[0].close()
                found.append(name)
            except OSError as error:
                # A deaf hub has no queue, because it does not listen.
                if error.errno != (errno.EINVAL if name in self.deaf else errno.EAGAIN):
                    raise
        return found


def bind_error(one, address):
    try:
        one.bind(address)
    except OSError as error:
        return error.errno
    return 0


class Traced:
    """A process that does nothing before its tracer is ready."""

    def __init__(self, command):
        pipe = subprocess.PIPE
        gate, self.gate = os.pipe()
        self.process = subprocess.Popen([sys.executable, "-I", "-c", LAUNCHER, str(gate), *command], stdin=pipe, stdout=pipe, stderr=pipe, pass_fds=[gate])
        os.close(gate)
        self.tracer = subprocess.Popen([sys.executable, "-I", str(ROOT / "second-hub" / "trace.py"), str(self.process.pid)], stdout=pipe, stderr=pipe, text=True)
        ready = select.select([self.tracer.stdout], [], [], 10)[0]
        line = self.tracer.stdout.readline() if ready else ""
        if '"ready"' not in line:
            # In this order: a process that somebody traces cannot be waited for.
            self.tracer.kill()
            leaf.loopback.finish(self.process)
            raise LabError(f"no trace: {line!r} {self.tracer.communicate(timeout=5)[1]!r}")

    def go(self):
        os.write(self.gate, b"x")
        os.close(self.gate)

    def calls(self):
        """All calls, after the end of the process."""
        text, errors = self.tracer.communicate(timeout=5)
        expect("the tracer", (self.tracer.returncode, errors), (0, ""))
        return [json.loads(line) for line in text.splitlines()]


def history(calls, names):
    """The calls as words, with the names of the ports, and the ports that the client bound for UDP.
    A connection counts as refused or open only when the system says so, and never as in progress."""
    words, bound, waiting = [], [], {}
    for one in calls:
        fd, result = one["fd"], one["result"]
        if one["call"] == "connect":
            ip, port = one["to"]
            waiting[fd] = name = names.get(port, "?") if ip == HERE else "?"
            expect(f"result of connect to {name}", result in (OPENED, IN_PROGRESS), True)
            words.append(f"connect {name}")
            if result == OPENED:
                words.append(f"{waiting.pop(fd)} open")
        elif one["call"] == "error":
            how = {0: "open", errno.ECONNREFUSED: "refused"}.get(one["error"], f"error {one['error']}")
            words.append(f"{waiting.pop(fd, '?')} {how}")
        elif one["call"] == "bind":
            expect("address and result of bind", (one["to"][0], result), (HERE, 0))
            words.append("bind")
            if one["to"][1]:
                bound.append(one["to"][1])
        else:
            words.append(one["call"])
    expect("connections without an outcome", waiting, {})
    return words, bound


def attempt(name, how):
    """The calls of one attempt: two sockets, a connection, and then all three closed."""
    return ["bind", "bind", f"connect {name}", f"{name} {how}", "close", "close", "close"]


CACHE = ["connect cache", "cache open", "close"]
WANTED = {
    "tcp": [*CACHE, *attempt("A", "refused"), *attempt("B", "open")],
    "503": [*CACHE, *attempt("A", "open"), *attempt("B", "open")],
    "cut": [*CACHE, *attempt("A", "open")],
}
# Connections started, taken by a listener and failed.
TCP = {"tcp": [3, 2, 1], "503": [3, 3, 0], "cut": [2, 2, 0]}


def check_instruments():
    """Tries the counts and the trace on connections that are known, before the first run."""
    first.check_counts()
    with Net() as net:
        before = tcp_counts()
        with socket.create_connection((HERE, net.ports["C"])):
            net.sockets["C"].accept()[0].close()
        expect("counts of an open connection", since(before)[:3], (1, 1, 0))
        before = tcp_counts()
        with socket.socket() as one:
            expect("a connection to A", one.connect_ex((HERE, net.ports["A"])), errno.ECONNREFUSED)
        expect("counts of a refused connection", since(before)[:3], (1, 0, 1))
        before = tcp_counts()
        known = Traced([sys.executable, "-I", "-c", KNOWN, *(str(net.ports[name]) for name in "CAB")])
        known.go()
        expect("the process for the trace", (*known.process.communicate(timeout=10), known.process.returncode), (b"", b"", 0))
        words, _ = history(known.calls(), net.names)
        expect("trace of known connections", words, ["connect C", "C open", "close", "connect A", "A refused", "close", "connect B", "B open", "close"])
        expect("counts of known connections", since(before)[:3], (3, 2, 1))


class Run(first.Run):
    """One client. Of the experiment before this one it takes the exchange with the cache, which is
    called C there, and the checks of a session."""

    def __init__(self, client, net):
        self.all, self.peer, self.port, self.output, self.cache = net, None, None, b"", None
        self.net = types.SimpleNamespace(sockets={"C": net.sockets["cache"]}, ports={"C": net.ports["cache"]}, waiting=net.waiting)
        self.deadline = time.monotonic() + first.WATCHDOG
        self.traced = Traced([client, *(str(net.ports[name]) for name in ("cache", "B", "C", "A"))])
        self.leaf = self.traced.process
        self.before, self.tcp_before, self.marks = first.counts(), tcp_counts(), {}
        self.mark("start")
        self.traced.go()

    def at(self, name):
        """From now on this hub is the one that the client has to reach."""
        self.listener, self.hub_port = self.all.sockets[name], self.all.ports[name]

    def refused_by_a(self, case):
        """A reads the first block and refuses, with the address of C. Nobody else may hear from the
        client before the last byte. Returns the port at which the leaf said that it listens."""
        self.at("A")
        peer = self.connected()
        text = b"GNUTELLA/0.6 503 Busy\r\nX-Try-Hubs: %s:%d 2027-01-01T00:00Z\r\n\r\n" % (HERE.encode(), self.all.ports["C"])
        peer.send(text[:-2])
        time.sleep(first.QUIET)
        expect("connections that wait before the last bytes of A", self.all.waiting(), [])
        expect("the client runs", self.leaf.poll(), None)
        if case == "cut":
            peer.end()
        else:
            peer.send(text[-2:])
        # No third block and no /LNI.
        expect("bytes at A after the first block", peer.rest(), b"")
        peer.socket.close()
        self.mark("refused by A")
        return self.port, len(text) - 2

    def __exit__(self, *_):
        super().__exit__()
        self.traced.tracer.kill()
        self.traced.tracer.communicate()


def line(net, name, age):
    return b"h|%s:%d|%d\n" % (HERE.encode(), net.ports[name], age)


def told(number, permit, age, phase, code, why, outcome, pings=0):
    """What the report says of one attempt. It has no address and no port."""
    exchange = " exchange=answered" if pings else ""
    return (
        f" try={number} permit={permit} age={age} phase=Phase.{phase} code={code} why=Outcome.{why}{exchange}"
        f" tries=1 pings={pings} pongs=0 others=0 held=0 outcome=Outcome.{outcome}"
    )


def scenario(client, case):
    """Returns the times of the run, the most memory of the client in KiB, three counts for the
    report, and the ports. The first count is of connections that the system still remembers, and
    that belong to no process."""
    with Net("A" if case == "tcp" else "") as net:
        net.check_a()
        body = first.PONG_LINE + line(net, "C", 30) + line(net, "A", 10) + line(net, "B", 20)
        answer = web.whole(body)
        listens = []
        with Run(client, net) as run:
            run.asked()
            run.say(answer[:-1])
            run.quiet()
            time.sleep(first.QUIET)
            run.quiet()
            run.mark("last byte")
            run.cache.sendall(answer[-1:])
            run.cache_closed()
            unread = 0
            if case != "tcp":
                port, unread = run.refused_by_a(case)
                listens.append(port)
            if case != "cut":
                run.at("B")
                peer = run.active()
                listens.append(run.port)
                run.mark("active")
                expect("connections that wait during the session", net.waiting(), [])
                run.ping(leaf.PING)
                run.mark("pong")
                peer.end()
                expect("bytes after the pong", peer.rest(), b"")
            report = run.report()
            run.mark("report")
            kinds = [os.readlink(one.path) for one in os.scandir(f"/proc/{run.leaf.pid}/fd") if int(one.name) > 2]
            expect("descriptors after the report", kinds in ([], ["anon_inode:[eventpoll]"]), True)
            memory = int(re.search(r"VmHWM:\s+(\d+) kB", pathlib.Path(f"/proc/{run.leaf.pid}/status").read_text())[1])
            run.exits(1 if case == "cut" else 0)
            # A segment that the kernel sends again is no attempt, so it is only reported.
            *tcp, requests_again, others_again = since(run.tcp_before)
            expect("connections started, taken and failed", tcp, TCP[case])
            run.attempts(TCP[case][0])
            expect("connections that wait after the end", net.waiting(), [])
            calls = run.traced.calls()
        words, bound = history(calls, net.names)
        expect("calls of the client", words, WANTED[case])
        expect("ports of the leaf", bound[-len(listens):], listens)
        expect("another port for each attempt", len({*bound, *net.ports.values()}), 4 + len(bound))
        to_a = next(one["at"] for one in calls if one["call"] == "connect" and one["to"][1] == net.ports["A"])
        expect("A is asked after the last byte of the cache", to_a > run.marks["last byte"], True)
        # The permits are B, C and A, in this order.
        to_b = told(2, 1, 20, "Session", 200, "Active", first.CLOSED.removeprefix("Outcome."), pings=1) + " plan=End.Active"
        over = "Over {{ end: End {{ reason: Reason.{}, unread: {}, unsent: 0 }} }}"
        want = "cache=answer network=gnutella2 hosts=3 candidates=3" + {
            "tcp": told(1, 3, 10, "Connect", "none", "TcpRefused", "NotConnected { reason: Connection refused }") + to_b,
            "503": told(1, 3, 10, "Handshake", 503, "Said503", over.format("Refused { code: 503 }", 0)) + to_b,
            "cut": told(1, 3, 10, "Handshake", "none", "ProtocolError", over.format("CutShort", unread)) + " plan=End.ProtocolError",
        }[case]
        expect("report", report, want + "\n")
        ports = {*bound, *net.ports.values()}
        rows = [row for row in leaf.table("tcp") + leaf.table("udp") if ports & {row["local"][1], row["remote"][1]} and row["state"] != leaf.LISTEN]
        expect("sockets that are left and not in TIME_WAIT", [row for row in rows if row["state"] != leaf.TIME_WAIT or row["inode"] != "0"], [])
        net.check_a()
        return run.marks, memory, (len(rows), requests_again, others_again), frozenset(net.ports.values())


SEEN = {
    "tcp": "cache open, A refused, B open and active, ping and pong, closed by B, C never asked",
    "503": "cache open, A open and 503, B open and active, ping and pong, closed by B, C never asked",
    "cut": "cache open, A open and a 503 without its end, B and C never asked",
}


def main():
    if not 2 <= len(sys.argv) <= 4 or sys.argv[3:] and sys.argv[3] not in CASES:
        sys.exit(__doc__.split("\n\n")[1])
    client, runs = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else RUNS
    first.prepare()
    check_instruments()
    print("ok    the counts and the trace show connections that are known, one of them refused")
    cases = [(case, runs) for case in sys.argv[3:]] or [("tcp", runs), ("503", runs), ("cut", 1)]
    good = {case: [] for case, _ in cases}
    for case, number in ((case, number) for case, times in cases for number in range(1, times + 1)):
        try:
            marks, memory, (remembered, requests, others), ports = scenario(client, case)
        except (Failure, LabError, OSError, subprocess.TimeoutExpired) as error:
            print(f"FAIL  {case}, run {number}: {type(error).__name__}: {error}", flush=True)
            continue
        good[case].append((marks["report"] - marks["last byte"], memory, ports))
        print(f"ok    {case}, run {number}: {SEEN[case]}; {remembered} in TIME_WAIT; sent again by the kernel: {requests} requests, {others} other segments", flush=True)
    for case, all_of in good.items():
        if all_of:
            times = [one[0] * 1000 for one in all_of]
            print(f"time  {case}, last byte of the cache to report, with the trace: median {statistics.median(times):.1f} ms, longest {max(times):.1f} ms; most memory {max(one[1] for one in all_of)} KiB")
    passed, wanted = sum(map(len, good.values())), sum(times for _, times in cases)
    sets = len({one[2] for all_of in good.values() for one in all_of})
    print(f"{passed} of {wanted} scenarios passed: {', '.join(f'{len(all_of)} {case}' for case, all_of in good.items())}, with {sets} sets of ports")
    return passed != wanted


if __name__ == "__main__":
    sys.exit(main())
