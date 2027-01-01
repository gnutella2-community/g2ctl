"""The test server of the experiment with a web cache over HTTP.

usage: python3 -I gwc-http/cache.py CLIENT G2CTL [REPEATS]

For each run it listens on a new port of 127.0.0.1, starts the client with that port, checks the
whole request and answers it as the scenario says. It is written apart from the client and uses
only the standard library, and /proc, so it runs on Linux. G2CTL is the command line: for a whole
body, `g2ctl gwc inspect` has to print the same for the same bytes.

A piece counts as read when the kernel has no byte of it left, in the queue of either end. Only
such a cut is sure to reach the client as one. What is written without waiting for that can
arrive in other pieces.

A run can end in two other ways than a pass: `Failure`, the client did not do what it should, and
`Watchdog`, something did not happen in time, for which the client is killed.
"""

import concurrent.futures
import http.client
import io
import os
import pathlib
import random
import socket
import statistics
import struct
import subprocess
import sys
import time
import urllib.parse

HERE = "127.0.0.1"
WATCHDOG = 12.0
DEADLINE = 5.0
REPEATS = 20
LINE = b"GET /?get=1&hostfile=1&net=gnutella2&ping=1&client=GCTL HTTP/1.1"
QUERY = {"get": "1", "hostfile": "1", "net": "gnutella2", "ping": "1", "client": "GCTL"}

A = b"i|pong|lab|gnutella2\nh|192.0.2.10:6346|90\n"
B = b"h|192.0.2.10:6346|12\n"
assert len(A) == 42 and len(A + B) == 63
ONE = b"network=gnutella2 hosts=1 duplicates=0 candidates=1 caches=0 other=0\ncandidate=192.0.2.10:6346 lowest_age=90\n"
BOTH = b"network=gnutella2 hosts=2 duplicates=1 candidates=1 caches=0 other=0\ncandidate=192.0.2.10:6346 lowest_age=12\n"

# Written by the serializer of gwc-edge 0.8.3, commit 2538b8a, for invented hosts.
EDGE_HOSTS = (
    b"i|pong|gwc-edge 0.8.3|gnutella2\nh|192.0.2.10:6346|42\nh|192.0.2.11:6347|75||120|TEST|7300|300\n"
    b"h|192.0.2.12:65535|31536000\nu|http://cache.example.net/|0\n"
)
EDGE_NONE = b"i|pong|gwc-edge 0.8.3|gnutella2\nu|http://cache.example.net/|0\n"
NONE = b"network=gnutella2 hosts=0 duplicates=0 candidates=0 caches=1 other=0\n"


CHUNKED = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n"


class Failure(Exception):
    pass


class Watchdog(Failure):
    pass


def expect(what, got, want):
    if got != want:
        raise Failure(f"{what}: {got!r}, expected {want!r}")


def head(length, status=b"200 OK", more=b""):
    return b"HTTP/1.1 %s\r\nContent-Type: text/plain\r\n%sContent-Length: %d\r\n\r\n" % (status, more, length)


def whole(body):
    return head(len(body)) + body


def chunks(*parts):
    """An answer with these chunks, up to the line of the last chunk. The empty line is missing."""
    return CHUNKED + b"".join(b"%x\r\n%s\r\n" % (len(part), part) for part in parts) + b"0\r\n"


def divided(body, size):
    return [body[at:at + size] for at in range(0, len(body), size)]


def check_request(data, host):
    """Refuses everything but the one request that the client may send."""
    expect("end of the request", data[-4:], b"\r\n\r\n")
    expect("line ends", (data.count(b"\r"), data.count(b"\n")), (data.count(b"\r\n"),) * 2)
    lines = data[:-4].split(b"\r\n")
    expect("request line", lines[0], LINE)
    method, target, version = lines[0].decode("ascii").split(" ")
    url = urllib.parse.urlsplit(target)
    pairs = urllib.parse.parse_qsl(url.query, keep_blank_values=True, strict_parsing=True)
    expect("path", (method, url.scheme, url.netloc, url.path, url.fragment), ("GET", "", "", "/", ""))
    expect("parameters", sorted(pairs), sorted(QUERY.items()))
    fields = [tuple(line.split(b": ", 1)) for line in lines[1:]]
    want = {
        b"Host": host,
        b"User-Agent": b"g2ctl (alpha, unreleased)",
        b"Accept-Encoding": b"identity",
        b"Connection": b"close",
    }
    expect("header fields", sorted(fields), sorted(want.items()))


def self_test():
    """The checks above have to refuse requests that differ in one thing."""
    good = LINE + b"\r\nHost: 127.0.0.1:1\r\nUser-Agent: g2ctl (alpha, unreleased)\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n"
    check_request(good, b"127.0.0.1:1")
    bad = [
        good.replace(b"&client=GCTL", b""), good.replace(b"client=GCTL", b"client=GCTL&client=GCTL"), good.replace(b"get=1&", b"get=1&get=1&"),
        good.replace(b"127.0.0.1:1", b"127.0.0.1"), good.replace(b"\r\nHost", b"\nHost"), good.replace(b"close\r\n", b"close\r\nCookie: a=b\r\n"),
        good.replace(b"/?", b"http://127.0.0.1:1/?"), good + good, good[:-2], good + b"x",
    ]
    for data in bad:
        try:
            check_request(data, b"127.0.0.1:1")
        except Failure:
            continue
        raise SystemExit(f"self-test: this request was taken: {data!r}")
    # The chunks of this server have to be right for a reader that neither side here wrote.
    for size in (1, 15, 16, 17, 42, 63, 255, 4096):
        for body in (A + B, EDGE_HOSTS * 9):
            text = io.BytesIO(chunks(*divided(body, size)) + b"\r\n")
            answer = http.client.HTTPResponse(type("Wire", (), {"makefile": lambda _, mode, text=text: text})())
            answer.begin()
            if not answer.chunked or answer.read() != body:
                raise SystemExit(f"self-test: chunks of {size} bytes are wrong")


def tcp_rows(port):
    """The IPv4 TCP sockets here with this port at either end: {(local, remote): (sent, received, inode)}.

    The table also has the closed connections of the last minute, and there can be a thousand.
    Only the lines with the port are read, or one byte at a time takes longer than the deadline."""
    rows, end = {}, ":%04X " % port
    for line in pathlib.Path("/proc/self/net/tcp").read_text().splitlines()[1:]:
        if end not in line:
            continue
        part = line.split()
        local, remote = (
            (socket.inet_ntoa(struct.pack("=I", int(address, 16))), int(port, 16))
            for address, port in (end.split(":") for end in part[1:3])
        )
        sent, received = (int(size, 16) for size in part[4].split(":"))
        rows[local, remote] = (sent, received, part[9])
    return rows


class Run:
    """One listener, one client process and the connection between them."""

    def __init__(self, client, listens=True):
        self.deadline = time.monotonic() + WATCHDOG
        self.listener = socket.socket()
        self.listener.bind((HERE, 0))
        self.port = self.listener.getsockname()[1]
        if listens:
            self.listener.listen(5)
        # Nobody may come here: it is the target of the redirects, and the proxy of the environment.
        self.trap = socket.create_server((HERE, 0))
        self.trap_url = f"http://{HERE}:{self.trap.getsockname()[1]}/"
        names = ("http_proxy", "HTTP_PROXY", "https_proxy", "all_proxy", "ALL_PROXY")
        self.started = time.monotonic()
        self.process = subprocess.Popen(
            [client, str(self.port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=dict.fromkeys(names, self.trap_url),
        )
        self.conn = None

    def left(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Watchdog("watchdog")
        return left

    def accept(self):
        self.listener.settimeout(self.left())
        self.conn, self.peer = self.listener.accept()
        self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        data = b""
        while not data.endswith(b"\r\n\r\n"):
            self.conn.settimeout(self.left())
            piece = self.conn.recv(4096)
            if not piece:
                raise Failure(f"the client closed after {data!r}")
            data += piece
        check_request(data, b"%s:%d" % (HERE.encode(), self.port))

    def send(self, data):
        self.conn.settimeout(self.left())
        self.conn.sendall(data)
        self.last = time.monotonic()

    def until_read(self):
        """Waits until the client has read every byte that was sent, or has closed."""
        here, seen = (HERE, self.port), 0
        # The two rows are not read at one moment, so they have to say it twice in a row.
        while seen < 2:
            rows = tcp_rows(self.port)
            ours, theirs = rows.get((here, self.peer)), rows.get((self.peer, here))
            done = theirs is None or theirs[2] == "0" or (ours and ours[0] == 0 and theirs[1] == 0)
            seen = seen + 1 if done else 0
            self.left()
            time.sleep(0.0002)

    def check_quiet(self):
        """The client waits: it has read all, holds one socket and has printed nothing."""
        self.until_read()
        expect("running", self.process.poll(), None)
        for stream in (self.process.stdout, self.process.stderr):
            os.set_blocking(stream.fileno(), False)
            expect("output so far", stream.read(), None)
            os.set_blocking(stream.fileno(), True)
        targets = [os.readlink(entry.path) for entry in os.scandir(f"/proc/{self.process.pid}/fd")]
        expect("sockets of the client", len([one for one in targets if one.startswith("socket:")]), 1)

    def closed_by_client(self):
        """Waits for the client to close, and returns how long after the last write it did."""
        try:
            self.conn.settimeout(self.left())
            expect("after the request", self.conn.recv(4096), b"")
        except ConnectionResetError:
            pass  # It closed with bytes in its queue that it never read.
        return time.monotonic() - self.last

    def finish(self, code, out, err):
        # communicate() would close stdin first, and that stops the client.
        self.process.wait(self.left())
        got = self.process.returncode, self.process.stdout.read(), self.process.stderr.read()
        expect("exit code, stdout, stderr", got, (code, out, err))
        for listener, what in ((self.listener, "second connection"), (self.trap, "visit to the other listener")):
            listener.setblocking(False)
            try:
                listener.accept()
            except (BlockingIOError, OSError):
                continue
            raise Failure(f"there was a {what}")

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        for one in (self.conn, self.listener, self.trap, self.process.stdin, self.process.stdout, self.process.stderr):
            if one:
                one.close()


class Lab:
    def __init__(self, client, g2ctl, repeats):
        self.client, self.g2ctl, self.repeats = client, g2ctl, repeats
        self.closes, self.timeouts = [], []

    def inspect(self, body):
        done = subprocess.run([self.g2ctl, "gwc", "inspect"], input=body, capture_output=True, timeout=WATCHDOG, check=False)
        return done.returncode, done.stdout, done.stderr

    def play(self, act, want):
        """Runs one client. `act` has the connection, and `want` is the exit code and the two texts."""
        run = Run(self.client)
        try:
            run.accept()
            act(run)
            run.finish(*want)
        except (subprocess.TimeoutExpired, socket.timeout) as error:
            raise Watchdog("watchdog") from error
        finally:
            run.close()

    def answer(self, *pieces, body, want=None, wait=True):
        """Sends these pieces, and leaves the connection open until the client closes it."""
        same = self.inspect(body)
        if want is not None:
            expect("gwc inspect", same, want)

        def act(run):
            for piece in pieces:
                run.send(piece)
                if wait:
                    run.until_read()
            self.closes.append(run.closed_by_client())

        self.play(act, same)

    def fails(self, text, *pieces, then=None):
        def act(run):
            for piece in pieces:
                run.send(piece(run) if callable(piece) else piece)
            if then:
                then(run)
            else:
                run.closed_by_client()

        self.play(act, (1, b"", b"g2ctl-gwc-http: %s\n" % text))

    # The scenarios.

    def pause(self, before, after):
        def act(run):
            run.send(before)
            run.check_quiet()
            time.sleep(1)
            run.check_quiet()
            run.send(after)
            self.closes.append(run.closed_by_client())

        expect("gwc inspect", self.inspect(A + B), (0, BOTH, b""))
        self.play(act, (0, BOTH, b""))

    def timeout(self, start, drip=b""):
        def act(run):
            run.send(start)
            rest = iter(drip)
            while drip and run.process.poll() is None:
                try:
                    run.send(bytes([next(rest)]))
                except (BrokenPipeError, ConnectionResetError):
                    break
                time.sleep(0.1)
            run.process.wait(run.left())
            self.timeouts.append(time.monotonic() - run.started)
            run.closed_by_client()

        self.play(act, (1, b"", b"g2ctl-gwc-http: no whole answer within 5000 ms\n"))

    def late_bytes(self):
        """More bytes come when the client has the whole body, and may find it gone."""
        def act(run):
            run.send(whole(A))
            run.until_read()
            try:
                run.send(B)
            except (BrokenPipeError, ConnectionResetError):
                pass
            run.closed_by_client()

        self.play(act, (0, ONE, b""))

    def no_stdin(self):
        """Linux cannot wait for /dev/null, and the client has to say so in one line."""
        done = subprocess.run([self.client, "1"], stdin=subprocess.DEVNULL, capture_output=True, timeout=WATCHDOG, check=False)
        text = b"g2ctl-gwc-http: cannot wait for the connection and standard input\n"
        expect("exit code, stdout, stderr", (done.returncode, done.stdout, done.stderr), (1, b"", text))

    def refused(self):
        run = Run(self.client, listens=False)
        try:
            run.finish(1, b"", b"g2ctl-gwc-http: cannot connect\n")
        finally:
            run.close()

    def cuts(self, text, first, step):
        for cut in range(first, len(text), step):
            self.answer(text[:cut], text[cut:], body=A + B)

    def mixed(self, by_chunks):
        for seed in range(self.repeats):
            draw, text, pieces = random.Random(seed), whole(EDGE_HOSTS), []
            if by_chunks:
                ends = sorted({draw.randrange(1, len(EDGE_HOSTS)) for _ in range(12)} | {len(EDGE_HOSTS)})
                text = chunks(*(EDGE_HOSTS[start:end] for start, end in zip([0, *ends], ends))) + b"\r\n"
            while text:
                size = draw.randint(1, 60)
                pieces.append(text[:size])
                text = text[size:]
            self.answer(*pieces, body=EDGE_HOSTS, wait=False)


def reset(run):
    run.until_read()
    run.conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    run.conn.close()


def end(run):
    run.conn.shutdown(socket.SHUT_WR)
    run.closed_by_client()


def stop(run):
    run.check_quiet()
    run.process.stdin.close()
    run.closed_by_client()


def redirect(run):
    return head(len(A), b"302 Found", b"Location: %s\r\n" % run.trap_url.encode()) + A


def scenarios(lab):
    long_body = b"i|pong|lab|gnutella2\n" + (b"x|" + b"a" * 1021 + b"\n") * 63
    long_body += b"x|" + b"a" * (65536 - len(long_body) - 3) + b"\n"
    assert len(long_body) == 65536
    short = b"incomplete HTTP answer: bytes missing from its body: %d"
    outside = b"outside this experiment: "
    two_ends = b"invalid HTTP answer: it has both a Content-Length and a Transfer-Encoding"
    ok, size = b"HTTP/1.1 200 OK\r\n", b"Content-Length: 42\r\n"
    no_line_end = 2, b"", b"g2ctl: invalid GWC answer: line 2 has no line end, so it may be cut short\n"
    no_end = b"incomplete HTTP answer: the connection ended before the end of its chunks"
    stopped = b"stopped before the end of the answer"
    both = chunks(A, B)
    drip = b"Content-Length: 63\r\n\r\n" + A + B
    cuts = 8
    return [
        ("42 declared, 42 sent, connection open", lambda: lab.answer(head(42) + A, body=A, want=(0, ONE, b""))),
        ("63 declared, a pause, then the rest", lambda: lab.pause(head(63) + A, B)),
        ("63 declared, 42 sent, end", lambda: lab.fails(short % 21, head(63) + A, then=end)),
        ("63 declared, 42 sent, silence", lambda: lab.timeout(head(63) + A)),
        ("41 declared, 41 sent", lambda: lab.answer(head(41) + A[:41], body=A[:41], want=no_line_end)),
        ("42 declared, 41 sent, end", lambda: lab.fails(short % 1, head(42) + A[:41], then=end)),
        *((f"cut in two at every place, {i + 1} of {cuts}", lambda i=i: lab.cuts(whole(A + B), i + 1, cuts)) for i in range(cuts)),
        ("one byte at a time", lambda: lab.answer(*(bytes([byte]) for byte in whole(A + B)), body=A + B, want=(0, BOTH, b""))),
        (f"{lab.repeats} answers in many writes that TCP may join", lambda: lab.mixed(False)),
        ("a byte every 0.1 seconds", lambda: lab.timeout(ok, drip)),
        ("a body of gwc-edge with hosts", lambda: lab.answer(whole(EDGE_HOSTS), body=EDGE_HOSTS)),
        ("a body of gwc-edge without hosts", lambda: lab.answer(whole(EDGE_NONE), body=EDGE_NONE, want=(0, NONE, b""))),
        ("65,536 bytes", lambda: lab.answer(whole(long_body), body=long_body, wait=False)),
        ("no body", lambda: lab.answer(head(0), body=b"")),
        ("a bad last line", lambda: lab.answer(whole(A + b"h|192.0.2.10:65536|1\n"), body=A + b"h|192.0.2.10:65536|1\n")),
        ("an error of the cache with status 200", lambda: lab.answer(whole(b"i|error|client required\n"), body=b"i|error|client required\n")),
        ("more bytes with the body", lambda: lab.answer(whole(A) + B + whole(B), body=A, want=(0, ONE, b""))),
        ("more bytes after the body", lab.late_bytes),
        ("status 302 to another listener", lambda: lab.fails(b"the cache answered with HTTP status 302, not 200", redirect)),
        ("status 429", lambda: lab.fails(b"the cache answered with HTTP status 429, not 200", head(42, b"429 Too Many Requests", b"Retry-After: 1\r\n") + A)),
        ("status 503", lambda: lab.fails(b"the cache answered with HTTP status 503, not 200", head(42, b"503 Service Unavailable") + A)),
        ("chunks, connection open", lambda: lab.answer(both + b"\r\n", body=A + B, want=(0, BOTH, b""))),
        ("chunks, a pause before the empty line", lambda: lab.pause(both, b"\r\n")),
        ("chunks, a pause in the empty line", lambda: lab.pause(both + b"\r", b"\n")),
        ("chunks, end before the empty line", lambda: lab.fails(no_end, both, then=end)),
        ("chunks, end in the empty line", lambda: lab.fails(no_end, both + b"\r", then=end)),
        ("chunks, silence before the empty line", lambda: lab.timeout(both)),
        ("chunks, stopped before the empty line", lambda: lab.fails(stopped, both, then=stop)),
        ("chunks without the last line end of the body", lambda: lab.answer(chunks(A, B[:-1]) + b"\r\n", body=A + B[:-1], want=(2, b"", no_line_end[2].replace(b"line 2", b"line 3")))),
        *((f"chunks cut in two at every place, {i + 1} of {cuts}", lambda i=i: lab.cuts(both + b"\r\n", i + 1, cuts)) for i in range(cuts)),
        ("chunks, one byte at a time", lambda: lab.answer(*(bytes([byte]) for byte in both + b"\r\n"), body=A + B, want=(0, BOTH, b""))),
        (f"{lab.repeats} answers in chunks and many writes that TCP may join", lambda: lab.mixed(True)),
        ("chunks, a byte every 0.1 seconds after the head", lambda: lab.timeout(CHUNKED, both[len(CHUNKED):] + b"\r\n")),
        ("65,536 bytes in chunks", lambda: lab.answer(chunks(*divided(long_body, 1000)) + b"\r\n", body=long_body, wait=False)),
        ("65,537 bytes in chunks", lambda: lab.fails(outside + b"the answer declares more than 65536 bytes", chunks(*divided(long_body, 1024), b"\n"))),
        ("no body, in chunks", lambda: lab.answer(chunks() + b"\r\n", body=b"")),
        ("more bytes after the chunks", lambda: lab.answer(both + b"\r\n" + B + whole(B), body=A + B, want=(0, BOTH, b""))),
        ("a problem of the body, then end", lambda: lab.fails(no_end, chunks(b"h|x\n" + A), then=end)),
        ("a chunk extension", lambda: lab.fails(outside + b"a chunk has an extension or a space after its size", both.replace(b"15\r\n", b"15;a=b\r\n") + b"\r\n")),
        ("a trailer field", lambda: lab.fails(outside + b"the answer has fields after its last chunk", both + b"X-Sum: 1\r\n\r\n")),
        ("a chunk that is longer than its size", lambda: lab.fails(b"invalid HTTP answer: its chunks are not in the right form", both.replace(b"15\r\n", b"14\r\n") + b"\r\n")),
        ("length, then chunked", lambda: lab.fails(two_ends, ok + size + b"Transfer-Encoding: chunked\r\n\r\n" + A)),
        ("chunked, then length", lambda: lab.fails(two_ends, ok + b"Transfer-Encoding: chunked\r\n" + size + b"\r\n2a\r\n" + A + b"\r\n0\r\n\r\n")),
        ("gzip and chunked", lambda: lab.fails(outside + b"the answer has a Transfer-Encoding other than chunked alone", ok + b"Transfer-Encoding: gzip, chunked\r\n\r\n")),
        ("no length, then end", lambda: lab.fails(outside + b"the answer has neither a Content-Length nor chunks", ok + b"\r\n" + A, then=end)),
        ("two equal lengths", lambda: lab.fails(b"invalid HTTP answer: it has more than one Content-Length", ok + size + size + b"\r\n" + A)),
        ("65,537 declared", lambda: lab.fails(outside + b"the answer declares more than 65536 bytes", head(65537))),
        ("gzip declared", lambda: lab.fails(outside + b"the body of the answer has a content coding", ok + b"Content-Encoding: gzip\r\n" + size + b"\r\n" + A)),
        ("an interim answer first", lambda: lab.fails(outside + b"the cache sent an interim answer first", b"HTTP/1.1 103 Early Hints\r\n\r\n" + whole(A))),
        ("reset in the body", lambda: lab.fails(b"the connection failed", head(63) + A, then=reset)),
        ("end before the answer", lambda: lab.fails(b"incomplete HTTP answer: the connection ended before the end of the head", then=lambda run: (run.send(b""), end(run)))),
        ("stopped in the body", lambda: lab.fails(stopped, head(63) + A, then=stop)),
        ("nobody listens", lab.refused),
        ("standard input is /dev/null", lab.no_stdin),
    ]


def main():
    if len(sys.argv) not in (3, 4) or not sys.argv[3:] in ([], [*filter(str.isdigit, sys.argv[3:])]):
        sys.exit(__doc__.split("\n\n")[1])
    self_test()
    lab = Lab(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), int(sys.argv[3]) if sys.argv[3:] else REPEATS)
    todo, failed = scenarios(lab), 0
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        results = [(name, pool.submit(act)) for name, act in todo]
        for name, result in results:
            error = result.exception()
            failed += error is not None
            print(f"ok    {name}" if error is None else f"FAIL  {name}: {type(error).__name__}: {error}", flush=True)
    if lab.closes:
        print(f"the client closed after the last byte of {len(lab.closes)} whole answers: median {statistics.median(lab.closes) * 1000:.1f} ms, longest {max(lab.closes) * 1000:.1f} ms")
    if lab.timeouts:
        print("the client gave up after its start:", ", ".join(f"{one:.3f} s" for one in sorted(lab.timeouts)))
    if any(one < DEADLINE for one in lab.timeouts):
        failed += 1
        print("FAIL  a timeout before the deadline")
    passed = sum(result.exception() is None for _, result in results)
    print(f"{passed} of {len(todo)} scenarios passed")
    return failed > 0


if __name__ == "__main__":
    sys.exit(main())
