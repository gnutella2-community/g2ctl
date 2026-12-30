# Research

**Status.** The first experiment is done, with [synthetic results](#results-m1) only. Nothing else on this page is implemented.

## Questions

1. **Can Blood handle the two encodings of the same G2 ping and keep their original form?** A reader should give both the same meaning and still know which bytes it read.
2. **Do the build and the tests stay reproducible after a coding agent changes the code?** From a clean clone of the changed commit, `mise install --locked github:anomalyco/blood` and `scripts/verify.sh` should pass, with the compiler pin and `mise.lock` unchanged unless the change was about them.

## First experiment

It is offline and uses only these synthetic byte strings:

| Message | Length field omitted | Length field of one zero byte |
|---|---|---|
| `/PI` (ping) | `08 50 49` | `48 00 50 49` |
| `/PO` (pong) | `08 50 4F` | `48 00 50 4F` |

The first byte is the control byte. Its top two bits give the size of the length field, and the next three give the size of the name, less one. `08` therefore means no length field and a name of two bytes. `48` means a length field of one byte and a name of two bytes.

### Source

The strings are the claims F2 and F3 of the [Gnutella2 Protocol Reference](https://github.com/gnutella2-community/gnutella2-spec), compared on 2026-12-30:

- Revision: commit `12672e51edcd63ae82279a0f7b58e2b990bb383e`.
- Page: [`specifications/framing.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/framing.md#the-bytes-of-an-empty-ping-and-pong), section *The bytes of an empty ping and pong*.
- Fixtures: [`tests/framing.json`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/framing.json), entries `F2-PI`, `F2-PO`, `F3-PI` and `F3-PO`.

All four strings agree with that revision. The reference is a working draft that claims no authority over any client. If a later revision differs, record the disagreement here and leave the reference to its own process.

### Criterion

The experiment succeeds when, for `/PI` and for `/PO`:

- both strings give the same name, no children and an empty payload;
- the result records the size of the encoded length field, zero bytes or one, so that the two forms stay distinct;
- writing the result back gives the original bytes.

It must also cover:

- **Truncated input.** Each string cut short at every position, down to empty input, gives a clear error, never a packet.
- **Resource limits.** The size of the input and the declared length have limits, checked before any memory is reserved for them.

### Results (M1)

**Method.** The tests came first and take their expected bytes from the fixtures, never from the encoder. The codec in [`packet.blood`](../packet.blood) reads the control byte and the fields. It keeps the message and the form of the length field, and drops the input. The encoder builds the bytes from those two fields. `scripts/verify.sh` runs the tests and the built program.

**Result.** Each form gave the expected fields and its own bytes again:

| Fixture | Input | Name | Length field | Rebuilt |
|---|---|---|---|---|
| F2-PI | `08 50 49` | `/PI` | 0 bytes | `08 50 49` |
| F3-PI | `48 00 50 49` | `/PI` | 1 byte | `48 00 50 49` |
| F2-PO | `08 50 4F` | `/PO` | 0 bytes | `08 50 4F` |
| F3-PO | `48 00 50 4F` | `/PO` | 1 byte | `48 00 50 4F` |

- The two forms of a message are equal in meaning and differ as packets. Changing only the length field turns one form into the other.
- Every proper prefix of the four strings, the empty one included, is refused as truncated.
- Of all strings of up to four bytes over a set of 16 byte values, only the four forms are read.
- Input over four bytes is refused before it is converted or read. The declared length never sets the size of an allocation: any length other than zero is refused.

**Two kinds of refusal.** The reader stops at the first problem and names it.

- *Invalid* means that the layout in the reference does not allow what it met: a packet that ends early, a control byte of zero, or a zero byte in the name.
- *Outside this experiment* means that it met something that it does not read, such as a flag, a body or another name. It does not check the rest, so the packet can also be incomplete. Bytes after the packet are in this group, because a stream can carry one packet after another.

**What Blood was like to use**, version 0.0.26:

- The two-part model fits in two enums and a struct, so a packet with a child or a payload cannot be built.
- A bounds check stopped an early version of the reader on `48 00 50`, with the line and the index. The mistake was in the reader, not in Blood.
- `catch` needs the full name of an error type, where `match` and `fail` take the short form. The compiler's message said so.
- `blood lint` warned about code that no command used yet, and about a text function that a wrong byte could stop. Both warnings were useful.
- The ownership checker refused a borrowed text passed to a function that takes `str` and returns a copy of it. Declaring the parameter as `view str` was enough. Whether the refusal is intended was not checked.
- No confirmed compiler defect was found.

**Limits.** These results are synthetic expectations about one small program. They show nothing about another client, and they do not show that g2ctl conforms to Gnutella2. The first question has an answer for the empty ping and pong only. For the second question this is one case: a coding agent wrote the change, and its pull request records the check from a clean clone.

### Three kinds of evidence

Keep these apart in code, tests and reports:

| Kind | What it can show | Example |
|---|---|---|
| Synthetic expectation | That g2ctl does what this plan says | The four strings above |
| Observation of an independent client | What one build did in one run | [Run 1](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/run-1.md) of the reference |
| Statement of a specification | What a document says, at a given revision | The claims of the reference and the wiki that it cites |

A passing test of g2ctl is evidence of the first kind only. It says nothing about another client.

## Deferred

A general packet codec, handshakes, GWebCache, UDP, searches, transfers and tests on a public network. Each needs a plan of its own.
