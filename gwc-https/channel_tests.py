"""Tests of channel.py without TLS and without a connection.

usage: python3 -I gwc-https/channel_tests.py

`Script` stands for the wait of the channel: each time the channel has nothing left to do, the next
step of the script happens. So every order of events here is the same in each run. Nothing here
may use the network, and in this process a call that would is stopped.
"""

import sys
import time

BEGAN = time.monotonic()
sys.dont_write_bytecode = True
import importlib.util
import os
import pathlib
import re
import select
import signal
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
# Python remembers this. The channel clears the environment, and with it the place for such files.
tempfile.gettempdir()
spec = importlib.util.spec_from_file_location("channel", HERE / "channel.py")
channel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(channel)
ssl, End = channel.ssl, channel.End


def no_network(event, _):
    if event in ("socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        raise AssertionError(f"a test without a connection used {event}")


sys.addaudithook(no_network)

# The registry of IANA for special-purpose IPv4 addresses, and multicast.
# https://www.iana.org/assignments/iana-ipv4-special-registry/
SPECIAL = """0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24 192.0.2.0/24
192.31.196.0/24 192.52.193.0/24 192.88.99.0/24 192.168.0.0/16 192.175.48.0/24 198.18.0.0/15 198.51.100.0/24
203.0.113.0/24 224.0.0.0/4 240.0.0.0/4""".split()
GOOD = "outcome=answer reason=- http=200 framing=length hosts=2 duplicates=1 candidates=1 caches=0 other=0 network=gnutella2 ms=12\n"
NONE = "hosts=- duplicates=- candidates=- caches=- other=- network=- ms=12\n"
REQUEST = b"GET / HTTP/1.1\r\nHost: a\r\n\r\n"


class Tls:
    """A connection that takes `room` bytes at a time, and gives `inbox` when it has a request."""

    def __init__(self, inbox=b"", room=10**6, error=None):
        self.inbox, self.room, self.error = bytearray(inbox), room, error
        self.got, self.given, self.sends, self.blocks, self.is_early = b"", 0, 0, None, False

    def recv(self, most):
        if not self.is_early and not self.got.endswith(b"\r\n\r\n"):
            raise ssl.SSLWantReadError
        if not self.inbox:
            raise self.error or ssl.SSLWantReadError
        piece = bytes(self.inbox[:most])
        del self.inbox[:most]
        self.given += len(piece)
        return piece

    def send(self, data):
        self.sends += 1
        if self.blocks and self.sends % 2:
            raise self.blocks
        self.got += data[: self.room]
        return len(data[: self.room])


class Engine:
    """The three pipes of an engine, and its ends of them."""

    def __init__(self):
        ends = [os.pipe() for _ in range(3)]
        self.input, self.stdin = ends[0][0], os.fdopen(ends[0][1], "wb", 0)
        self.stdout, self.output = os.fdopen(ends[1][0], "rb", 0), ends[1][1]
        self.stderr, self.errors = os.fdopen(ends[2][0], "rb", 0), ends[2][1]

    def read_all(self):
        os.set_blocking(self.input, False)
        data = b""
        while True:
            try:
                piece = os.read(self.input, 65536)
            except BlockingIOError:
                return data, False
            if not piece:
                return data, True
            data += piece

    def end(self, line=b"done"):
        os.write(self.errors, line)
        os.close(self.errors)

    def close(self):
        for one in (self.stdin, self.stdout, self.stderr):
            one.close()
        os.close(self.output)


class Script:
    def __init__(self, *steps):
        self.steps, self.waits = list(steps), []

    def wait(self, read=(), write=()):
        self.waits.append((list(read), list(write)))
        self.steps.pop(0)()


class Relay(unittest.TestCase):
    def play(self, tls, *steps, request=REQUEST, engine=None):
        engine = engine or Engine()
        self.addCleanup(engine.close)
        os.write(engine.output, request)
        script = Script(*(lambda step=step: step(engine) for step in steps))
        return channel.relay(script, tls, engine), script

    def test_the_request_arrives_whole_however_little_the_connection_takes(self):
        for blocks in (None, ssl.SSLWantWriteError, ssl.SSLWantReadError):
            tls = Tls(room=1)
            tls.blocks = blocks
            steps = [lambda engine: None] * (len(REQUEST) + 1) if blocks else []
            self.play(tls, *steps, lambda engine: engine.end())
            self.assertEqual(tls.got, REQUEST)

    def test_it_waits_for_what_tls_needs(self):
        tls = Tls(room=1000)
        tls.blocks = ssl.SSLWantReadError
        _, script = self.play(tls, lambda engine: None, lambda engine: engine.end())
        self.assertIn(tls, script.waits[0][0])
        self.assertNotIn(tls, script.waits[0][1])

    def test_no_line_end_is_lost_or_changed(self):
        for text in (b"0\r\n\r\n", b"\r\n", b"\n", b"\r", b"a\n\r\0"):
            self.play(Tls(text), lambda engine: (self.assertEqual(engine.read_all(), (text, False)), engine.end()))

    def test_an_engine_that_does_not_read_stops_the_reading(self):
        text = bytes(range(256)) * 2000
        tls, got = Tls(text), []

        def look(engine):
            # What is on its way is a full pipe and the one piece that did not fit.
            self.assertLessEqual(tls.given - len(b"".join(got)), 65536 + channel.PIECE)
            got.append(engine.read_all()[0])

        self.play(tls, *[look] * 9, lambda engine: engine.end())
        self.assertEqual(b"".join(got), text)

    def test_it_ends_with_the_line_of_the_engine_and_not_with_the_connection(self):
        tls = Tls(b"answer")
        (report, is_broken), script = self.play(tls, lambda engine: (os.close(engine.input), engine.end(b"line")))
        self.assertEqual((report, is_broken, len(script.waits)), (b"line", False, 1))

    def test_bytes_for_an_engine_that_is_done_are_dropped(self):
        tls = Tls(b"answer")

        def more(engine):
            os.close(engine.input)
            tls.inbox += b"more"

        (report, is_broken), _ = self.play(tls, more, lambda engine: engine.end(b"line"))
        self.assertEqual((report, is_broken), (b"line", False))

    def test_a_failed_connection_ends_the_input_and_is_told(self):
        for error in (ssl.SSLEOFError(), ConnectionResetError()):
            def check(engine):
                self.assertEqual(engine.read_all(), (b"answer", True))
                engine.end()

            (_, is_broken), _ = self.play(Tls(b"answer", error=error), check)
            self.assertTrue(is_broken)

    def test_an_engine_that_asks_twice_is_refused(self):
        with self.assertRaises(End):
            self.play(Tls(), request=REQUEST * 50)

    def test_an_answer_before_the_request_is_refused(self):
        engine, tls = Engine(), Tls(b"early")
        tls.is_early = True
        with self.assertRaises(End) as caught:
            self.play(tls, engine=engine)
        self.assertEqual((caught.exception.reason, tls.got), ("EarlyAnswer", b""))


class Addresses(unittest.TestCase):
    def refusal(self, *found):
        with self.assertRaises(End) as caught:
            channel.choose(found)
        return caught.exception.outcome

    def test_no_special_address_is_taken_alone_or_beside_a_public_one(self):
        for block in map(channel.ipaddress.IPv4Network, SPECIAL):
            for address in (str(block[0]), str(block[1]), str(block[-1])):
                with self.subTest(address):
                    self.assertEqual(self.refusal(address), "not-public")
                    self.assertEqual(self.refusal("1.2.3.4", address), "not-public")
        for one in ("192.0.0.9", "192.0.0.10", "239.255.255.250"):
            self.assertEqual(self.refusal(one), "not-public")

    def test_the_addresses_beside_the_blocks_are_taken(self):
        for one in ("1.0.0.0", "9.255.255.255", "11.0.0.0", "100.63.255.255", "100.128.0.0", "126.255.255.255", "128.0.0.0", "172.15.255.255", "172.32.0.0",
                    "192.0.1.0", "192.0.3.0", "192.167.255.255", "192.169.0.0", "198.17.255.255", "198.20.0.0", "223.255.255.255"):
            self.assertEqual(channel.choose([one]), one)

    def test_the_first_one_counts_and_repeats_do_not(self):
        self.assertEqual(channel.choose(["5.6.7.8", "1.2.3.4", "5.6.7.8"]), "5.6.7.8")
        self.assertEqual(self.refusal(), "no-address")
        for odd in ("", "1.2.3", "::1", "1.2.3.4.5", "cache.g2ctl.test"):
            self.assertEqual(self.refusal(odd), "failed")

    def test_the_resolver_is_asked_once_for_the_whole_name(self):
        rows = [(2, 1, 6, "", ("5.6.7.8", 443)), (2, 1, 6, "", ("1.2.3.4", 443))]
        with mock.patch.object(channel.socket, "getaddrinfo", return_value=rows) as asked:
            self.assertEqual(channel.look_up("cache.g2ctl.test"), ["5.6.7.8", "1.2.3.4"])
        asked.assert_called_once_with("cache.g2ctl.test.", 443, channel.socket.AF_INET, channel.socket.SOCK_STREAM, channel.socket.IPPROTO_TCP)

    def test_the_port_is_that_of_https(self):
        with mock.patch.object(channel.socket, "socket") as made:
            made.return_value.getsockopt.return_value = 0
            channel.dial(Script(), "1.2.3.4")
        made.return_value.connect.assert_called_once_with(("1.2.3.4", 443))


class Line(unittest.TestCase):
    def test_only_fixed_words_and_numbers_pass(self):
        self.assertEqual(channel.read_report(GOOD.encode(), False)["hosts"], "2")
        cut = "outcome=cut-short reason=Body http=200 framing=length " + NONE
        self.assertEqual(channel.read_report(cut.encode(), False)["outcome"], "cut-short")
        self.assertEqual(channel.read_report(cut.encode(), True)["outcome"], "broken")
        bad = [
            "", "\n", GOOD[:-1], GOOD + "\n", GOOD + GOOD, "x" + GOOD, GOOD.replace("hosts=2", "hosts=192.0.2.10"), GOOD.replace("hosts=2", "hosts=-"),
            GOOD.replace("reason=-", "reason=Secret"), GOOD.replace("outcome=answer", "outcome=secret"), GOOD.replace("http=200", "http=2000"),
            cut.replace("hosts=-", "hosts=0"), cut.replace("Body", "NoPong"), GOOD.replace("gnutella2", "gnutella"), GOOD.replace("200", "２００"),
        ]
        for line in bad:
            with self.subTest(line), self.assertRaises(End) as caught:
                channel.read_report(line.encode(), False)
            self.assertEqual((caught.exception.outcome, caught.exception.reason), ("failed", "engine"))

    def test_the_words_are_those_of_the_engine(self):
        def names(file, kind):
            text = (HERE.parent / file).read_text()
            body = re.search(r"pub enum %s \{\n(.*?)\n\}" % kind, text, re.S)[1]
            return set(re.findall(r"^    ([A-Z]\w*),$", body, re.M))

        ours = set().union(*(channel.WORDS[one] for one in ("refused", "malformed", "unsupported", "limit")))
        self.assertEqual(ours, names("gwc.blood", "Reason") | names("gwc_http.blood", "Fault"))


class Limits(unittest.TestCase):
    def test_the_time_counts_from_the_start_of_the_process(self):
        before = {one: signal.getsignal(one) for one in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        guard = channel.Guard()
        signal.set_wakeup_fd(-1)
        for one, handler in before.items():
            signal.signal(one, handler)
        os.close(guard.woken)
        os.close(guard.bell)
        self.assertLess(guard.start, BEGAN)
        self.assertGreater(guard.start, BEGAN - 5)
        self.assertAlmostEqual(guard.until - guard.start, 15)

    def test_a_crash_leaves_no_dump(self):
        child = os.fork()
        if not child:
            try:
                channel.no_dumps()
                os.abort()
            finally:
                os._exit(1)
        status = os.waitpid(child, 0)[1]
        self.assertEqual((os.WTERMSIG(status), os.WCOREDUMP(status)), (signal.SIGABRT, False))


class Handshake(unittest.TestCase):
    def test_nothing_less_than_a_checked_certificate_is_asked_for(self):
        context = channel.trust(channel.SYSTEM_ROOTS)
        self.assertEqual(
            (context.verify_mode, context.check_hostname, context.minimum_version, context.hostname_checks_common_name, context.keylog_filename),
            (ssl.CERT_REQUIRED, True, ssl.TLSVersion.TLSv1_2, False, None),
        )

    def test_a_protocol_that_was_not_offered_is_refused(self):
        class Wrapped(Tls):
            closed = False

            def do_handshake(self):
                pass

            def selected_alpn_protocol(self):
                return "h2"

            def close(self):
                self.closed = True

        tls = Wrapped()
        context = type("Context", (), {"wrap_socket": lambda *_, **__: tls})()
        with self.assertRaises(End) as caught:
            channel.secure(Script(), None, context, "a")
        self.assertEqual((caught.exception.reason, tls.closed), ("alpn", True))


class Attempt(unittest.TestCase):
    """The whole way of the channel, up to where it has to stop."""

    def fetch(self, dial):
        guard = type("Guard", (), {"wait": lambda _, read=(), write=(): select.select(read, write, [], 10)})()
        names = []
        route = channel.Route("cache.g2ctl.test", lambda name: names.append(name) or ["5.6.7.8", "1.2.3.4"], dial, channel.SYSTEM_ROOTS)
        with self.assertRaises(End) as caught, mock.patch.object(channel.subprocess, "Popen") as engine:
            channel.fetch(guard, route, "engine", {})
        engine.assert_not_called()
        self.assertEqual(names, ["cache.g2ctl.test"])
        return caught.exception.outcome, caught.exception.reason

    def test_after_a_failed_connection_no_other_address_is_tried(self):
        asked = []

        def dial(_, address):
            asked.append(address)
            raise End("failed")

        self.assertEqual(self.fetch(dial), ("failed", "-"))
        self.assertEqual(asked, ["5.6.7.8"])

    def test_before_the_certificate_only_the_handshake_goes_out(self):
        ours, theirs = channel.socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        ours.setblocking(False)
        theirs.sendall(b"this is no TLS")
        self.assertEqual(self.fetch(lambda *_: ours), ("failed", "protocol"))
        sent = theirs.recv(65536)
        # One record of the handshake, and after that at most one that tells of the mistake.
        size = 5 + int.from_bytes(sent[3:5], "big")
        self.assertEqual((sent[0], sent[5]), (22, 1))
        self.assertIn(sent[size:size + 1], (b"", b"\x15"))
        self.assertLessEqual(len(sent) - size, 7)

    def test_the_text_of_a_failed_resolver_is_not_told(self):
        with tempfile.TemporaryDirectory() as place:
            client = [sys.executable, "-I", str(HERE / "lab_client.py"), "engine", "system", str(pathlib.Path(place, "calls")), "fails"]
            done = subprocess.run(client, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False)
        self.assertEqual((done.returncode, done.stdout), (1, b""))
        self.assertRegex(done.stderr, rb"\Aphase=resolve outcome=failed reason=-( [a-z_]+=[0-9-]+)+\n\Z")


if __name__ == "__main__":
    done = unittest.main(exit=False).result
    written = len(re.findall(r"^    def test_", pathlib.Path(__file__).read_text(), re.M))
    if len(sys.argv) == 1 and (done.testsRun != written or done.skipped):
        sys.exit(f"{written} tests are written here, {done.testsRun} ran and {len(done.skipped)} of them were skipped")
    if not done.wasSuccessful():
        sys.exit(1)
    if len(sys.argv) == 1:
        print(f"channel_tests: all {written} tests ran")
