"""The experiment with a stop between two hubs: pairs of runs, with a stop and without one.

usage: unshare --user --map-root-user --net python3 -I second-hub/stop.py CLIENT [PAIRS]

Question: when the client is done with A, and a stop is there before it looks for one, does it make
no connection to B at all? The network, the client and its arguments are those of the case 503 of
network.py: A refuses the leaf with a whole 503 that names C, and B comes next in the plan. B and C
listen from before the client starts until after it has ended, and B takes a leaf that comes.

The tracer holds the client when its `close` of the connection to A has returned. That is after the
last byte of the 503, and before the client looks at its stop signal. Both runs of a pair are held.
In one of them a byte goes to the standard input of the client in that time, which is how anybody
stops it, and in the other nothing. Then the client goes on. No time is waited to hit that moment, and
the client is the same file as for network.py.

A run answers the question only if the moment was the right one: that is checked while the client is
held. A run in which it was not is `invalid`, and neither passed nor failed. A client that is wrong
before that moment can cause this too. So can a tracer that fails. No run is made again, and the
program passes only if all runs do. Before the
pairs, a run with a stop that comes too early has to be found invalid.
"""

import array
import fcntl
import importlib.util
import os
import pathlib
import select
import statistics
import subprocess
import sys
import termios
import time

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("second_hub_network", pathlib.Path(__file__).resolve().parent / "network.py")
network = importlib.util.module_from_spec(spec)
spec.loader.exec_module(network)
first, leaf, web, HERE, expect = network.first, network.leaf, network.web, network.HERE, network.expect
Failure, LabError = network.Failure, network.LabError

PAIRS = 10
ARMS = ("control", "stop")


class Invalid(Exception):
    """The run does not answer the question, whoever is at fault."""


def must(what, got, want):
    if got != want:
        raise Invalid(f"{what}: got {got!r}, want {want!r}")


def in_pipe(file):
    """How many bytes wait in a pipe."""
    count = array.array("i", [0])
    fcntl.ioctl(file, termios.FIONREAD, count)
    return count[0]


def input_of(pid):
    """What a wait on the standard input of this process would find now. Nothing is read."""
    other = os.open(f"/proc/{pid}/fd/0", os.O_RDONLY | os.O_NONBLOCK)
    try:
        poll = select.poll()
        poll.register(other, select.POLLIN)
        return [events for _, events in poll.poll(0)]
    finally:
        os.close(other)


def state(pid):
    return pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0]


class Run(network.Run):
    """A client that the tracer holds when it has left A."""

    def held(self):
        """Waits until the tracer holds the client."""
        channel = self.traced.channel
        channel.settimeout(self.left())
        try:
            must("the tracer", channel.recv(16), b"held\n")
        except TimeoutError:
            raise Invalid("the client never closed its connection to A") from None

    def check_held(self, waiting):
        """The client stands still, without its connection to A and before any other, and this many
        bytes wait in its input, which has not ended."""
        pid = self.leaf.pid
        must("state of the client", state(pid), "t")
        rows, sockets = leaf.held(pid)
        must("sockets of the client", (sorted(row["kind"] for row in rows), sockets), (["tcp", "udp"], 2))
        must("the TCP socket listens", [row["state"] for row in rows if row["kind"] == "tcp"], [leaf.LISTEN])
        must("connections started, taken and failed", list(network.since(self.tcp_before)[:3]), [2, 2, 0])
        must("connections that wait", self.all.waiting(), [])
        must("bytes in the input of the client", in_pipe(self.leaf.stdin), waiting)
        must("what a wait on that input finds", input_of(pid), [select.POLLIN] if waiting else [])

    def go_on(self):
        self.traced.channel.sendall(b"x")

    def __exit__(self, *_):
        # The tracer ends at the end of the channel, and the client with it.
        self.traced.channel.close()
        super().__exit__()


def words_of(calls, names):
    """What the client did, in its order and in words: each connection, each socket that it closed,
    each look for the stop signal, and the hold. What A sent is one word, whatever its parts were.
    A look is a wait that waits for nothing but standard input, and that does not wait."""
    words, who = [], {}
    for one in calls:
        kind, fd, result = one["call"], one["fd"], one["result"]
        if kind in ("connect", "error"):
            if kind == "connect":
                ip, port = one["to"]
                who[fd] = names.get(port, "?") if ip == HERE else "?"
                words.append(f"connect {who[fd]}")
            if kind == "error" or result == 0:
                words.append(f"{who.get(fd, '?')} {'open' if result == 0 and not one.get('error') else 'failed'}")
        elif kind == "bind":
            who[fd] = "local"
            words.append("bind")
        elif kind == "send":
            words.append(f"send {who.get(fd, '?')}")
        elif kind == "read" and result > 0 and words[-1] != f"read {who.get(fd, '?')}":
            words.append(f"read {who.get(fd, '?')}")
        elif kind == "close":
            words.append(f"close {who.pop(fd, '?')}")
        elif kind == "wait" and one["looks"] and one["watched"] == [0]:
            found = {0: "nothing", select.EPOLLIN: "a byte"}.get(sum(events for _, events in one["ready"]), "an end or an error")
            words.append(f"look: {found}")
        elif kind == "wait" and any(of == 0 for of, _ in one["ready"]) and not any(word == "report" for word in words):
            words.append("a stop during a wait")
        elif kind == "input":
            words.append(f"input: {result}")
        elif kind in ("held", "resumed", "exit"):
            words.append(kind)
        elif kind == "output":
            words.append("report")
        elif kind not in ("read", "wait"):
            words.append(kind)
    return words


TO_A = ["connect cache", "cache open", "send cache", "read cache", "close cache", "bind", "bind", "connect A", "A open", "send A", "read A", "close A"]
LOCAL = ["close local", "close local"]
TO_B = ["bind", "bind", "connect B", "B open", "send B", "read B", "send B", "send B", "read B", "send B", "close B", *LOCAL]
AFTER = {
    "control": [*LOCAL, "look: nothing", *TO_B, "report", "input: 0", "exit"],
    "stop": [*LOCAL, "look: a byte", "report", "input: 1", "input: 0", "exit"],
}


def check_order(words, arm):
    """An unexpected call before the hold makes the run invalid. After it, the client is wrong. A look
    before the hold that finds nothing is neither: what the client does with it is seen later."""
    at = words.index("held") if "held" in words else len(words)
    must("calls before the hold", [word for word in words[:at] if word != "look: nothing"], TO_A)
    must("the hold", words[at:at + 2], ["held", "resumed"])
    expect("calls after the hold", words[at + 2:], AFTER[arm])


def wanted_report(arm):
    """The code of A is there in both. Without a second attempt the report has none."""
    over = "Over {{ end: End {{ reason: Reason.{}, unread: 0, unsent: 0 }} }}"
    text = "cache=answer network=gnutella2 hosts=3 candidates=3" + network.told(1, 3, 10, "Handshake", 503, "Said503", over.format("Refused { code: 503 }"))
    if arm == "control":
        return text + network.told(2, 1, 20, "Session", 200, "Active", over.format("Closed"), pings=1) + " plan=End.Active\n"
    return text + " plan=End.Stopped\n"


def watch(run, arm):
    """The part before the client goes on again. Returns the port at which the leaf listened for A."""
    run.asked()
    run.say(network.whole_answer(run.all))
    run.cache_closed()
    if arm == "early":
        run.at("A")
        run.connected()
        os.write(run.leaf.stdin.fileno(), b"\n")
        port = run.port
    else:
        port, _ = run.declined_by_a("503")
    run.held()
    run.check_held(0)
    if arm == "stop":
        must("bytes that the input of the client took", os.write(run.leaf.stdin.fileno(), b"\n"), 1)
    run.check_held(1 if arm == "stop" else 0)
    return port


def tracer_failed(run):
    """Whether the tracer ended by itself. It can take a moment longer to end than the client."""
    try:
        return run.traced.tracer.wait(timeout=1) != 0
    except subprocess.TimeoutExpired:
        return False


def scenario(client, arm):
    """One run. Returns three times in milliseconds: the hold, and from its end to the report and to
    the exit, which waits for the checks of this program. Then how many connections the system still
    remembers, how many segments the kernel sent again, and the ports."""
    with network.Net("") as net:
        try:
            run = Run(client, net, net.ports["A"])
        except LabError as error:
            raise Invalid(str(error)) from error
        with run:
            try:
                listens = [watch(run, arm)]
                run.go_on()
            except (Failure, LabError, OSError) as error:
                raise Invalid(f"before the client went on: {type(error).__name__}: {error}") from error
            try:
                if arm == "control":
                    listens.append(run.session_with("B"))
                report = run.report()
                run.exits(0 if arm == "control" else 1)
                *tcp, requests_again, others_again = network.since(run.tcp_before)
                others = [after - before for after, before in zip(first.counts(), run.before)]
                waiting = net.waiting()
                calls = run.traced.calls()
            except (Failure, LabError, OSError, subprocess.TimeoutExpired) as error:
                # The client ends with its tracer, so this is not its fault.
                if tracer_failed(run):
                    raise Invalid(f"the tracer failed: {error}") from error
                raise
        held = next((i for i, one in enumerate(calls) if one["call"] == "held"), len(calls))
        to_a = next((i for i, one in enumerate(calls) if one["call"] == "connect" and one["to"][1] == net.ports["A"]), held)
        must("bytes that the client read from A", sum(max(one["result"], 0) for one in calls[to_a:held] if one["call"] == "read"), len(network.busy(net)))
        must("threads and children of the client", calls[held]["tasks"], 1)
        check_order(words_of(calls, net.names), arm)
        expect("report", report, wanted_report(arm))
        expect("connections started, taken and failed", tcp, [3, 3, 0] if arm == "control" else [2, 2, 0])
        expect("attempts without a route, and datagrams", others[1:], [0, 0])
        expect("connections that wait after the end", waiting, [])
        bound = [one["to"][1] for one in calls if one["call"] == "bind" and one["to"][1]]
        remembered = network.check_left(net, bound, listens)
        at = {one["call"]: one["raw"] * 1000 for one in calls if "raw" in one}
        times = at["resumed"] - at["held"], at["output"] - at["resumed"], at["exit"] - at["resumed"]
        return times, remembered, requests_again + others_again, frozenset(net.ports.values())


def check_hold():
    """The tracer holds a process at the connection with this port, and not at the first one that had
    the same descriptor. Nothing else holds it. An input that ends looks different from one with data."""
    with network.Net() as net:
        known = network.Traced([sys.executable, "-I", "-c", network.KNOWN, *(str(net.ports[name]) for name in "CAB")], net.ports["B"])
        known.go()
        known.channel.settimeout(10)
        expect("the tracer", known.channel.recv(16), b"held\n")
        expect("state of the process", state(known.process.pid), "t")
        for what, want in (b"", []), (b"x", [select.POLLIN]):
            os.write(known.process.stdin.fileno(), what)
            expect("a wait on its input", (in_pipe(known.process.stdin), input_of(known.process.pid)), (len(what), want))
        known.process.stdin.close()
        known.process.stdin = None
        expect("a wait on an input that ended", input_of(known.process.pid), [select.POLLIN | select.POLLHUP])
        known.channel.sendall(b"x")
        expect("the process for the hold", (*known.process.communicate(timeout=10), known.process.returncode), (b"", b"", 0))
        calls = known.calls()
        known.channel.close()
        expect("calls around the hold", words_of(calls, net.names)[-8:], ["connect B", "B open", "send B", "send B", "close B", "held", "resumed", "exit"])
        expect("descriptors of the three connections", len({one["fd"] for one in calls if one["call"] == "connect"}), 1)


def check_judge(client):
    """A stop that comes before the 503 is no evidence, in a real run and in a list of calls. A
    connection to B after a stop is a failure, also if it is closed at once."""
    try:
        scenario(client, "early")
    except Invalid as error:
        expect("why an early stop is invalid", str(error), "bytes in the input of the client: got 1, want 0")
    else:
        raise Failure("a stop before the 503 was taken for one after it")
    good = [*TO_A, "held", "resumed", *AFTER["stop"]]
    check_order(good, "stop")
    early = [*TO_A[:-2], "a stop during a wait", "close A", *good[len(TO_A):]]
    for events, word in (select.EPOLLIN, "a byte"), (select.EPOLLHUP, "an end or an error"), (select.EPOLLIN | select.EPOLLHUP, "an end or an error"):
        look = {"call": "wait", "fd": 3, "result": 1, "looks": True, "watched": [0], "ready": [[0, events]]}
        expect("a look", words_of([look], {}), [f"look: {word}"])
    ended = ["look: an end or an error" if word == "look: a byte" else word for word in good]
    brief = [*good[:-5], "look: a byte", "bind", "bind", "connect B", "B open", "close B", *LOCAL, *good[-4:]]
    for words, want in (early, Invalid), (good[:-4], Failure), (brief, Failure), (ended, Failure):
        try:
            check_order(words, "stop")
        except (Invalid, Failure) as error:
            expect("kind of this error", type(error), want)
        else:
            raise Failure(f"this order was taken: {words}")


SEEN = {
    "control": "cache, A with a 503, held, nothing to see, B with ping and pong, closed by B, C never asked",
    "stop": "cache, A with a 503, held, stop seen, plan over, B and C never asked",
}


def main():
    if not 2 <= len(sys.argv) <= 3:
        sys.exit(__doc__.split("\n\n")[1])
    client, pairs = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if sys.argv[2:] else PAIRS
    first.prepare()
    network.check_instruments()
    check_hold()
    check_judge(client)
    print("ok    the counts, the trace and the hold work on connections that are known, and an early stop is found invalid", flush=True)
    good, bad = {arm: [] for arm in ARMS}, {"failed": 0, "invalid": 0}
    for number in range(1, pairs + 1):
        for arm in ARMS if number % 2 else ARMS[::-1]:
            try:
                times, remembered, again, ports = scenario(client, arm)
            except (Invalid, Failure, LabError, OSError, subprocess.TimeoutExpired) as error:
                how = "invalid" if isinstance(error, Invalid) else "failed"
                bad[how] += 1
                print(f"{'INVALID' if how == 'invalid' else 'FAIL'}  pair {number}, {arm}: {type(error).__name__}: {error}", flush=True)
                continue
            good[arm].append((times, ports))
            print(f"ok    pair {number}, {arm}: {SEEN[arm]}; {remembered} in TIME_WAIT; {again} segments sent again by the kernel", flush=True)
    for arm, runs in good.items():
        if runs:
            what = [f"{name} {statistics.median(one[0][i] for one in runs):.1f} ms, at most {max(one[0][i] for one in runs):.1f}" for i, name in enumerate(("hold", "end of the hold to the report", "to the exit"))]
            print(f"time  {arm}, with the trace, median: {'; '.join(what)}")
    sets = len({ports for runs in good.values() for _, ports in runs})
    passed = sum(map(len, good.values()))
    print(f"{passed} of {2 * pairs} runs passed: {len(good['control'])} control, {len(good['stop'])} stop; {bad['failed']} failed, {bad['invalid']} invalid; {sets} sets of ports")
    return passed != 2 * pairs


if __name__ == "__main__":
    sys.exit(main())
