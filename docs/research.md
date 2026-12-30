# Research

**Status.** Two experiments are done: the [empty ping and pong](#first-experiment) (M1) and the [frame of any packet](#second-experiment) (M2). Their results are synthetic only. The [deferred](#deferred) work is not implemented.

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

## Second experiment

**Question.** Can g2ctl find where one packet ends, rebuild it exactly from its fields, and keep a body that it does not understand?

### Source and vectors

The layout is that of [`specifications/packet-structure.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/packet-structure.md) in the reference, at the same commit as the first experiment, compared on 2026-12-30. It covers the control byte, the size of the length field, the byte order, the name and what the length counts. No disagreement was found.

- **Published:** V1 to V6 in [`tests/packet-structure.json`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/packet-structure.json), and the four forms of the first experiment.
- **Local:** all other bytes in [`frame_tests.blood`](../frame_tests.blood) are synthetic. They were written by hand from the layout or generated in a test, never taken from the writer.

### Design

[`frame.blood`](../frame.blood) has three parts:

| Part | What it does |
|---|---|
| `read_header` | Reads the control byte, the length field and the name. It works when the body has not arrived, and it looks at no byte after the name |
| `read` | Reads exactly one whole packet. The body is opaque, zeros included |
| `write` | Builds the control byte and the length field from the fields, then adds the name and the body |

- **No stored length.** A `Frame` has a body and the width of the length field, and no declared length that could disagree with the body. The writer uses the real size of the body.
- **The form is kept.** The width of the length field, its byte order and the compound flag come back as they were, also a length field that is wider than needed. That g2ctl keeps such a form does not show that another client accepts it.
- **Copies.** The name and the body borrow from the input, and the reader reserves no heap memory. The writer makes one buffer of the size of the packet and copies the name and the body into it. The command line also holds the converted bytes and the text of the answer.
- **The compound flag is not checked against the body.** The outer length alone gives the end of the packet.

Two limits belong to this experiment and not to Gnutella2, whose length field can state 16777215:

- `read` and `write` take a body of at most 65536 bytes.
- `packet inspect` takes a packet of at most 4096 bytes, and checks the size of the text before it converts it.

### Which problem is reported

When a packet has several problems, `read` reports the first in this list. `read_header` stops after the fifth.

| Order | Problem | Kind |
|---|---|---|
| 1 | No bytes | Incomplete |
| 2 | The control byte is zero | Invalid |
| 3 | The reserved bit is set | Outside this experiment |
| 4 | The header is cut short | Incomplete |
| 5 | The name has a zero byte | Invalid |
| 6 | The declared body is over 65536 bytes | Outside this experiment |
| 7 | The body is cut short | Incomplete, with the number of missing bytes |
| 8 | Bytes follow the packet | Not one exact packet, with their number |

A declared length over the limit is therefore refused without waiting for its bytes. `packet inspect` checks its text before all of these. `packet decode` keeps the order and the messages of the first experiment.

`write` refuses a name of zero bytes or more than eight, a zero byte in the name, a length field over three bytes, a body over the limit, a body that does not fit the width of the length field, and fields that would give a control byte of zero.

### Results (M2)

| ID | Input | Result |
|---|---|---|
| V1 | `40 02 41 01 02` | `/A`, header of 3 bytes, body of 2, rebuilt |
| V2 | `44 05 58 40 02 41 01 02` | `/X`, compound, body of 5 bytes, rebuilt |
| V3 | `44 08 58 40 02 41 01 02 00 03 04` | `/X`, compound, body of 8 bytes with its zero, rebuilt |
| V4 | `04 41` | `/A`, compound, no body, rebuilt |
| V5 | `44 0E 58 44 06 42 40 01 43 05 00 06 40 02 41 01 02` | `/X`, compound, body of 14 bytes, rebuilt |
| V6 | `80 2C 01 41` | The header is read and declares 300 bytes. As a packet, 300 bytes are missing |
| V6, big-endian | `82 01 2C 41` | The same values, and the same bytes missing |

- **The end of a packet.** With 299 bytes of body, V6 misses one byte. With 300 it is read and rebuilt, in both byte orders. With 301 there is one byte too many.
- **Large lengths.** A body of 65536 bytes is read and rebuilt in both byte orders. A header that declares 16777215 bytes is read, and `read` refuses the packet for its limit.
- **Every published packet cut short,** at every position, is incomplete.
- **An opaque body.** `44 01 58 FF` has the compound flag and a body that is not a whole child. Its outer length is right, so it is read and rebuilt.
- **Written from fields.** V1, V2, V4 and one form of the ping were built without the reader and gave the published bytes. Changing one byte of a body changed that byte of the output and no other.
- **The first experiment is unchanged.** Its tests of the codec pass as they were, and `packet decode` still refuses V1.

**What Blood was like to use**, version 0.0.26:

- A struct can borrow from the input without lifetime syntax. The compiler refused a frame that outlived its bytes, and a write to the bytes while a frame still borrowed them.
- The type of such a field matters. A function could not return `input[a..b]` in a field of type `view [u8]`, but could in a field of type `[u8]`, which is already a view. The message pointed at the borrow and not at the type:

  ```text
  pub struct Refused { pub name: view [u8] }
  pub fn refused(input: [u8]) -> Refused { Refused { name: input[1..2] } }     // view_escapes

  pub struct Accepted { pub name: [u8] }
  pub fn accepted(input: [u8]) -> Accepted { Accepted { name: input[1..2] } }  // passes
  ```

- `@derive(Show)` does not work on a struct with a `[u8]` field. `blood lint` said so, and `blood test` did not.
- `@budget(max_heap_allocs: 0)` turned "the reader reserves no heap memory" into a test. The test failed when a deliberate defect made the reader copy its input to the heap.
- No confirmed compiler defect was found.

**Limits.** These are synthetic expectations about one program, as in the first experiment. They show nothing about another client. A compound packet that `packet inspect` reads can still have a body that does not hold children as the layout describes.

### Open for the next experiment

- Read the children of a compound packet, with a limit on their depth and number, and find the zero byte that ends them.
- Decide what to do with a compound packet whose body does not start with a child.
- Decide whether a rebuilt packet keeps a zero byte that ends the children when no payload follows, since the reference allows both forms.

## Three kinds of evidence

Keep these apart in code, tests and reports:

| Kind | What it can show | Example |
|---|---|---|
| Synthetic expectation | That g2ctl does what this plan says | The byte strings above |
| Observation of an independent client | What one build did in one run | [Run 1](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/run-1.md) of the reference |
| Statement of a specification | What a document says, at a given revision | The claims of the reference and the wiki that it cites |

A passing test of g2ctl is evidence of the first kind only. It says nothing about another client.

## Deferred

The children and the payload of a packet, the meaning of any packet other than the empty ping and pong, handshakes, GWebCache, UDP, searches, transfers and tests on a public network. Each needs a plan of its own.
