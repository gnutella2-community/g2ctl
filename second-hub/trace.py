"""Writes down which connections one process starts, and how the system says that they ended.

usage: python3 -I second-hub/trace.py PID

It follows the system calls of a process that runs already, with ptrace, and prints one line of
JSON for each of these, when it returns: `bind` and `connect` with the address, a `getsockopt` that
asks for the error of a socket, and for a socket that one of the others had, how much a call to send
gave to the system, and its `close`. It prints
`ready` first, so the process can be kept waiting until then. It reads no other data of the process,
and above all no byte that the process sends or receives. It ends with the process.

A connection that is in progress has the result -115 (EINPROGRESS), which is no refusal: the error
of the socket says later how it ended. A packet that the kernel sends again is no call.

Only the standard library is used. It knows the numbers of Linux on x86-64 and refuses any other
system. It sees threads and children of the process too, and no input that goes around system calls.
"""

import ctypes
import errno
import json
import os
import platform
import signal
import socket
import struct
import sys
import time

SEIZE, INTERRUPT, SYSCALL, GET_SYSCALL_INFO = 0x4206, 0x4207, 24, 0x420E
# Stops for system calls are marked, new threads and children are followed, and the process does
# not outlive its tracer.
OPTIONS = 0x1 | 0x2 | 0x4 | 0x8 | 0x100000
WALL = 0x40000000
CLOSE, CONNECT, BIND, GETSOCKOPT, IO_URING_SETUP = 3, 42, 49, 55, 425
# write, writev, sendto and sendmsg.
SENDS = 1, 20, 44, 46
SOL_SOCKET, SO_ERROR = 1, 4

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p
libc.ptrace.restype = ctypes.c_long


def ptrace(request, pid, address=0, data=0):
    ctypes.set_errno(0)
    result = libc.ptrace(request, pid, address, data)
    if result < 0:
        raise OSError(ctypes.get_errno(), f"ptrace {request:#x}: {os.strerror(ctypes.get_errno())}")
    return result


def memory(pid, address, size):
    with open(f"/proc/{pid}/mem", "rb", 0) as file:
        file.seek(address)
        return file.read(size)


def address_of(pid, pointer, size):
    data = memory(pid, pointer, min(size, 28))
    family = struct.unpack_from("=H", data)[0]
    if family == socket.AF_INET:
        return [socket.inet_ntoa(data[4:8]), struct.unpack_from("!H", data, 2)[0]]
    return [f"family {family}", 0]


def call_info(pid):
    """Whether this stop is an entry or an exit, and the number and arguments, or the result."""
    buffer = ctypes.create_string_buffer(88)
    ptrace(GET_SYSCALL_INFO, pid, len(buffer), ctypes.addressof(buffer))
    if buffer.raw[0] == 1:
        number, *arguments = struct.unpack_from("=7Q", buffer.raw, 24)
        return "entry", number, arguments
    return "exit", struct.unpack_from("=q", buffer.raw, 24)[0], None


def say(**what):
    print(json.dumps({"at": time.monotonic(), **what}), flush=True)


def returned(pid, number, arguments, result, known):
    fd = ctypes.c_int(arguments[0]).value
    if number in (BIND, CONNECT):
        known.add(fd)
        say(call="bind" if number == BIND else "connect", fd=fd, to=address_of(pid, arguments[1], arguments[2]), result=result)
    elif number == GETSOCKOPT and arguments[1:3] == [SOL_SOCKET, SO_ERROR]:
        say(call="error", fd=fd, result=result, error=struct.unpack("=i", memory(pid, arguments[3], 4))[0] if result == 0 else None)
    elif number in SENDS and fd in known:
        say(call="send", fd=fd, result=result)
    elif number == CLOSE and fd in known:
        known.discard(fd)
        say(call="close", fd=fd, result=result)
    elif number == IO_URING_SETUP:
        say(call="io_uring", fd=-1, result=result)


def main():
    if platform.machine() != "x86_64" or sys.platform != "linux" or len(sys.argv) != 2:
        sys.exit("trace: needs one process identifier, on Linux on x86-64")
    first = int(sys.argv[1])
    ptrace(SEIZE, first, 0, OPTIONS)
    ptrace(INTERRUPT, first)
    entries, known, living = {}, set(), {first}
    while living:
        pid, status = os.waitpid(-1, WALL)
        if os.WIFEXITED(status) or os.WIFSIGNALED(status):
            living.discard(pid)
            continue
        if pid == first and not entries.get("said"):
            entries["said"] = True
            say(call="ready", fd=-1, result=0)
        living.add(pid)
        stop, event, deliver = os.WSTOPSIG(status), status >> 16, 0
        try:
            if stop == signal.SIGTRAP | 0x80:
                kind, number, arguments = call_info(pid)
                if kind == "entry":
                    entries[pid] = number, arguments
                elif pid in entries:
                    returned(pid, *entries.pop(pid), number, known)
            elif not event:
                deliver = stop
            ptrace(SYSCALL, pid, 0, deliver)
        except OSError as error:
            if error.errno != errno.ESRCH:
                raise


if __name__ == "__main__":
    main()
