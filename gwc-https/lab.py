"""The test server of the experiment with a web cache over HTTPS.

usage: unshare --user --map-root-user --net python3 -I gwc-https/lab.py ENGINE G2CTL

Each run has a new TLS listener on 127.0.0.1 and a second one that nobody may visit. It starts
lab_client.py, looks at every connection, name, request and byte, and answers as the scenario says.
It works only in a network namespace that has nothing but the loopback interface. The kernel counts
there how many connections were started, to any address. The certificates are made for one run of
this program by the `openssl` command, and are deleted with the temporary directory.

Every client starts with an environment that tries to change whom it trusts, to have it write the
keys of its session and to send it through a proxy. The texts with SECRET in them are in every
place where a server can put one, and none may come out of the client.
"""

import concurrent.futures
import contextlib
import importlib.util
import os
import pathlib
import re
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import warnings

sys.dont_write_bytecode = True


def load(name, *parts):
    spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).resolve().parent.parent.joinpath(*parts))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


network = load("network", "discovery", "network.py")
web, Failure, expect, HERE = network.web, network.web.Failure, network.web.expect, "127.0.0.1"
NAME = "cache.g2ctl.test"
ONE, TWO = "1.2.3.4", "5.6.7.8"
WATCHDOG, LIMIT, QUIET = 20.0, 15.0, 0.2
# What a server, a resolver or a test put somewhere, and the client must not say.
HIDDEN = ("SECRET", NAME, ONE, TWO, "192.0.2.")
OUTCOME = "answer|status|refused|malformed|unsupported|limit|cut-short|timed-out|broken|cancelled|failed|certificate|no-address|not-public"
NUMBER = r"(?:[0-9]+|-)"
LINE = re.compile(
    rf"phase=(?P<phase>start|resolve|connect|tls|answer) outcome=(?P<outcome>{OUTCOME}) reason=(?P<reason>[A-Za-z-]+) tls=(?P<tls>1\.2|1\.3|-) "
    rf"alpn=(?P<alpn>http/1\.1|none|-) http=(?P<http>{NUMBER}) framing=(?P<framing>length|chunked|-) hosts=(?P<hosts>{NUMBER}) "
    rf"duplicates=(?P<duplicates>{NUMBER}) candidates=(?P<candidates>{NUMBER}) caches=(?P<caches>{NUMBER}) other=(?P<other>{NUMBER}) "
    rf"network=(?P<network>gnutella2|unstated|-) resolve_ms=(?P<resolve_ms>{NUMBER}) connect_ms=(?P<connect_ms>{NUMBER}) "
    rf"tls_ms=(?P<tls_ms>{NUMBER}) http_ms=(?P<http_ms>{NUMBER}) total_ms=(?P<total_ms>[0-9]+)\n"
)
COUNTS = ("network", "hosts", "duplicates", "candidates", "caches", "other")
BODY = web.A + web.B
LATE = b"i|pong|lab|gnutella2\nh|192.0.2.77:6346|90\nu|http://SECRET.example.net/|1\n"


class Papers:
    """Certificates for this run: one authority and a stranger, and what they signed."""

    def __init__(self, place):
        self.place, now = pathlib.Path(place), time.time()
        (self.place / "index").touch()
        (self.place / "ca.cnf").write_text(
            "[ca]\ndefault_ca = a\n[a]\ndatabase = index\nnew_certs_dir = .\nrand_serial = yes\ndefault_md = sha256\nunique_subject = no\n"
            "policy = p\n[p]\ncommonName = supplied\n"
        )
        authority = "subjectKeyIdentifier=hash\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n"
        leaf = "authorityKeyIdentifier=keyid\nbasicConstraints=CA:FALSE\nsubjectAltName=DNS:"
        # From yesterday on, because the clock of a virtual machine can be set back at any moment.
        for name, signer, extensions, first, last in (
            ("ours", None, authority, -1, 2), ("stranger", None, authority, -1, 2),
            ("good", "ours", leaf + NAME, -1, 1), ("wrong-name", "ours", leaf + "SECRET.g2ctl.test", -1, 1),
            ("expired", "ours", leaf + NAME, -2, -1), ("future", "ours", leaf + NAME, 1, 2), ("unknown", "stranger", leaf + NAME, -1, 1),
        ):
            key = "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", f"{name}.key"
            self.openssl("req", *key, "-out", "request.csr", "-subj", f"/CN=SECRET {name}")
            (self.place / "ext").write_text(extensions + "\n")
            dates = (time.strftime("%Y%m%d%H%M%SZ", time.gmtime(now + day * 86400)) for day in (first, last))
            by = ("-selfsign",) if signer is None else ("-cert", f"{signer}.pem")
            self.openssl("ca", "-batch", "-notext", "-config", "ca.cnf", *by, "-keyfile", f"{signer or name}.key", "-in", "request.csr", "-extfile", "ext", "-out", f"{name}.pem", "-startdate", next(dates), "-enddate", next(dates))
        # A client that reads this configuration speaks no TLS 1.3.
        (self.place / "openssl.cnf").write_text("openssl_conf = a\n[a]\nssl_conf = b\n[b]\nsystem_default = c\n[c]\nMaxProtocol = TLSv1.2\n")

    def openssl(self, *words):
        subprocess.run(["openssl", *words], cwd=self.place, check=True, capture_output=True, timeout=WATCHDOG)

    def at(self, name):
        return str(self.place / name)


class Run:
    """One TLS listener, one client process with its engine, and the connection between them."""

    def __init__(self, lab, places=None, roots=None, listens=True, isolated=True):
        self.lab, self.until = lab, time.monotonic() + WATCHDOG
        self.room = tempfile.TemporaryDirectory(dir=lab.papers.place)
        self.listener, self.trap = socket.socket(), socket.create_server((HERE, 0))
        self.listener.bind((HERE, 0))
        if listens:
            self.listener.listen(5)
        self.port, trap = self.listener.getsockname()[1], self.trap.getsockname()[1]
        self.trap_url, self.names, self.conn, self.raw = b"https://127.0.0.1:%d/SECRET" % trap, [], None, None
        place = [f"{ONE}={self.port}"] if places is None else [one.replace("TRAP", str(trap)).replace("PORT", str(self.port)) for one in places]
        self.calls = pathlib.Path(self.room.name, "calls")
        self.empty = pathlib.Path(self.room.name, "empty")
        self.empty.mkdir()
        proxy = {name: f"http://{HERE}:{trap}/" for name in ("http_proxy", "https_proxy", "HTTPS_PROXY", "ALL_PROXY")}
        environment = {
            **proxy, "SSLKEYLOGFILE": str(self.empty / "keys"), "SSL_CERT_FILE": lab.papers.at("stranger.pem"), "SSL_CERT_DIR": lab.papers.at("."),
            "OPENSSL_CONF": lab.papers.at("openssl.cnf"), "RES_OPTIONS": "SECRET", "LOCALDOMAIN": "SECRET",
        }
        client = str(pathlib.Path(__file__).resolve().parent / "lab_client.py")
        self.started = time.monotonic()
        self.process = subprocess.Popen(
            [sys.executable, *(["-I"] if isolated else []), client, lab.engine, roots or lab.papers.at("ours.pem"), str(self.calls), *place],
            cwd=self.empty, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, process_group=0,
        )

    def left(self):
        left = self.until - time.monotonic()
        if left <= 0:
            raise web.Watchdog("watchdog")
        return left

    def accept(self):
        self.listener.settimeout(self.left())
        self.raw, self.peer = self.listener.accept()
        self.raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.raw.settimeout(self.left())

    def secure(self, paper="good", change=None):
        """The handshake of the server, which writes down the name that the client asks for."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.lab.papers.at(f"{paper}.pem"), self.lab.papers.at(f"{paper}.key"))
        context.set_alpn_protocols(["h2", "http/1.1"])
        context.sni_callback = lambda sock, name, context: self.names.append(name)
        if change:
            change(context)
        self.conn = context.wrap_socket(self.raw, server_side=True, do_handshake_on_connect=False, suppress_ragged_eofs=False)
        self.conn.do_handshake()

    def read_request(self):
        data = b""
        while not data.endswith(b"\r\n\r\n"):
            self.conn.settimeout(self.left())
            piece = self.conn.recv(4096)
            if not piece:
                raise Failure(f"the client closed after {data!r}")
            data += piece
        web.check_request(data, NAME.encode())
        expect("server name", self.names, [NAME])

    def open(self, paper="good", change=None):
        self.accept()
        self.secure(paper, change)
        self.read_request()

    def say(self, data):
        self.conn.settimeout(self.left())
        self.conn.sendall(data)
        self.last = time.monotonic()

    def until_read(self):
        """Waits until the client has taken every byte from its socket, or has closed."""
        here, seen = (HERE, self.port), 0
        while seen < 2:
            rows = web.tcp_rows(self.port)
            ours, theirs = rows.get((here, self.peer)), rows.get((self.peer, here))
            seen = seen + 1 if theirs is None or theirs[2] == "0" or (ours and ours[0] == 0 and theirs[1] == 0) else 0
            self.left()
            time.sleep(0.0005)

    def quiet(self):
        """The client has all that was sent, and for a while it neither ends nor prints."""
        self.until_read()
        time.sleep(QUIET)
        expect("running", self.process.poll(), None)
        for stream in (self.process.stdout, self.process.stderr):
            os.set_blocking(stream.fileno(), False)
            expect("output so far", stream.read(), None)
            os.set_blocking(stream.fileno(), True)

    def children(self):
        return [int(one) for one in pathlib.Path(f"/proc/{self.process.pid}/task/{self.process.pid}/children").read_text().split()]

    def until_called(self, what):
        while not self.calls.exists() or what not in self.calls.read_text():
            self.left()
            time.sleep(0.001)

    def until_engine(self):
        while not self.children():
            self.left()
            time.sleep(0.001)
        return self.children()[0]

    def closed_by_client(self):
        try:
            self.conn.settimeout(self.left())
            expect("after the request", self.conn.recv(4096), b"")
        except (ConnectionResetError, BrokenPipeError, ssl.SSLEOFError):
            pass  # It closed with bytes that it never read.
        return time.monotonic() - self.last

    def no_bytes(self):
        """The client sent nothing after a handshake that it did not accept."""
        try:
            self.conn.settimeout(self.left())
            data = self.conn.recv(4096)
        except OSError:
            return
        expect("bytes of HTTP", data, b"")

    def finish(self, connects=1, looks=1, **want):
        """Waits for the client and compares its one line, its calls and its traces."""
        out, err = self.process.communicate(timeout=self.left())
        self.took = time.monotonic() - self.started
        text = (out + err).decode("ascii")
        expect("told from outside", [one for one in HIDDEN if one in text], [])
        match = LINE.fullmatch(text)
        if not match:
            raise Failure(f"not one line of fixed fields: {text!r}")
        got = match.groupdict()
        is_answer = got["outcome"] == "answer"
        expect("stream and exit code", (bool(out), bool(err), self.process.returncode), (is_answer, not is_answer, 0 if is_answer else 1))
        expect("counts", [got[name] != "-" for name in COUNTS], [is_answer] * 6)
        for name, value in {"reason": "-", **want}.items():
            expect(name, got[name], value)
        calls = self.calls.read_text().splitlines() if self.calls.exists() else []
        expect("calls of the resolver", [one for one in calls if one.startswith("look")], [f"look up {NAME}"] * looks)
        expect("calls to connect", len([one for one in calls if one.startswith("connect")]), connects)
        expect("files", list(self.empty.iterdir()), [])
        for listener, what in ((self.listener, "second connection"), (self.trap, "visit to the other listener")):
            listener.setblocking(False)
            with contextlib.suppress(OSError):
                listener.accept()
                raise Failure(f"there was a {what}")
        self.lab.add(connects)
        return got

    def close(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        for one in (self.conn, self.raw, self.listener, self.trap, self.process.stdout, self.process.stderr):
            if one:
                one.close()
        self.room.cleanup()


def gone(pid):
    """Whether this process is over. A zombie is."""
    with contextlib.suppress(FileNotFoundError, ProcessLookupError):
        return pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] == "Z"
    return True


class Lab:
    def __init__(self, engine, g2ctl, papers):
        self.engine, self.g2ctl, self.papers, self.lock = engine, g2ctl, papers, threading.Lock()
        self.connects = 0

    def add(self, connects):
        with self.lock:
            self.connects += connects

    @contextlib.contextmanager
    def run(self, **more):
        run = Run(self, **more)
        try:
            yield run
        except (subprocess.TimeoutExpired, socket.timeout) as error:
            raise web.Watchdog("watchdog") from error
        finally:
            run.close()

    def inspect(self, body):
        """The counts that `g2ctl gwc inspect` has for this body."""
        done = subprocess.run([self.g2ctl, "gwc", "inspect"], input=body, capture_output=True, timeout=WATCHDOG, check=True)
        return dict(pair.split("=") for pair in done.stdout.decode().splitlines()[0].split())

    # The scenarios.

    def answer(self, body, *pieces, wait=True, change=None, isolated=True, after=b"", **more):
        """The client is done while the server still holds the connection open. It may close while
        the server still writes what comes `after` the answer."""
        with self.run(isolated=isolated) as run:
            run.open(change=change)
            for piece in pieces:
                run.say(piece)
                if wait:
                    run.until_read()
            with contextlib.suppress(OSError):
                run.conn.sendall(after)
            if run.closed_by_client() > 1:
                raise Failure("the client waited after the whole answer")
            want = {"tls": "1.3", "alpn": "http/1.1", **self.inspect(body)}
            # What a scenario says about the counts has to be what `gwc inspect` says.
            expect("gwc inspect", {name: want[name] for name in more if name in COUNTS}, {name: more[name] for name in more if name in COUNTS})
            run.finish(phase="answer", outcome="answer", http="200", **{**want, **more})

    def problem(self, *pieces, then=None, then_quiet=False, **want):
        with self.run() as run:
            run.open()
            for piece in pieces:
                run.say(piece(run) if callable(piece) else piece)
            if then_quiet:
                run.quiet()
            if then:
                then(run)
            else:
                run.closed_by_client()
            run.finish(phase="answer", **want)

    def no_trust(self, paper, reason, change=None, roots=None):
        with self.run(roots=roots) as run:
            run.accept()
            with contextlib.suppress(OSError):
                run.secure(paper, change)
                run.no_bytes()
            outcome = "failed" if reason == "protocol" else "certificate"
            run.finish(phase="tls", outcome=outcome, reason=reason, http="-", http_ms="-")
            expect("server name", run.names, [NAME] if outcome == "certificate" else run.names)

    def no_connect(self, places, outcome, **more):
        with self.run(places=places) as run:
            run.finish(connects=0, phase="resolve", outcome=outcome, connect_ms="-", tls_ms="-", **more)

    @contextlib.contextmanager
    def silent(self, start):
        """A run in which the resolver or the connection gets no answer, if it starts with that."""
        if start != "connection":
            with self.run(**({"places": ["hangs"]} if start == "resolver" else {})) as run:
                yield run
            return
        # Linux drops the first packet of a connection when the queue of the listener is full.
        with socket.create_server((HERE, 0), backlog=0) as full, socket.create_connection(full.getsockname()):
            self.add(1)
            with self.run(places=[f"{ONE}={full.getsockname()[1]}"]) as run:
                yield run

    def first_refuses(self):
        """The first address has nobody behind it. The second would answer, and is not asked."""
        with self.run(places=[f"{ONE}=PORT", f"{TWO}=TRAP"], listens=False) as run:
            run.finish(phase="connect", outcome="failed", tls_ms="-")

    def first_of_two(self):
        with self.run(places=[f"{ONE}=PORT", f"{TWO}=TRAP", f"{ONE}=PORT"]) as run:
            run.open()
            run.say(web.whole(BODY))
            run.closed_by_client()
            run.finish(outcome="answer")

    def refused_by_server(self):
        """A server that speaks no TLS at all."""
        with self.run() as run:
            run.accept()
            expect("first byte of a handshake", run.raw.recv(4096)[:1], b"\x16")
            run.raw.sendall(b"HTTP/1.1 400 SECRET\r\n\r\n")
            run.finish(phase="tls", outcome="failed", reason="protocol")

    def ends_in_handshake(self):
        with self.run() as run:
            run.accept()
            run.raw.recv(4096)
            run.raw.close()
            run.finish(phase="tls", outcome="failed", reason="protocol")

    def early(self):
        """The answer comes together with the last message of the handshake, before any request."""
        with self.run() as run:
            run.accept()
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.papers.at("good.pem"), self.papers.at("good.key"))
            # Only here has the server the last word of the handshake.
            only_1_2(context)
            coming, going = ssl.MemoryBIO(), ssl.MemoryBIO()
            tls = context.wrap_bio(coming, going, server_side=True)
            while True:
                try:
                    tls.do_handshake()
                    break
                except ssl.SSLWantReadError:
                    run.raw.sendall(going.read())
                    coming.write(run.raw.recv(4096))
            tls.write(web.whole(BODY))
            run.raw.sendall(going.read())
            run.finish(phase="answer", outcome="malformed", reason="EarlyAnswer", http="-")
            with contextlib.suppress(OSError):
                coming.write(run.raw.recv(4096))
            with contextlib.suppress(ssl.SSLError):
                expect("bytes of HTTP", tls.read(), b"")

    def stop(self, one, start):
        """A signal ends the client at once, with its engine and its connection. It goes to the
        whole group of processes, as from a terminal."""
        with self.silent(start) as run:
            engine = None
            if start == "resolver":
                run.until_called("look up")
            elif start == "connection":
                run.until_called("connect")
            elif start == "handshake":
                run.accept()
                run.raw.recv(4096)
            else:
                run.open()
                run.say(web.chunks(BODY[:30], BODY[30:]) + b"\r")
                engine = run.until_engine()
                run.quiet()
            time.sleep(0.05)
            if engine:
                # The engine has to live through a signal to the group, until the client ends it.
                run.process.send_signal(signal.SIGSTOP)
            os.killpg(run.process.pid, one)
            if engine:
                time.sleep(0.05)
                expect("the engine is over", gone(engine), False)
                run.process.send_signal(signal.SIGCONT)
            at = time.monotonic()
            run.finish(connects=int(start != "resolver"), phase=PHASES[start], outcome="cancelled")
            if time.monotonic() - at > 1:
                raise Failure("the client was slow to stop")
            if engine and not gone(engine):
                raise Failure("the engine is still there")

    def killed(self):
        """Nothing can catch this signal. The engine ends by itself, because its input does."""
        with self.run() as run:
            run.open()
            run.say(web.head(63) + web.A)
            engine = run.until_engine()
            run.quiet()
            run.process.kill()
            run.process.wait()
            while not gone(engine):
                run.left()
                time.sleep(0.001)
            expect("output", run.process.communicate(), (b"", b""))
            self.add(1)

    def limit(self, start):
        """Fifteen seconds for everything, also when the resolver or the server says nothing."""
        with self.silent(start) as run:
            if start == "handshake":
                run.accept()
            run.finish(connects=int(start != "resolver"), phase=PHASES[start], outcome="timed-out")
            if not LIMIT - 0.1 <= run.took <= LIMIT + 1:
                raise Failure(f"it took {run.took:.2f} s")

    def engine_stuck(self):
        """The engine is stopped, so its own five seconds cannot end it."""
        with self.run() as run:
            run.open()
            engine = run.until_engine()
            os.kill(engine, signal.SIGSTOP)
            run.say(web.whole(BODY))
            run.finish(phase="answer", outcome="timed-out", http="-")
            if not LIMIT - 0.1 <= run.took <= LIMIT + 1 or not gone(engine):
                raise Failure(f"it took {run.took:.2f} s, and the engine is over: {gone(engine)}")

    def five_seconds(self, *pieces, **want):
        with self.run() as run:
            run.open()
            for piece in pieces:
                run.say(piece)
            run.closed_by_client()
            got = run.finish(phase="answer", outcome="timed-out", reason="-", http="200", **want)
            if not 4900 <= int(got["http_ms"]) <= 6000:
                raise Failure(f"the engine took {got['http_ms']} ms")

    def sentinel(self):
        """The second listener shows a visit when there is one. This one is made here."""
        with self.run(places=["fails"]) as run:
            with socket.create_connection(run.trap.getsockname()):
                try:
                    run.finish(connects=0)
                except Failure as error:
                    expect("found", str(error), "there was a visit to the other listener")
                    self.add(1)
                    return
            raise Failure("the visit was not seen")


PHASES = {"resolver": "resolve", "connection": "connect", "handshake": "tls", "answer": "answer"}


def old_tls(context):
    warnings.simplefilter("ignore", DeprecationWarning)
    context.set_ciphers("ALL:@SECLEVEL=0")
    context.minimum_version = ssl.TLSVersion.TLSv1
    context.maximum_version = ssl.TLSVersion.TLSv1_1


def only_1_2(context):
    context.maximum_version = ssl.TLSVersion.TLSv1_2


def no_alpn(context):
    context.set_alpn_protocols([])


def scenarios(lab):
    chunked = web.chunks(web.A, web.B)
    away = lambda run: web.head(len(BODY), b"302 SECRET", b"Location: " + run.trap_url + b"\r\nSet-Cookie: SECRET\r\n") + BODY
    marked = web.head(len(LATE), b"200 SECRET", b"Server: SECRET\r\nX-SECRET: SECRET\r\n") + LATE
    no_host = b"i|pong|lab|gnutella2\nu|http://cache.example.net/|1\n"
    long_body = b"i|pong|lab|gnutella2\n" + b"".join(b"h|192.0.2.%d:6346|%d\n" % (i % 60 + 1, i) for i in range(200)) + (b"x|" + b"a" * 1000 + b"\n") * 50
    cut = lambda run: run.conn.unwrap()
    abrupt = lambda run: run.conn.close()
    return [
        ("length", lambda: lab.answer(BODY, web.whole(BODY), framing="length")),
        ("chunks", lambda: lab.answer(BODY, chunked + b"\r\n", framing="chunked")),
        ("the file for the keys of the session, where Python reads that variable", lambda: lab.answer(BODY, web.whole(BODY), isolated=False)),
        ("TLS 1.2", lambda: lab.answer(BODY, web.whole(BODY), change=only_1_2, tls="1.2")),
        ("no ALPN", lambda: lab.answer(BODY, web.whole(BODY), change=no_alpn, alpn="none")),
        ("one byte in each TLS record, length", lambda: lab.answer(BODY, *web.divided(web.whole(BODY), 1), wait=False, framing="length")),
        ("one byte in each TLS record, chunks", lambda: lab.answer(BODY, *web.divided(chunked + b"\r\n", 1), framing="chunked")),
        ("records and chunks with other borders", lambda: lab.answer(long_body, *web.divided(web.chunks(*web.divided(long_body, 777)) + b"\r\n", 1000), framing="chunked")),
        ("a long answer in one write", lambda: lab.answer(long_body, web.whole(long_body), framing="length")),
        ("a pause before the last piece", lambda: lab.answer(BODY, chunked + b"\r", b"\n", framing="chunked")),
        ("bytes after the answer", lambda: lab.answer(BODY, web.whole(BODY) + b"SECRET", wait=False, after=b"SECRET" * 9000)),
        ("a cache and no host", lambda: lab.answer(no_host, web.whole(no_host), hosts="0", candidates="0", caches="1")),
        ("a server that puts SECRET everywhere", lambda: lab.answer(LATE, marked, hosts="1", caches="1")),
        ("the wrong name", lambda: lab.no_trust("wrong-name", "name")),
        ("the wrong name, TLS 1.2", lambda: lab.no_trust("wrong-name", "name", only_1_2)),
        ("an expired certificate", lambda: lab.no_trust("expired", "expired")),
        ("a certificate of the future", lambda: lab.no_trust("future", "not-yet-valid")),
        ("an unknown authority", lambda: lab.no_trust("unknown", "untrusted")),
        ("an unknown authority in SSL_CERT_FILE, with those of the system", lambda: lab.no_trust("unknown", "untrusted", roots="system")),
        ("TLS 1.1 only", lambda: lab.no_trust("good", "protocol", old_tls)),
        ("a server without TLS", lab.refused_by_server),
        ("the end in the handshake", lab.ends_in_handshake),
        ("no address", lambda: lab.no_connect([], "no-address")),
        ("a private address", lambda: lab.no_connect(["10.0.0.1=PORT"], "not-public")),
        ("a public address and a private one", lambda: lab.no_connect([f"{ONE}=PORT", "192.168.0.1=PORT"], "not-public")),
        ("a multicast address", lambda: lab.no_connect(["224.0.1.1=PORT"], "not-public")),
        ("no such name", lambda: lab.no_connect(["fails"], "failed")),
        ("two addresses, and the first refuses", lab.first_refuses),
        ("two addresses, and the first answers", lab.first_of_two),
        ("302 to the other listener", lambda: lab.problem(away, outcome="status", http="302")),
        ("503", lambda: lab.problem(web.head(len(BODY), b"503 SECRET") + BODY, outcome="status", http="503")),
        ("an answer before the request", lab.early),
        ("HTTP/1.0", lambda: lab.problem(b"HTTP/1.0 200 OK\r\n\r\n" + BODY, outcome="unsupported", reason="Version", http="-")),
        ("an extension of a chunk", lambda: lab.problem(web.CHUNKED + b"2a;SECRET\r\n", outcome="unsupported", reason="ChunkExtension")),
        ("more than the limit", lambda: lab.problem(web.head(65537), outcome="limit", reason="BodyTooLong")),
        ("more than the limit in chunks", lambda: lab.problem(web.chunks(*[b"a" * 4096] * 17), outcome="limit", reason="BodyTooLong")),
        ("hosts and then a bad line", lambda: lab.problem(web.whole(LATE + b"h|SECRET|1\n"), outcome="refused", reason="BadAddress", http="200")),
        ("no last line end", lambda: lab.problem(web.whole(BODY[:-1]), outcome="refused", reason="NoLineEnd")),
        ("zero chunk, CR and the end", lambda: lab.problem(chunked + b"\r", then=cut, then_quiet=True, outcome="cut-short", reason="Chunks", http="200")),
        ("half a body and the end", lambda: lab.problem(web.head(63) + web.A, then=cut, outcome="cut-short", reason="Body")),
        ("half a body, and no word of TLS at the end", lambda: lab.problem(web.head(63) + web.A, then=abrupt, outcome="broken", framing="length")),
        ("the end before the answer", lambda: lab.problem(then=cut, outcome="cut-short", reason="Head", http="-")),
        ("zero chunk, CR and silence", lambda: lab.five_seconds(chunked + b"\r", framing="chunked")),
        ("half a body and silence", lambda: lab.five_seconds(web.head(63) + web.A, framing="length")),
        ("stopped while the resolver hangs", lambda: lab.stop(signal.SIGHUP, "resolver")),
        ("stopped while it connects", lambda: lab.stop(signal.SIGTERM, "connection")),
        ("stopped in the handshake", lambda: lab.stop(signal.SIGTERM, "handshake")),
        ("stopped in the answer", lambda: lab.stop(signal.SIGINT, "answer")),
        ("killed in the answer", lab.killed),
        ("the resolver hangs", lambda: lab.limit("resolver")),
        ("the connection hangs", lambda: lab.limit("connection")),
        ("the server says nothing in the handshake", lambda: lab.limit("handshake")),
        ("the engine hangs", lab.engine_stuck),
        ("a visit to the other listener is seen", lab.sentinel),
    ]


def main():
    engine, g2ctl = (str(pathlib.Path(one).resolve()) for one in sys.argv[1:3])
    network.prepare()
    network.check_counts()
    before, failed = network.counts(), []
    with tempfile.TemporaryDirectory() as place, concurrent.futures.ThreadPoolExecutor(8) as pool:
        lab = Lab(engine, g2ctl, Papers(place))
        cases = scenarios(lab)
        # The long ones first, so that nothing waits for them at the end.
        order = sorted(cases, key=lambda case: not re.search("hang|silence|nothing", case[0]))
        jobs = {name: pool.submit(act) for name, act in order}
        for name, _ in cases:
            try:
                jobs[name].result()
            except Exception as error:  # Every other failure of a scenario counts too.
                failed.append(name)
                print(f"FAIL {name}: {type(error).__name__}: {error}")
            else:
                print(f"ok   {name}")
    got = tuple(after - first for after, first in zip(network.counts(), before))
    print(f"{len(cases) - len(failed)} of {len(cases)} scenarios passed")
    if failed:
        return 1
    if got != (lab.connects, 0, 0):
        print(f"FAIL the kernel counted {got} connections, attempts without a route and datagrams, expected {lab.connects}, 0 and 0")
        return 1
    print(f"They made {lab.connects} connections, and the kernel counted the same, no attempt without a route and no datagram")
    return 0


if __name__ == "__main__":
    sys.exit(main())
