# Research plan

**Status.** Plan only. Nothing on this page is implemented, and there are no results yet.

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
