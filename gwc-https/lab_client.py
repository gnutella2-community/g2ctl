"""Runs channel.py against the test server of lab.py, and nothing else.

usage: python3 -I gwc-https/lab_client.py ENGINE ROOTS CALLS [ADDRESS=PORT...]

The resolver is a list: it gives these addresses, in this order, and asks nobody. The word `hangs`
in their place makes it wait forever, and `fails` makes it fail. An address only names a port:
every connection goes to that port of 127.0.0.1, whatever the address is. Each call of the two is
written to the file CALLS.
"""

import sys

sys.dont_write_bytecode = True
# First, because it clears the environment before anything loads OpenSSL.
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("channel", pathlib.Path(__file__).resolve().parent / "channel.py")
channel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(channel)

import time

NAME = "cache.g2ctl.test"


def main(engine, roots, calls, *places):
    ports = dict(place.split("=") for place in places if "=" in place)

    def note(text):
        with open(calls, "a", encoding="ascii") as file:
            file.write(text + "\n")

    def look_up(name):
        note(f"look up {name}")
        if "hangs" in places:
            time.sleep(3600)
        if "fails" in places:
            raise OSError("SECRET-RESOLVER-TEXT")
        return list(ports)

    def dial(guard, address):
        note(f"connect {address}")
        return channel.dial(guard, "127.0.0.1", int(ports[address]))

    roots = channel.SYSTEM_ROOTS if roots == "system" else roots
    return channel.run(channel.Route(NAME, look_up, dial, roots), engine)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
