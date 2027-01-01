"""The connection of the experiment with a web cache over HTTPS.

One process does this once: it asks the resolver for a name, takes the first address, connects to
it, checks the certificate and the name, and only then starts the engine, a Blood program without a
network. After that it carries bytes between the two and changes none of them. It does not read
HTTP. The engine ends with one line of fixed words and numbers, which is checked and printed here.

There is no command here, and nothing in this repository gives `run` the name of a cache in use:
`lab_client.py` calls it with a test server on 127.0.0.1. Only the standard library is used, and
/proc, so it runs on Linux.

What came from outside is never printed: no address, name, header, text of a certificate or text of
an exception. A `-` is for what is not known.
"""

import os

# Before the import of `ssl`: OpenSSL reads its configuration and its list of authorities from the
# environment, the resolver its options, and Python the file for the keys of a session.
os.environ.clear()

import collections
import ipaddress
import pathlib
import re
import resource
import select
import signal
import socket
import ssl
import subprocess
import threading
import time

PORT = 443
# For everything, from the start of this process. The engine has its own five seconds for HTTP.
LIMIT = 15.0
# The authorities of the system, in one file that no variable can change.
SYSTEM_ROOTS = "/etc/ssl/certs/ca-certificates.crt"
# The engine sends one request and is not asked for a second one.
MOST_REQUEST = 1024
MOST_REPORT = 512
PIECE = 4096

# Blocks that are not ordinary public addresses, although `is_global` takes some of them:
# protocol assignments, AS112, AMT, the old 6to4 relays and multicast.
SPECIAL = [ipaddress.IPv4Network(block) for block in (
    "192.0.0.0/24", "192.31.196.0/24", "192.52.193.0/24", "192.88.99.0/24", "192.175.48.0/24", "224.0.0.0/4",
)]

# OpenSSL's numbers for why a certificate is refused.
CERTIFICATE = {10: "expired", 9: "not-yet-valid", 62: "name", 18: "untrusted", 19: "untrusted", 20: "untrusted", 21: "untrusted"}
VERSIONS = {"TLSv1.2": "1.2", "TLSv1.3": "1.3"}

# What the engine may say: each outcome with its reasons.
WORDS = {
    "answer": {"-"}, "status": {"-"}, "timed-out": {"-"}, "broken": {"-"}, "cut-short": {"Head", "Body", "Chunks"},
    "refused": {"Empty", "NotALine", "ControlByte", "NoLineEnd", "BadAddress", "BadPort", "BadAge", "NoUrl", "NoPongName", "NoPong", "WrongNetwork", "CacheError", "AsksRemoval"},
    "malformed": {"EarlyAnswer", "NotHttp", "BadLine", "BadLength", "TwoLengths", "LengthAndChunks", "BadChunk"},
    "unsupported": {"Version", "Interim", "NoLength", "TransferCoding", "ContentCoding", "ChunkExtension", "Trailer"},
    "limit": {"HeadTooLong", "TooManyFields", "BodyTooLong", "SizeLineTooLong", "TooManyChunks", "TooMuchFraming", "LineTooLong", "TooManyLines", "TooManyCandidates"},
}
COUNTS = ("hosts", "duplicates", "candidates", "caches", "other")
REPORT = re.compile(
    r"outcome=([a-z-]{1,20}) reason=([A-Za-z-]{1,20}) http=([0-9]{1,3}|-) framing=(length|chunked|-) "
    + " ".join(rf"{name}=([0-9]{{1,3}}|-)" for name in COUNTS) + r" network=(gnutella2|unstated|-) ms=([0-9]{1,5})\n"
)
FIELDS = ("phase", "outcome", "reason", "tls", "alpn", "http", "framing", *COUNTS, "network", "resolve_ms", "connect_ms", "tls_ms", "http_ms", "total_ms")

# Where to go and whom to trust: a name, a function that gives its addresses, a function that
# connects to one, and a file with the authorities. None of them has a default.
Route = collections.namedtuple("Route", "name look_up dial roots")


class End(Exception):
    """Why this program stops before an answer. Both words come from this file."""

    def __init__(self, outcome, reason="-"):
        super().__init__(outcome)
        self.outcome, self.reason = outcome, reason


def started():
    """When this process started, on the clock of `time.monotonic`."""
    ticks = int(pathlib.Path("/proc/self/stat").read_text().rpartition(")")[2].split()[19])
    age = time.clock_gettime(time.CLOCK_BOOTTIME) - ticks / os.sysconf("SC_CLK_TCK")
    return time.monotonic() - max(age, 0.0)


def no_dumps():
    """No memory of this process or of the engine goes to a file if one of them crashes. Linux takes
    a limit of 1 as a no also where a program gets the dump, and a limit of 0 only for files."""
    if resource.getrlimit(resource.RLIMIT_CORE)[1]:
        resource.setrlimit(resource.RLIMIT_CORE, (1, 1))


class Guard:
    """The time limit and the signals to stop. Nothing in this program waits anywhere else."""

    def __init__(self, limit=LIMIT):
        self.start = started()
        self.until = self.start + limit
        self.woken, self.bell = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        signal.set_wakeup_fd(self.bell, warn_on_full_buffer=False)
        for one in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(one, lambda *_: None)

    def wait(self, read=(), write=()):
        """Waits until one of these can go on."""
        while True:
            left = self.until - time.monotonic()
            if left <= 0:
                raise End("timed-out")
            can_read, can_write, _ = select.select([self.woken, *read], list(write), [], left)
            if self.woken in can_read:
                raise End("cancelled")
            if can_read or can_write:
                return


def look_up(name):
    """Asks the resolver of the system once. That can be more than one datagram. The dot at the end
    means that the name is whole, so no suffix of this network is tried."""
    rows = socket.getaddrinfo(name + ".", PORT, socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)
    return [row[4][0] for row in rows]


def resolve(guard, route):
    """Asks in a thread of its own, because nothing can stop a resolver that hangs. The thread ends
    with the process."""
    found, (done, bell) = [], os.pipe()

    def ask():
        try:
            found.extend(route.look_up(route.name))
        except BaseException:  # Its text can hold the name, and a thread would print it.
            found[:] = [None]
        os.close(bell)

    threading.Thread(target=ask, daemon=True).start()
    guard.wait(read=[done])
    os.close(done)
    if found == [None]:
        raise End("failed")
    return found


def is_public(address):
    return address.is_global and not any(address in block for block in SPECIAL)


def choose(found):
    """The first address. One that is not public makes the whole result suspect."""
    try:
        addresses = list(dict.fromkeys(ipaddress.IPv4Address(text) for text in found))
    except ValueError:
        raise End("failed") from None
    if not addresses:
        raise End("no-address")
    if not all(map(is_public, addresses)):
        raise End("not-public")
    return str(addresses[0])


def dial(guard, address, port=PORT):
    """Connects to a number, once."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setblocking(False)
        try:
            sock.connect((address, port))
        except BlockingIOError:
            guard.wait(write=[sock])
        if sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
            raise End("failed")
        return sock
    except OSError:
        sock.close()
        raise End("failed") from None
    except BaseException:
        sock.close()
        raise


def trust(roots):
    """TLS 1.2 or later, with a trusted chain, the right name and the right time. There is no way
    to ask for less."""
    context = ssl.create_default_context(cafile=roots)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.hostname_checks_common_name = False
    context.set_alpn_protocols(["http/1.1"])
    return context


def attempt(act, waits, one, side):
    """Does `act` if it can go on now. If not, it notes what to wait for and returns None."""
    try:
        return act()
    except ssl.SSLWantReadError:
        waits[0].append(one)
    except ssl.SSLWantWriteError:
        waits[1].append(one)
    except BlockingIOError:
        waits[side].append(one)
    return None


def secure(guard, sock, context, name):
    """The handshake. It returns only when the certificate and the name are verified."""
    tls = None
    try:
        tls = context.wrap_socket(sock, server_hostname=name, do_handshake_on_connect=False, suppress_ragged_eofs=False)
        while True:
            waits = [], []
            attempt(tls.do_handshake, waits, tls, 0)
            if waits == ([], []):
                if tls.selected_alpn_protocol() not in (None, "http/1.1"):
                    raise End("failed", "alpn")
                return tls
            guard.wait(*waits)
    except BaseException as error:
        (tls or sock).close()
        if isinstance(error, ssl.SSLCertVerificationError):
            raise End("certificate", CERTIFICATE.get(error.verify_code, "other")) from None
        if isinstance(error, ssl.SSLError):
            raise End("failed", "protocol") from None
        if isinstance(error, OSError):
            raise End("failed", "connection") from None
        raise


def relay(guard, tls, engine):
    """Carries bytes both ways until the engine has said how it ended, and returns its line and
    whether the connection failed. Each direction holds one piece at most, and reads the next one
    when that is gone."""
    to_cache, to_engine, report = b"", b"", b""
    sent, asks, hears, is_broken = 0, True, True, False
    request, answer, line = (pipe.fileno() for pipe in (engine.stdout, engine.stdin, engine.stderr))
    for pipe in (request, answer, line):
        os.set_blocking(pipe, False)
    while True:
        waits = [], []
        moved = False
        piece = attempt(lambda: os.read(line, PIECE), waits, line, 0)
        if piece is not None:
            report, moved = report + piece, True
            if not piece or len(report) > MOST_REPORT:
                return report, is_broken
        if asks and not to_cache:
            piece = attempt(lambda: os.read(request, PIECE), waits, request, 0)
            if piece is not None:
                to_cache, asks, moved = piece, bool(piece), True
                if sent + len(piece) > MOST_REQUEST:
                    raise End("failed", "engine")
        try:
            if hears and sent and not to_cache and not to_engine:
                piece = attempt(lambda: tls.recv(PIECE), waits, tls, 0)
                if piece is not None:
                    to_engine, hears, moved = piece, bool(piece), True
            if to_cache:
                # What is already here cannot be an answer to a request that did not go out yet.
                if sent == 0 and attempt(lambda: tls.recv(PIECE), waits, tls, 0):
                    raise End("malformed", "EarlyAnswer")
                count = attempt(lambda: tls.send(to_cache), waits, tls, 1)
                if count is not None:
                    to_cache, sent, moved = to_cache[count:], sent + count, True
        except OSError:  # `SSLError` is one, also for an end that TLS did not announce.
            to_cache, asks, hears, is_broken, moved = b"", False, False, True, True
        if to_engine:
            try:
                count = attempt(lambda: os.write(answer, to_engine), waits, answer, 1)
            except BrokenPipeError:  # The engine has its outcome, and its line follows.
                to_engine, hears, count = b"", False, None
            if count is not None:
                to_engine, moved = to_engine[count:], True
        if not hears and not to_engine and not engine.stdin.closed:
            engine.stdin.close()
        if not moved:
            guard.wait(*waits)


def read_report(report, is_broken):
    """The fields of the engine's line. Anything else is refused and not shown."""
    match = REPORT.fullmatch(report.decode("ascii", "replace"))
    if not match or match[2] not in WORDS.get(match[1], ()):
        raise End("failed", "engine")
    fields = dict(zip(("outcome", "reason", "http", "framing", *COUNTS, "network", "http_ms"), match.groups()))
    counts = [fields[name] for name in (*COUNTS, "network")]
    if (fields["outcome"] == "answer") != ("-" not in counts) or (fields["outcome"] != "answer" and set(counts) != {"-"}):
        raise End("failed", "engine")
    if is_broken and fields["outcome"] == "cut-short":
        fields.update(outcome="broken", reason="-")
    return fields


def fetch(guard, route, engine, fields):
    """Does everything once, and writes into `fields` what it learns on the way."""
    at = time.monotonic()

    def lap(name):
        nonlocal at
        now = time.monotonic()
        fields[name], at = str(int((now - at) * 1000)), now

    context = trust(route.roots)
    fields["phase"] = "resolve"
    address = choose(resolve(guard, route))
    lap("resolve_ms")
    fields["phase"] = "connect"
    sock = route.dial(guard, address)
    lap("connect_ms")
    fields["phase"] = "tls"
    tls = secure(guard, sock, context, route.name)
    with tls:
        lap("tls_ms")
        fields.update(phase="answer", tls=VERSIONS.get(tls.version(), "-"), alpn=tls.selected_alpn_protocol() or "none")
        pipe = subprocess.PIPE
        # In a session of its own, so that Ctrl-C in a terminal reaches only this process.
        child = subprocess.Popen([engine, route.name], stdin=pipe, stdout=pipe, stderr=pipe, env={}, bufsize=0, start_new_session=True)
        try:
            fields.update(read_report(*relay(guard, tls, child)))
        finally:
            # However this ends, the engine is over before the connection is closed.
            child.kill()
            child.wait()
            for one in (child.stdin, child.stdout, child.stderr):
                one.close()
            # Tells the other end that no more comes, and does not wait for its answer.
            try:
                attempt(tls.unwrap, ([], []), tls, 0)
            except (OSError, ValueError):
                pass


def run(route, engine, limit=LIMIT):
    """Does one request and prints one line: an accepted answer to standard output, with exit
    code 0, and anything else to standard error, with 1."""
    fields = dict.fromkeys(FIELDS, "-")
    fields["phase"] = "start"
    guard = Guard(limit)
    try:
        no_dumps()
        fetch(guard, route, engine, fields)
    except End as end:
        fields.update(outcome=end.outcome, reason=end.reason)
    except Exception:
        fields.update(outcome="failed", reason="internal")
    fields["total_ms"] = str(int((time.monotonic() - guard.start) * 1000))
    is_answer = fields["outcome"] == "answer"
    line = " ".join(f"{name}={value}" for name, value in fields.items()) + "\n"
    try:
        os.write(1 if is_answer else 2, line.encode("ascii"))
    except OSError:
        return 1
    return 0 if is_answer else 1


if __name__ == "__main__":
    raise SystemExit("ALPHA · EXPERIMENTAL RESEARCH SOFTWARE\n\nThis file has no command. scripts/gwc-https.sh runs the experiment on this computer.")
