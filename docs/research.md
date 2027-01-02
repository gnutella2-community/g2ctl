# Research

**Status.** Twenty-four experiments are done: the [empty ping and pong](#first-experiment) (M1), the [frame of any packet](#second-experiment) (M2), the [packets inside a packet](#third-experiment) (M3), the [generated tests](#fourth-experiment) (M4), the [simulated session](#fifth-experiment) (M5), the [session over TCP on one computer](#sixth-experiment) (M6a), the [session with one real hub](#seventh-experiment) (M6b), the [first ping and the length of that session](#eighth-experiment) (M6c), the [children of the `/LNI`](#ninth-experiment) (M7b), the [address of a leaf that listens](#tenth-experiment) (M7c), the [datagrams of that leaf](#eleventh-experiment) (M8a), the [packets in several parts](#twelfth-experiment) (M8b), the [parts that the leaf sends](#thirteenth-experiment) (M8c), the [compressed packets](#fourteenth-experiment) (M8d), the [answers of a web cache](#fifteenth-experiment) (M9a), the [request for one over HTTP](#sixteenth-experiment) (M9b), the [way from the answer to a session](#seventeenth-experiment) (M9c), the [answers in chunks](#eighteenth-experiment) (M9d.1), the [request over TLS](#nineteenth-experiment) (M9d.2), the [order of several hubs](#twentieth-experiment) (M10a), the [way from a refused connection to a second hub](#twenty-first-experiment) (M10b), the [way on after a refusal in the handshake](#twenty-second-experiment) (M10d), the [refusal that the leaf sends](#twenty-third-experiment) (M10e) and the [stop between two hubs](#twenty-fourth-experiment) (M10f). The results of the first six and of the last fifteen are synthetic only. The seventh, eighth and ninth are observations of one client. The [deferred](#deferred) work is not implemented.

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

## Third experiment

**Question.** Can g2ctl tell the children, the zero byte that ends them and the payload apart at every level of a packet, and rebuild the original bytes, with bounded memory and depth?

### Source and vectors

The source is the same revision of the reference as before, `12672e51edcd63ae82279a0f7b58e2b990bb383e`, which was still the latest on 2026-12-30:

- [`specifications/packet-structure.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/packet-structure.md), claims H2 and H4 to H8, for the children, the zero byte and the payload;
- [`specifications/data-types.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/data-types.md), claim H1, for the byte order;
- V1 to V5 in [`tests/packet-structure.json`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/packet-structure.json), and F2 to F4 in [`tests/framing.json`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/framing.json), with the tree of each.

No disagreement was found. The other bytes in [`tree_tests.blood`](../tree_tests.blood) are synthetic, with invented names.

### How a body is read

| Body | Result |
|---|---|
| Empty | No children and no payload. The compound flag is kept, as in V4 |
| Not empty, compound flag clear | The whole body is payload, also when it has zeros or looks like packets |
| Not empty, compound flag set | At least one whole child. A body that starts with a zero byte is refused, and is not taken as payload |
| A child ends where its parent ends | No zero byte and no payload |
| A zero byte where the next child would start | That one byte ends the children. All bytes after it are payload, more zeros included. The byte is kept when no payload follows |

- **Boundaries.** The header and the body of a child are read in what is left of the body of its own parent. The reader goes from one child to the next by their lengths, and does not search for a zero byte.
- **Byte order.** The first packet gives the order of every length field in the tree. The reference gives every length the order of the outermost packet, so the flag of a child does not change how its length is read. Each node keeps its own flag, and the writer restores it.
- **Names.** Unknown and repeated names are kept, in their order. The position in the tree tells two children with the same name apart.

### Design

[`tree.blood`](../tree.blood) uses the frame reader of the second experiment for the root and for each child. A tree is one list of nodes in the order of their headers. A node has its depth, the form of its header, whether a zero byte ends its children, and its payload.

- **No length, offset or number of children is stored.** `layout` works them out from the nodes, from the last to the first, so they cannot disagree with the content. The writer and the command line use the same function.
- **No recursion.** The reader and the writer each keep a list of the packets that are still open, 17 at most.
- **The writer uses only the nodes.** It never copies the body of a compound packet as a whole. It refuses nodes that would read back differently, such as a payload after children without the zero byte between them. A length field that has become too small is an error and is not widened.

Two more limits belong to this experiment and not to Gnutella2. The reader checks them before it adds a node, and the writer before it reserves memory:

- at most 16 levels under the root, which has depth 0;
- at most 1024 packets in one tree, the root included, counted over all branches.

### Which problem is reported in a tree

The frame of the root is read first, with the [order of the second experiment](#which-problem-is-reported). The reader then goes through the packets in the order of the input and stops at the first problem. At the place of one child, the order is:

1. a zero byte before any child of this parent;
2. a depth over the limit;
3. a number of packets over the limit;
4. the frame of the child, with the order of the second experiment.

Each error has an offset in bytes, counted from zero. It is where the packet with the problem starts:

- For a packet that is cut short, it is the start of that packet and not the place where the bytes end.
- For a limit, it is the start of the first packet over it.
- For a zero byte before any child, and for bytes after the root, it is where a packet would start.

### Results (M3)

V5 gives these nodes. The names, the nesting and the payloads agree with the tree in the reference. The offsets and the zero byte were counted by hand from the bytes. The tests check all of them, apart from rebuilding the bytes:

| Packet | Offset | Children | Zero byte | Payload |
|---|---|---|---|---|
| `/X` | 0 | 2 | No | None |
| `/X/B` | 3 | 1 | Yes | `06` |
| `/X/B/C` | 6 | 0 | No | `05` |
| `/X/A` | 12 | 0 | No | `01 02` |

These inputs are read and rebuilt:

| Case | Input | Result |
|---|---|---|
| V1 | `40 02 41 01 02` | A with the payload `01 02` |
| V2 | `44 05 58 40 02 41 01 02` | X with the child A, no zero byte |
| V3 | `44 08 58 40 02 41 01 02 00 03 04` | X with the child A, the zero byte and the payload `03 04` |
| V4 | `04 41` | A without children, compound flag kept |
| F4 | `44 07 58 40 04 41 00 00 00 00` | X with the child A, whose payload is four zeros |
| Zero byte at the end | `44 06 58 40 02 41 01 02 00` | As V2, with the zero byte and no payload |
| Two zeros | `44 04 58 04 41 00 00` | The first ends the children, the second is payload |
| Zero inside a child | `44 06 58 40 01 41 00 04 42` | A with the payload `00`, then B |
| Same name twice | `44 04 58 04 41 04 41` | Two children A |
| Big-endian root | `46 05 58 80 00 01 41 AA` | The length of A is 1, its own flag is clear |
| Little-endian root | `44 05 58 82 01 00 41 AA` | The length of A is 1, its own flag is set |

These have a whole frame, so `packet inspect` reads them, and `packet tree` refuses them:

| Case | Input | Problem |
|---|---|---|
| Zero byte first | `44 01 58 00` | No child, at offset 3 |
| Child cut short | `44 03 58 40 01 41` | One byte missing from A, at offset 3 |
| Child past its parent | `44 08 58 44 03 42 40 01 43 04 41` | One byte missing from C, at offset 6. The next byte is outside B |

- **Limits.** Trees with 15 and 16 levels under the root are read, and one with 17 is refused. Trees with 1023 and 1024 packets over three branches are read, and one with 1025 is refused.
- **A changed payload.** With the payload of C in V5 changed from `05` to `05 07`, the lengths of C, B and X become 2, 7 and 15, and A is unchanged.
- **Memory.** The reader took two to ten heap allocations, ten for 1024 packets, where the list of nodes grows as they are found. The writer took six, for one packet and for 1024. The numbers were measured with Blood's allocation budgets, and a test keeps the largest ones. The reader does not copy names or payloads. The frame reader still makes no heap allocation.
- **The first two experiments are unchanged.** Their tests pass as they were.

**What Blood was like to use**, version 0.0.26:

- A list of nodes that borrow from the input needed no annotation, also when the code changes a node after it is in the list.
- The length of a fixed array must be a written number. A named constant is refused, so the arrays for each depth are vectors, which cost three of the writer's six allocations.
- `blood lint` found a function that only tests still used after a change. The change was corrected, not the lint rule.
- No confirmed compiler defect was found.

**Limits.** These are synthetic expectations about one program. They do not show which of these forms another client writes or accepts.

## Fourth experiment

**Question.** Which errors of structure, length or kept bytes do generated tests tell apart that the examples of the first three experiments do not? Can a failure be repeated and made smaller with the pinned compiler?

The program did not change. The source is still the revision of the reference that the third experiment names. Everything is in [`properties_tests.blood`](../properties_tests.blood).

### Method

Blood 0.0.26 has what this needs. A test with the parameters `(seed: u64, mut t: std.Tape)` draws its choices from `t`. The seed decides every draw, so a case can be repeated. The tests use no clock, network or system randomness.

There are three kinds of input:

- **Packets that are valid by construction.** A test draws a description, which is a tree of names, flags, sizes and payloads. A builder in the test gives its bytes, and the node, offset and body length expected of each packet. The builder shares no code with the program. It joins finished children and does arithmetic, where the program has a flat list and shifts bits. One test checks it on V5. A valid packet that is not read is a failure.
- **One change to a valid packet**, with the result known before the program runs.
- **Short byte strings** that can be a packet or not. There is no independent expectation for them, so only P1 and P2 use them, and those check that the readers and writers agree with each other.

The seed also picks one of eight shapes for a valid packet, so any eight seeds in a row have all of them. A test counts 23 features over the seeds 0 to 63, such as a body of 255 or of 256 bytes, or a length two levels down that its own flag would misread. It fails if one never appears. No case is discarded: the generators build only cases that a property can use.

### Properties

| | Property | Input |
|---|---|---|
| P1 | What `frame.read` or `tree.read` accepts, its writer gives back byte for byte | Valid packets, byte strings |
| P2 | A tree is also a frame, and a ping or pong of the first experiment is also both. A frame that is refused is refused as a tree for the same reason | Byte strings |
| P3 | The nodes have the depth, name, flags, width, zero byte and payload of the description, in its order | Valid packets |
| P4 | `layout` gives the offsets and lengths of the builder. The children, the zero byte and the payload fill each body, with no gap or overlap | Valid packets |
| P5 | A zero byte added or removed after the last child, without a payload, changes only that field, the lengths around it and the bytes | One change |
| P6 | The byte-order flag of a descendant with a length of 258 to 509 changes one byte and no boundary | One change |
| P7 | A payload with another byte moves nothing. One byte more lengthens only the packets around it and moves only what comes after. A length field that is too small is refused at its own packet | One change |
| P8 | Each proper prefix, and added bytes, are refused with the right count. A child that passes the end of its parent is refused at its own offset, while `frame.read` accepts the whole | One change |

### Run it

`blood test`, and so `scripts/verify.sh`, runs the nine generated tests on the seeds 0 to 7. That is 72 cases. The limits of 65,536 bytes, 16 levels and 1024 packets stay with the examples of the earlier experiments.

The longer run has 20,000 seeds, 180,000 cases, and took about a minute:

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test properties_tests.blood --engine native --seeds 0:20000
```

The variable makes Blood run every test, also one with a stored result.

### Results (M4)

**No defect was found in g2ctl.** All properties hold on the seeds 0 to 19,999. One property failed at first, because of an error in its generator: it filled a body before it chose the width of a length field inside it. The generator was corrected.

A run of 2000 seeds, counted apart, gave 2000 different valid packets of 3 to 555 bytes, with 10,281 nodes. The 32,000 byte strings of the same seeds had 19,481 different ones. `frame.read` accepted 22,754 of the 32,000, `tree.read` 13,775 and `packet.decode` 7973.

**Deliberate defects.** Ten defects were chosen before any of them was run. Each was put alone in a copy of the program that still compiled. The 85 tests of the first three experiments and the generated tests, on the seeds 0 to 7, then ran apart from each other. "Missed" means that all tests passed.

| Defect | Earlier tests | Generated tests | Properties that fail |
|---|---|---|---|
| The reader loses a zero byte that no payload follows | Found | Found | P1, P3, P4, P5, P6, P7 |
| The reader takes the byte order from the child's flag | Found | Found | P3 to P8 |
| The place after a packet with children and a payload is too early | Found | Found | P4, P7 |
| The writer takes the byte order from the node's flag | Found | Found | P1, P5, P6, P7 |
| The reader clears the compound flag of an empty body | Found | Found | P1, P3, P5, P6, P7 |
| Reader and writer both use the child's flag, for lengths of three bytes only | Found | Found | P3 to P8 |
| The writer uses the node's flag from the second level down only | Found | Found | P1, P5, P6, P7 |
| `layout` keeps the number of children of a branch that comes later in the packet | **Missed** | Found | P1, P4 to P7 |
| Below the root, a payload that starts with a zero byte loses it | **Missed** | Found | P1, P3, P4 |
| A child three levels down or more is not held to the end of its parent | **Missed** | Found | P1 and P2 by a trap, P8 |

- For seven defects the two sets overlap. The generated tests add three. Each of these needs a combination that no earlier example has, such as a zero byte at the start of a payload below the root.
- The defect that the reader and the writer share passes P1, because what they read wrong they write back the same. It shows when a packet that is known to be valid is refused.
- P8 missed the last defect at first, because its child was always two levels down. Only a trap under P1 and P2 showed the defect. P8 now goes four levels down. This change came after the first result.
- The table counts ten defects that one author chose. It is no measure of how many other defects the tests would find.

### One failure, from start to end

The defect is the second one that the earlier tests missed. In a copy, replace this line of `tree.blood`:

```text
            nodes[parent.node].payload = input[at + 1..parent.end]
```

with these:

```text
            let skip: u64 = if open.len() > 1 && at + 1 < parent.end && input[at + 1] == 0 { 2 } else { 1 }
            nodes[parent.node].payload = input[at + skip..parent.end]
```

1. **Fail and reduce.** This fails at seed 0 with a packet of 78 bytes, reduced to one of 34:

   ```sh
   mise exec -- blood test -k 'P1, P3' --shrink-probes 5000
   ```

2. **Repeat.** The reduced case fails again. The message names the node and has the bytes, `44 1F 41 40 00 41 44 16 41 …`:

   ```sh
   mise exec -- blood test --engine vm --replay 'bt1_91_g2ctl.properties.P1, P3: a generated packet has the described nodes and its own bytes again_0_3_z7_2_3_z18_3_z8_1_z31'
   ```

3. **Reduce by hand.** Eleven bytes are enough: `44 08 41 44 05 41 40 00 41 00 00`. With the defect, `g2ctl packet tree` ends with an internal error and exit code 1, because the command compares the rebuilt bytes with its input.
4. **Restore the line.** The same replay passes, and `packet tree` reads the eleven bytes and writes them back.

The replay token holds the draws, not the bytes. It is good only for this version of the test and its generators.

### What Blood was like to use for this

These hold for version 0.0.26:

- Seeds, draws, reduction and replay are built in and needed no dependency. A failure prints the command that repeats it.
- Only a failed `assert` or a trap is reduced. An error that leaves the test through `?` is not, so the properties use `assert`.
- Only the VM reduces a case. The native engine gives the seed. It ran 500 seeds in 2 to 2.5 s, against 15 to 16 s for the VM.
- With the usual limit of 192 attempts, the case above only went from 78 bytes to 71.
- The same command run again starts from the reduced case that Blood stored, and does not reduce it further. This is so with a higher limit and with `BLOOD_NO_VERDICT_CACHE=1` too. A new store, with `--db` and an empty directory, starts from the seed again.
- A replay that passes after a correction is reported as `NON-DETERMINISTIC (if code is unchanged)`, with exit code 0. Here the code had changed, so that is the expected result.
- No confirmed compiler defect was found.

**Limits.** The builder and the program were written from the same reading of the reference by the same author, so an error in that reading would pass. The results are synthetic and say nothing about another client.

## Fifth experiment

**Question.** With the same bytes, the same order and the same logical deadlines, does a leaf rebuild the same session when the cuts of the reads and writes change?

This is a simulation. Nothing here opens a connection, and no command of g2ctl uses it.

### Source

The source is still commit `12672e51edcd63ae82279a0f7b58e2b990bb383e` of the reference, the latest on 2026-12-31. Three kinds of expectation stay apart:

| Kind | What it gives |
|---|---|
| Description of the protocol, [`specifications/tcp-connection.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/tcp-connection.md) | Three text blocks, Gnutella2 agreed in both directions, the roles, then packets |
| Published observation, [`tests/run-1.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/run-1.md) | On a connection without compression, a Shareaza hub sent five pings `48 00 50 49`, and a gtk-gnutella leaf answered each with `08 50 4F`. The record has the events and their forms, not the whole stream |
| Choice of this experiment | The text of the blocks, the times, the cuts, the partial writes, every limit and every rule below that is called local |

The blocks are the example of the reference without its compression headers. They keep its documentation addresses and invented names. This leaf answers with `08 50 4F` because this experiment chose that form. Run 1 does not show that every client does.

### Design

| Part | File | Role |
|---|---|---|
| Handshake | [`handshake.blood`](../handshake.blood) | Makes the first and the third block, and checks the second |
| Session | [`session.blood`](../session.blood) | The state of one connection. It could be used with a real transport |
| Simulator | [`session_tests.blood`](../session_tests.blood) | Test code only: a hub that follows a script of literal bytes, the cuts and the logical clock |

The session is a plain state machine. Its caller reports one event at a time: bytes that arrived, bytes that the transport took, the end of the input, an error, a cancellation, or that time passed. The caller then calls `step` until it says `Waiting` or `Ended`, and writes what is pending. One step reads one packet at most.

**Why not typed effects.** Blood can replace a service in a test, and a small trial did this for a transport and a clock without a new capability in `package.blood`. Two things decided against it:

- A layer cannot change a value that it was given. A scripted transport that moves through its script was refused with `layer_captures_borrow`, and needs a `Mutex` or an atomic.
- Code that calls `read` and then `write` fixes their order. This experiment has to put a partial write, a clock change and a read in any order.

| Phase | What happens | Ends on time |
|---|---|---|
| Sending the request | The first block goes out, by the number of bytes that the transport took. What arrives is kept and not read | 4000 ms from the start |
| Waiting for the answer | The second block is collected to its empty line, then checked | 10,000 ms from the last byte of the request |
| Sending the confirmation | The third block goes out. The session is active after its last byte | 4000 ms from the answer |
| Active | Whole packets are read, and each empty ping gets one pong | See below |
| Draining | Nothing more is read. The pending pongs go out, then the session ends | 5000 ms without a byte taken |
| Ended | Every later event changes nothing, and nothing is pending | |

An active session has no deadline when nothing is pending and no packet is incomplete. A packet has 8000 ms from the first byte seen of it, and more bytes do not extend this. A pong has 5000 ms, counted again after each write that takes a byte. A deadline is reached when the time is equal to it.

### Rules

These are local choices.

- **Order of events.** The order in which the caller reports events is their order. A caller that learns several things at once should report them in this order: cancellation, bytes written, bytes read, end of the input, error, time. A write comes before a read because what arrives can be the answer to it. An error comes after both, so that the counts of the result include them.
- **Time.** An event with bytes has the time at which it happened, so no deadline starts from an old clock after a quiet period. Bytes count before the clock in the step that follows them: a packet completed by an event at its deadline, or later, is read, unless an event reported before it already had that time. If two deadlines have passed, the earlier one is the reason.
- **Bytes before the confirmation is out.** Packet bytes in the same read as the answer, or before the last byte of the third block, end the session as early data. The leaf does not keep them for later.
- **End of the input.** Between two packets it is a clean end. Before the session is active, or inside a packet, it is not.
- **Pending pongs.** An end that comes from the input, clean or not, waits for the pongs to earlier pings. An error, a cancellation or a deadline does not wait. The result has the number of bytes that did not go out. If the session was already ending because of a problem in the input, that problem stays the reason.
- **Nothing is lost in silence.** The result also has the number of bytes that the session took and did not use. After a problem, this number depends on how much had arrived.
- **A refusal by this leaf sends nothing.** The reference lets a node refuse in the third block. This leaf only ends the session. Since the [twenty-third experiment](#twenty-third-experiment) one client sends a refusal in one case.

**The answer that this leaf takes.** The reader covers the headers of the example and is no general header parser:

- Lines end with CR LF. Other control characters except a tab, a continued line, and a line without a name and a colon are malformed. Names and known values are read in any case.
- The first line is `GNUTELLA/0.6` and a code of three digits. Any code but 200 is a refusal, and the text after it is not read. Since the [twenty-third experiment](#twenty-third-experiment) a control character in this line, also a tab, makes the block malformed.
- `Accept` must list `application/x-gnutella2`, and `Content-Type` must be it.
- `X-Hub`, or its other name `X-Ultrapeer`, must say `True`. Both names may be there, and must agree. The same holds for the two names of `X-Hub-Needed`, which otherwise changes nothing: a hub that asks for a hub gets a leaf.
- `Accept-Encoding` is passed over, because it only says what the hub can receive. Any `Content-Encoding` is refused, because it says that the hub will send encoded data.

**Packets.** The frame reader of the second experiment finds the end of each packet, and the codec of the first one gets exactly those bytes. A pong gets no answer. Any other whole packet is reported as such, gets no answer, and does not end the session. Its body is not checked. A header that cannot be read ends the session, because the next packet cannot be found.

| Limit | Value | At the limit |
|---|---|---|
| Second block | 4096 bytes | Error |
| Packet, and input kept | 8192 bytes | Error as soon as the header is there |
| Pending output | 512 bytes, or 170 pongs | Reading stops until the transport takes bytes. The input then fills up, and the session takes no more |

The limit of the codec stays 65,536 bytes of body, and that of the command line 4096 bytes.

**Buffers.** The session copies what arrives into one buffer of 8192 bytes, so the caller can use its own again at once. A packet is read in place. What the session keeps from it is its kind and size, never a view, so the used bytes can go when the next ones arrive. After the start, 5000 pings through full buffers took 5000 heap allocations, all of them the pong that `encode` returns.

### Results (M5)

The answer is yes, for the sessions tried here. "The same" means the bytes that reached the hub, the packets in their order, the moment of activation, the end and no bytes left over. The number of reads and writes differs.

| Case | Result |
|---|---|
| Run 1, simulated with 70 s between pings | One handshake, five pings, five pongs, a clean end |
| Five pings in one read | Five pongs in order |
| The answer cut at each of its places, and one byte at a time | The same session |
| Two pings, 8 bytes, in all 128 partitions | 128 times two pongs, 6 bytes |
| Writes of one byte, and writes that take nothing for a while | The same bytes, once each |
| 5000 pings offered at once to a transport that takes nothing | 170 pongs pending and 8192 bytes kept, then all 5000 pongs |

[`handshake_tests.blood`](../handshake_tests.blood) has the answers that are taken and refused. [`stream_tests.blood`](../stream_tests.blood) has the limits, the endings, and each deadline one millisecond before, at and after it.

**A defect that the first tests did not show.** The deadlines first started from the last time that the caller had reported, and only a separate event reported it. A review found that a ping after a quiet minute could then end the session at once, if it came in two reads or its pong was not out yet. The simulator hid this, because it always reported the time before the bytes. With the simulator changed, the Run 1 test failed. Each event with bytes now has its own time. The same review found that the leaf still queued its confirmation for a hub that had closed early.

**P9, generated cuts.** It uses the seeds of the [fourth experiment](#method). The packets are fixed: five pings in both forms, two pongs and two packets that this leaf does not know, in two sends. The seed draws the sizes of the reads and the writes, with up to two writes of nothing in a row. The result is compared with literals, and then with the run in whole blocks. `blood test` runs 8 cases. 20,000 seeds passed on the native engine, with 19,991 different lists of cuts. None was discarded.

**Deliberate defects.** Twelve were chosen before any was run, each alone in a copy that compiled. The tests existed before, and none was added because of the outcome. The counts are from before the correction above. After it, with six more tests, each of the twelve still makes at least one test fail, and the last column is the same:

| Defect | Tests that fail | P9 |
|---|---|---|
| The bytes after the first packet are lost | 12 | Fails |
| The last byte of a partial write is sent again | 8 | Fails |
| Active one byte before the end of the confirmation | 4 | Fails |
| Each part of a packet extends its deadline | 1 | Passes |
| The deadline of the answer stays after the answer | 7 | Passes |
| A deadline is reached one millisecond late | 7 | Passes |
| Used bytes stay in the buffer | 25 | Fails |
| A pong gets a pong | 3 | Fails |
| Pending pongs are dropped at the end of the input | 6 | Passes |
| A ping is dropped when the output is full | 2 | Passes |
| Early data is kept for later | 1 | Passes |
| Pending bytes stay after the end | 2 | Passes |

P9 alone would miss seven. Its session meets no deadline, no early data and no full queue, and its hub closes only after it has every pong.

### Run it (M5)

The smallest scenario is one test:

```sh
mise exec -- blood test session_tests.blood -k 'five pings F3'
```

The longer run of P9 took about three seconds:

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test session_tests.blood -k P9 --engine native --seeds 0:20000
```

### What Blood was like to use for M5

These hold for version 0.0.26:

- `blood lint` reports a public function that only tests use, and has no exception for one place. The functions of the session are therefore private to their namespace, where the tests can still call them. The adapter of the sixth experiment is in the same namespace, so they stayed private.
- `is` binds tighter than `try`, so `if try f() is .Err(e)` needs parentheses. The message was about an unbound name.
- A list of three borrowed texts, built only to loop over them, was refused as a move. Three calls replaced the loop.
- No confirmed compiler defect was found.

**Limits.** The hub and the leaf were written by the same author from one reading of the reference. The simulation shows that this leaf does not depend on the cuts. It does not show that a real hub accepts it, and it is no evidence of interoperability.

### Before a real transport

The [sixth experiment](#sixth-experiment) did what this list asked for. A TCP adapter has to:

- open the connection, and turn non-blocking reads and writes, errors and the end of the input into events, in the order above;
- give each read, write and tick the time of a monotonic clock, and wake up at the session's `deadline`;
- stop asking for input when `receive` takes nothing, so that a full session does not make it spin;
- start on a loopback connection to a test hub, before any other program;
- decide what an idle session does, whether to send a refusal in the third block, and how to treat a hub that sends packets early.

## Sixth experiment

**Question.** Can the session of the fifth experiment run on a real non-blocking TCP socket with Blood 0.0.26, and keep its bytes, the order of its events, its deadlines and its limits, while the command line gets no access to the network?

Two processes on one computer take part: a leaf in Blood and a test hub in Python. The maintainer agreed to this for `127.0.0.1` only.

### Source (M6a)

The reference is still at commit `12672e51edcd63ae82279a0f7b58e2b990bb383e`, looked up on 2026-12-31. The pages on [opening a connection](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/tcp-connection.md), [framing](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/framing.md) and [Run 1](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/run-1.md) are those of the fifth experiment. The forms of the ping and the pong are those of Run 1. The blocks of the handshake are synthetic.

### Isolation

| | Command line | Loopback leaf |
|---|---|---|
| Manifest | [`package.blood`](../package.blood) | [`loopback/package.blood`](../loopback/package.blood) |
| Capabilities | `.Env`, `.Stdio` | `.Env`, `.Stdio`, `.Net`, `.Clock` |
| Built by | `blood build`, CI | [`scripts/build-leaf.sh`](../scripts/build-leaf.sh), never in CI |

`.Env` gives the leaf its one argument, the port. Without `.Net` or `.Clock`, `blood check` refuses its `main` with `service_wiring`, for example "cannot provide `std.sys.Poll`: package does not declare capability `.Net`".

**The compiler does not limit the leaf to this computer.** `.Net` allows any address. The code does the rest: the address is a constant, [`link.blood`](../loopback/link.blood) has no other, and the only argument is a port number. There is no host name to give.

**One copy of the session.** A package reads one directory, and Blood 0.0.26 refuses a symbolic link in it. The script therefore copies the shared sources and the manifest to a temporary directory for each build. The repository has them once.

### Design (M6a)

| Service of Blood | Use |
|---|---|
| `std.sys.Net.connect_start`, `connect_finish` | Start a connection without waiting, then ask how it went |
| `std.sys.Net.send_vectored2`, `recv_upto` | One write and one read, each with the count of bytes. Nothing ready is the error `WouldBlock` |
| `std.sys.Poll` | Wait until the socket can be read or written, with a limit in nanoseconds (`epoll` on Linux) |
| `std.sys.Clock.now` | Monotonic clock |

`Net.send` is not used: on a socket that does not wait, it can send a part and fail without the count.

One turn of the adapter is one wait and what it found, reported in the order of the [fifth experiment](#rules). After each event the session steps until it waits or ends.

- **Connection.** It has 4000 ms. `connect_finish` is asked only when the socket can be written, because before that it finds no error. The session starts after its answer.
- **Waiting.** The limit is the session's deadline, less the time that has passed. With no deadline there is no limit. The adapter asks for readiness to write only with bytes pending, and to read only while it holds no bytes.
- **Reading.** One read takes at most 8192 bytes, all that a session can use. The adapter holds what the session refuses, offers it again after each write, and reads nothing more until it is gone.
- **Errors.** `WouldBlock` and an interruption change nothing. A write that takes nothing without an error counts as an error, because it could repeat forever. After a failed write, the adapter first reads what had arrived. That no more bytes come then says nothing about the hub, so the session gets an error and not the end of the input.
- **Stop.** The leaf stops when its standard input has data or ends. The hub uses this, and a leaf whose hub dies does not stay behind.
- **Closing.** Blood does not compile a path on which the socket is not closed, or is closed twice. The queue has no such check, so a test counts both.

**Decisions left open by the fifth experiment.**

| Case | Choice |
|---|---|
| A quiet active session | No deadline. The hub ends a scenario after 30 s, which is a failure of the test and not a rule |
| The leaf refuses the answer | It closes and sends no third block. The reference allows a refusal there, and this leaf does not send one. The client of the [twenty-third experiment](#twenty-third-experiment) does, in one case |
| Packets before the confirmation is out | Refused as early data, by the order that the leaf sees. TCP does not tell when the hub sent them |

### Results (M6a)

The answer is yes, for this hub and the cases below.

**Over TCP.** The hub is [`loopback/hub.py`](../loopback/hub.py). It has its own literals and compares every byte that it gets, the report of the leaf and its exit code.

| Scenario | Runs | Result |
|---|---|---|
| Right after the confirmation, five pings in one write and the end of the hub's side | 20 of 20 | One activation, exactly 15 bytes `08 50 4F` five times, then the end. Nothing left over |
| Five pings, each byte in a write of its own | 20 of 20 | The same. The leaf waited between 15 and 30 times, so the bytes did arrive in different groups |
| 5000 pings in one write | 1 | 15,000 bytes, then the end |
| Code 503, and an answer without Gnutella2 | 1 each | No third block, and the reason in the report |
| The answer ends after 100 bytes | 1 | `CutShort` with 100 bytes unread |
| A ping, three bytes of another one, then the end | 1 | One pong, then `CutShort` with 3 bytes unread |
| A quiet session is stopped | 1 | `Cancelled` |
| The hub resets a quiet connection | 1 | `Failed` |
| Nobody listens on the port, which the hub holds | 1 | No session, `Connection refused` |
| The hub says nothing | 1 | `TimedOut` after 10.01 s and three waits. 9.9 to 11.0 s is accepted: the leaf starts to count a little before the hub has the whole request, and the computer can be busy |

**With a scripted socket.** The tests in [`link_tests.blood`](../loopback/link_tests.blood) run the same adapter with other services in place of the socket, the queue and the clock. They open no connection and wait for no real time. They force what the runs above did not show:

- writes of one byte, writes that block, a write that takes nothing, an interrupted read;
- a hub that does not read: the session keeps 8192 bytes and 170 pongs, the adapter holds 7512 bytes, and the rest stays in the socket. With 5000 pings, all pongs go out when the hub reads again;
- the last byte of the confirmation and the first ping in one wait, and the same case with that byte missing, which is early data;
- a quiet minute, then a ping in two parts, with its deadline one millisecond before, at and after;
- waits that end early, a clock that is late, stop together with other events, and a connection that never opens.

A wait that nothing can end fails there at once. An adapter that spins fails after a fixed number of waits, or in the tests that count them.

**A separate try, not in the script.** A leaf with a silent hub was suspended and continued five times in the first four seconds. Five waits ended early, and it still gave up after 10.01 s.

**A defect that the first tests did not show.** After a failed write, the adapter took the end of the reads for the end of the input. A reset in the middle of a packet was then reported as a cut packet. The scripted socket hid this, because it gave its error to every operation, and Linux gives it to one. A review found the difference. The script now does as Linux does, and a test has the case.

**Memory.** The adapter holds at most 8192 bytes, besides the 8192 and 512 of the session. In a run with five pings, both and Blood's queue asked for 25,912 bytes in 15 allocations. 5000 pings add one allocation each, the pong that `encode` returns.

**Deliberate defects.** Twelve were chosen before any was run, each alone in a temporary copy that compiled. Over TCP, the two scenarios with five pings ran three times each. The table is from a second run, after the correction above. Its only difference is one more failing test in the first row:

| Defect in the adapter | Scripted tests that fail | Over TCP |
|---|---|---|
| No step after a write | 3 | 5000 pings |
| The refused rest of a read is lost | 2 | 5000 pings |
| A wait without a deadline | 6 | Silent hub, only by the limit of 30 s |
| Readiness to write always asked for | 9 | Silent hub and stop, by the number of waits |
| A partial write counts as whole | 4 | Passes |
| Reading goes on while bytes are held | 3 | Passes |
| Any wake-up means connected | 1 | Passes |
| A failed write hides what had arrived | 1 | Passes |
| The time left is not computed again | 2 | Passes |
| Stop waits for other events | 1 | Passes |
| Reads of half the size | 4 | Passes |
| `WouldBlock` is an error | 1 | Passes |

The real socket finds four. The other eight need an event that this connection did not give, such as a partial write or a wait that ends early, or change nothing that the hub can see. The five pings alone find neither of the first two: the ping came in a later wait than the end of the confirmation.

### Run it (M6a)

```sh
scripts/loopback.sh
```

Python 3 needs only its standard library. The script stops at the first step that fails, and the hub ends the leaf also after a failed comparison.

### What Blood was like to use for M6a

These hold for version 0.0.26:

- Every service that this needed was in the standard library, without `ffi`. The documentation of each operation says what it does on a socket that does not wait.
- Tests can replace `Net`, `Poll` and `Clock`, so the scripted tests run the adapter itself and not a copy with hooks. The replacement had to keep its state behind a `Mutex`, and to write out every operation of `Net` without a default.
- The socket is a linear value. Forgetting to close it does not compile.
- A capability covers a whole service. There is none for one address or for this computer only.
- The text that `Show` gives for an enum has its type in front, `Reason.Closed`. The first run of the hub expected `Closed`, and failed on that text alone.
- No confirmed compiler defect was found.

### Limits (M6a)

- The hub and the leaf come from one author and one reading of the reference. This is no evidence of interoperability.
- One computer, Linux x86-64 under WSL2. Loopback loses nothing and is fast, so a slow or full connection was only forced, never seen.
- If the program was stopped for a while, one wait can find room to write and the rest of a late packet together. The write comes first, with the late time, and the session ends for that packet. This is the order of the fifth experiment, and a test has the case.
- A leaf that closes while the hub still sends can make the system reset the connection, and pongs that the hub has not read can then be lost. The leaf does not wait for the hub to end.
- CI does not run any of this, not even the scripted tests.

### Before another program

This section listed what a run with another program needed: agreement, isolation, other header values and a decision on compression. The [seventh experiment](#seventh-experiment) has them. A refusal in the third block, which one client has since the [twenty-third experiment](#twenty-third-experiment), and a limit for a quiet session were still open.

## Seventh experiment

**Question.** Does a hub that this project did not write accept the leaf of the sixth experiment, keep the session without compression, and send by itself an empty ping that the leaf answers on the same connection?

The hub is Shareaza 2.8.0.0. The maintainer agreed to runs by hand with this one program, isolated on one computer. Nothing here starts one.

### Source (M6b)

The reference is still at commit `12672e51edcd63ae82279a0f7b58e2b990bb383e`, looked up on 2026-12-31. The experiment uses its pages on [opening a connection](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/tcp-connection.md), [keeping connections](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/connections.md), [neighbour information](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/neighbour-information.md) and [the structure of a packet](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/packet-structure.md), and [Run 1](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/run-1.md).

### What the leaf says of itself

It is the leaf of the sixth experiment, with the same session, adapter, capabilities and limits. Only its request changed:

| Header | Test hub | Another program |
|---|---|---|
| `Listen-IP` | A documentation address | Left out: the leaf does not listen |
| `Remote-IP` | A documentation address | `127.0.0.1`, where the leaf sees the hub |
| `User-Agent` | `ExampleLeaf 1.0` | `g2ctl (alpha, unreleased)` |

The wiki says that `Listen-IP` should be there (H2 of the page on opening a connection). Two of the inspected clients also leave it out when they have no address to give (W1, W9). The leaf offers no compression, and it still refuses an answer that announces one.

[`loopback/identity.blood`](../loopback/identity.blood) and [`interop/identity.blood`](../interop/identity.blood) hold the two sets of values of these experiments, and [`scripts/build-leaf.sh`](../scripts/build-leaf.sh) builds the leaf with one of them. The address and the port argument are those of the sixth experiment.

### The laboratory

| | Run 1 of the reference | This experiment |
|---|---|---|
| Hub | Shareaza 2.7.11.10 x64, `v2.7.11.10-previ.15` | Shareaza 2.8.0.0 x64, [`v2.8.0.0-previ.16`](https://github.com/gnutella2-community/Shareaza/releases/tag/v2.8.0.0-previ.16), checked against the SHA-256 of the release |
| Where the hub ran | Windows, with firewall rules | Windows Sandbox, a disposable virtual machine without a network adapter |
| Leaf | gtk-gnutella 1.3.2 | g2ctl, commit `703789caa00173881ff570baab2a525b7f55105d` |
| Where the leaf ran | A Linux network namespace with loopback only | The same |
| Between the two | A TCP relay | A relay through files in a shared folder |

- **Isolation.** Before the hub started, a script in the virtual machine found no adapter that was up, no address other than loopback and no default route, for IPv4 and IPv6. It stops otherwise. The namespace of the leaf and of its end of the relay had only `lo`. The hub did not use the settings or data of the Shareaza installed on the computer, and no step changed the computer's firewall or network settings.
- **The hub.** A new profile without web caches: Gnutella2 only, forced hub, no compression, no UPnP. Port 26346.
- **The relay.** It changes, adds and drops no byte: random bytes came back the same through an echo program first. Before each connection it checked that the port belonged to that Shareaza. It has one destination. It looks for new files, so it adds a delay of up to a few seconds, and the times below are those at the leaf's end.
- **The observer.** The relay recorded each chunk with a monotonic clock. [`interop/observe.py`](../interop/observe.py) reads the record. It takes the three blocks, then goes from packet to packet by their lengths, and does not search for bytes. Its self-test has records with single bytes, joined packets, and a ping inside another packet. It shares no code with g2ctl. After the sessions, a review made its rule for a clear exchange stricter, and the three records gave the same result again. A second reader, the one used for Run 1, found the same packets in each record.

### Expected before the first session

These were written down before the leaf connected. They come from the reference, from the [source of the release](https://github.com/gnutella2-community/Shareaza/blob/v2.8.0.0-previ.16/shareaza/G2Neighbour.cpp) and, for the times of the plain pings, from Run 1:

- the three blocks, then at once `/KHL`, `/LNI`, `/UPROC` and a ping with the compound flag from the hub, which its source shows in `CG2Neighbour::SendStartups`;
- plain F3 pings after about 70 and 140 seconds, each with an F2 pong. Shareaza pings after 70 seconds without a packet, and at least 15 seconds after the ping before (R1 of the page on keeping connections). If it did not take the first pong as a packet, the second ping would come after about 85 seconds;
- the end by the hub after about 180 seconds. The leaf sends no `/LNI`, and Shareaza closes a connection on which none has arrived after three minutes (R1 of the page on neighbour information). So there would be two exchanges, and not the five of Run 1.

### Results (M6b)

The answer is yes, for this hub and these settings, in three sessions of three.

Times are in seconds after the third block. A clock that ran fast probably makes them about 4 % too long, except those of the end, which come from the side of the hub: see [the eighth experiment](#results-m6c).

| | Session 1 | Session 2 | Session 3 |
|---|---|---|---|
| Handshake | Complete, no compression, one activation | The same | The same |
| First packets of the hub: `/LNI`, `/KHL`, `/UPROC`, compound ping | 5.0 | 4.0 | 3.9 |
| First plain ping, F3 | 77.5 | 76.4 | 76.3 |
| Its pong, F2 | 6.2 ms later | 6.0 ms later | 6.4 ms later |
| Second plain ping, F3 | 150.1 | 149.5 | 149.0 |
| Its pong, F2 | 6.9 ms later | 6.9 ms later | 6.7 ms later |
| Other packets of the hub | `/LNI` and `/KHL`, about every 62 | The same | The same |
| End, on the side of the hub | The hub closed 180.0 after it accepted the connection | 180.1 | 180.1 |
| Report of the leaf | 2 pings, 8 other packets, `Closed`, nothing unread or unsent, exit code 0 | The same | The same |
| Left over in the record | Nothing | Nothing | Nothing |

| Level | Evidence | Conclusion |
|---|---|---|
| Transport | TCP connections to the port that the checked process owned | Observed |
| Handshake | Three whole blocks, Gnutella2 both ways, hub and leaf, no encoding | Complete, 3 of 3 |
| Acceptance | The log of Shareaza names `g2ctl (alpha, unreleased)` and says that it accepted it as a shielded leaf. Packets followed | The hub accepted each session |
| Exchange | A plain empty ping of the hub, then an empty pong of the leaf on the same connection, twice in each session | Observed, 6 of 6 |
| Reception | The relay passed all the bytes of the leaf to the hub's socket. The log has no line for a pong | Indirect: from the times, for both pongs |

**What the times say about the pongs.** After the third block the leaf sent nothing but pongs. By its source, Shareaza pings when 70 seconds have passed since the last packet that arrived and 15 since the ping before, and closes after 140 seconds without a packet (R1 of the page on keeping connections).

- Without the first pong, the second ping was due about 15 seconds after the first. It came about 73 seconds after it, and the connection lasted longer than 140 seconds.
- Without the second pong, a third ping was due about 15 seconds after the second. None came in the about 36 seconds that were left.

So a packet of the leaf arrived each time, and it can only have been the pong. This does not show that Shareaza recognised it as a pong: any packet would have had this effect.

**The end.** The time fits the missing `/LNI` (R1 of the page on neighbour information), as expected. The log gives "lack of traffic", the text that Shareaza also has for 140 seconds without a packet, so it does not settle the cause. A run in which the leaf sends an `/LNI` would.

**Only names, sizes, relative times and the forms of the empty pings and pongs are published.** The records stay with the maintainer.

### The first difference

The first ping of the hub is `4C 00 50 49`: empty, with the compound flag. The leaf read it as another packet and did not answer. The limit is in g2ctl: the first experiment takes only the four plain forms, and the wiki says that the flag is ignored on a packet of zero length (H7 of the page on the structure of a packet). The hub kept the session all the same.

The leaf was not changed for this, nor made to send an `/LNI`. Both are in the [eighth experiment](#eighth-experiment).

### Repeat it (M6b)

```sh
python3 -I interop/observe.py --self-test
scripts/build-leaf.sh interop /tmp/g2ctl-interop
```

These two steps are offline. A run also needs the maintainer's agreement, and then:

1. Start the hub where it has no network, with a new profile, and check that before it starts.
2. Start the relay, and check which program owns the port of the hub.
3. Start the leaf with the port of the relay in a namespace with only loopback, for example with `unshare -rn`. Keep its standard input open: input or its end stops the leaf.
4. Stop after five exchanges, or six minutes after the confirmation. Have a longer limit outside.
5. Give the record to `interop/observe.py`. Its first lines say which format it reads.

The scripts for the virtual machine and the relay are not in the repository, because they fit one computer.

### What Blood was like to use for M6b

- An optional header was one `Option<str>`, and the compiler named each place that built an identity.
- The leaf that met a real hub is the one of the sixth experiment. Its adapter needed no change.
- No confirmed compiler defect was found.

### Limits (M6b)

- One release of one client with one set of settings, on one computer, without compression. It is no conformance result, and says nothing about other clients, versions, roles or networks.
- The hub had no other neighbour, no shared files and no address that it could announce.
- The relay adds delays, so the times say nothing about the speed of the hub or the network.
- The hub ended each session after three minutes. A longer one was not seen.
- The installer of Shareaza needs the Visual C++ runtime, which it downloads. Two attempts to prepare the virtual machine failed for this before the hub first started. Then Microsoft's packages were copied in.

## Eighth experiment

The seventh experiment left two questions, and this one keeps them apart:

1. Does the leaf answer the first ping of the hub, which is empty and has the compound flag, without a change to the commands or to the bytes that they keep?
2. With the same answers to pings, does one `/LNI` with a child, sent at the start, let the same release of Shareaza keep the session for more than three minutes?

The maintainer agreed to six runs by hand, in the laboratory of the seventh experiment.

### Source (M6c)

The reference is still at commit `12672e51edcd63ae82279a0f7b58e2b990bb383e`, looked up on 2026-12-31. The release `v2.8.0.0-previ.16` of Shareaza is commit `99e7964a6a800ae0c5df6372a7e4d62fc85dd1e7`, the one that the reference cites.

| Kind | Statement | Source |
|---|---|---|
| Format | On a packet of zero length, the compound flag is ignored | H7 of [the structure of a packet](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/packet-structure.md) |
| Format | `/LNI` has no payload, and its children `NA` and `GU` are required | H1 and H2 of [neighbour information](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/neighbour-information.md) |
| Choice of a program | Shareaza closes a connection on which no `/LNI` with children has arrived for three minutes. One is enough | R1 of the same page, `CG2Neighbour::OnRun` and `CG2Neighbour::OnLNI` |
| Choice of a program | It also closes one on which no packet of any kind has arrived for 140 seconds | R1 of [keeping connections](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/specifications/connections.md), `CNeighbour::OnRun` |

Both checks close with the same text, "lack of traffic", so the log does not say which one it was. The first looks at `/LNI` only, and any packet moves the second.

### The two leaves

| | A, the seventh experiment | B | C |
|---|---|---|---|
| Commit | `703789caa00173881ff570baab2a525b7f55105d` | `f74b9af84b5d4248b8f2bb862c1540aef5e7f620` | `7bec8e87c455294d43c57cb5c0985702752da0c0` |
| First ping of the hub, `4C 00 50 49` | Not recognised | Answered | Answered |
| `/LNI` of the leaf | None | None | One, right after the confirmation |

**B, the ping.** The session reads the meaning of a packet from its header: name `PI` or `PO`, no body, at most one length byte, little-endian. The compound flag does not count. Other flags, wider length fields and packets with a body are what they were. The commands do not change: `packet decode` still takes four forms, and `packet inspect` and `packet tree` give the same bytes back, with the flag.

**C, the `/LNI`.** A leaf with a GUID in its identity sends one `/LNI` as soon as the transport has taken the last byte of the confirmation. The packet waits in the same output as the pongs and before them, so no packet can cut another. The output has one timer, which starts again only when the transport takes a byte. A ping does not move it, and the greeting delays a pong by its 25 bytes at most. Of the two leaves so far, only the one of [`interop/identity.blood`](../interop/identity.blood) has a GUID, an invented one.

**The packet is incomplete, and only for this experiment.** It has the child `GU` and no `NA`. The leaf does not listen, and the reference has no form of the node address for that. A temporary port, the port of the relay or an invented one would say something false. So the result can say how this release treats this packet, and not that the packet is a good `/LNI`.

### Tests (M6c)

- Every control byte for a name of two bytes and without the reserved bit, with four names: only the compound flag stopped making a difference. Without it, the session and `packet decode` agree.
- A ping with a child or a payload, a ping inside another packet, every cut of a compound ping and a compound ping before the end of the confirmation: no pong that is not due.
- The start of a hub as in the seventh experiment, a full output, and writes of one byte.
- The `/LNI` against a literal written by hand from V1 of the reference's `tests/neighbour-information.json`: sent once, never before the last byte of the confirmation, never after a refusal or an early end, and not again after 60, 180, 360 and 3600 simulated seconds. A ping at each byte of it, a transport that blocks, a timer that runs out and a cancel.
- [P9](#fifth-experiment) now compares each list of cuts with and without the `/LNI`.
- Ten deliberate defects, each in a copy, were all found: the old reading of the ping, the flag ignored on a packet with a body, the `/LNI` too early, again with each ping, without a timer or with a short GUID, and an observer that swaps the direction of an `/LNI`, skips compound pings, gives an unclear pong to the last ping or forgets a ping without a pong.

[`interop/observe.py`](../interop/observe.py) keeps its count of plain pings and adds a second count of every ping. If more than one ping waits when a pong comes, it says that the pong is unclear and gives it to none. It also lists the `/LNI` of each side with the names and sizes of the children, and compares the two GUIDs without showing them.

**The records of the seventh experiment, read again.** The first count is the same: six plain pings, each with its pong. By the second, no pong is clear. The compound ping of each session had no pong, so it still waited when the first plain ping came, and by the bytes alone each later pong could be for it. That each pong came 6 to 7 milliseconds after a plain ping points to that ping, but the count does not use it.

### Method (M6c)

- **Order:** B1, C1, then C2, B2, then B3, C3. B is a control of the same day, not only the records of A.
- **Window:** 360 seconds from the confirmation, or until the connection ends, whatever has happened before. A separate limit ends a run after 480 seconds. By the corrected clock below, the window was about 346 seconds.
- **The same start each time:** before each session Shareaza was stopped, its settings and data were put back as they were before its first start, and it was started again. Each session had a folder of its own. In the seventh experiment, one process served the three sessions.
- The rest of the [laboratory](#the-laboratory) is the same: the release and its checks, the isolation, the forced hub, Gnutella2 only, no compression, the relay and the namespace.

**Expected before the first session.** Both leaves answer the compound ping. B gets two plain pings, about 73 seconds apart, and the hub closes after about 180 seconds. C gets four, and the hub does not close in 360 seconds. In both, no pause between two packets of the leaf comes near 140 seconds, so the general limit cannot be the reason for an end after 180.

### Results (M6c)

Both answers are yes, for this release and these settings.

1. The leaf answered the compound ping in six sessions of six. The commands gave the same output as before.
2. The hub closed each of the three B sessions after 180 seconds. It closed none of the three C sessions, which the leaf ended after about 346 seconds. All three pairs agree with what was expected, as far as this window goes: the expectation was for 360 seconds, and the last 14 were not seen.

| | B1 | B2 | B3 | C1 | C2 | C3 |
|---|---|---|---|---|---|---|
| Place in the order | 1 | 4 | 5 | 2 | 3 | 6 |
| Handshake, and acceptance in the log of the hub | Yes | Yes | Yes | Yes | Yes | Yes |
| `/LNI` of the leaf | None | None | None | One, `GU` 16 | One, `GU` 16 | One, `GU` 16 |
| Compound ping at | 4.9 | 4.9 | 4.9 | 3.9 | 4.9 | 4.9 |
| Its pong, F2, after | 5.1 ms | 5.6 ms | 5.2 ms | 5.5 ms | 5.3 ms | 5.4 ms |
| Plain pings at | 79.9, 150.0 | 80.0, 155.0 | 79.9, 150.0 | 79.0, 149.0, 219.1, 289.2 | 79.9, 150.0, 220.2, 290.2 | 80.0, 155.1, 225.2, 295.3 |
| Clear pairs, every ping counted | 3 of 3 | 3 of 3 | 3 of 3 | 5 of 5 | 5 of 5 | 5 of 5 |
| `/LNI` of the hub | 3 | 3 | 3 | 6 | 6 | 6 |
| Last packet of the hub at | 150.0 | 155.0 | 150.0 | 304.2 | 305.4 | 305.3 |
| At 180 | Ended just before | Ended just before | Ended just before | Open | Open | Open |
| At 240 | Ended | Ended | Ended | Open | Open | Open |
| Packets of the hub after 180, and after 240 | 0, 0 | 0, 0 | 0, 0 | 8, 5 | 8, 5 | 8, 5 |
| Longest pause between packets of the leaf | 75.0 | 75.1 | 75.0 | 75.1 | 75.0 | 75.1 |
| End, after | 179.9 | 179.9 | 179.9 | 346.9 | 346.8 | 346.5 |
| Ended by | The hub | The hub | The hub | The leaf, as planned | The leaf, as planned | The leaf, as planned |
| Left over, or lost by the relay | Nothing | Nothing | Nothing | Nothing | Nothing | Nothing |

Times are in seconds after the third block, at the leaf's end, by the corrected clock. The relay adds up to about five seconds, so they are not the times of the hub. On the clock of the virtual machine, the hub closed the B sessions 180.0, 180.0 and 180.1 seconds after the relay had connected to it. The relay passed the same number of bytes in each direction as the record of the leaf's end has.

**The clock.** Under WSL2, the monotonic clock that the recorder used ran 4 % fast: 50.0 seconds for 48.1 of Windows. The raw monotonic clock agreed with Windows. The files of the relay have times of the Windows clock, which gave a rate for each session, between 1.0388 and 1.0398, with an error of at most 0.06 seconds. The table uses it. The planned window of 360 seconds was therefore about 346. It still passes 180 and 240 by far. The times of the seventh experiment were not corrected. The hub sent its `/LNI` every 62.2 seconds there, and every 62.4 here before the correction, 60.0 after it. So those times are probably about 4 % too long as well, and the 73 seconds between two plain pings were 70.

### What the results show, and what they do not

- **Sent, passed on, taken into account.** The record shows that the leaf sent the `/LNI` and the pongs, and that the relay passed them on. That the hub read them is an inference from what it did next.
- **The first pong.** In B, the first plain ping came 75 seconds after the compound ping. In the seventh experiment, where that ping got no answer, it came after 72.5, or about 70 with the correction. By its source, Shareaza pings after 70 seconds without a packet. The way from the hub to the leaf did not vary by that much: the `/LNI` of the hub arrived every 60 seconds, to within 0.2. So the five seconds more fit a pong that the relay delivered late and the hub counted as a packet. This was the same in all six sessions. As before, any packet would have had this effect.
- **Why B ended.** The leaf's last pong was sent 25 to 30 seconds before the end, and no pause was longer than 76 seconds. The general limit of 140 seconds therefore does not fit. The check for an `/LNI` after three minutes does, to the second. The hub's log gives the text that both share, and nothing observed the branch itself.
- **Why C went on.** The two leaves differ in one packet at the start. As a mere packet it could only move the general limit, which the next pong moved again four to five seconds later. The check of three minutes looks for an `/LNI` with children (R1), and this was one. A different packet in its place, or an `/LNI` without children, was not tried here. The [ninth experiment](#ninth-experiment) tried the second.
- **What it does not show.** That a session lasts for longer than the window, that this `/LNI` is enough for anything else, or how another client, version or role behaves. A longer connection is not conformance.

In the log of the hub, the end of a C session reads as a connection that the neighbour dropped unexpectedly: the leaf closes when it is told to stop.

### Repeat it (M6c)

```sh
python3 -I interop/observe.py --self-test
git worktree add /tmp/g2ctl-b f74b9af84b5d4248b8f2bb862c1540aef5e7f620
(cd /tmp/g2ctl-b && mise trust && scripts/build-leaf.sh interop /tmp/leaf-b)
git worktree add /tmp/g2ctl-c 7bec8e87c455294d43c57cb5c0985702752da0c0
(cd /tmp/g2ctl-c && mise trust && scripts/build-leaf.sh interop /tmp/leaf-c)
sha256sum /tmp/leaf-b /tmp/leaf-c
```

The leaves of the runs have these SHA-256 values, on Linux x86-64 with the pinned compiler:

| Leaf | SHA-256 |
|---|---|
| B | `0a69e4acce8d081a81da93fedbd20e5d4ab40e455aa043d912f91b4b689091e0` |
| C | `778a0a09cc6d9dddbb4c852720bab63ae33f95776959e9fa1aa92ff206cd6237` |

These steps are offline. For a run, see [the seventh experiment](#repeat-it-m6b), with the order and the window above, and use a clock that no time service adjusts.

### What Blood was like to use for M6c

- `Option<[u8; 16]>` for the GUID left no wrong length to test, and the compiler named each place that builds an identity.
- The tree writer of the third experiment built the `/LNI` without a change.
- The type of a list does not reach a literal inside a `for`, or one given to a function through `move`. Each needed a `let` with its type. The messages said so.
- `blood check` in the root also reads `interop/`, which has no manifest, so two files with the same function cannot be there. The two leaves are therefore two commits, not two profiles.
- No confirmed compiler defect was found.

### Limits (M6c)

- Three pairs with one release of one client, on one computer, without compression, files or other neighbours.
- The `/LNI` lacks `NA`, and is not a model for one.
- After the sixth session the script started the hub once more before it saw the signal to stop. No leaf connected to it.

## Ninth experiment

In the eighth experiment the two leaves differed in one packet, so two explanations were left. Either the hub went on because of an `/LNI` with children, or because of one more packet at the start. This experiment sends an `/LNI` from both leaves and asks two questions:

1. Does the same release of Shareaza close the session after three minutes when the `/LNI` has no children, and keep it when the packet has children but no `NA`?
2. Does the hub read a child of that packet?

The maintainer agreed to six runs by hand, in the same laboratory.

### Source (M7b)

The reference is at commit `8fbcbfca6975d159c59f6192cf119e9348e8d1c6`, looked up on 2026-12-31. The release of Shareaza is the one of the eighth experiment.

| Kind | Statement | Source |
|---|---|---|
| Format | The children `NA` and `GU` of `/LNI` are required. `FW` is a name in the wiki's list, with no section of its own | H2 and H4 of [neighbour information](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/neighbour-information.md) |
| Open question | What a node writes in `NA` when a connection is open while it does not listen | [Open questions](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/neighbour-information.md#open-questions) of the same page |
| Advice | A node binds its sockets before it looks for hubs | [When the node does not listen](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/neighbour-information.md#when-the-node-does-not-listen) |
| Choice of a program | Shareaza closes a connection on which no `/LNI` with children has arrived for three minutes. One is enough | R1 of the same page |
| Choice of a program | Shareaza reads `FW`, among other children | R2 of the same page |

The leaf does not follow the advice: it never listens. It stays a probe for the laboratory.

### The leaves K and T

| | K, the control | T |
|---|---|---|
| Commit | `2dd53159a3a4293a7bb5667b349340682c149876` | `2540188b45fcfdaf82a1337a37c610e095b0a1b2` |
| `/LNI`, sent once, right after the confirmation | No children | `GU` and `FW`, no `NA` |
| Bytes | `10 4C 4E 49` | `54 17 4C 4E 49`, `48 10 47 55` with the 16 invented bytes `A0` to `AF`, `08 46 57` |

Nothing else differs. `FW` is there because Shareaza writes a line in its log when it reads that child, so the log can answer the second question. The child marks a node as firewalled, and nobody can reach this leaf.

### Method (M7b)

- **Order:** K1, T1, then T2, K2, then K3, T3. Each session starts from the same saved state of the hub, as before.
- **Window:** 300 seconds from the confirmation, or until the connection ends.
- **Clock:** the raw monotonic clock. It agreed with the stopwatch of Windows to within 0.001 % over 55 seconds, before the first session and after the last. The clock of the earlier recorder ran more than 4 % fast on the same day.
- **Starts:** the hub started only after the session before had been judged, and the number of starts was written down first, so that a seventh was impossible. There were six.
- **Rules, written before the first session.** The first answer is yes if the hub closes K at 180 seconds, 5 more or less, and T is open until the leaf stops, with packets of the hub after 185. It is no if K is open at 185 seconds or T closes at 180. The second is yes if the log has the line for T and not for K. All three pairs must agree. Any other end or a ping without a clear pong makes a session void and stops the series. A clock that is more than 0.2 % off makes the whole series void. A ping that comes while the leaf is being stopped does not count.

The rules were tried on synthetic records first: with a hub that counts any packet, one that needs `NA`, one that reads no child, a fast clock and a silent leaf.

### Results (M7b)

Both answers are yes, for this release and these settings. The three pairs agree, and no session was void.

| | K1 | K2 | K3 | T1 | T2 | T3 |
|---|---|---|---|---|---|---|
| Place in the order | 1 | 4 | 5 | 2 | 3 | 6 |
| Children of the leaf's `/LNI` | None | None | None | `GU` 16, `FW` 0 | `GU` 16, `FW` 0 | `GU` 16, `FW` 0 |
| Compound ping at | 4.9 | 4.9 | 3.8 | 3.8 | 3.8 | 3.8 |
| Plain pings at | 79.9, 150.1 | 79.9, 150.1 | 78.8, 148.9 | 78.8, 148.9, 219.0, 289.1 | 78.8, 149.0, 219.1, 289.2 | 78.8, 148.9, 219.1, 289.1 |
| Clear pairs, every ping counted | 3 of 3 | 3 of 3 | 3 of 3 | 5 of 5 | 5 of 5 | 5 of 5 |
| Longest pause between packets of the leaf | 75.0 | 75.0 | 75.0 | 75.0 | 75.0 | 75.0 |
| Packets of the hub from 185 to the end | – | – | – | 4 | 4 | 4 |
| End, after | 179.9 | 179.9 | 178.8 | 300.4 | 300.4 | 300.4 |
| Ended by | The hub | The hub | The hub | The leaf, as planned | The leaf, as planned | The leaf, as planned |
| Line about `/LNI/FW` in the hub's log | No | No | No | One | One | One |

Times are in seconds after the third block, at the leaf's end. On the clock of the virtual machine, the hub closed the K sessions 180.1, 180.0 and 180.1 seconds after the relay had connected to it. In each T session, bytes of the hub reached the leaf's end of the relay about four seconds after the leaf had stopped, and could not be delivered. They are not in the table.

### What the ninth experiment shows, and what it does not

- **One more packet is not enough.** K sent an `/LNI` too, and the hub closed at the time at which it closed B in the eighth experiment.
- **The hub read a child.** The line in its log is the first direct sign that the hub read this packet. In the eighth experiment that was an inference.
- **Not separated.** T has children, and with them the compound flag, which K lacks. The experiment does not say which of the two counts. The log does not show that the hub read `GU`, or used it.
- **`NA` is not optional.** The reference requires it from every sender. That one release of one hub goes on without it is a choice of that program. The open question of the reference stays open.

### Repeat it (M7b)

```sh
git worktree add /tmp/g2ctl-k 2dd53159a3a4293a7bb5667b349340682c149876
(cd /tmp/g2ctl-k && mise trust && scripts/build-leaf.sh interop /tmp/leaf-k)
git worktree add /tmp/g2ctl-t 2540188b45fcfdaf82a1337a37c610e095b0a1b2
(cd /tmp/g2ctl-t && mise trust && scripts/build-leaf.sh interop /tmp/leaf-t)
sha256sum /tmp/leaf-k /tmp/leaf-t
```

The leaves of the runs have these SHA-256 values, on Linux x86-64 with the pinned compiler:

| Leaf | SHA-256 |
|---|---|
| K | `2dc7c0abfeb2ce4d542a0afb390bc819f6af49392744da68fff39d9bc7887576` |
| T | `a0831af2cf30f4260e231b556c8b99ff2ff083d1987af4879934a1a60b4ec587` |

The two leaves of the runs were built before these commits were written. The commits give the same bytes. These steps are offline. For a run, see [the seventh experiment](#repeat-it-m6b), with the order, the window and the clock above.

### Limits (M7b)

- Three pairs with one release of one client, on one computer, without compression, files or other neighbours.
- Neither `/LNI` is a model for one: both lack `NA`, and K lacks `GU` too.
- A session longer than the window was not seen.

## Tenth experiment

**Question.** Can a leaf in Blood 0.0.26 open a TCP listener and a UDP socket on one port of `127.0.0.1` before it connects to a test hub, say exactly that address in `Listen-IP` and in `/LNI/NA`, and release both sockets on every way out?

The leaves of the earlier experiments never listened. This one opens its sockets first. Everything runs between processes of this project on one computer. The maintainer agreed to a TCP listener, a UDP socket, one connection and one datagram between them, on `127.0.0.1` only.

### Source (M7c)

The reference is still at commit `8fbcbfca6975d159c59f6192cf119e9348e8d1c6`, looked up on 2026-12-31.

| Kind | Statement | Source |
|---|---|---|
| Advice of the community | A node binds its TCP and UDP sockets before it looks for hubs. This is not a rule of the wiki | [When the node does not listen](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/neighbour-information.md#when-the-node-does-not-listen) |
| Format | `Listen-IP` gives the address and port where the sender listens for TCP. It should listen for UDP on the same port | H2 of [opening a connection](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/tcp-connection.md#what-the-wiki-says) |
| Format | `/LNI` needs the children `NA`, a node address, and `GU` | H2 of [neighbour information](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/neighbour-information.md) |
| Format | An IPv4 node address has the four bytes of the address, then two for the port. The byte order of the packet affects only the port | H3 of [common data types](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/data-types.md#what-the-wiki-says) |
| Choices of programs | Shareaza and gtk-gnutella wait for their sockets. GnucDNA, Quazaa and Sharelin can connect without a listener | W6 to W10 of neighbour information |

### Design (M7c)

The experiment is a third profile of the leaf, `bind-first`, beside `loopback` and `interop`. It has [a manifest of its own](../bind-first/package.blood), with the capabilities of the others: `.Env`, `.Stdio`, `.Net` and `.Clock`. The code that opens the two sockets is in [`bind-first/bound.blood`](../bind-first/bound.blood), which the other two profiles do not contain.

1. **Open.** The leaf listens on `127.0.0.1` with port zero, asks for the port that it got, and binds a UDP socket to the same number. `reuse_addr` is off, so a port in use is an error. If that number is taken for UDP, the leaf closes the listener and starts again, with four attempts in all. It does not try again after any other error, or when it was given a port.
2. **Describe.** One `Endpoint` comes from the open pair. `Listen-IP` and `NA` are both written from it, so they cannot differ. A port of zero is refused.
3. **Connect.** Only then does the leaf start its connection to the hub.
4. **Serve.** While the session runs, the leaf takes one connection and one datagram, of 64 bytes at most. The connection has five seconds to end. Each wait leads to one read of each at most, and nothing that arrives there is read as Gnutella2.
5. **Release.** One function owns the pair, and closes the accepted connection, the UDP socket and the listener on every way out.

The `/LNI` has `NA` and `GU`, and no `FW`: an open socket on `127.0.0.1` says nothing about whether another network could reach the leaf.

| Service of Blood | Use |
|---|---|
| `std.sys.Net.listen` | A listener on an exact address, with `reuse_addr` off |
| `std.sys.Net.local_port` | The port that the system chose. It does not give the address |
| `std.sys.Net.socket`, `bind` | The UDP socket, on the same address and port |
| `std.sys.Net.accept_nonblocking`, `recv_upto` | The one connection |
| `std.sys.Net.recv_from` | The one datagram. A longer one is an error, and it is gone |
| `std.sys.Net.set_nonblocking`, `std.sys.Poll` | No call waits outside the queue of the leaf |

### The test hub

[`bind-first/hub.py`](../bind-first/hub.py) does not take the leaf's word. It asks the kernel, through `/proc`, which sockets the process of the leaf holds, and goes on only if there is one listener and one UDP socket at the same address on `127.0.0.1`. That address, `Listen-IP` and `NA` have to be equal. Then it connects there and sends a datagram, each with a random token, and never tries another port.

- **TCP.** The leaf closes the connection after it has read the token to its end. A connection that only the kernel took would stay open.
- **UDP.** The hub waits until the kernel shows that the leaf has taken the datagram from its socket. The leaf does not answer it.
- **Release.** The leaf stays for up to five seconds after its report. In that time the hub checks that the living process has no socket left.

### Results (M7c)

The answer is yes, for this computer and this hub.

| Scenario | Runs | Result |
|---|---|---|
| Full path: handshake, `/LNI`, compound ping, connection with a ping inside it, datagram, plain ping | 12 of 12 | The two sockets, `Listen-IP` and `NA` agree, both tokens arrived, three pongs `08 50 4F` |
| The same, datagram first | 12 of 12 | The same |
| The UDP port is taken | 1 | `Address already in use`. The listener is closed, and the hub gets no connection |
| The TCP port is taken | 1 | The same error, no UDP socket, no connection |
| Code 503, the end of the input, a silent hub | 1 each | No `/LNI`, both sockets closed |
| Nobody listens at the hub's port | 1 | Both sockets closed |
| No datagram, or no connection | 1 each | The session ends well. Only the leaf's report shows that the check is missing |
| The leaf is stopped with a connection open | 1 | `Cancelled`, and all four sockets closed |
| The hub forgets to go on | 1 | The hub's time limit ends the wait. The session is still good, and answers a ping after it |

Each of the 24 leaves got its pair at the first attempt, so a second attempt was seen only with the scripted socket. After each full path the system kept one connection with the leaf's port in `TIME_WAIT`. It belongs to no process and is no socket that the leaf left open.

In the first run of the script, the scenario of a hub that forgets to go on failed for a fault of the test hub: it stopped the leaf in a way that made it exit before the hub could ask the kernel. The leaf did not change.

**Offline.** The tests in [`bound_tests.blood`](../bind-first/bound_tests.blood) use the scripted socket of the sixth experiment, which now also writes down each call. They show the order that the stream does not: listen, bind, connect, and at the end the three closes. They have the second to fourth attempts, a connection that does not end, checks of 64 and 65 bytes, and a second connection and datagram that nobody takes. For port 4660, which is `0x1234`, `NA` is `7F 00 00 01 34 12` in a little-endian packet and `7F 00 00 01 12 34` in a big-endian one. The leaf writes only the first. The hub has a decoder of its own, and reads both.

**Deliberate defects.** Three were chosen before the code was written, each alone in a temporary copy that compiled:

| Defect | Scripted tests that fail | With the test hub |
|---|---|---|
| The leaf starts its one connection before it opens its sockets | 8 | A taken port no longer keeps the leaf from the hub. The full path passes |
| The two bytes of the port are swapped | 9, and 2 of the packet | `NA` differs from the socket, and the hub contacts nothing |
| The UDP socket is closed after the bind | 7 | No pair in the kernel, and the hub contacts nothing |

The first row is from a second version of that defect. The first version opened an extra connection and closed it, and the full path failed for that connection and not for the order. With the version in the table, the full path passes: what the hub receives does not show which came first. The scenarios with a taken port and the scripted tests do.

### Run it (M7c)

```sh
scripts/bind-first.sh
```

It needs Linux and Python 3.9 or later, and takes about 15 seconds. A number after the command changes how often the full path runs, 24 by default. `python3 -I bind-first/hub.py --self-test` checks the decoder without a socket.

### What Blood was like to use for M7c

These hold for version 0.0.26:

- The standard library had all of it, without `ffi`. A listener takes an exact address, and address reuse can be turned off, although it is on by default.
- `std.sys.Net` has no function for the local address of a socket, only for its port. The leaf knows the address because it asked for it, and the test hub checks it from outside.
- A socket is a linear value, and so is a struct that has one. A path that forgets to close the pair does not compile.
- What an `Option` holds cannot be changed in place, and a socket returned through `try` counted as borrowed from the argument of the call. Both cost a new shape for the code, not a workaround at run time.
- A directory without a manifest belongs to the package above it. Without one, this experiment was compiled into the command line, and `blood check` stopped at two functions of one name.
- `blood lint` reported public functions that a profile never reaches. That led to the code that listens being only in the profile that needs it.
- No confirmed compiler defect was found.

### Limits (M7c)

- The address is checked only inside one network namespace. This shows nothing about reachability from another computer or network, about firewalls or about address translation.
- It does not say what a node without a listener writes in `NA`. That stays an [open question](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/neighbour-information.md#open-questions) of the reference.
- The leaf does not speak Gnutella2 on either socket. It answers no handshake there and no packet.
- The leaf and the hub come from one author and one reading of the reference. No other client took part, so this is no evidence of interoperability.
- One computer, Linux x86-64 under WSL2. CI does not run this experiment, not even its scripted tests.

## Eleventh experiment

**Question.** Can a leaf in Blood 0.0.26 take several Gnutella2 datagrams on the UDP socket that it declared in `/LNI/NA`, acknowledge each copy that asks for it, and hand each packet on only once, while its TCP session goes on?

The maintainer agreed to an exchange of datagrams and acknowledgements between the leaf and its test hub, on `127.0.0.1` only and during their TCP session. The leaf is that of the tenth experiment, started with a third port.

### Source (M8a)

The reference is at commit `098393236812213d526205c2ecefee76bc201837`, looked up on 2026-12-31. The page on [the UDP header](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/udp-header.md), the page on framing and the fixtures of both are the same as at commit `8fbcbfca6975d159c59f6192cf119e9348e8d1c6`, which the links use.

| Kind | Statement | Source |
|---|---|---|
| Rule of the wiki | Eight bytes: `GND`, the flags, two bytes of sequence, the part, the count. The low four flags are critical, the high four are not | H1, H2 |
| Rule of the wiki | A count of zero marks an acknowledgement. It repeats the sequence and the part | H4 |
| Rule of the wiki | The receiver acknowledges each part that asks for it, passes a packet on once, and remembers it for a while. The key is the IP address and the sequence | H5 |
| Advice of the wiki | It is remembered for 30 seconds. A note recommends at most 476 bytes after the header | H6 |
| Rule of the wiki | Software must support compression | H2 |
| Behaviour of clients | The inspected writers put at most 476, 500 or 692 bytes in a part | W1, W2, W4, W5 |

The three byte strings are the fixtures of that page, [`tests/udp-header.json`](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/tests/udp-header.json). `/A` is an invented name:

| ID | Bytes | Meaning |
|---|---|---|
| V1 | `47 4E 44 00 00 01 01 01 40 02 41 01 02` | One packet, no acknowledgement asked |
| V2 | `47 4E 44 02 00 02 01 01 40 02 41 01 02` | The same packet with another sequence, acknowledgement asked |
| V3 | `47 4E 44 00 00 02 01 00` | The acknowledgement of V2 |

### Rules of this leaf

This is a part of the layer, on purpose, and not a complete implementation. It takes packets of one part that are not compressed. The [twelfth experiment](#twelfth-experiment) adds packets of several parts and the [fourteenth](#fourteenth-experiment) compressed ones, so the code that is linked here now does more than this table says. [`gnd.blood`](../gnd.blood) has the header and the memory, without a socket or a clock, and [`loopback/mail.blood`](../loopback/mail.blood) has the socket.

| Case | What the leaf does | Origin |
|---|---|---|
| Data, part 1 of 1, not compressed, 476 bytes at most | Takes it. With the flag `02`, it sends the plain acknowledgement, with the two bytes of the sequence as they came | H2, H4, H5. The size is the advice of H6 to senders, and a limit of this experiment |
| The high four flags on data | Ignores them, and answers in the plain form | H2, H7 |
| The low flags `04` and `08` | Drops the datagram | H2 |
| A count of zero | Never answers it and never reads a packet in it. The [extended form](https://github.com/gnutella2-community/gnutella2-spec/blob/8fbcbfca6975d159c59f6192cf119e9348e8d1c6/specifications/udp-header.md#the-extended-acknowledgement) is counted apart | H4, H7 |
| A copy: the same sequence and bytes | Acknowledges it again, and hands nothing on | H5 |
| A good header around something that the reader of the [second experiment](#second-experiment) does not take as exactly one whole packet. That includes a packet with the reserved bit, which is a limit of that reader | Acknowledges and remembers it, and hands nothing on. The acknowledgement is about the part, not about what is in it | Choice, after H4 and H5 |
| The same sequence with other bytes | Does not answer. An acknowledgement would say that the other bytes had arrived. The first packet stays | Choice |
| Compressed data, one of several parts, a longer datagram | Drops it without an answer, because the leaf keeps nothing of it. A complete receiver would take all three: some inspected writers put more than 476 bytes in a part (W1, W4, W5) | Limit of this experiment |
| 64 packets are remembered already | Drops a new one without an answer. A sender that asked for one can send it again, and a packet that did not ask is lost | Choice |
| Anybody but the one sender | Ignores the datagram and only counts it. The sender is one IP address and one port | Limit of this experiment |

**An acknowledgement says that a part has arrived. It does not say that anybody read the packet.**

**Memory.** The leaf remembers a packet for 30,000 ms from its first arrival: at 29,999 ms a repeated one is a copy, and at 30,000 ms it is new. Copies do not make the time longer. The 64 packets hold at most 30,464 bytes, and a few bytes more for each. The consumer of this experiment keeps as much again. When the memory is full, a new packet is dropped and none is forgotten early, because that could hand one on twice. The sender has one IP address, so the sequence alone is the key.

**Order.** A packet is remembered first, then handed on, and then acknowledged. An acknowledgement that the socket does not take is counted and not kept: the next copy gets one, and is still a copy. A datagram goes whole or not at all, so nothing sends the rest of one.

**One at a time.** Each wait of the leaf leads to one read of a datagram at most, between the events of the TCP session. Only before it sends a part, since the [thirteenth experiment](#rules-of-the-sender-m8c), does it read more. After a lasting error of the UDP socket the leaf reads no more datagrams, and the session goes on.

**The consumer.** One function gets each packet, counts it and writes down its sequence and bytes, 64 at most. The other counts of the leaf do not touch that list.

### The hub with datagrams

[`bind-first/gnd_hub.py`](../bind-first/gnd_hub.py) uses the runs and the kernel checks of the tenth experiment. It has its own UDP socket open before the leaf starts, and tells the leaf the port as an argument. It sends only to the port that `Listen-IP`, `NA` and the kernel name. It compares each acknowledgement byte by byte, with the address that it came from, and the list of the consumer with what it sent.

To act as if the first acknowledgement was lost, the hub writes it down and sends V2 again all the same. Nothing was lost, and this does not test the timer of any sender.

### Results (M8a)

The answer is yes, for this computer and this hub.

| Scenario | Runs | Result |
|---|---|---|
| Full path, in a different order each time | 24 of 24 | Below |
| V2, V3, V2 again, V3, with a ping after each | 1 | Two acknowledgements, one packet at the consumer |
| 14 datagrams that the leaf does not take, each before a good one | 1 | No answer to any of the 14, and one to each good one |
| 484 bytes, 485 bytes with the same start, 1408 bytes | 1 | The first is taken. The others are lost whole |
| Nothing, a cut packet, two packets or a zero byte after a good header, each twice | 1 | Eight acknowledgements, nothing at the consumer |
| The sequence of V2 with other bytes | 1 | No answer, and V2 is still a copy |
| 65 packets | 1 | 64 are taken. The last gets no answer |
| The leaf is stopped after a datagram | 1 | Both sockets closed |

A full path has a compound ping, then V1, V2 twice, V3, a packet with the sequence `12 A7`, two plain pings and a stranger who uses a sequence before the sender does, and then a last ping. In half of the runs the hub waits for each answer. In the other half it sends everything first. Every run had four exact acknowledgements from the declared port, four packets at the consumer, four pongs `08 50 4F`, no other byte on TCP and no other datagram. The kernel dropped none.

**Offline.** The tests in [`gnd_tests.blood`](../gnd_tests.blood) run in `scripts/verify.sh` and in CI. They have the literal bytes, each case of the rules and the exact times. Those in [`bind-first/mail_tests.blood`](../bind-first/mail_tests.blood) run only when the leaf is built. They have scripted errors: a read that finds nothing or is interrupted, a lasting error, and an acknowledgement that is refused or goes out one byte short. They also show that a ping among 50 waiting datagrams is answered before the third, that datagrams do not move the eight seconds that a packet has on TCP, and that a datagram from the right port of another address is ignored.

**Deliberate defects.** They were chosen before the code was written, each alone in a temporary copy that compiled:

| Defect | Tests in CI that fail | Scripted tests of the leaf that fail | With the test hub |
|---|---|---|---|
| The two bytes of the sequence are swapped in the acknowledgement | 11 | 6 | Every scenario fails at the first acknowledgement |
| A copy gets no acknowledgement | 7 | 3 | The second V3 never comes |
| A copy is handed on again, with perfect acknowledgements | 7 | 3 | All acknowledgements pass, and the list of the consumer does not |
| The adapter hands each packet on twice, with perfect acknowledgements | 0 | 10 | The same |
| The leaf stops waiting after the first datagram | 0 | 10 | The next acknowledgement never comes |

CI does not see the last two. They are in the part that has the socket, and only a local run finds them.

Two more came after the code, from its review: a leaf that knows its sender by the port alone, and one that still reads a datagram when it is told to stop. One scripted test finds each. The test hub finds neither, because both of its sockets have the same address and it does not send at the moment of a stop.

### Run it (M8a)

```sh
scripts/udp-gnd.sh
```

It needs Linux and Python 3.9 or later, and takes about five seconds. A number after the command changes how often the full path runs, 24 by default.

### What Blood was like to use for M8a

These hold for version 0.0.26:

- `std.sys.Net.recv_from` gives the sender's address and keeps the edges of datagrams. An empty datagram is a read of zero bytes, and an empty queue is an error, so the two cannot be confused.
- A datagram longer than the limit of the read is an error, `Message too long`. It is gone, and nothing of it is in the buffer. A program cannot take its start for a whole one by mistake, but it does not learn who sent it either.
- `std.sys.Net.send_to` sends from the bound socket. Neither call needed `ffi`.
- On loopback, a send to a port that nobody has open gave no error.
- `blood lint` asked for `priv` on a function that only tests reach, and advised against copying a struct of 120 bytes.
- No confirmed compiler defect was found.

### Limits (M8a)

- No compression, no packets of several parts, no extended acknowledgement, and no datagram that the leaf sends on its own. A complete implementation needs at least the first two. A part of more than 476 bytes, which some inspected writers can send, is lost.
- The pings stay on TCP. This experiment says nothing about pings over UDP.
- The 30 seconds were measured with a scripted clock, not with a real one.
- No datagram was lost, repeated or reordered by a network.
- The leaf and the hub come from one author and one reading of the reference. No other client took part, so this is no evidence of interoperability.
- One computer, Linux x86-64 under WSL2.

## Twelfth experiment

**Question.** Can the same leaf take the parts of a divided Gnutella2 packet in any order, acknowledge each copy of a part that asks for it, and hand the whole packet on only once, with a fixed limit on its memory and with its TCP session going on?

The leaf, the test hub, the sockets and the limits to `127.0.0.1` are those of the eleventh experiment. Only the test hub divides packets. The leaf still sends nothing but plain acknowledgements.

### Source (M8b)

The reference is still at commit `098393236812213d526205c2ecefee76bc201837`, and the links of the [eleventh experiment](#source-m8a) hold. This experiment uses these statements of the page on the UDP header:

| Kind | Statement | Source |
|---|---|---|
| Rule of the wiki | The part is a number from 1 to the count. All parts of a packet have the same sequence | H1, H3 |
| Rule of the wiki | The receiver acknowledges each part that asks for it, and passes the packet on once, when all parts have arrived. The key is the IP address and the sequence | H5 |
| Advice of the wiki | A packet is remembered for 30 seconds. A note recommends at most 476 bytes after the header | H6 |

All other numbers and rules below are choices of this experiment. They are no advice for another program.

### Rules of this leaf (M8b)

| Case | What the leaf does | Origin |
|---|---|---|
| A new part, 1 to 16 parts, 476 bytes at most | Keeps its bytes, then acknowledges it if it asks | H5. The limits are choices |
| The last part that was missing | Puts the parts together in the order of their numbers, with the size that each one has. If that is exactly one whole packet, hands it on once | H1, H5 |
| The parts together are not exactly one packet | Acknowledges the parts and remembers the packet, and hands nothing on | Choice, as in the eleventh experiment |
| A copy: the same sequence, count, part and bytes | Acknowledges it if this copy asks. The first one need not have asked | H5 |
| Another count, or other bytes for a part that is there, before or after the end | Does not answer. What was there stays, and so does its time | Choice |
| More than 16 parts | Drops the datagram | Choice |
| An empty part of a divided packet | Drops the datagram. An empty packet in one part is still acknowledged and not handed on | Choice |
| No room for a new packet | Drops the datagram without an answer. Packets that were let in go on | Choice |

The other rules of the eleventh experiment did not change: the flags, the count of zero, the one sender, the order of its steps. The reader of a packet runs only on the whole packet. A part that looks like a packet by itself is never handed on.

**Two times, one after the other.** The parts have 30,000 ms, counted from the first one. When the last one arrives, 30,000 ms more start, in which the packet is remembered. Nothing else moves either limit. At the limit itself the packet is forgotten before the new datagram is looked at. A part that comes later starts a new packet: nothing in the datagram tells a late part from the first part of a new packet with the same sequence. Nothing runs at the limit: the leaf forgets when the next data comes, so its last report can still count an unfinished packet whose time is over.

**Memory.** There are 64 places for parts, for finished and unfinished packets together. The first part of a packet takes a place for each part of its count, and the packet keeps them until it is forgotten. So a packet that was let in can always be finished. None is forgotten early.

| What | Limit | Measured |
|---|---|---|
| Bytes of parts in the leaf | 64 places of 476 bytes: 30,464 | 30,464 with four packets of 16 full parts |
| One packet | 16 parts of 476 bytes: 7616 | 7616 |
| Records | 64 packets of 48 bytes and 64 places of 24: 4608, before what the allocator adds | 48 and 24 |
| The read buffer | One datagram: 484 | Not measured |
| Allocated for one datagram | Its part and the whole packet: 476 and 7616, which is 8092 | 8144, because the allocator gives 520 and 7624 for them |
| The consumer of this experiment | 64 packets and 30,464 bytes | A test on the exact limit |
| The report at the end | A copy of the consumer's list, and its text with two characters for each byte | Not measured |

Tests in `gnd_tests.blood` check these numbers, except 520 and 7624.

The consumer counts every packet, and keeps the bytes of those that fit. The first count is the evidence that a packet was handed on once, and the list shows which bytes it had.

### The first case

`/A` is again `40 02 41 01 02`. The hub cuts it inside its header into one, two and two bytes, with the sequence `12 A7`, and each part asks for an acknowledgement:

| Datagram | Acknowledgement | Packets handed on so far |
|---|---|---|
| Part 3: `47 4E 44 02 12 A7 03 03 01 02` | `47 4E 44 00 12 A7 03 00` | 0 |
| Part 1: `47 4E 44 02 12 A7 01 03 40` | `47 4E 44 00 12 A7 01 00` | 0 |
| Part 3 again | `47 4E 44 00 12 A7 03 00` | 0 |
| Part 2: `47 4E 44 02 12 A7 02 03 02 41` | `47 4E 44 00 12 A7 02 00` | 1 |
| Part 2 again | `47 4E 44 00 12 A7 02 00` | 1 |

The hub sees the middle column, one line at a time, and the source of each acknowledgement. The last column is only visible offline, in [`gnd_tests.blood`](../gnd_tests.blood). Of the leaf that runs, the hub knows only the list at the end.

### Offline tests (M8b)

- **All cuts and orders.** There are 16 ways to cut five bytes into parts that are not empty, and 261 pairs of a cut and an order. Each starts with an empty leaf. After every arrival, a test compares the acknowledgement and what was handed on.
- **Generated packets.** A packet of 5 to 7616 bytes is cut into 1 to 16 parts, uneven except in one shape of eight. They arrive in a random order with copies and conflicts among them. Some ask for an acknowledgement and some do not. The packet is built with arithmetic only, and the test keeps its own list of the parts that have arrived. The generator discards no case.
- **By example.** Two packets with the same part numbers, of which the second ends first. A part that is a whole ping by itself. Conflicts before and after the end. 16 and 17 parts, 476 and 477 bytes. Four packets of 16 parts, a fifth one, and a packet that ends when all places are taken. The times 29,999, 30,000 and 30,001 ms for the parts, and 59,998, 59,999 and 60,000 ms for a packet that ended at 29,999 ms.
- **With scripted sockets**, in [`bind-first/mail_tests.blood`](../bind-first/mail_tests.blood). A stranger with the missing part, from another port and from another address. An acknowledgement that fails, for the first part and for the last. A stop between two parts. Both times with the clock of the leaf.

`blood test` runs the generated test on eight seeds. The longer run has 20,000 and took two seconds:

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test gnd_tests.blood -k 'a packet in parts' --engine native --seeds 0:20000
```

It passed. A temporary test, which is not in the repository, counted the first 2000 seeds: 2000 different cases with 15,868 parts and 12,184 copies and conflicts. Another test fails if one of 14 features, such as a copy after the end, is missing from the first 64.

**One failure, repeated.** With the first defect of the table below, this test fails. `--engine vm` reduces the case to a packet in two parts and prints a `--replay` command. The replay fails with the defect and passes without it. At first it could not run without the defect, because the test drew its times while it ran, and a failure ended the draws too soon. Now all draws come first.

### Results on the wire (M8b)

The answer is yes, for this computer and this hub. [`bind-first/gnd_hub.py`](../bind-first/gnd_hub.py) has six more scenarios:

| Scenario | What the hub saw |
|---|---|
| The first case, with a ping while part 2 is missing and one after the end | Five exact acknowledgements, two pongs, one packet at the consumer |
| Two divided packets between each other, a ping, then the last part of the first | Six acknowledgements. The consumer has the second packet and then the first, each with its own bytes |
| Part 2 is never sent by the sender. A stranger sends it, and the sender sends conflicts | No answer to those. Nothing at the consumer, one packet unfinished |
| Other bytes for part 3, then parts 1 and 2 | No answer to the conflict. The packet has the first bytes |
| Four packets of 16 parts begin, a packet in one part comes, and the first of the four is finished | No answer to the packet in one part, before or after. The consumer has the 7616 bytes, and three packets are unfinished |
| The leaf is stopped while part 2 is missing | Both sockets closed, nothing at the consumer |

Each ran once and passed. The scenarios of the eleventh experiment passed too, with 24 of 24 full paths. Every pong was `08 50 4F`, no other byte came on TCP, and every acknowledgement came from the port in `NA`.

**Left out and lost are different things.** The hub leaves parts out on purpose, and knows which. A datagram that is really lost would show as an acknowledgement that does not come, or in the kernel's count of dropped datagrams for the leaf's socket. Neither happened.

**One error of the lab.** A run of the tenth experiment failed while the other scripts ran beside it, because the hub counted one socket twice. Linux can list a socket twice in `/proc/net/udp`, or leave it out, when other processes open and close sockets during the read. A separate check with such processes saw both. The hub now counts each socket once, and reads again if one is missing.

**Two old expectations changed.** In the eleventh experiment, part 1 of 2 and part 2 of 2 were among the datagrams that the leaf drops. They are now taken. In their place are part 1 and part 17 of 17, and an empty part of 2.

**Deliberate defects.** They were chosen before the code was written, with the place where each should be found, and each was alone in a temporary copy that compiled. The numbers are the tests or scenarios that failed. The hub ran the full path four times and each other scenario once, and the full path counts as one:

| Defect | Tests in CI | Scripted tests of the leaf | Test hub |
|---|---|---|---|
| The parts are joined in the order of their arrival | 6 | 2 | 4 |
| A copy counts as a new part | 4 | 1 | 2 |
| No part is acknowledged before the packet is whole | 11 | 6 | 6 |
| Every acknowledgement names part 1 | 12 | 3 | 5 |
| A copy after the end hands the packet on again | 13 | 6 | 7 |
| The time after the end is counted from the first part | 2 | 1 | 0 |
| When all places are taken, no packet can be finished | 1 | 0 | 1 |

All were found where the plan said. The hub cannot see the sixth, because it does not wait 30 seconds, and no scripted test has an unfinished packet when all places are taken.

These are the first results. After the review, a test of the memory was added and the test with four packets of 16 parts became longer. With them, the first defect fails seven tests in CI, because its copy has a larger record, and the seventh fails two. The other numbers are the same.

### Run it (M8b)

`scripts/udp-gnd.sh` runs both experiments with datagrams. On the same computer, before and after this change, it took about 4.5 seconds, and `scripts/verify.sh` took 3.3 and then 3.5.

### What Blood was like to use for M8b

These hold for version 0.0.26:

- The type `Vec<Option<Vec<u8>>>` is enough for parts with their own sizes. The bytes are copied out of the read buffer once, and a second time when the packet is put together. The whole packet then moves to the consumer without a copy.
- `--replay` needs the same draws on both sides of a correction. A test that draws while it runs can lose that, as above.
- `std.perf.heap_bytes()` and `std.mem.size_of` gave the numbers on memory without another tool. The first counts what was allocated, not what is still in use.
- No confirmed compiler defect was found.

### Limits (M8b)

- No compression, and no divided packet that the leaf sends. At most 16 parts of 476 bytes, so a larger packet or a larger part is lost.
- The generated test has one packet at a time. Several at once are examples only.
- Both times were measured with a scripted clock, not with a real one.
- Nothing was lost, repeated or reordered by a network. The hub chose every order.
- The leaf and the hub come from one author and one reading of the reference. No other client took part, so this is no evidence of interoperability.
- One computer, Linux x86-64 under WSL2.

## Thirteenth experiment

**Question.** Can the same leaf cut a packet into parts, send again only the parts without an acknowledgement and stop in time, from the UDP socket that its `/LNI` names, while it goes on with its TCP session and takes packets in the other direction?

The leaf, the sockets and the limits to `127.0.0.1` are those of the twelfth experiment. The sending has to be asked for: the leaf gets the packet and its sequence as two more arguments, and sends that one packet to the one port of its test hub. No address comes from a datagram, and no datagram makes the leaf send a packet.

### Source (M8c)

The reference is still at commit `098393236812213d526205c2ecefee76bc201837`, and the links of the [eleventh experiment](#source-m8a) hold. No statement of it conflicts with this plan.

| Kind | Statement | Source |
|---|---|---|
| Rule of the wiki | All parts of a packet have the same sequence. The next packet has another one, which was not used recently | H3 |
| Rule of the wiki | A part is not sent again once it is acknowledged. One without an acknowledgement is sent again a limited number of times | H5 |
| Rule of the wiki | The sender decides whether to compress. The leaf of this experiment never does. The [fourteenth](#fourteenth-experiment) adds that | H2 |
| Advice of the wiki | 10 seconds between attempts, 26 seconds in all, at most 476 bytes after the header | H6 |

All other numbers and rules below are choices of this experiment, and no advice for another program.

### Rules of the sender (M8c)

[`gnd_out.blood`](../gnd_out.blood) has the rules, without a socket or a clock. [`loopback/mail.blood`](../loopback/mail.blood) has the socket.

- **Start.** The packet starts when the session is active and the last byte of the `/LNI` is written. It has to be exactly one packet of at most 7616 bytes. If not, nothing is sent. There is one packet at a time and no queue.
- **Parts.** Each has 476 bytes and the last one what is left, so none is empty. Each asks for an acknowledgement.
- **Sequence.** Each packet has the next number, and none comes twice in a session: after 65,536 packets nothing starts. A leaf that starts again does not know which numbers it used before. If it uses one of them within the time that the receiver remembers, the receiver can take a new packet for an old one.
- **Attempts.** The next attempt of a part comes 10,000 ms after its last one, measured from the clock that the leaf reads when the socket has taken the datagram. A leaf that wakes late sends once and counts from there. It never catches up.
- **End.** The time is over 26,000 ms after the start, whatever happened in between. In the ideal case a part goes out at 0, 10,000 and 20,000 ms.
- **Acknowledgements.** One counts if it comes from the exact address and port, has none of the flags `01`, `02`, `10` and `20`, and names the sequence that is being sent and a part that has left. Anything else changes nothing. An acknowledgement gets no answer. The two directions share nothing, so the same sequence can be in use in both.
- **A socket that takes nothing.** That attempt was none. The leaf waits for room, and decides again when there is some. After an interruption it does so at once. Any other error, or a datagram that was taken only in part, ends the delivery.
- **The session.** No outcome of the packet ends the TCP session. The end of the session cancels the packet.

**Order at the same moment.** A stop comes first, then the 26,000 ms, then the datagrams that are there, and then an attempt. Before each attempt, the leaf reads up to 64 waiting datagrams, and it sends one part in each round, so that TCP has its turn in between. The clock has whole milliseconds and is read again before each datagram. So an acknowledgement counts by the time when the leaf reads it, and one that arrived in time but is read at 26,000 ms is late.

**What the leaf can say.** The report has one of these outcomes, with the attempts of each part and the parts without an acknowledgement:

| Outcome | What it means |
|---|---|
| `Confirmed` | Each part arrived. It does not say that the receiver took the packet |
| `TimedOut` | At least one part has no acknowledgement. The receiver can have the packet all the same |
| `Failed` | The socket of the leaf gave an error |
| `Cancelled` | The session ended first |
| `Refused` | The packet did not start |

### The two decisive cases

The packet `/A` has 953 bytes: `80 B5 03 41`, and a body in which byte i is i modulo 251. The sequence is `12 A7`:

| Part | Header | Bytes of the packet | Size of the datagram |
|---|---|---|---:|
| 1 | `47 4E 44 02 12 A7 01 03` | 0 to 475 | 484 |
| 2 | `47 4E 44 02 12 A7 02 03` | 476 to 951 | 484 |
| 3 | `47 4E 44 02 12 A7 03 03` | 952, which is `C3` | 9 |

The hub acknowledges parts 1 and 3 at once. In one case it throws the first part 2 away. In the other it uses that part and keeps the acknowledgement, `47 4E 44 00 12 A7 02 00`, to itself. In both it acknowledges the second part 2:

| Case | | Datagrams of the leaf | Bytes | Handed on before the second part 2 | At the end |
|---|---|---|---:|---:|---:|
| Data thrown away | Expected | 1, 2, 3, 2 | 1461 | 0 | 1 |
| | Observed | 1, 2, 3, 2 | 1461 | 0 | 1 |
| Acknowledgement not sent | Expected | 1, 2, 3, 2 | 1461 | 1 | 1 |
| | Observed | 1, 2, 3, 2 | 1461 | 1 | 1 |

The leaf gets the same acknowledgements and sends the same bytes in both. Only the receiver knows that they are different. The order of the first three is known from the offline tests, not from their arrival over UDP.

### Offline tests (M8c)

- **All histories.** Each attempt of a part can lose the data, lose the acknowledgement, or succeed, which ends the history of that part. With three attempts there are 15 histories of one part and 3375 of three parts. A test plays them all with a simulated clock and compares each datagram, its time, the end and the packets handed on with a model written apart. They are in `blood test`, so CI runs them:

  | The sender | Packets handed on | Expected | Observed |
  |---|---:|---:|---:|
  | Confirmed | 1 | 343 | 343 |
  | Timed out | 1 | 2401 | 2401 |
  | Timed out | 0 | 631 | 631 |
  | Confirmed | 0 | 0 | 0 |

- **By example.** 476 and 477 bytes, 952 and 953, 7616 and 7617. Fourteen datagrams that confirm nothing. An acknowledgement that is left over from the packet before. All 65,536 sequences. The limits at 9999, 10,000 and 10,001 ms and at 25,999, 26,000 and 26,001 ms. After a second attempt at 19,000 ms there is none at 20,000 ms.
- **Generated deliveries.** A packet of 1 to 16 parts. Each attempt arrives up to two times, up to three seconds late, with acknowledgements that are lost or up to 27 seconds late, among datagrams that confirm nothing. The expected attempts come from arithmetic on the draws, and all draws come before the run. The clock of this test is never late.
- **With scripted sockets**, in [`bind-first/sending_tests.blood`](../bind-first/sending_tests.blood). A blocked second attempt, with and without an acknowledgement before there is room. An interruption, an error and a cut datagram. A leaf that wakes late, to the millisecond around both limits. A stop at the moment when an attempt is due. An `/LNI` whose last byte has to wait. 64 and 65 foreign datagrams before the acknowledgement that would save an attempt. The same sequence in both directions.

The longer run of the generated test has 20,000 seeds, took two seconds and passed:

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test gnd_out_tests.blood -k 'each part goes out' --engine native --seeds 0:20000
```

**One failure, repeated.** A small defect was put into a copy: the leaf still wakes up at the right time, but if something else wakes it 1 ms before that, the part goes out already. The generated test fails on seed 259 and on none before it. The `--replay` command that `--engine vm` prints fails with this defect and passes without it.

### Results on the wire (M8c)

The answer is yes, for this computer and this hub. [`bind-first/send_hub.py`](../bind-first/send_hub.py) runs these scenarios at the same time, with the real 10 and 26 seconds:

| Scenario | Expected | Observed |
|---|---|---|
| Data thrown away | The first case above, and no other datagram until 11.5 seconds after the second part 2 | The same |
| Acknowledgement not sent | The second case above, and no other datagram until then | The same |
| Never acknowledged: the hub keeps back every acknowledgement of part 2. A stranger sends it three times, and the hub sends four other datagrams that do not count | Part 2 three times, parts 1 and 3 once. The hub hands the packet on once. The leaf says `TimedOut` with part 2 open, and an acknowledgement after that changes nothing | The same |
| Stopped: the leaf is stopped while it waits | `Cancelled` with parts 2 and 3 open | The same |

Each ran three times with the code of this experiment, and passed each time. Before that, in the very first run, the one that is never acknowledged had failed: the hub allowed fewer waits than its own pings need. That limit now depends on the number of pings, and the leaf did not change.

In all scenarios but the last, the hub also sent `08 50 49` over TCP about once a second, during the wait and after the outcome. Every answer was `08 50 4F`, and no other byte came. In the two decisive cases, the leaf took packets from the hub over UDP while it waited, one of them with the sequence `12 A7`. Every part came from the port in `NA`, and the leaf had no socket after its report.

**Times.** The hub uses the time when the kernel got each datagram. In all runs, part 2 came again after 10.000 or 10.001 seconds, also in six more runs of each scenario while the four processors of the computer were kept busy. The hub allows 0.002 seconds less than 10, because the leaf counts whole milliseconds, and 1.5 more, for a busy computer. At first it used the time when it read a datagram itself, and saw intervals from 9.940 seconds on when many runs shared the computer. That was the delay of the hub and not of the leaf. A run that hangs is ended after 60 seconds by a watchdog, which counts as a failure of the run and not as an end by the leaf.

**Left out, not lost.** The hub got every datagram, and threw away or kept back on purpose what the scenarios call lost.

**Deliberate defects.** The first eight were chosen before the code was written, with the place where each should be found. Each was alone in a temporary copy that compiled. The numbers are the tests or scenarios that failed, of the four that the hub runs:

| Defect | Tests in CI | Scripted tests of the leaf | Test hub |
|---|---:|---:|---:|
| A second attempt sends every part | 3 | 5 | 3 |
| A second attempt has another sequence | 3 | 10 | 3 |
| One acknowledgement confirms the packet | 7 | 6 | 4 |
| An acknowledgement from another port counts | 0 | 3 | 1 |
| An acknowledgement counts before the part has left | 1 | 0 | 0 |
| Each datagram starts the 26 seconds again | 4 | 7 | 1 |
| An acknowledgement is ignored while the socket is blocked, so the part goes out | 0 | 1 | 0 |
| The leaf does not wake up for its own datagrams, only for events | 0 | 18 | 4 |
| Added later: no datagram is read before an attempt | 0 | 1 | 0 |
| Added later: after a late wake, the leaf catches up | 1 | 3 | 0 |

These are the first results. One differs from the plan: the scripted tests did not find the fifth defect. A test was added for it, and after the review another one for the limit of 64 datagrams. With both, the numbers of the third column are 7, 12, 8, 4, 1, 8, 2, 20, 2 and 4, and a leaf that reads on without that limit fails the second test. CI does not find the fourth, the seventh, the eighth and the ninth, because only a socket, scripted or real, shows them.

**One error of the tests.** The first long run failed on seed 376. The generator gave a packet of 259 bytes a length field of one byte, which cannot hold 256, and the leaf refused it. The eight seeds of `blood test` had no such size. The generator was wrong and the leaf was right.

### Memory (M8c)

| What | Limit | Measured |
|---|---|---|
| Held while the packet is sent | The packet, 7616 bytes, and 16 records of 24 bytes: 8000, and a small fixed state | 7616 and 16 of 24 |
| Held after the end | The records, for the report | No byte of the packet |
| Allocated at the start | The records. The packet moves in without a copy | 392 |
| Allocated for one attempt, and freed after it | One datagram: 484 | 520 |
| Allocated in all for the largest packet, each part three times | 48 datagrams: 23,232 | Not measured. 48 times 520 is 24,960 for the attempts alone, and 25,352 with the 392 of the start |

This is apart from the memory of the receiver, which has not changed, and from the text of the report. `gnd_out_tests.blood` checks the measured numbers.

### Run it (M8c)

```sh
scripts/udp-send.sh
```

It takes about 36 seconds, and the paths of the scenarios run beside each other. A number after the command changes how often each one runs. `scripts/udp-gnd.sh` stays at about four seconds, and `scripts/verify.sh` took 5.2 seconds. The code of this experiment is commit `23777bf61260585e98f8cb96046a2b30098cd4bb`.

### What Blood was like to use for M8c

These hold for version 0.0.26:

- One pure state machine served the exhaustive test, the generated test, the scripted sockets and the real ones.
- All 3375 histories run in less than two seconds with the other tests of the file, so they did not need a command of their own.
- A generated test needs its long run: eight seeds did not show the error of the generator.
- Two files of one package cannot have a function or a type with the same name, also when both are only for tests. That cost two new names.
- No confirmed compiler defect was found.

### Limits (M8c)

- One packet in a session of the leaf that runs. Two in a row are tested only offline.
- No compression, no queue, no extended acknowledgement, and no other pace when many parts are lost.
- The generated test has no late clock and no blocked socket. Those are examples only.
- No network lost, repeated or reordered anything. A blocked socket was only scripted.
- The leaf and the hub come from one author and one reading of the reference. No other client took part, so this is no evidence of interoperability.
- One computer, Linux x86-64 under WSL2.

## Fourteenth experiment

**Question.** Can the same leaf send and take a packet that is compressed with zlib, with nothing but Blood's standard library, with a limit on what comes out while it is being decompressed, and with the acknowledgements, the delivery and the second attempts of the last three experiments unchanged?

The leaf, the sockets and the limits to `127.0.0.1` are those of the [thirteenth experiment](#thirteenth-experiment). The leaf takes compressed packets whenever it has a sender. It sends one only if it is started with the word `zlib` after the packet.

### Source (M8d)

The reference is still at commit `098393236812213d526205c2ecefee76bc201837`, and the links of the [eleventh experiment](#source-m8a) hold. No statement of it conflicts with this plan.

| Kind | Statement | Source |
|---|---|---|
| Rule of the wiki | Software must support compression. The sender decides for each packet | H2 |
| Rule of the wiki | The whole packet is compressed, in the zlib format, and then split. The flag `01` says so | H2 |
| Rule of the wiki | The receiver joins the parts in the order of their numbers, and then decompresses the result if the flag `01` is set | H2, H5 |
| Read in the source of four writers | They set `01` in each part of a compressed packet | W1, W2, W4, W5 |
| Read in the source of two of them | Each tries only from a size of its own, 45 bytes in one and more than 64 in the other. The first keeps the result only if it is smaller | W1, W5 |

All other numbers and rules below are choices of this experiment, and no advice for another program.

### The library first

Before any other code, a small program was compiled and run with [`std.compress.deflate`](https://github.com/anomalyco/blood/blob/v0.0.26/std/compress/deflate/lib.blood) of the pinned version. `inflate_zlib` reads one stream in the format of [RFC 1950](https://www.rfc-editor.org/rfc/rfc1950). The stream here is `78 9C 73 60 72 64 64 02 00 02 14 00 87`, which holds the five bytes `40 02 41 01 02`:

| Input | Limit | Expected | Observed |
|---|---:|---|---|
| The stream | 5 | `40 02 41 01 02` | The same |
| The stream | 4 | Too much output | `OutputTooLarge` |
| Last byte `86` instead of `87` | 5 | A wrong checksum | `ChecksumMismatch` |
| One byte `00` after the stream | 5 | Refused | `Malformed` |

So the library can do what the question asks, and this leaf has no decoder of its own. The library also has functions that accept bytes after the stream or only its beginning. This leaf uses neither. The library calls `max_out` a hard bound on the bytes that a decoder writes. An error alone does not show that, so an [offline test](#offline-tests-m8d) also measures it. The option says nothing about the memory of the decoder itself. A second option, `max_blocks`, stays at its default of 1,000,000: a block takes at least 10 bits, so 7616 bytes cannot hold more than 6092.

### Rules of this leaf (M8d)

**It sends** ([`gnd_out.blood`](../gnd_out.blood)):

- The packet has to be exactly one packet of at most 7616 bytes before anything is compressed.
- With `zlib`, the whole packet is compressed once. The stream is used only if it is strictly shorter. If not, the packet goes as it is, without the flag `01`.
- That choice comes before the number of parts, and holds until the end. All parts have the flags `03`, or all have `02`.
- A second attempt sends the same bytes again. Nothing is compressed twice.
- The start, the sequences, the times, the outcomes and the one receiver are those of the thirteenth experiment.

**It takes** ([`gnd.blood`](../gnd.blood)):

- The first datagram that gets a place fixes the count and the flag `01` for its sequence, whichever part it is. A datagram with the other flag is a conflict, also with the same payload and also after the last part. It gets no acknowledgement and changes nothing.
- The flag `02` still belongs to each datagram. The 64 places, the two times of 30 seconds and the one sender do not change.
- The leaf keeps the parts as they arrived, and compares copies with those bytes.
- When the last part is there, it joins them and starts the decoder, once. The bytes have to be exactly one zlib stream, and no more than 7616 bytes may come out. The stream itself can be longer than the packet in it.
- What comes out has to be exactly one packet for the reader of the [second experiment](#second-experiment). The consumer gets those bytes.
- The leaf counts three failures apart: no good stream, too much output, and no whole packet. In each case the last part is acknowledged if it asks for that, because it arrived. Nothing is handed on, and the packet is remembered for 30 seconds like any other. The leaf never tries to read the stream as a packet.

### The decisive pair

The packet `/A` has 3076 bytes: `80 00 0C 41` and a body of 1024 generated bytes, three times. Python's zlib 1.4 makes 1110 bytes of it at level 6, in parts of 476, 476 and 158. A second sequence has the same three parts, with one bit of the last byte changed, which belongs to the checksum. Both arrive in the order 3, 1, 3, 2, 2, and each datagram asks for an acknowledgement:

| Stream | After each datagram | Expected | Observed |
|---|---|---|---|
| Good | Acknowledged part | 3, 1, 3, 2, 2 | The same |
| | Times that the decoder has started | 0, 0, 0, 1, 1 | The same |
| | Packets handed on | 0, 0, 0, 1, 1 | The same |
| | Bad streams at the end | 0 | 0 |
| Bad checksum | Acknowledged part | 3, 1, 3, 2, 2 | The same |
| | Times that the decoder has started | 0, 0, 0, 1, 1 | The same |
| | Packets handed on | 0, 0, 0, 0, 0 | The same |
| | Bad streams at the end | 1 | 1 |

The offline test sees each step. It also sends a copy 29,999 ms later, which is acknowledged without the decoder, and then another packet, which is handed on. Over the sockets, the acknowledgements were read one by one. The other rows come from the counts at the end, and there too the next packet was handed on. An acknowledgement therefore says nothing about the stream.

### Offline tests (M8d)

They are in [`gnd_zlib_tests.blood`](../gnd_zlib_tests.blood), which CI runs, and with scripted sockets in [`bind-first/zlib_tests.blood`](../bind-first/zlib_tests.blood):

- **Kinds of blocks.** Stored, with fixed codes and with dynamic codes. The type of the first block is read from its bits.
- **The limit.** One whole packet of 7615, 7616 and 7617 bytes, each from a stream of 37 bytes. The first two are handed on. The third is too large, and is not counted as a bad packet. 7616 bytes that are no packet are counted as one.
- **The limit acts early.** A stream of a million zeros is refused as too large, with 15,977 bytes allocated for its last part. So the decoder stops, and does not write all of it first.
- **Streams that are no use.** Raw DEFLATE, gzip, a stream that needs a dictionary, each of the 13 beginnings of the short stream, each byte of the checksum changed, a byte after the stream, two streams, two packets in one stream, nothing in it, and a packet with the flag `01` that is not compressed. After each one the next packet is handed on.
- **Cuts.** The short stream cut at each of its 12 places, in both orders, and in 13 parts of one byte. So the header and the checksum are cut too.
- **The rest.** The other flag for each part, before and after the end. Both times, to the millisecond. A compressed packet and an ordinary one between each other. All places taken.
- **Sending.** The end of the time and a cancelled delivery, which let the stream go. The forms of the table below, a stream of exactly the size of its packet, which is not used, and a packet of 7617 bytes, which is refused although its stream would have 37.

One old test expected a compressed datagram to be dropped, and so did one step of the test hub of the eleventh experiment. Both cases moved to the new tests, where the leaf takes that packet. The 3375 histories of the thirteenth experiment still give 343, 2401, 631 and 0.

**Generated packets.** Bodies of 1 to 7612 bytes, of zeros, a short period, a repeated block or noise, compressed at levels 1 to 9 or not, with a bad checksum in some, in 1 to 16 parts with any cuts, in any order, with copies and with datagrams that have another flag, byte or count. All draws come before the run. The longer run has 20,000 seeds, took three seconds and passed:

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test gnd_zlib_tests.blood -k 'a packet with or without' --engine native --seeds 0:20000
```

With the fourth defect below, the `--replay` command that Blood prints fails. The same command passes without the defect.

### Results on the wire (M8d)

The answer is yes, for this computer and this hub. [`bind-first/zlib_hub.py`](../bind-first/zlib_hub.py) compresses and decompresses with Python's zlib, so each end reads what another implementation wrote.

**The leaf sends.** The same packets with and without the word `zlib`. The bytes include the headers of eight bytes, and leave out the acknowledgements, which are eight bytes for each part:

| Packet | | Parts | Flags | Bytes over UDP |
|---|---|---:|---|---:|
| 953 bytes, of the thirteenth experiment | Without | 3 | `02` | 977 |
| | With `zlib` | 1 | `03` | 292 |
| 3076 bytes, of the decisive pair | Without | 7 | `02` | 3132 |
| | With `zlib` | 3 | `03` | 1133 |
| 5 bytes | With `zlib` | 1 | `02` | 13 |
| 7616 bytes of noise | With `zlib` | 16 | `02` | 7744 |

These packets were made to be easy or hard to compress. They say nothing about the savings with real traffic.

**A second attempt.** The leaf sent the 3076 bytes in three parts, and the hub did not acknowledge the first part 2. That part alone came again, with the same bytes, after 10.000 seconds in one run and 10.001 in the next. The receiver of the hub had handed the packet on after the first three datagrams, and did not do it again when part 2 came back. In all, the leaf sent 4 datagrams with 1617 bytes. During the wait it answered a ping over TCP about once a second, and took a compressed packet from the hub with the same sequence.

**The leaf takes.** The decisive pair, the three sizes around the limit, a stored stream of 7616 bytes in 16 parts for a packet of 7605, 13 streams that are no use, the other flag, and two packets between each other. All went as planned.

**A corpus in both directions.** In 64 runs, each made from its number alone, the leaf opened 510 streams of Python, with any level, window, memory and strategy that Python offers. It sent 64 packets, 40 of them compressed, and Python opened those 40. The hub also checks that a stream which the leaf uses is shorter than its packet, and that Python would save four bytes at most on a packet that the leaf did not compress. No stream needs to have fixed bytes for this: Blood makes 1109 bytes of the packet of 3076, and Python 1110.

### Deliberate defects (M8d)

They were chosen before the code was written, with the place where each should be found. Each was alone in a temporary copy that compiled. The numbers are the tests that failed, and for the test hub its failed scenarios, with eight runs of the corpus:

| Defect | Tests in CI | Scripted tests of the leaf | Test hub |
|---|---:|---:|---:|
| Each part is compressed by itself | 1 | 1 | 5 |
| The count comes from the size before compression | 1 | 1 | 5 |
| Part 2 lacks the flag `01` | 1 | 1 | 2 |
| A datagram with the other flag is accepted | 2 | 0 | 1 |
| The limit is one byte higher | 1 | 0 | 1 |
| Bytes after the stream are accepted | 1 | 0 | 1 |
| The last part of a bad stream is not acknowledged | 3 | 1 | 3 |
| A copy after the end starts the decoder again | 5 | 1 | 4 |
| Added later: the limit is checked only after everything is decompressed | 2 | 0 | 0 |
| Added later: the other flag starts the 30 seconds again | 2 | 0 | 0 |
| Added later: a stream is used only if it is half as long | 1 | 0 | 1 |

The first eight are first results, and each defect was found where the plan said, with the three zeros. The last three came after the review. Older tests in CI find them too, but no test measured directly that the decoder stops early, none had the other flag just before the end of the first 30 seconds, and the hub could not see the third. Two tests and a check in the hub were added for that.

**One error of the tests.** In the first run, 12 of the 64 runs of the corpus failed. The hub joined two pieces of a stream in the wrong order, so the streams were broken and the leaf was right to refuse them. The hub now opens each stream itself before it sends it.

### Memory (M8d)

The first three rows count every allocation, also what is freed at once. They are no peak:

| What | Without zlib | With zlib |
|---|---:|---:|
| Allocated when a packet of 7616 bytes starts | 392 | 391,408 for noise, 382,848 for zeros |
| Allocated when the packet of 3076 bytes starts | 176 | 283,904 |
| Allocated for the last part of a packet that comes in | 8144 at most | 15,768 at most |
| Held for a packet that goes out | Its bytes | Its stream, or its bytes if they are shorter. 4096 bytes are reserved for a stream of 37 |
| Held for a packet that comes in | Its parts | Its parts, still compressed. The consumer's copy of 7616 bytes had 8704 reserved |

The second packet of a process allocates as much as the first. The memory of the process shows a little about the peak: a program that compresses 7616 bytes of noise had 1.9 MB resident before, 2.4 MB after the first time, and still 2.4 MB after 10,000 more times and 10,000 streams opened. So the work is freed. The peak of the leaf itself was not measured.

A temporary test, which is not in the repository, measured the time, 2000 times for each packet, in three rounds that differ by 12 % at most. Without `zlib`, the start is that of the thirteenth experiment:

| Packet | Start without zlib | Start with zlib | Opening the stream |
|---|---:|---:|---:|
| 5 bytes | 0.2 µs | 21 µs | 0.5 µs |
| 953 bytes | 0.2 µs | 41 µs | 2.4 µs |
| 3076 bytes | 0.3 µs | 196 µs | 36 µs |
| 7616 bytes, zeros | 0.3 µs | 207 µs | 9.5 µs |
| 7616 bytes, noise | 0.3 µs | 338 µs | 1.5 µs |

These are times of one computer. The first use of a process was not measured alone.

### Run it (M8d)

```sh
scripts/udp-zlib.sh
```

It takes about 25 seconds, 20 of them for the second attempt and the silence after it. A number after the command changes how many runs the corpus has. `scripts/verify.sh` took seven seconds. The code of this experiment is commit `069d743cbc93ace4516a62c494346a7fb4339218`.

### What Blood was like to use for M8d

These hold for version 0.0.26:

- The standard library had what was needed: an exact reader with a limit, separate errors for too much output and a bad checksum, and a writer. No package, no `ffi` and no new capability.
- The functions that accept bytes after the stream say so. That `inflate_zlib` refuses them is not in its description. The small program showed it.
- The writer allocates between 380 and 392 KB in all for a packet of 7616 bytes. Another function takes a scratch space that can be used again. One packet for each run does not need it.
- The lint refuses a handler that hides which error it caught, and led to a better one.
- No confirmed compiler or library defect was found.

### Limits (M8d)

- At most 7616 bytes, before and after compression, and at most 16 parts.
- The leaf has one level of compression, the default of the library, and no smallest size for trying.
- With this leaf, a bad stream costs the whole packet: the sender gets all its acknowledgements and does not learn of it.
- 30 seconds of memory were tested offline and not on the sockets.
- No network lost, repeated or reordered anything.
- The two implementations of zlib are independent. The leaf and the hub are not: they have one author and one reading of the reference. No other client took part, so this is no evidence of interoperability.
- One computer, Linux x86-64 under WSL2.

## Fifteenth experiment

**Question.** Given the body of an answer that a GWebCache sends to a request for Gnutella2 hosts, can a reader tell an invalid answer, a valid answer without hosts and an ordered list of different candidates apart, however the bytes arrive?

A GWebCache is a web page that gives a program addresses to start from. This experiment reads such an answer, offline, and never asks for one. `g2ctl gwc inspect` takes the body from standard input. It opens no connection, looks up no name and stores nothing.

### Source (M9a)

Each source was read at one revision:

- **The documents.** Claims H1 to H10 of the reference, commit `098393236812213d526205c2ecefee76bc201837`, [*Finding hubs through a GWebCache*](https://github.com/gnutella2-community/gnutella2-spec/blob/098393236812213d526205c2ecefee76bc201837/specifications/gwebcache.md). They cite the developers' guide, GWC2, and a page of the Shareaza wiki. For details, the [copy of GWC2](https://github.com/gnutella2-community/gwc-edge/blob/2538b8a0b571a3fbdf0996f2e29ff4505c91a45a/docs/spec/gwc2-newgwc.html) in gwc-edge, steps 2 and 3.
- **One cache.** [gwc-edge](https://github.com/gnutella2-community/gwc-edge) 0.8.3, commit `2538b8a0b571a3fbdf0996f2e29ff4505c91a45a`: `get_reply`, `render` and `HostEntry::render` in [`response.rs`](https://github.com/gnutella2-community/gwc-edge/blob/2538b8a0b571a3fbdf0996f2e29ff4505c91a45a/crates/gwc-core/src/response.rs), and `parse` in [`query.rs`](https://github.com/gnutella2-community/gwc-edge/blob/2538b8a0b571a3fbdf0996f2e29ff4505c91a45a/crates/gwc-core/src/query.rs).
- **One client.** Shareaza, as gwc-edge's [protocol notes](https://github.com/gnutella2-community/gwc-edge/blob/2538b8a0b571a3fbdf0996f2e29ff4505c91a45a/docs/protocol.md) describe it at the same commit. They read an older Shareaza, commit `f24b0ce3753067e02fb6ee7dbf82d8c214c291d2` of ansani/Shareaza. Nothing was run.

The answer is one to a request with `get=1`, `hostfile=1`, `net=gnutella2` and `ping=1`. A real request needs `client` too (H4). Without it, gwc-edge answers `i|error|client required`.

### Rules of this reader

The third and the last column are not the same thing. The last one holds the choices of [`gwc.blood`](../gwc.blood), which are no advice for another program.

| Subject | Documents | gwc-edge writes | Shareaza, by those notes | This reader |
|---|---|---|---|---|
| Line end | CR, LF or CRLF | LF, also after the last line | CR or LF, and skips empty lines | All three. An LF after a CR belongs to it, also in another read. Empty lines are skipped |
| Last line without an end | Nothing | Never | The notes name no rule | Refused. A number that is cut short is still a number |
| Form of a line | One letter or digit, then a bar (H5) | `i`, `h` or `u` | Refuses the answer for most other text | The same form. Anything else refuses the answer |
| Upper and lower case | `I`, `H`, `U` | Lower case for Gnutella2 | No difference | No difference, in letters, words and networks |
| Pong | In the answer to a request with `ping=1` (H9) | First line, with `gnutella2` | The notes name no need for it | Needed, with a field for the name. Its place does not matter |
| Networks in the pong | An extension of the wiki, joined by hyphens (H6) | `gnutella2` | If there, one must be `gnutella2` | The same. If absent, the answer is valid and the network `unstated` |
| `i\|nets` and `i\|networks` | Extensions of the wiki, by gwc-edge's notes | Never | One must be `gnutella2` | The same, and all such lines must agree with the pong |
| `i\|net-not-supported` | The cache does not serve the network (GWC2, *Extras*) | Never | Ignores it | Another network, refused |
| `i\|error` | Nothing in GWC2 | For a request it cannot read | Ignores it | An error of the cache, refused |
| Line that starts with `ERROR` | An answer that starts so is an error (H8) | Never | Refuses other lines that contain the word, with one exception | Refused in any line |
| `i\|force\|remove` | Nothing in GWC2 | Never | Removes the cache from its list | Refused. Nothing is removed, as there is no list |
| `i\|update\|WARNING\|bad url` | GWC2 has warnings in the answer to an update | Never | Removes the cache from its list | Counted as `other`: the request has no update that it could be about |
| Other `i` lines | To be expected (H5) | `i\|support\|gnutella2` if asked | Uses the period in `i\|access\|period`, ignores the others | Counted as `other` |
| Lines with another letter or a digit | To be expected (H5) | Never | Refuses the answer | Counted as `other` |
| No host in the answer | A cache always sends at least one line (GWC2, step 2) | The pong and its own `u` line | A success only if it took a host or a cache | Valid, without candidates |
| Host | Address, port and age. No leading zeros in the address | Those three, and up to five more fields | At least those three, and a bad value in some of the later ones refuses the answer | Four decimal numbers from 0 to 255, a port from 1 to 65535 and an age, without signs, spaces or leading zeros. Later fields are not read |
| Age | Seconds, no highest value | At most a year | At most a year | Fits 32 bits. More than a year is reported as a year |
| `u` line | `http://` address and age | Its own address last | Reads the address of a cache | `http://` is counted as a cache, others as `other`. Never a host, and not repeated |

- **The same host twice** is the same address and the same port. It is one candidate, in the place of its first line and with the lowest age. Two ports of one address are two candidates.
- **Hosts without a pong** are refused, because the request asks for one, the guide describes it and gwc-edge sends it. Nothing in those notes says that Shareaza needs one.
- **A valid answer without hosts** has no known cause. gwc-edge writes the same lines when it has no host and when it limits how often one address may ask, so the reader does not guess.
- **A candidate** is an address in the right form and nothing more. The addresses in these tests are reserved for documentation, and the reader takes them. Whether a program may contact an address is a separate decision, and has to come before any connection. IPv6 is outside this experiment and refuses the answer.
- **Control bytes**, NUL and tab included, refuse the answer. Bytes above 127 can stand in text that is not used.

**Limits.** 65,536 bytes, 1024 bytes in a line without its end, 256 lines with the empty ones, and 64 candidates. Those for bytes, for the length of a line and for candidates are checked before anything more is stored, and that for lines at the end of a line. Beyond a limit there is no answer, and never a shorter one. A repeated host in a full list can still lower its age.

**One result, at the end.** `feed` takes bytes and says only whether more of them can matter. `finish` gives the answer or the first problem in the order of the bytes, so the pieces cannot change it. After a problem the reader lets its candidates go and looks at no later byte. `finish` uses the reader up: a second call, or more bytes after it, [do not compile](#what-blood-was-like-to-use-for-m9a).

### The main answer

```sh
printf 'i|pong|lab|gnutella2\nh|192.0.2.10:6346|90\nh|192.0.2.10:6346|12\nh|192.0.2.10:6347|30\nh|198.51.100.8:6346|7\nu|http://cache.invalid/|0\n' | ./g2ctl gwc inspect
```

```text
network=gnutella2 hosts=4 duplicates=1 candidates=3 caches=1 other=0
candidate=192.0.2.10:6346 lowest_age=12
candidate=192.0.2.10:6347 lowest_age=30
candidate=198.51.100.8:6346 lowest_age=7
```

The expected results were written down before the reader. Each body was read whole, one byte at a time, and cut in two at every place:

| Body | Expected | Observed |
|---|---|---|
| The main answer, with LF, CR and CRLF | 4 hosts, 1 duplicate, 3 candidates, 1 cache | The same |
| Only the pong and the `u` line | Valid, no candidate | The same |
| One more host at the end, with port 65536 | Refused at line 7, no candidate | The same |
| `gnutella` in the pong | Another network, line 1 | The same |
| The two ages of the repeated host swapped | The same answer | The same |
| A line for another network after the hosts | Refused at line 7, no candidate | The same, for four such lines |
| A host and no pong | Refused | The same |

An error is one line on stderr with exit code 2, and nothing is on stdout. It gives the number of the line and never its text:

```console
$ printf 'i|pong|lab|gnutella2\nh|192.0.2.10:6346|12\nh|203.0.113.5:65536|1\n' | ./g2ctl gwc inspect
g2ctl: invalid GWC answer: the port in line 3 is not a number from 1 to 65535
```

### Tests (M9a)

[`gwc_tests.blood`](../gwc_tests.blood) checks the structured result, and [`scripts/smoke.sh`](../scripts/smoke.sh) the executable.

- **Answers of a real cache program.** `get_reply` and `render` of gwc-edge were compiled and called with invented hosts, outside this repository. Three of the bodies that they wrote are tests here: one with three hosts, one without hosts and one with the support line. gwc-edge is no dependency of g2ctl.
- **The edges of each limit:** one less, exact and one more in the tests, and one more in the executable too.
- **A slow pipe.** The executable gets the first half of a host line, and the rest 0.2 seconds later.
- **Generated answers.** Hosts, repeated hosts, other lines, line ends and cuts are drawn. The expected result comes from the draws and not from the text. A quarter of the bodies have one bad line, with a known reason and number.
- **Damaged answers.** Up to three bytes of a generated body are changed, added or removed, or its end is cut off. The expected result comes from a second reader in the tests. It has the whole text, splits it into lines and fields, and checks a number by writing it again. Both readers have one author and one plan, so they can share a wrong decision.

Both generated tests pass on the seeds 0 to 19,999, in under two seconds each, and CI runs the seeds 0 to 7. No draw is thrown away. Of the 20,000 generated bodies, 15,050 are valid and 4213 of those repeat a host. Of the damaged ones, 6176 are valid, and the others have 13 different problems.

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test gwc_tests.blood -k 'a generated answer' --engine native --seeds 0:20000
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test gwc_tests.blood -k 'a damaged answer' --engine native --seeds 0:20000
```

### Deliberate defects (M9a)

The first eleven defects were chosen before any of them was run, and most before the reader was written. Each was put alone in a copy that still compiled. The numbers are failing tests, failing generated tests of the two, and failing invocations of the executable:

| Defect | Fixed tests | Generated, 8 seeds | Generated, 2000 seeds | Executable |
|---|---:|---:|---:|---:|
| The same address with another port is a duplicate | 3 | 1 | 2 | 2 |
| The highest age is kept | 4 | 2 | 2 | 2 |
| A `u` line counts as a host | 5 | 2 | 2 | 3 |
| `gnutella` is enough | 2 | 0 | 2 | 2 |
| A late error still gives the candidates before it | 11 | 1 | 2 | 8 |
| The command writes before the end of the input | 0 | 0 | 0 | 12 |
| The line after a CRLF in two reads is lost | 2 | 1 | 2 | 1 |
| 65,537 bytes are taken | 1 | 0 | 0 | 1 |
| 1025 bytes in a line are taken | 2 | 0 | 0 | 1 |
| 257 lines are taken | 1 | 0 | 0 | 1 |
| 65 candidates are taken | 1 | 0 | 0 | 1 |
| Added later: the command stops at the first read that is not full | 0 | 0 | 0 | 1 |

- All are found by CI. The generated bodies are too small for the limits, as planned.
- These are the numbers for the final tests. In the first run, the executable missed the defects with 65,537 bytes and 257 lines, because its one body over the limit was much too long. The exact cases were added after that. The last defect came from the review, and only the case with the slow pipe finds it, which was added for it.
- The generated case that finds the lost line was reduced and replayed. It fails again with the defect, and passes without it.

**One real defect was found,** by measuring and not by a test. The first version searched the networks of an `i|networks` line from its start for every field. 1500 readings, 300 each of five bodies, did not end in 30 seconds. Now the search goes through the line once. No test measures time, so none would notice its return.

### Memory and time (M9a)

- **Held.** A full reader holds 1792 bytes: a line of 1024 and 64 candidates of 12. That excludes the fixed size of the reader and the input. The command reads 4096 bytes at a time.
- **Allocated on the way.** The sum is 3656 bytes for a full list and a full line, and 2120 for a body of 65,536 bytes. A million bytes without a line end stop at byte 1025.

| Body | Bytes | One reading |
|---|---:|---:|
| The main answer | 132 | 7 µs |
| 64 hosts | 1483 | 0.23 ms |
| 65 lines, 64 of them long | 65,536 | 1.8 ms |
| 60 long `i\|networks` lines | 61,260 | 3.7 ms |

A temporary test, which is not in the repository, measured the times, as means of 300 readings on one computer. `scripts/verify.sh` took six to eight seconds, and seven before the change. The code of this experiment is commit `98f76e9870535e707c60315516bc7890f346c553`.

### What Blood was like to use for M9a

These hold for version 0.0.26:

- A parameter that is moved makes the end final. `finish` takes the reader with `move`, and a small program that called it twice was refused with `use_after_move`.
- The capabilities did not change. The manifest already had the standard streams, so reading standard input needed no new permission: one permission covers all three.
- A failed comparison of two structures names the test, and not the two values.
- The command line turns `cannot read standard input` into an error of its own. Without that, Blood writes `blood failure: std.sys.IoError`.
- No confirmed compiler or library defect was found.

### Limits (M9a)

- No cache was asked, and no answer of a cache in use was read. gwc-edge wrote the lines of three tests from invented data, as a library and without HTTP.
- The reader is stricter than those notes say of Shareaza in some points and looser in others. It may refuse an answer that Shareaza uses, and take one that it refuses.
- It reads a body only. Status, headers and the length of a body belong to HTTP, which does not exist here. With a known length, the rule for the last line may change.
- A candidate says nothing about a host: not that it exists, can be reached or is a hub.
- One computer, Linux x86-64 under WSL2. The experiment changes no code that the experiments on sockets use, so they were not repeated.

## Sixteenth experiment

**Question.** Can a client ask a controlled HTTP server for Gnutella2 hosts, and give the result of `g2ctl gwc inspect` only when the whole body is there, however TCP divides the bytes?

Yes, for the small part of HTTP below and with a server that this experiment wrote. The client is an executable of its own. `g2ctl` is unchanged and still cannot connect to anything.

### Source (M9b)

- **HTTP.** [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) and [RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html). The table below names the sections.
- **The request.** [gwc-edge](https://github.com/gnutella2-community/gwc-edge) 0.8.3, commit `2538b8a0b571a3fbdf0996f2e29ff4505c91a45a`: `parse` in [`query.rs`](https://github.com/gnutella2-community/gwc-edge/blob/2538b8a0b571a3fbdf0996f2e29ff4505c91a45a/crates/gwc-core/src/query.rs), and `is_denied` and `RateKind::of` in [`policy.rs`](https://github.com/gnutella2-community/gwc-edge/blob/2538b8a0b571a3fbdf0996f2e29ff4505c91a45a/crates/gwc-core/src/policy.rs).
- **The body.** The [rules of the fifteenth experiment](#rules-of-this-reader), with the same reader.

### The request

```text
GET /?get=1&hostfile=1&net=gnutella2&ping=1&client=GCTL HTTP/1.1
Host: 127.0.0.1:PORT
User-Agent: g2ctl (alpha, unreleased)
Accept-Encoding: identity
Connection: close
```

`GCTL` is a name for this laboratory, which nobody has assigned. Before any connection, the query string went through the real code of gwc-edge, outside this repository:

| Query | What gwc-edge makes of it |
|---|---|
| The one above | Accepted: Gnutella2, hosts and no caches, a ping, no update. The client is `GCTL` without a version, and is not on the default list of denied ones |
| The same without `client` | Refused: `MissingClient`, which it answers with `i\|error\|client required` |

That shows how one parser reads the query. The test server does not use it and only compares the bytes.

### Rules of this client

The first column says what HTTP asks for. The second holds the choices of [`gwc_http.blood`](../gwc_http.blood), which are narrower. **They make it no HTTP client:** HTTP asks a client to read chunked bodies, interim answers and folded lines, and this one refused them all. The [eighteenth experiment](#eighteenth-experiment) added chunked bodies without extensions and trailer fields. A test with a cache in use would have to begin there.

| Subject | HTTP | This client |
|---|---|---|
| Version and status | | `HTTP/1.1` and 200 only. Any other final status ends the exchange with its number. No redirect is followed |
| Interim answer, 1xx | A client must read past it (RFC 9110, 15.2) | Refused |
| Line ends of the head | CRLF. A recipient may take a single LF (RFC 9112, 2.2) | CRLF only |
| One `Content-Length` | Decimal digits | The same, up to 65,536. A longer one is refused at its line, also when it fits no integer |
| `Content-Length` twice, or a list | An error, but equal values may count as one (RFC 9112, 6.3) | Refused, equal or not |
| `Transfer-Encoding` | Chunked must be read (RFC 9112, 7.1). With a length it ought to be an error (6.3) | Refused, with and without a length. Since the eighteenth experiment chunked alone is read |
| Neither of them | The body ends with the connection (RFC 9112, 6.3) | Refused |
| `Content-Encoding` | | Refused, except `identity` |
| The connection ends early | The answer is incomplete (RFC 9112, 8) | No result |
| Folded line in the head | No sender may make one, and a client must read it as spaces (RFC 9112, 5.2) | Refused |
| Bytes before the whole request is out | Without any request they are no answer (RFC 9112, 9.2). A server may answer before it has read a whole request, and a client that sends a body should watch for that (9.5) | Refused |

- **Limits.** 8192 bytes of head, with the status line and the last CRLF, 64 header fields, and 65,536 bytes of body. All the limits of the reader hold too. A declared length reserves no memory.
- **The body.** Only the bytes of the declared length go to the reader, which is finished once, when the last one is there. The client does not wait for the connection to end. Bytes after the length are not read as anything, and the connection is closed and never used again.
- **One result.** Until the body is whole there is no result, and that holds for a refusal by the reader too. A host in the first part can still get a lower age, as in the second row below, or be taken back by a bad last line.
- **The last line.** It needs its own line end also when the length is exact. The length says how many bytes the server meant to send. The line end belongs to the format of the lines. This is a local choice, to be looked at again if an independent example shows up.
- **Time.** Five seconds from the start of the connection, for everything, by a clock that does not go back. No byte extends it. From 5000 ms on, every event is a timeout, whatever it is.
- **Output.** An answer and a refusal of the reader look exactly as in `g2ctl gwc inspect`, with exit codes 0 and 2. All before that, such as a timeout, a status or a bad head, is one line on stderr with exit code 1, and repeats no text of the server.

### The seven answers

Two fragments, `a` of 42 bytes and `b` of 21, were fixed before the code:

```python
a = b"i|pong|lab|gnutella2\nh|192.0.2.10:6346|90\n"
b = b"h|192.0.2.10:6346|12\n"
```

| Declared | Sent | Expected | Observed on TCP |
|---:|---|---|---|
| 42 | `a`, connection open | One candidate with age 90, without waiting for the end | The same. The client closed first |
| 63 | `a`, then a pause | Nothing yet | Nothing on stdout or stderr for one second, with all 42 bytes read |
| 63 | `a`, then `b` | 2 hosts, 1 duplicate, one candidate with age 12 | The same |
| 63 | `a`, then the end | Incomplete, no candidate | `bytes missing from its body: 21` |
| 63 | `a`, then silence | Timeout, no candidate | The same, 5.01 to 5.09 seconds after the start of the process |
| 41 | `a` without its last LF | HTTP is whole, the reader refuses line 2 | The same, as in `gwc inspect` |
| 42 | `a` without its last LF, then the end | Incomplete, and the reader is not finished | `bytes missing from its body: 1` |

Quiet output could also come from a buffer. The first test in [`gwc_http_tests.blood`](../gwc_http_tests.blood) therefore asks the exchange itself after the 42 bytes, and it has no outcome yet.

### Tests (M9b)

**Without a connection, in CI.** `gwc_http.blood` has no socket and no clock: each event carries its time. The tests give it every answer whole, one byte at a time and cut in two at every place, the line ends of the head and of the body included. They cover each limit with one less, exact and one more, and each event at 4999, 5000 and 5001 ms.

The generated test draws an answer, its pieces and their times before it plays anything. The expected outcome comes from the draws, and for a body from the reader alone. Half of the plans try to settle within a millisecond of the deadline. CI runs 8 seeds, and 20,000 pass in just over one second: 4700 answers, 1846 refusals by the reader, 1699 bad heads, 1643 other statuses, 3271 cut short and 6841 timeouts.

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test gwc_http_tests.blood -k 'a generated answer' --engine native --seeds 0:20000
```

**With a scripted socket.** `scripts/gwc-http.sh` first tests the adapter, [`gwc-http/link.blood`](../gwc-http/link.blood), with the simulated socket, queue and clock of the sixth experiment: writes of one byte, a socket that is full for a while, interrupted reads, a reset, a cancel, a slow connection, and a wait that returns too late. Each run closes its one socket.

**On real TCP.** Then the client runs against [`gwc-http/cache.py`](../gwc-http/cache.py), which shares no code with it. All 40 scenarios pass:

- **The whole request is checked,** with its line ends, its fields and each parameter once. The server first shows that its check refuses ten wrong requests. No run had a second connection. No run had a second request either, which is checked until the client closes. Only the run that the server resets cannot show that.
- **Cuts that are sure.** The server sends the next piece only when the kernel says, twice in a row, that the client has read the one before. So the answer with both fragments was cut in two at each of its places, and read one byte at a time. In 20 more runs the server wrote without waiting, and TCP may have joined those writes.
- **Nobody else is contacted.** A second listener is the target of a redirect with status 302, and the proxy in the environment of every run. It had no visit. In the pause, the client has one socket.
- **Each body is also given to `g2ctl gwc inspect`,** which prints the same. Two were written by the serializer of gwc-edge for invented hosts. The one with a pong and a `u` line only is a valid answer without candidates, and its cause is not known. An `i|error` line with status 200 is refused.
- **Time.** After the last byte of 158 whole answers the client closed by itself, with medians from 3 to 60 ms and 165 ms at most in the first seven runs of the script, the slowest beside all other checks. The server checked each read once in the first five and twice after that. That includes the work of the server, with eight runs at once on four processors, so it depends on the load and no test has a limit for it. An answer that came one byte every 0.1 seconds ended at the deadline too, as late as the silent one.

### Deliberate defects (M9b)

These were chosen before the code. Each was put alone in a copy. The numbers are failing tests, and for TCP failing scenarios of 40:

| Defect | Fixed tests, in CI | Generated, 8 seeds | Generated, 2000 seeds | Scripted socket | TCP |
|---|---:|---:|---:|---:|---:|
| `client` is left out | 1 | 0 | 0 | 5 | 38 |
| The exchange ends at the first host | 4 | 0 | 1 | 2 | 6 |
| Body bytes that were read with the head are lost | 7 | 1 | 1 | 4 | 21 |
| The client waits for the end of the connection | 2 | 0 | 1 | 4 | 21 |
| An early end counts as the end of the body | 4 | 1 | 1 | 1 | 2 |
| A line end is added to the body | 3 | 0 | 1 | 1 | 2 |
| Each byte moves the deadline | 3 | 1 | 1 | 2 | 1 |
| Two equal lengths are taken | 1 | 0 | 0 | 0 | 1 |
| `Transfer-Encoding` is ignored | 1 | 0 | 1 | 0 | 2 |
| Bytes after the length go to the reader | 1 | 0 | 1 | 1 | 1 |
| The time is over only after 5000 ms | 3 | 1 | 1 | 4 | 0 |
| The networks are searched from the start each time | 1 | 0 | 0 | 0 | 0 |

- CI finds all twelve. The other columns say where else each one shows.
- Real TCP does not show a deadline that is one millisecond late, as expected. Only the tests with their own clock do.
- The generated case that finds the lost start of a body was reduced and replayed. It fails again with the defect and passes without it.
- **Added later:** the scenario with bytes that come after the whole body, after a first run on TCP with 38 scenarios; two heads with a second length that is bad in another way too, after the mistake below; and, after the review, the scenario with `/dev/null` and the check for a second request after a timeout. A client that sends its request again when its time is up had failed only with the scripted socket. On TCP it passed before that check, and fails two scenarios now.

**One mistake was found, in the tests.** In the first run with 2000 seeds the good code failed: for a second `Content-Length` that was also too long, the generator expected the wrong one of two reasons. No defect was found in the client.

### The search that was slow

The fifteenth experiment had a [real defect](#deliberate-defects-m9a) that no test would have noticed if it came back: a long `i|networks` line was searched again from its start for every network. Blood can count the steps of a call, with `@budget(max_steps: ...)`, and stop it at a limit. The count depends on the input alone, and it was the same in the interpreter and in the native code. Only a helper of the tests has it, so `gwc.blood` did not change.

| Networks before `gnutella2` or before the end of the line | Steps now | Steps with the first version |
|---:|---:|---:|
| 125 | 60,000 | 960,000 |
| 250 | 109,000 | 3,700,000 |
| 500 | 205,000 | 14,300,000 |

These are the smallest limits that pass, to about 2 %. The test in CI has the last row and a limit of 400,000. With the first version put back, it fails.

### Memory and time (M9b)

- **Held.** At most 10,176 bytes: a line of the head of 8192, the 1792 of the reader and the request in 192. That excludes the fixed size of the exchange, 312 bytes, and the 4096 that the adapter reads at a time.
- **Allocated on the way,** as a sum: 632 bytes for the answer with both fragments, 2104 for 64 hosts and 2656 for a body of 65,536 bytes. A head that never ends costs 16,480 and stops at byte 8192.
- **The process** had at most 2.1 MB of resident memory, with 42 bytes of body and with 65,535.
- **One exchange without a socket** takes 5 µs for both fragments and 1.2 ms for 65,536 bytes.
- **Checks.** `scripts/verify.sh` takes six to nine seconds, and the new script about ten. The code of this experiment is commit `94f9ff16d1416f7665e2cc3d365b95a3bd447c6a`.

### Run it (M9b)

```sh
scripts/gwc-http.sh
```

It needs Python 3.9 or later, `unshare` and a Linux that lets users make namespaces, and a number after it changes the 20 runs without waiting. The client takes only a port, and its address is fixed in the code. Do not point it at another program.

### What Blood was like to use for M9b

These hold for version 0.0.26:

- **Its HTTP package was not used.** It is a separate download, and its clients need name lookup, random numbers and the roots for TLS. The package asks for files and processes too. A small program showed that its parser takes two equal lengths, a chunked body and a body without a length. Those are allowed in HTTP, and this experiment has to tell them apart. The rest was read in its documentation and not tried: one client follows no redirect and has a deadline for everything, but keeps the whole body before it gives any of it. The other one gives the body in pieces. No setting for a proxy was found.
- The sockets, the queue and the clock of the sixth experiment were enough, and so was its simulated socket, without a change.
- The step budget turned a defect of speed into a test without a clock.
- No confirmed compiler or library defect was found.

### Limits (M9b)

- The server belongs to this experiment. That says nothing about a cache in use, a proxy on the way or another client.
- No chunked body, TLS, name lookup, IPv6, retry or reuse of a connection. Many web servers send chunked bodies, so this client would fail with them. The [eighteenth experiment](#eighteenth-experiment) took up chunked bodies.
- The pieces on TCP were made on loopback. Losses, delays and small segments of a real network were not tried.
- An interrupted write is not simulated. Interrupted reads are, and both go through the same check.
- The scripted socket shows what the adapter does with rare events, not that a real socket gives them.
- One computer, Linux x86-64 under WSL2. The code of the earlier experiments on sockets did not change, so they were not repeated.

## Seventeenth experiment

**Question.** Can one Blood process ask a test web cache, choose a hub among those that are allowed only after the whole answer is valid, and exchange Gnutella2 packets with that hub?

Yes, with a cache and hubs that this experiment wrote, all on one computer. The process joins the HTTP exchange of the [sixteenth experiment](#sixteenth-experiment) and the leaf of the [tenth](#tenth-experiment). Neither was changed. It is an executable of its own, and `g2ctl` is the same as before.

### Source (M9c)

No new source was needed. The answer follows the [rules of the fifteenth experiment](#rules-of-this-reader), the HTTP part those of the [sixteenth](#rules-of-this-client), and the handshake, the `/LNI`, the ping and the pong those of the [tenth](#source-m7c), each with its revisions there.

**These rules are of this laboratory,** and not of Gnutella2 or of web caches: the lowest age wins, only two hubs are allowed, and there is one attempt. The answers name hosts at `127.0.0.1` because the test hubs are there. They are synthetic, and say nothing about the answers of a cache in use.

### The decisive answer

The cache C, the hubs A and B and a listener S have four ports of `127.0.0.1`. The client knows the port of C and the set of A and B. Nothing tells it which one to take, and S is not in the set. All answers begin with these lines, and then the cache waits:

```text
i|pong|lab|gnutella2
h|127.0.0.1:{S}|1
h|127.0.0.1:{A}|90
h|127.0.0.1:{B}|30
```

During the wait the client has read every byte, has printed nothing, and has one socket, that to C. The kernel has counted one connection. Then one more line comes, of the same length each time:

| Last line | Expected | Observed on TCP |
|---|---|---|
| `h\|127.0.0.1:{A}\|12` | A, with age 12 | The same |
| `h\|127.0.0.1:{A}\|99` | B, with age 30. A keeps 90 | The same |
| `h\|127.0.0.1:{A}\|30` | A, with age 30: a tie, and A came first | The same |
| `h\|127.0.0.1:{A}\|xx` | The answer is refused, and there is no session | The same |

The four runs use the same listeners and a new process each. They were repeated with the two allowed ports in the other order, which changed nothing, and with B before A in the answer, which changed only the tie.

### Rules of this path

1. **One request,** as in the sixteenth experiment, with its limits and its five seconds. Only an answer that the reader accepts goes on. Everything else ends the run.
2. **The choice,** in [`discovery.blood`](../discovery.blood). A host counts if its address is `127.0.0.1` and its port is one of the two. The address is compared first, so another address with the port of A is never read as A. Among these hosts the lowest age wins, as the reader gives it, and then the one that came first. The result has a type that no other namespace can make.
3. **The plan is checked first.** Ports that are zero or the same end the run before any connection. Only the port of the leaf can be left to the system.
4. **No host and no allowed host are told apart.** A pong without networks is valid, and the report says `network=unstated`.
5. **The stop signal is asked for between the two connections,** in [`discovery/path.blood`](../discovery/path.blood). Nobody reads it, so it is still there. Without this step the leaf would look only after it had started to connect.
6. **The session.** The HTTP socket is closed. The leaf opens its TCP listener and its UDP socket on one port, and only then connects, once, with the timers of the tenth experiment. It sends no datagram. If a port is taken, it closes the other socket and does not connect.
7. **Nobody else is asked.** After a refusal, an early end or a failed connection there is no second hub, no second request, and no look at the hubs that a refusal names.

The report has one line. It says how far the run came: the answer, the choice, the address of the leaf, the connection, the handshake, the pings and the end. For this leaf, the end of the handshake and the start of the active session are one step. The report cannot say that the hub received the pong. That is for the hub, which checks it on the same connection. `pongs` counts those that the leaf received, and is 0 here. When the attempt to connect is stopped or runs out of time, the report says `tcp=unfinished`: the hub can have a connection that the leaf never saw open.

### Results (M9c)

All 32 scenarios pass on TCP, in 214 runs of the client. The hub saw in every whole session: the three blocks, a `Listen-IP` and an `NA` with the address where the kernel has both sockets of the leaf, one `/LNI`, and the pong `08 50 4F` after the ping `48 00 50 49`. The source port of the connection is another one.

| The answer of the cache | End of the run, without a session |
|---|---|
| Ends early, stops, or its last line has no end | Cut short, timeout, refused |
| A last line that names another network | Refused |
| Status 302 to S, or 503 | The status |
| A `u` line and no host | `no-host` |
| Only S, C and another address with the port of A | `none-allowed` |

| After A was chosen, while B listens | End of the run |
|---|---|
| A answers 503, and names B in `X-Try-Hubs` | `Refused { code: 503 }` |
| A ends inside its answer | `CutShort` |
| A does not listen | `NotConnected` |
| A ends the session before a ping | `Closed`, with `pings=0` and exit code 1 |
| The TCP or the UDP port of the leaf is taken | `unbound`, and no connection |
| The signal comes in the pause, or together with the last line | Cancelled, before any choice |
| The signal comes in the handshake, or after the pong | Cancelled, and the session is closed |

In none of them did anything reach B or S.

**How attempts are counted.** A quiet listener does not show that nobody tried elsewhere. So [`discovery/network.py`](../discovery/network.py) works only in a network namespace that has nothing but loopback. There it reads counters of the kernel before and after each run, for IPv4 and IPv6: connections started, attempts without a route, and datagrams sent. It first does one of each itself, and checks that the right counter moves. The first is 2 for a run with a session, also when A does not listen, and 1 without one. The others stay at 0. It also looks for connections that wait in any of the four listeners, and at the end for descriptors that the client left open.

### Tests (M9c)

- **The choice, in CI.** Four tests in [`discovery_tests.blood`](../discovery_tests.blood). One is generated. It draws hosts, ages and pieces, and works out the choice from what it drew, without the text.
- **The whole path, with scripted sockets.** [`discovery/path_tests.blood`](../discovery/path_tests.blood) puts two of the worlds of the sixth experiment one after another, with one clock. The tests compare the list of all calls to listen, bind, connect and close, with their addresses, also those that fail. The decisive answer is cut in two at every place and given one byte at a time. Every wait of a good run is made to fail once, and then the calls that open and those that close are counted: there are as many of both.
- **Generated runs of the path.** The test draws the answer, its pieces and their times, what goes wrong in HTTP and what the hub does. Nothing is discarded. 20,000 seeds pass in about 20 seconds: in 47 % an allowed hub is chosen, in 39 % HTTP or the body fails, and in 14 % there is no allowed hub.

Foreign addresses are in the tests above, and in two answers on TCP that lead to no connection with them.

### Deliberate defects (M9c)

These were chosen before the code. The numbers are failing tests, and for TCP failing scenarios of 32:

| Defect | Root tests, in CI | Client without TCP, 10 tests | TCP |
|---|---:|---:|---:|
| The exchange ends before the whole answer | 4 | 2 | 11 |
| The first port of the set is taken | 3 | 3 | 6 |
| Only the port is compared | 2 | 2 | not run |
| A repeated host keeps its first age | 8 | 5 | 17 |
| A tie goes to the later host | 3 | 2 | 4 |
| The leaf starts after a late error in the body | 6 | 2 | 5 |
| The other hub is tried after a failure | 0 | 3 | 4 |
| The signal is not asked for between the connections | 0 | 3 | 0 |
| Any host at any port is allowed | 3 | 7 | not run |
| A hub is taken when none of the set is named | 2 | 1 | 1 |
| Ports that are the same are accepted | 1 | 1 | 1 |

The two rows without TCP weaken the limits to the allowed hubs, so they ran with scripted sockets only. **CI did not find two of the defects,** the second hub and the lost signal, because it did not build this client. Since then it runs the [tests without a connection](#checks-of-the-web-cache-clients-in-ci), which find both. The lost signal shows in no scenario on TCP either: no test there can place it between the two connections. With 2000 seeds the generated runs of the path find all but the last. One case of the second hub was reduced and replayed: it fails with the defect and passes without it.

**Failures on the way.** The first test of the choice failed before there was one, as it should. The simulated path had one wrong failure: the script reported the error of the second connection before anybody had opened it. That was a mistake in the test. The review found no defect in the choice or in the two parts that the client joins, and one wrong word in its report: a stopped attempt to connect was called `failed`. **Added after the first results:** the hub that names another one, the hub that stays silent, the look at open descriptors, and the check that the counters of the kernel move.

### Time and memory (M9c)

Medians of 12 whole sessions, measured by the test network. Its own work is in them:

| Step | Time |
|---|---:|
| Start of the process to the whole request at C | 0.7 ms |
| Last line to the end of the HTTP connection | 0.1 ms |
| From there to the first block at the hub | 1.4 ms |
| First block to the `/LNI` | 2.5 ms |
| `/LNI` to the pong | 0.1 ms |

**Allocated on the way,** as a sum and in one run: 13,056 bytes for the HTTP part, none for the choice, 8224 for the look at the signal, which is the queue of Blood, and 27,248 for the leaf. The choice itself takes 8 bytes. The process had at most 2.4 MB of resident memory. After the report it has no socket and no file open but its three streams and the queue with which it waits for the end of its input.

`scripts/verify.sh` takes about as long as before, and the new script about 15 seconds with its build. The code of this experiment is commit `cf24630bf7c14a49c2149545cfeee92da1fd841a`.

### Run it (M9c)

```sh
scripts/gwc-discovery.sh
```

It needs Linux, Python 3.9 or later and `unshare` from util-linux, and a system that lets a user make a network namespace. Without one it stops after the tests without TCP. Do not point the client at another program.

### What Blood was like to use for M9c

These hold for version 0.0.26:

- **The two parts joined without a change.** Each gives back a value that says how it ended, so the path is a few lines. `match` makes it name each end.
- **`defer` did the cleaning.** Each part closes its sockets when its function returns, whatever the reason, so the HTTP connection is over before the leaf begins. The test with a failing wait confirmed it at each place.
- **A private field was enough** for a destination that only the choice can make. It holds inside one namespace only, so the files of this client could still get round it.
- One directory for each package was a nuisance: two files named `link.blood` need other names for the build.
- No confirmed compiler or library defect was found.

### Limits (M9c)

- The cache and the hubs belong to this experiment. Nothing here shows interoperability, or that a cache in use answers like this.
- **A test with a cache in use needs more first:** the client has to read chunked bodies, which many servers send (see the [eighteenth experiment](#eighteenth-experiment)), and the rules for the choice have to be thought through again.
- A signal that comes after the look between the two connections can find the leaf with its connection started, to the chosen hub only. It then ends there.
- If the system picks the port of the leaf, it could be that of an allowed hub that is not running. The leaf would then reach itself. Here the test network holds both ports.
- The leaf would take a connection or a datagram that somebody sends to its own port, as in the tenth experiment, and this report does not say so. The test network sends none.
- One computer, Linux x86-64 under WSL2, and one connection at a time. The experiments with datagrams were not repeated, because no file that they use has changed.

## Eighteenth experiment

**Question.** Does the client of the [sixteenth experiment](#sixteenth-experiment) get the same result from the same body with a `Content-Length` and in chunks, and never start a Gnutella2 session on an answer that is not complete?

Yes, for chunks without extensions and without trailer fields. HTTP allows both, so the client still cannot read every chunked answer. Both clients that use this reader, that one and the one of the [seventeenth experiment](#seventeenth-experiment), read such answers now. They still talk only to test servers on this computer.

### Source (M9d.1)

[RFC 9112](https://www.rfc-editor.org/rfc/rfc9112.html), sections [6.3](https://www.rfc-editor.org/rfc/rfc9112.html#section-6.3), [7.1](https://www.rfc-editor.org/rfc/rfc9112.html#section-7.1) and [8](https://www.rfc-editor.org/rfc/rfc9112.html#section-8). The request and the rules for the body are those of the sixteenth experiment.

The public notes of [gwc-edge](https://github.com/gnutella2-community/gwc-edge), at the commit of the sixteenth experiment, do not say how it gives the length of its own answers. When it checks another cache, it is content with one whole pong line ([`protocol.md`](https://github.com/gnutella2-community/gwc-edge/blob/2538b8a0b571a3fbdf0996f2e29ff4505c91a45a/docs/protocol.md)). This client needs the whole answer, because a later line can change the result.

**When is a chunked body whole?** Section 7.1 says that it ends with a chunk of size zero, possibly trailer fields, and "finally terminated by an empty line". Section 8 calls a body incomplete when the chunk of size zero did not come, and does not speak of the empty line. This reader follows 7.1, so a body without the empty line is incomplete here.

### Rules for chunks

What HTTP says, and what [`gwc_http.blood`](../gwc_http.blood) does. The choices in the last column were written down before the tests.

| Subject | HTTP | This client |
|---|---|---|
| `Transfer-Encoding: chunked` | Must be read. The name has no fixed case (7, 7.1) | Read, in any case, when it is the whole value of the only such field |
| Any other coding, a list, or the field twice | A list can be valid. Chunked must not be applied twice (6.1) | Refused |
| With a `Content-Length` too | The coding wins, but it ought to be handled as an error (6.3) | Refused, in either order |
| Size of a chunk | Hexadecimal digits of any number. A reader must be ready for very large ones (7.1) | The same, in either case and with zeros before it, up to the limits below |
| Chunk extensions | A reader must ignore those that it does not know (7.1.1) | **Refused** |
| A space after the size | Valid only before an extension (7.1.1) | Refused, with the same reason as an extension |
| Trailer fields | A reader may keep or discard them (7.1.2) | **Refused** |
| Line ends | CRLF (7.1) | CRLF only |
| The connection ends before the empty line | See above | Incomplete, no result |

- **Limits of this experiment.** 128 bytes for a line with a size, with its CRLF. 4096 chunks with data. 32,768 bytes for all that is not data: the lines with a size, the CRLF after each chunk and the empty line. 65,536 bytes of data in all chunks together. The limits of the head are separate and did not change.
- **Which limit wins.** The one whose byte comes first. A size that is over what is left is refused at the digit that makes it so, and before its data. The number of chunks is checked at the end of the line with the size. When one byte has several problems, they are told in this order: the framing in all, the length of the line, the form, and the data in all.
- **The data goes on at once.** The reader of the answer gets the bytes of each chunk as they come, and the body is not kept. A line of the answer can go through several chunks, and a chunk can have many lines. The CRLF after a chunk belongs to HTTP, and ends no line of the answer.
- **The end.** After the empty line the exchange is over. It does not wait for the connection to end, and bytes after that are not looked at.
- **Order of problems.** As before: a cut or a mistake in the chunks is told also when the reader already found a problem in the answer.
- **Time.** The same five seconds for everything. No chunk extends them.

### The decisive answer (M9d.1)

The two fragments of the sixteenth experiment, 42 and 21 bytes, came in one chunk each:

```python
head = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
prefix = head + b"2a\r\n" + a + b"\r\n15\r\n" + b + b"\r\n0\r\n"
```

Every byte of the answer is there, and the last chunk too. Only the empty line is missing.

| After `prefix` | Expected, and observed on TCP | The client that goes on to a hub |
|---|---|---|
| A pause | Nothing yet | One connection, that to the cache |
| CR, and a pause | Nothing yet | The same |
| CRLF, connection open | 2 hosts, 1 duplicate, lowest age 12 | One session with the chosen hub |
| The end, also after CR | Incomplete | No session |
| Silence | Timeout | No session |
| The signal to stop | Stopped | No session |

With `Content-Length: 63` the result is the same. Without the last LF of the answer, in chunks that are right, the reader refuses line 3, with both ways to give the length. The pause after CR alone ran on TCP with the first client, and with a scripted socket with both.

The quiet output could come from a buffer. So a test asks the exchange itself after `prefix`: it has no outcome, and it has counted two chunks and 63 bytes and waits for the empty line.

### Tests (M9d.1)

**Without a connection, in CI,** in [`gwc_http_chunk_tests.blood`](../gwc_http_chunk_tests.blood), 15 tests:

- **All 1954 ways** to cut the 63 bytes into one, two or three chunks (1 + 62 + 1891) give what the same body gives with a length.
- **Apart from that,** the decisive answer is cut in two at every place, given one byte at a time, and ended after every shorter part.
- Each limit has one less, exact and one more. Each mistake has its own reason, and is also cut at every place.
- A generated test draws the body, its chunks, the pieces of TCP and the times independently, before anything is played. 20,000 seeds pass: 4637 answers, 1870 refusals by the reader, 4856 mistakes in the head or the chunks, 1603 cut short and 7034 timeouts.

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test gwc_http_chunk_tests.blood -k 'a generated answer in chunks' --engine native --seeds 0:20000
```

**What changed in the old tests.** The sixteenth experiment refused every `Transfer-Encoding`. Chunked alone is now read. Chunked beside a length is still refused, with a reason of its own. `identity` is refused as before. The old generated test had chunked as one of its bad fields, and now has `gzip` there. The same two cases changed on TCP, and two messages of the client were reworded.

**With scripted sockets.** The two scripts now run 9 and 12 tests before they open a connection, of which 2 each are new. The path is also cut at every place of a chunked answer, and its generated runs draw one of the two ways to give the length. 20,000 seeds pass. Two tests of the seventeenth experiment that CI did not run then were repeated with a chunked answer: a signal between the two connections, and a chosen hub that fails.

**On real TCP.**

- [`gwc-http/cache.py`](../gwc-http/cache.py) has 68 scenarios, 28 more than before. It makes the chunks itself, and the HTTP reader of Python's library has to read them back before it starts.
- [`discovery/network.py`](../discovery/network.py) has 46 scenarios, 14 more than before, in 429 runs of the client. The four last lines of the seventeenth experiment came in chunks as well, with the pause after the last chunk. Before the empty line the kernel had counted one connection, and no listener had another. After it there was one more, to the right hub, with the handshake, one `/LNI`, the ping and the pong, or none when the last line was bad.

### Deliberate defects (M9d.1)

These were chosen before the code. The numbers are failing tests, and for TCP failing scenarios. "Generated" is the new generated test with 2000 seeds. CI runs 8, which find three of the defects.

| Defect | Tests in CI, new and old | Generated | HTTP adapter | Path | TCP, HTTP of 68 | TCP, path of 46 |
|---|---:|---:|---:|---:|---:|---:|
| The body ends at the last chunk | 6 | 1 | 2 | 1 | 9 | 10 |
| The byte after a CRLF that TCP cut is lost | 7 | 1 | 1 | 1 | 5 | 5 |
| The LF or CR after a chunk goes to the reader | 6 | 1 | 0 | 4 | 3 | 8 |
| The limit of the data starts again with each chunk | 4 | 0 | 0 | 0 | 1 | 0 |
| A length beside chunks is taken | 3 | 1 | 0 | 0 | 2 | 1 |
| Each chunk moves the deadline | 3 | 1 | 1 | 0 | 1 | 0 |
| The client waits for the end of the connection | 3 | 1 | 2 | 4 | 17 | 8 |
| The end after the last chunk counts as the empty line | 3 | 1 | 1 | 1 | 3 | 2 |
| Trailer fields are skipped | 2 | 1 | 0 | 1 | 1 | 1 |
| A problem of the reader hides a later one of HTTP | 1 | 1 | 0 | 0 | 1 | 0 |
| The limit of the framing is one byte higher | 2 | 0 | 0 | 0 | 0 | 0 |
| The body is kept | 1 | 0 | 0 | 0 | 0 | 0 |
| Any number of chunks is taken | 1 | 0 | 0 | 0 | 0 | 0 |
| The other hub is tried after a failure | 0 | 0 | 0 | 4 | 0 | 4 |
| The signal is not asked for between the connections | 0 | 0 | 0 | 4 | 0 | 0 |

- **CI found the first thirteen.** It did not build the client that goes on to a hub, so the last two were not in its reach, as in the seventeenth experiment. Since then it runs the [tests without a connection](#checks-of-the-web-cache-clients-in-ci) too. The scripted path finds both, and now also after a chunked answer: each fails four of its tests, one of them new. With 2000 seeds its generated run finds both too.
- The generated test does not find four of them with 2000 seeds. Its answers are too short to come near the limits, and it does not look at memory. The fixed tests do.
- Real TCP does not show the last three defects of the reader, and was not expected to.
- **Two predictions were wrong.** The scripted path finds the skipped trailer fields too, which was not expected. And TCP should have shown the moving deadline and did not. In that scenario a byte came every 0.1 seconds from the head on, so the time was over before the first chunk. Now the head comes at once, here and with the scripted socket, and TCP finds it. This change came after the first results, and the table has the new ones.
- After the review two more defects were tried: the line and the data are checked in the other order, and the character before `a` counts as a digit. Two cases were added for them, and CI finds both.
- The generated case that finds the first defect was reduced and replayed. It fails with the defect and passes without it.

**Mistakes on the way.** One test took `10000` for a size over the limit, and it is the limit itself. The test server read the table of all TCP connections for every byte. After many runs that table was long, and once, with other checks at the same time, one byte at a time took longer than the five seconds of the client. The server now reads only its own lines. No defect was found in the client.

### Work and memory (M9d.1)

The same body with a length, in one chunk and in 4096 chunks. Allocations are a sum, not a peak:

| Body | | Length | One chunk | 4096 chunks |
|---:|---|---:|---:|---:|
| 4096 bytes | Allocated | 2152 | 2216 | 2216 |
| | Time in the reader | 0.08 ms | 0.08 ms | 0.49 ms |
| 65,536 bytes | Allocated | 2152 | 2216 | 2216 |
| | Time in the reader | 1.21 ms | 1.21 ms | 1.78 ms |

- **Chunks allocate nothing.** The 64 bytes more are for the longer line in the head, not for the chunks. A test in CI compares the sums.
- **Held.** The place in the chunks takes 48 bytes, and no part of the body.
- **Times** are the best of 30 in one process without a socket. With 4096 chunks the 4096 bytes come with 20,485 bytes of framing.
- **The process** had at most 2.1 MB of resident memory for 65,536 bytes, with a length, in one chunk and in 4096.
- The code of this experiment is commit `09c7b785033ecde7c6aeaef5ddf2afb178a9dcb9`.

### Run it (M9d.1)

```sh
scripts/gwc-http.sh
scripts/gwc-discovery.sh
```

The first takes about 13 seconds and the second about 30. The seventeenth experiment says what both need.

### What Blood was like to use for M9d.1

These hold for version 0.0.26:

- **The change stayed in one file.** No adapter and nothing in the path to a hub changed. The new outcome had to be named in the text of one client, because `match` asks for every case.
- **The compiler refused to change a copy.** A value that `is .Some(...)` gives is a copy, and a call that would change it does not compile. Without that, the place in the chunks would have been lost without a word.
- Reading the heap counter before and after a call was enough to compare allocations in a test.
- No confirmed compiler or library defect was found.

### Limits (M9d.1)

- **Still no HTTP client.** It refuses chunk extensions, which a reader must ignore, and trailer fields. It also refuses other transfer codings, interim answers, and a body that ends with the connection. A cache in use may send any of them.
- The test servers belong to this experiment, and nothing here shows interoperability.
- The limits for lines, chunks and framing are guesses. No server was measured.
- No name lookup, TLS, IPv6 or second request. The [nineteenth experiment](#nineteenth-experiment) took up TLS.
- One computer, Linux x86-64 under WSL2.

## Nineteenth experiment

**Question.** Can a client send one request to a web cache over an authenticated channel, give the original bytes of HTTP to the reader in Blood, and return a useful summary when the addresses in the answer have to stay private?

Yes, with a test server on this computer. The client is two processes: Python and OpenSSL have the connection, and Blood has HTTP and the answer. So this says nothing about TLS in Blood. No cache in use was asked, and no command here can ask one.

### Source (M9d.2)

- The request, the rules for HTTP and those for the body are those of the [sixteenth](#sixteenth-experiment) and [eighteenth](#eighteenth-experiment) experiments, and the same code.
- [Python's `ssl`](https://docs.python.org/3/library/ssl.html) and [`ipaddress`](https://docs.python.org/3/library/ipaddress.html).
- IANA's [registry of special-purpose IPv4 addresses](https://www.iana.org/assignments/iana-ipv4-special-registry/), for the addresses that are not ordinary public ones.

### Shape

[`channel.py`](../gwc-https/channel.py) does these steps once and in this order. Any problem is the end:

1. It clears its environment, and reads the file with the trusted authorities.
2. It asks the resolver once for the IPv4 addresses of the name.
3. It takes the first address. If there is none, or one of them is not public, it connects to nobody.
4. It connects to that number once. The name is not looked up again.
5. It does the TLS handshake, and checks the chain, the name and the dates.
6. Only now it starts the engine, [`gwc-https/engine.blood`](../gwc-https/engine.blood). So there is no byte of HTTP before the certificate is verified.
7. It carries bytes both ways through pipes and changes none. The engine ends when it has its result, and the connection is closed then.

The engine writes its request to standard output, reads the answer from standard input, and writes one line to standard error. Its manifest has no network, and the compiler refuses a use of it.

- **The name.** It goes to the resolver with a dot at the end, so that no suffix of the local network is added.
- **TLS.** Version 1.2 or later. The name has to be in the list of names of the certificate. The client offers only `http/1.1` in ALPN. A server that does not answer that is accepted, and the line says `alpn=none`. There is no option to ask for less.
- **Time.** 15 seconds for everything, from the start of the first process. The engine keeps its five seconds for HTTP, which start with it. A resolver that hangs cannot be stopped from inside, so it is asked in a thread that ends with the process.
- **Memory.** Each direction holds one piece of 4096 bytes at most. When a pipe is full, nothing more is read from the connection.
- **Order of two problems.** As before for HTTP. A connection that ends without the closing message of TLS counts as failed, and not as the end of the answer.

### What comes out

One line of fixed fields. With the two fragments of the sixteenth experiment in chunks:

```text
phase=answer outcome=answer reason=- tls=1.3 alpn=http/1.1 http=200 framing=chunked hosts=2 duplicates=1 candidates=1 caches=0 other=0 network=gnutella2 resolve_ms=2 connect_ms=0 tls_ms=2 http_ms=0 total_ms=39
```

- A `-` is for what is not known, and `0` is a zero. Counts are there only for a whole, accepted answer.
- The words come from lists in the program. `limit` and `unsupported` are about this experiment, `malformed` and `refused` about the answer.
- No address, name, header, text of the server, certificate or exception is in it. The first process checks the line of the engine against the lists before it prints it.

### The decisive cases (M9d.2)

Expected before the code, and observed. Only the certificate that is not valid yet came later, from the review. "TLS" ran over TLS on loopback. "Before TLS" ended earlier. In all of them the resolver was a list in the test, and an address only named a port of `127.0.0.1`.

| Case | Requests | Result | How |
|---|---:|---|---|
| Trusted authority and right name, with a length or in chunks | 1 | The counts of `g2ctl gwc inspect`, while the server keeps the connection open | TLS |
| The same server with another name, a certificate that is over or not valid yet, or an unknown authority | 0 | `certificate`, and no byte of HTTP | TLS |
| No address, a private one, or a private one beside a public one | 0 | No connection | Before TLS |
| Two addresses, and the first refuses | 0 | One attempt | Before TLS, with a real refusal |
| 302 to a second listener, 503, HTTP/1.0 | 1 | Nobody else is contacted | TLS |
| The last chunk and CR, and then silence or the end | 1 | `timed-out` or `cut-short`, no counts | TLS |
| A valid answer without a host | 1 | Accepted, with zero candidates | TLS |
| Hosts, and then a line that is wrong | 1 | `refused`, no counts | TLS |

### Tests (M9d.2)

- **The engine:** 6 tests, five of them with a scripted pipe and clock.
- **The channel without TLS:** 20 tests. In some of them the connection takes one byte at a time or the engine does not read, in an order that is the same in each run. Others try each block of IANA's registry and the addresses beside it. That a slow server stops the request is shown only here.
- **TLS on loopback:** 54 scenarios, each run once, in a network namespace that has only the loopback interface. They made 49 connections, and the kernel counted the same number, no attempt without a route and no datagram. One scenario visits the second listener on purpose, to show that a visit is seen.
- **Hostile surroundings.** Every client starts with variables that name another authority, another configuration of OpenSSL, a file for the keys of the session, and proxies. Python's option `-I` ignores the one for the keys, so one scenario runs without it. The proxies and the options of the resolver have nobody here who reads them.
- **Nothing told.** The server and the resolver of the test put a marker in the certificate, the headers, the answer and an exception. No output had it, or the name or an address, every reason was compared with the expected one, and no file was left.
- **Stopping.** A signal ended the client within a second while the resolver or the connection was waiting, in the handshake, and in the answer, there with the engine. After a signal that cannot be caught, the engine ended by itself.
- All of this passed with Python 3.14.11 and OpenSSL 3.5.10, and with Python 3.12.3 and OpenSSL 3.0.13.

CI ran none of these then, only the tests of the HTTP reader, which did not change apart from the name in the request. Since then it runs the [tests without a connection](#checks-of-the-web-cache-clients-in-ci), and nothing over TLS.

### Deliberate defects (M9d.2)

The numbers are failing tests, and for TLS failing scenarios of 54. These were chosen before the code:

| Defect | Engine | Without TLS | TLS |
|---|---:|---:|---:|
| A second address is tried after a failure | 0 | 0 | 3 |
| The name is looked up again before the connection | 0 | 0 | 45 |
| A redirect starts a second request | 0 | 0 | 1 |
| The name in the certificate is not checked | 0 | 1 | 2 |
| The request goes out before the handshake | 0 | 0 | 40 |
| A CRLF at the end of a piece is lost | 0 | 1 | 2 |
| The engine tells an address of the answer | 2 | 0 | 13 |
| The client waits for the end of the connection | 0 | 5 | 24 |
| Any certificate is taken | 0 | 1 | 6 |
| Private addresses are left out of a mixed result | 0 | 1 | 1 |
| Only `is_global` of Python decides what is public | 0 | 1 | 1 |
| The resolver is asked in the main thread | 0 | 0 | 2 |
| The environment is kept | 0 | 0 | 12 |
| The relay reads ahead without a limit | 0 | 1 | 0 |
| The engine is left running at the end | 0 | 0 | 1 |
| The text of an exception is printed | 0 | 0 | 2 |

These came from the review. The tests missed them at first:

| Defect | Engine | Without TLS | TLS |
|---|---:|---:|---:|
| The text of an exception is the reason | 0 | 0 | 2 |
| The connection is made without a time limit | 0 | 0 | 2 |
| The time counts from the first look at the clock | 0 | 1 | 0 |
| One of the signals is not caught | 0 | 0 | 1 |
| Older versions of TLS are allowed | 0 | 1 | 0 |
| Another port is used | 0 | 2 | 0 |
| A suffix of the local network may be added to the name | 0 | 1 | 0 |
| Ctrl-C also reaches the engine | 0 | 0 | 1 |
| The variable for the keys of the session is kept | 0 | 0 | 1 |

- **CI found none of them,** because it built neither process. Since then it runs the [tests without a connection](#checks-of-the-web-cache-clients-in-ci).
- Over TLS a few are not seen. The client then does the same on loopback, or the server and OpenSSL refuse first.
- **Two predictions were wrong.** The tests without TLS did not find the lost CRLF at first, and have a case for it since then. And TLS finds the defect with `is_global` too, because one scenario has a multicast address, and `is_global` takes that one.
- Where many scenarios fail, the defect breaks every run, and the number says little.

**Mistakes on the way.** In the tests, a scripted connection gave its answer before the request, one limit was compared with the wrong sum, and a word for the reason could be anything. Once the clock of this virtual machine was set back just after the certificates were made, and the client refused them as not valid yet. They now start a day earlier. And once the test server was still writing bytes after the answer when the client closed, and took that for a failure. In the client, the review found that Ctrl-C in a terminal reached the engine too, and that the resolver could add a suffix to the name. Both are corrected.

### Time and memory (M9d.2)

Three measurements on this computer, which ran nothing else:

| | Both processes, over TLS | Engine alone |
|---|---:|---:|
| 63 bytes | 40 ms | 0.16 ms |
| 65,536 bytes with a length | 41 ms | 0.37 ms |
| 65,536 bytes in 4096 chunks | 41 ms | 0.50 ms |

- **Both processes:** the median of 20 runs, from the start of Python to the line. Of that, TLS takes 2 ms and the resolver of the test 2 ms. The rest was not divided. It has the start of Python, the list of authorities and the start of the engine in it.
- **The engine alone:** the median of 40 runs without TLS, from the request to the line, so without the start of its process.
- **Resident memory:** at most 21.2 MB for Python and 2.0 MB for the engine, in 20 runs for each body. It was read just before the last byte, and does not grow with the body.
- The eighteenth experiment has longer times for the reader, because it measured the build for tests. This is the normal build.
- The code of this experiment is commit `74071d6acd202588dcca06d1bb527d3ac79d52b2`.

### Run it (M9d.2)

```sh
scripts/gwc-https.sh
```

It takes about 20 seconds, 15 of them for the time limit. It needs the `openssl` command, the file `/etc/ssl/certs/ca-certificates.crt`, `unshare`, a Linux that lets users make namespaces, and Python 3.12 or later. The certificates are made for each run and deleted after it.

### What Blood was like to use for M9d.2

These hold for version 0.0.26:

- Standard input and output were enough for a binary protocol between two processes.
- **Waiting for a pipe needs a capability for something else.** `std.sys.Poll` asks for one of the capabilities `.Net`, `.Fs`, `.Process` and `.Tty`, also for standard input. The engine has `.Tty`, which it does not use otherwise. With it, the compiler still refuses the network.
- The reader and its limits were used again without a change. A scripted standard input took one small layer.
- No confirmed compiler or library defect was found.

### Limits (M9d.2)

- **No cache in use was asked.** The resolver was a list, and every connection went to `127.0.0.1`. The function that asks the resolver of the system was tested with a stand-in for that call, and it asked nobody.
- The server belongs to this experiment, and nothing here shows interoperability.
- **The limits of the HTTP reader stay,** so a valid answer can be refused.
- The list of authorities of the system was read, and a server that it does not know was refused. No chain to one of them was verified.
- No revocation of certificates, no IPv6, and no second attempt.
- Why an answer has no host is not visible to this client.
- The environment is cleared after Python has started, so variables of the dynamic linker still count. A signal in the first milliseconds, before the client is ready for it, ends it without its line.
- A crash leaves no memory dump, unless the hard limit for dumps was already 0 and a program of the system collects them. Nothing keeps an administrator from reading the memory.
- OpenSSL works through one message at a time without asking for the time. A server that is trusted and sends empty ones without a pause was not tried.
- If nobody reads the output of the client, its last write can wait longer than the 15 seconds. The engine and the connection are over by then.
- One computer, Linux x86-64 under WSL2.

## Checks of the web cache clients in CI

**Question (M9e).** Which defects that CI lets pass can a clean runner find with synthetic answers only, and what does that cost for each pull request?

[`scripts/verify-gwc.sh`](../scripts/verify-gwc.sh) has the checks of the three clients, and [a second workflow](../.github/workflows/gwc.yml) runs its first part. The [fourth client](#twenty-first-experiment) came later, and both parts have it too. The ordinary workflow did not change.

| Check | In CI | By hand |
|---|---|---|
| `scripts/verify.sh`: `g2ctl`, its tests and its executable | yes | yes |
| `verify-gwc.sh offline`: the three clients are built, and their Blood tests run with scripted sockets | yes | yes |
| `verify-gwc.sh offline`: the tests of the TLS channel, without a connection | yes | yes |
| `verify-gwc.sh`: the three clients with their test servers on `127.0.0.1` | **no** | yes |
| The leaf, with its five scripts and its scripted tests | no | yes |
| Longer runs of generated tests, measurements, sessions with another program | no | yes |

**Why the test servers are not in CI.** Their scripts run in a network namespace that has only the loopback interface, and [`scripts/alone.sh`](../scripts/alone.sh) shows that before it starts anything. The hosted runner, `ubuntu-24.04`, does not let an ordinary user make one: on 2027-01-01 `unshare` ended there with `write failed /proc/self/uid_map: Operation not permitted`. The script then said so and started no client and no server. Changing the protections of the runner for this is not wanted, so that part stays local.

**A test that does not run is an error.** The scripts compare the tests that ran with those that are written, and the check needs the last line of each suite. No number is fixed in the workflow. So a test that is skipped or not found is seen, and a test or a scenario that somebody deletes is not.

### Deliberate defects (M9e)

Each defect was put alone into a temporary copy, which compiled. The numbers are failing tests, and for the test servers failing scenarios. "Before" is with the tests as they were. Each script ran to its end for these numbers, while the check itself stops at the first suite that fails.

| Defect | `verify.sh` | Without a connection, before | Without a connection, now | Test servers |
|---|---:|---:|---:|---:|
| A stop between the cache and the hub is lost | 0 | 4 | 4 | 0 of 46 |
| The other hub is tried after a failure | 0 | 4 | 4 | 4 of 46 |
| A second address is tried after a failure | 0 | **0** | 1 | 1 of 54 |
| The request goes out before the handshake | 0 | **0** | 1 | 40 of 54 |
| The engine tells an address of the answer | 0 | 2 | 2 | 13 of 54 |
| The text of an exception is printed | 0 | **0** | 1 | 2 of 54 |
| The reader waits for the end of the connection | 6 | 20 | 20 | 86 of 168 |
| The TLS channel waits for the end of the connection | 0 | 5 | 5 | 24 of 54 |

- The ordinary check finds one of the eight. The command of the new job finds all eight, and ended with an error for each. This was seen on one computer. No defect was sent to GitHub.
- Three escaped at first, as predicted. Each got one test in [`gwc-https/channel_tests.py`](../gwc-https/channel_tests.py).
- The engine that tells an address did not compile at the first try. It was corrected and run again. The tests that find it are older.
- The stop is found only without a connection: no scenario can place it between the two connections.
- The second address is a simpler defect than the one of the nineteenth experiment, which three scenarios found. The other defects there were not run again, and this says nothing about them.
- The last row had 23 of 54 in the first round. Where a defect breaks the timing, the number can differ between runs.

### Time (M9e)

Three runs in a row in a clean clone on one computer, with nothing else running. All passed:

| Check | Time |
|---|---:|
| `scripts/verify.sh`, once | 7.0 s |
| `scripts/verify-gwc.sh offline` | 11.8 to 14.1 s |
| `scripts/verify-gwc.sh` | 54.8 to 55.1 s |

On GitHub the new job took 32 seconds the first time, 23 of them for the script. It runs beside the ordinary one.

## Twentieth experiment

**Question (M10a).** Given one whole answer of a web cache, a list of permits and the outcomes of the attempts, is it exactly foreseeable which hubs are proposed, in which order, and when the plan stops?

Yes, for the rules below. [`hub_plan.blood`](../hub_plan.blood) opens no connection and reads no clock, and no client used it then. The client of the [seventeenth experiment](#seventeenth-experiment) still makes one attempt.

### Source (M10a)

- The answer is that of the reader of the [fifteenth experiment](#rules-of-this-reader), which did not change. An `H` line without an age makes it refuse the whole answer, so no host without an age can come this far. A repeated address keeps its first place and gets its lowest age.
- The reference says that an age is the number of seconds since the address was submitted, and that a line does not show that the node can be reached: H5 and B2 in [`specifications/gwebcache.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/gwebcache.md). It has no rule for repeated addresses or for an order by age. Its worked example takes the candidates in the order of the answer, goes on to the next one also when a node is no hub or does not agree on Gnutella2, and then to the hubs that refusals name. This plan differs on purpose: it sorts by age, some refusals end it, and it does not read such names.

**The rules are of this laboratory,** and not of Gnutella2 or of web caches.

### Rules of a plan

1. **Only a valid answer begins one.** A body that the reader refuses, or an HTTP answer without its end, gives no answer, and so no plan.
2. **A permit is one IPv4 address with one port,** and comes from the caller. No permits means that nothing is allowed. A line of the cache is never a permit. Repeating a permit or changing the order of the permits changes nothing.
3. **The lowest age comes first,** and of two with the same age the one that the answer names first. Each permitted hub is proposed once at most.
4. **Three proposals at most,** one after another. A refused or an unfinished TCP connection leads to the next one, and since the [twenty-second experiment](#twenty-second-experiment) three answers of a hub do too. An active session, a stop, a local error, any other refusal and a protocol error end the plan.
5. **A stop that is there already comes before the next proposal.** It does not hide that there is none: without a host, without a permitted one, at the end of the list and at the limit the plan says so.
6. **The ends are different:** no host, none allowed, the list is exhausted, or the limit is reached. The last one needs a permitted hub that was not tried. No end has an address in it.

### The decisive answer (M10a)

The hosts A, B, C, D and E have the ages 50, 30, 30, 40 and 1, in this order, and E has no permit. Then comes A again. The reader was checked first, and it agreed with the plan of the experiment, so no expectation changed:

| Last line | Outcomes | Expected proposals and end | Observed |
|---|---|---|---|
| A 12 | active | A, active | The same |
| A 99 | refused, timed out, active | B, C, D, active | The same |
| A 30 | refused, active | A, B, active | The same |
| A 12 | refused three times | A, B, C, limit reached, and D is left | The same |
| A 12 | refused, and then a stop | A, stopped | The same |
| A 12 | the hub refuses | A, refused by the hub | The same |
| A xx | none | no proposal, `BadAge` in line 7 | The same |

With the permits in the other order it is the same.

### What the compiler holds, and what it does not

An attempt is a `linear` value with private fields, and it has the rest of its plan in it. A separate small program tried to misuse a copy of these types from another namespace:

| Use | Compiler |
|---|---|
| Report one attempt twice, or read it after the report | Refused |
| Clone an attempt, or the turn that has it | Refused |
| Drop an attempt without a report | Refused |
| Make one, change one or take one apart | Refused |
| Read a private field | **Allowed** in the same package |
| Two plans, whose reports come in the other order | Allowed. Each report goes to its own plan |

So an attempt cannot be reported twice, and a report moves only its own plan. Nothing ties the outcome to the hub: with two plans at once, a caller can mix them up. An ordinary value with private fields was not enough, because another namespace can clone it. A `linear` enum was too much, because another namespace cannot look into it.

Left to the tests and to the caller: that the outcome is what really happened, that the stop signal is asked for just before the report, and everything inside the namespace itself. A late event of a closed connection is not seen here either. A client that has one must not turn it into a report.

### Tests (M10a)

The eight tests in [`hub_plan_tests.blood`](../hub_plan_tests.blood) run in `scripts/verify.sh`, and so in the ordinary CI. Those that play a plan compare the whole list of proposals and its end.

- **Generated plans.** The draws have 0 to 12 lines with few hosts and ages, any permits, outcomes and stops. The expected plan sorts the drawn lines, while the code searches its list each time. 20,000 seeds pass in about a second, and nothing is thrown away. 18,489 of them are different, 13,849 repeat a host, and 9654 have two permitted hosts of the same age. Every end occurs at least 633 times.
- **The same first hub as before.** The generated test of the seventeenth experiment now also asks a plan with the same two permits for its first proposal. It is the same in 20,000 seeds.
- **An HTTP answer without its end.** The exchange of the [eighteenth experiment](#eighteenth-experiment) has both host lines and not the last empty line. It has no outcome, and then `ChunksCutShort`. With the line, the plan begins.

```sh
BLOOD_NO_VERDICT_CACHE=1 mise exec -- blood test hub_plan_tests.blood -k 'a generated plan' --engine native --seeds 0:20000
```

### Deliberate defects (M10a)

Chosen before the code, and each alone in a temporary copy that compiled. The older tests found none, before the comparison with the same first hub was added to one of them. "Fixed" are the seven tests without a seed, and the last columns are the two generated tests:

| Defect | Fixed, of 7 | Generated plan, 8 seeds | First seed that fails | Same first hub, 8 seeds |
|---|---:|---|---:|---|
| Only the port is compared | 1 | no | 14 | yes |
| Only the address is compared | 1 | yes | 2 | yes |
| The highest age comes first | 4 | yes | 0 | yes |
| A tie goes to the last | 2 | yes | 1 | yes |
| A hub is proposed again | 5 | yes | 0 | no |
| A fourth proposal | 3 | yes | 5 | no |
| The stop is lost | 2 | yes | 6 | no |
| The plan goes on after an active session | 2 | no | 11 | no |

- CI finds all eight. No test was added after these results.
- One prediction was wrong: the eight seeds were expected to find the last defect.
- The case of the fourth proposal was reduced and replayed: it fails with the defect and passes without it.

**Mistakes on the way.** The limit for the steps of a report was first measured where the last hub of the list is taken, and the test takes the first one, which costs more. So that test failed without any defect, and the first round was repeated with the right limit.

### Cost (M10a)

A full answer with 64 hosts of the same age. The steps are the smallest limits that pass, to about 1 %:

| | Steps | Allocated |
|---|---:|---:|
| Begin, with 64 permits in the other order | 711,000 | at most 776 bytes |
| Begin, with one permit | 25,000 | not measured |
| Report a failure and get the next proposal | 3700 | 0 |

Each host is compared with each permit, so the beginning grows with both, and that is most of the work. The list of permits has no limit of its own. After that, one proposal is one search of the list. Blood counts no steps in the native engine outside a `@budget`, so these come from trying limits.

### What Blood was like to use for M10a

These hold for version 0.0.26:

- **`linear` did what was needed** in one word, and only for the struct. Each `match` then has to do something with the attempt.
- The lint refuses a public function that no program calls. So `start`, `report` and `hub` are private to the namespace for now, as `choose` is, and the test of the other namespace goes through a helper in the tests.
- No confirmed compiler or library defect was found.

### Limits (M10a)

- Every outcome is simulated. Nothing here shows how a connection fails, or how long three attempts take.
- The age is only what the cache says. A low age does not show that the hub can be reached.
- No pause between attempts, no memory between plans, and no reading of the hubs that a refusal names.
- Which of these rules to keep is discussed in [Which hub next](bootstrap-policy.md).
- The stop signal has a gap: it can come after the look at it and before the next connection, as in the seventeenth experiment.

## Twenty-first experiment

**Question (M10b).** When the first of three permitted test hubs refuses the TCP connection, does the leaf go on to the second one and end a whole session there, without a word to the third?

Yes, in ten runs of ten. A new client, [`second-hub/`](../second-hub/client.blood), carries out the plan of the [twentieth experiment](#twentieth-experiment), whose code did not change. The client of the [seventeenth experiment](#seventeenth-experiment) still makes one attempt.

**Two of its rules changed later.** This client stopped at each answer that did not take the leaf. Since the [twenty-second experiment](#twenty-second-experiment) it goes on after three kinds of them, and its report has no address. This section describes it as it was.

### Sources (M10b)

The handshake, the ping, the pong and the `/LNI` are those of the [tenth experiment](#tenth-experiment), and the answer of the cache is that of the [fifteenth](#fifteenth-experiment). The order and the stops are rules of this laboratory. The reference has a worked example with other ones, as the [twentieth experiment](#source-m10a) says: there a leaf also goes on after a node that is no hub or does not agree, and then to the hubs that refusals name. This client does neither.

**A refused connection can be told from a local error.** A small program was tried first, in a network namespace with only the loopback interface:

| Case | What Blood 0.0.26 gives |
|---|---|
| The port is taken and nobody listens | `connect_start` is in progress, and after the event `connect_finish` fails with `ECONNREFUSED` |
| There is no route | `connect_start` fails with `ENETUNREACH` |
| `connect_finish` is asked again after the refusal | No error: the system gives the error of a socket once |

### What leads to another hub

| How the attempt ended | For the plan |
|---|---|
| `ECONNREFUSED` | TCP refused, and the next hub |
| Not open after the 4 seconds of the leaf | TCP timed out, and the next hub |
| Any other error of the system for the connection, also its own time limit, or an error of a wait before the session is active | Local error, and the end |
| No listener or no UDP socket | Local error, and the end. Nothing connected |
| Any code but 200, such as a `503`, with or without other addresses | Refused by the hub, and the end |
| A 200 that does not agree on Gnutella2, a malformed answer, the end of the stream, a reset, silence | Protocol error, and the end |
| The session became active, however it ended later | Active, and the end |
| The stop signal | Stopped, and the end |

The report has the exchange apart from that: `answered` if there was a ping and every byte of the leaf was written, and otherwise `unfinished`. The exit code is zero only for an active session with that exchange that the hub then closed.

### Two attempts share nothing

Each attempt is one run of the [bind-first leaf](#tenth-experiment). It opens its listener, its UDP socket, its connection, its queue and its clock, and has closed all of them before another hub is proposed.

- **The pair of sockets is opened again** for each hub, so the leaf gets its port from the system again and says that one in `Listen-IP` and `/LNI`. To keep the pair would need a leaf that takes sockets from outside. No hub that refuses a TCP connection has learned the first port.
- **A late event of A cannot reach B,** also when B gets the same descriptor. The queue that knew the socket of A is closed.
- **No time of A is left.** The clock of B starts with B.

### What the compiler holds, and what it does not (M10b)

[`second-hub/attempt.blood`](../second-hub/attempt.blood) is in the namespace of the plan, and its functions are the only way to it from outside. `carry_out` takes an attempt, finds the port in it, runs the leaf until its session is active or over, and reports what it found. An active session comes back as a value that only `see_out` takes, which runs it to its end. Each misuse was compiled alone:

| Misuse in the client | Compiler |
|---|---|
| Report an outcome that the caller chose | Refused: `report` is private |
| Carry out one attempt twice, or drop it | Refused |
| Run an active session to its end twice, leave it, or make one by hand | Refused |
| A fourth permit, or permits made by hand | Refused |
| Two plans at once | **Allowed** |

Left to the order of the code, and so to the tests: that the outcome is read from the run of this attempt, that there is one plan, which [`second-hub/client.blood`](../second-hub/client.blood) begins once, and that everything of an attempt is closed. The three ports are checked before there is a plan: three, all different and different from that of the cache. The client takes ports only, so no other address can be given.

**The stop has a gap.** It is looked at after the answer and after each attempt that leads on, just before the next proposal. The leaf then opens its pair and begins to connect before it waits for the first time. A signal in between ends that attempt, but the hub may have seen a connection.

### When the success is final

**The plan is over when the session becomes active,** and not when it ends. That was not so at first: the leaf returned only at the end of its session, and the attempt was reported after that. C was not asked because the caller waited, and not because the plan was over. From outside both look the same. The difference showed when the system failed during an active session: the plan then ended with a local error.

| Step | Where |
|---|---|
| The transport takes the last byte of the confirmation, and the session becomes active | `step` in [`session.blood`](../session.blood) |
| The adapter counts it, and returns before it waits again | `settle` and `run_to_active` in [`loopback/link.blood`](../loopback/link.blood) |
| The leaf keeps its sockets in one value | `start_leaf` in [`second-hub/leaf.blood`](../second-hub/leaf.blood) |
| The attempt is used up, and the plan is over | `carry_out` in [`second-hub/attempt.blood`](../second-hub/attempt.blood) |
| The session goes on to its end, and cannot change the plan | `see_out`, in the same file |
| The report is printed, once, at the end | `told` in [`second-hub/client.blood`](../second-hub/client.blood) |

`run` in the adapter is now these two parts, one after the other. The other experiments still call `run`, and their calls of sockets and queues are the same. What the leaf finds in the same wait as the last byte, such as a first packet, is still taken before the adapter returns.

**The last byte is taken by the transport of the leaf.** That is when this leaf is active. Whether the hub has read it is not known.

[`second-hub/active_tests.blood`](../second-hub/active_tests.blood) has six tests. Four of them look at the plan while the session with B is open, and two read only the report at the end:

| Moment | Expected and observed |
|---|---|
| B has all of the confirmation but its last byte, and then a stop or the time limit | No success: stopped, or a protocol error |
| B has the last byte, and the `/LNI` is not out yet | The plan is over with B, and no socket of B is closed |
| B says nothing for 60 seconds, after A used up its 4 | No proposal, no C, no wait that ends in between. B then gets its pong |
| B says nothing at all | The leaf waits without a limit |
| B ends the session before its ping | Active, exchange unfinished |
| B ends the session after the pong | Active, exchange answered |
| A reset or a stop after the last byte | Active, each with its own end of the session |
| An error of the system after the last byte (report only) | Active, and the report has the error |
| The end of B is there in the same moment as the last byte, and then a reset (report only) | Active, and the session failed |

These defects were chosen before the correction. Each was put alone into a temporary copy:

| Defect | One attempt (M9c), of 12 | This client, of 18 | Scenario, two runs |
|---|---:|---:|---|
| Success when the leaf returns, as before | 0 | 6 | **passes** |
| Success when the confirmation is only queued | 7 | 5 | **passes** |
| Success one wait later | 0 | 5 | **passes** |
| The session is closed when it becomes active | 6 | 7 | found |

So the real scenario shows who was contacted, and only the scripted sockets show when the plan is over.

### The scenario

The cache names C, A and B, in this order, with the ages 30, 10 and 20, and the permits are given as B, C and A. So A, B and C can come only from the ages. The last byte of the answer comes after a pause of 0.15 seconds. At its start and at its end the client has one connection, that to the cache.

| Destination | Expected | Observed, in each of ten runs |
|---|---|---|
| Cache | one connection, one request | The same |
| A, whose port is taken and has no listener | one attempt, refused by the kernel | The same |
| B | three blocks, one `/LNI` with the true address, one pong for one ping, and the end by B | The same |
| C, which listens from before the start until after the end | nobody, also not in its queue | The same |
| All | 3 connections started, 2 taken by a listener, 1 failed, no datagram, no attempt without a route | The same |
| The plan | ends because the session is active | The same |

Three sources show this, and each has a gap that another one closes:

| Source | What it shows | What it does not |
|---|---|---|
| Counters of the kernel, for the whole namespace | How many connections were started, taken and failed, to any address | Where they went |
| [`second-hub/trace.py`](../second-hub/trace.py), with `ptrace`, for the client alone | Each `connect` with its address, and the error of the socket later. `EINPROGRESS` is no outcome | Input and output that goes around system calls. The client made no such call, and the counters would show it |
| The listeners, and what the client prints | Who came, and that nobody waits at C | Attempts to a place without a listener |

The counters and the trace are first tried on known connections, one of them refused. In the trace the socket to A is closed, with its listener and UDP socket, before the pair for B is bound. After its report the client had no socket. Two connections were still in `TIME_WAIT`, which belong to no process.

### Tests (M10b)

Eleven tests run the real client with scripted sockets, queue and clock, and ten of them compare the whole list of calls. One more reads the arguments. The six tests of [when the success is final](#when-the-success-is-final) came later. CI runs all eighteen in `scripts/verify-gwc.sh offline`.

| Event | Hubs tried | End |
|---|---|---|
| The answer is cut short, or its last line is bad | none | no plan |
| A refuses, B takes the session and closes | A, B | active, exchange answered |
| A does not open in time, B opens after 3.9 s and answers after 9.9 s | A, B | active |
| A gives `503` and names B and C | A | refused by the hub |
| A opens and stays silent | A | protocol error, after 10 s |
| The stop comes after A | A | stopped |
| The stop comes while B connects | A, B | stopped |
| No listener can be opened | none | local error |
| All three refuse | A, B, C | the list is exhausted |
| A late event of A while B connects | A, B | active |
| B becomes active and ends before its ping | A, B | active, exchange unfinished |

All are as expected before the code. The script delivers the late event only while the queue of A is open. So that row shows that the queue is closed before B waits, and not that B sees such an event and ignores it. Other tests have hosts in the answer that are not permitted, and a failure of each single wait. The arguments are refused with a port that is zero or there twice, also as that of the cache, with a fourth hub, and with an address or a name. A generated test draws what each of the three hubs does, and 20,000 seeds passed.

### Deliberate defects (M10b)

The first eight were chosen before the code. They were tried on the client as it first was, with twelve tests. Each was put alone into a temporary copy, and all compiled. The numbers are failing tests, and the scenario ran twice for each:

| Defect | `verify.sh`, of 288 | One attempt (M9c), of 12 | New tests, of 12 | Scenario |
|---|---:|---:|---:|---|
| The order of the cache | 3 | 0 | 10 | found |
| Gives up after a refused connection | 0 | 0 | 7 | found |
| Goes on after a `503` | 0 | 0 | 2 | **passes** |
| The stop is lost | 0 | 0 | 1 | **passes** |
| The time of A counts for B | 0 | 0 | 2 | **passes** |
| The outcome of A is given for B | 0 | 0 | 8 | found: a fourth connection |
| C is asked after the success | 2 | 0 | 6 | found: a fourth connection |
| The port of the hub in `/LNI/NA` | 0 | 1 | 1 | found |
| The queue of A stays open | 0 | 2 | 3 | found: a descriptor is left |

- The new tests find all nine. The scenario has no `503`, stop or slow connection, so it cannot find those three.
- **The last one escaped the new tests at first.** The script gave the late event to nobody, because it took the closed queue of the look at the signal for that of A, and no test counted the queues. Both were corrected.

### Time and memory (M10b)

From the last byte of the cache to the report, with the trace, four rounds of ten runs had medians of 9, 25, 20 and 17 ms, and the longest run took 43 ms. The trace makes each system call slower, so these are no times of the client alone. The client had at most 2404 KiB in memory. Its allocations were not measured apart from that.

**One early run failed, and not because of the client.** The test network then expected that the kernel sends no segment again, and in the second run ever made it did so once. Which segment it was is not known: it did not happen in more than 100 later runs. Such a segment is no attempt, so the network now only reports it.

### Run it (M10b)

```sh
scripts/gwc-second-hub.sh
```

It ends with an error if it cannot make a network namespace, before it opens a socket.

### Limits (M10b)

- One real scenario. A connection that times out and a stop are only simulated, and a refusal by the hub was until the next experiment.
- `ECONNREFUSED` says that the system reports a refusal, and not who refused. A firewall can cause the same.
- If the system fails while an active session waits, the report has the error and not what the session had done by then.
- The report is printed at the end of the session, so nobody outside sees the activation before.
- Three ports of one computer are no list of hubs. How many permits a plan may have is not decided.
- The trace knows Linux on x86-64 only.
- All hubs and the cache are programs of this project. This shows no interoperability.

## Twenty-second experiment

**Question (M10d).** When the first hub opens the connection and refuses the leaf with a whole `503` that names the third one, does the leaf go on to the second, and only to that?

Yes, in ten runs of ten. This is decision 2 of [Which hub next](bootstrap-policy.md#decision-2-going-on), in the client of the [twenty-first experiment](#twenty-first-experiment) only. It is a rule of this laboratory and not of Gnutella2. It does not say that hubs are found more often.

### What an answer leads to

**Two rules here changed later,** in the [twenty-third experiment](#twenty-third-experiment): a control character in the first line makes any block malformed, and a node that says it is no hub gets a third block. This section describes the client as it was.

The reader of the handshake sees the block, so it says what a block means. The first row that fits counts:

| What the leaf has | Report | For the plan |
|---|---|---|
| A stop, an error on this side | `Stopped`, `LocalError` | The end |
| TCP refused, or not open in 4 seconds | `TcpRefused`, `TcpTimedOut` | The next hub, as before |
| No whole block: the end of the stream, a reset, silence for 10 seconds, more than 4096 bytes | `ProtocolError`, no code | The end |
| A first line without a code that can be read | `ProtocolError`, no code | The end |
| A code other than 200 and 503 | `HubRefused` | The end |
| A 503 or a 200 *in doubt* | `ProtocolError`, with the code | The end |
| **A 503** | `Said503` | **The next hub** |
| A 200 that says that the hub will compress | `ProtocolError` | The end |
| **A 200 without Gnutella2 in both directions** | `NoGnutella2` | **The next hub** |
| **A 200 with Gnutella2, whose role is `False` or not there** | `NoHub` | **The next hub** |
| A 200 that is right, and then bytes, an end or silence too early | `ProtocolError` | The end |
| The last byte of the confirmation is out | `Active` | The end, whatever the session does later |

- **In doubt** is a block with a line that is no header, a role that is neither `True` nor `False`, two roles that contradict each other, or one content type that is Gnutella2 and one that is not. A control character in the first line leaves a doubt about a refusal only: no other hub follows then. An acceptance that is right apart from that is still taken, as in all experiments before.
- **A 503 needs no other header.** Its text is not read, and that of a header such as `X-Try-Hubs` neither.
- **No role is not the same as no end.** Only a block with its empty line can be without a role.
- **What comes after a whole refusal does not count.** Whether it is there in the same read is chance. The report has the number of bytes.
- **The leaf sends no third block** in any of these cases but the last, as before, and no `/LNI`. The wiki says that two nodes that cannot agree on their roles end the connection with an error, at the third block at the latest (H4 in [`specifications/tcp-connection.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/tcp-connection.md)). This leaf closes instead, and that is still open.

**Two different things had one name before.** The reason `Refused { code: 503 }` was also given for a 503 with unreadable headers, and `Protocol` also for two content types. `declined` in [`handshake.blood`](../handshake.blood) now tells them apart. The reasons stay as they were, so the client of the [seventeenth experiment](#seventeenth-experiment) says and does the same as before.

### What a refusal cannot change

The next hub is the first one left in the order of the plan. Each comes from the one answer of the cache and has a permit, and the plan, the three permits and the three attempts are the same. A hub that a refusal names gets no permit, no place and no other turn. If it has its turn already, it keeps it.

The stop is looked at before each proposal, and the leaf has closed its sockets, its queue and its clock by then. The report numbers the attempts, and gives the hub as its place among the three hub ports in the arguments:

```text
cache=answer network=gnutella2 hosts=3 candidates=3 try=1 permit=3 age=10 phase=Phase.Handshake code=503 why=Outcome.Said503 … try=2 permit=1 age=20 phase=Phase.Session code=200 why=Outcome.Active exchange=answered … plan=End.Active
```

It has no address, no port, nothing of `X-Try-Hubs` and no text of the hub. `why` does not say that a hub is full, because a code does not say that.

Each misuse of the [client before](#what-the-compiler-holds-and-what-it-does-not-m10b) is still refused by the compiler, and so is a hub that is put into an attempt. Two plans at once are still allowed.

### The scenario (M10d)

The network is that of the experiment before. The cache names C, A and B with the ages 30, 10 and 20, and the permits are B, C and A. A now listens. It reads the first block, sends the `503` without its last two bytes, waits for 0.15 seconds, and sends them:

| | Client before, 503 | 503, ten runs | 503 without its end, one run | TCP refused, ten runs |
|---|---|---|---|---|
| Hubs asked | A | A, B | A | A, B |
| Connections started, taken, failed, with the cache | 2, 2, 0 | 3, 3, 0 | 2, 2, 0 | 3, 2, 1 |
| A gets after the first block | nothing | nothing | nothing | no connection |
| B gets | nobody | three blocks, `/LNI`, ping and pong, the end | nobody | the same as with the 503 |
| C, and a second request at the cache | nobody, none | nobody, none | nobody, none | nobody, none |
| The plan | refused by the hub | active, and the report keeps the 503 | protocol error | active |

All is as expected before the code. The check for the 503 was run on the client before the change first, and failed because B saw nobody. The check of the experiment before, with the refused connection, still passed on that client. An open connection to A is counted by the kernel as taken, and only the blocks say that A did not accept the leaf.

No run of the changed client failed, in these 21 or in any other round, and the kernel sent no segment again in these. From the last byte of the cache to the report, four rounds had medians of 15 to 17 ms with TCP refused and 172 to 210 ms with the 503, 150 of them the pause of A. The trace is in both. The client had at most 2444 KiB.

### Tests (M10d)

Eight tests in [`second-hub/refusal_tests.blood`](../second-hub/refusal_tests.blood) run the real client with scripted sockets, and compare every call. CI runs them in `scripts/verify-gwc.sh offline`:

| Event | Hubs tried | End |
|---|---|---|
| A gives a 503 and names C | A, B | active |
| A and B give a 503 | A, B, C | active |
| A is no hub, or does not say so | A, B | active |
| A does not offer Gnutella2, does not confirm it, or both | A, B | active |
| Three that decline | A, B, C | exhausted, with three codes and no second request |
| A names D, which has no permit, also when the cache names it first | A, B | active |
| A names C, which the cache does not name, and B gives a 503 | A, B | exhausted |
| The web cache gives an HTTP 503 | none | no plan |
| 15 other whole answers and one that is too long | A | refused, or protocol error |
| A declines in one of the three ways, and the stop comes | A | stopped |
| B is active and ends before its ping | A, B | active, exchange unfinished |

- **Every cut.** The 503 is cut in two at each place, with a second between the parts, and sent byte by byte. B is asked only after the last byte. With an end at each place instead, nobody else is asked. A last byte after 9.999 seconds still counts, and one after 10.001 does not.
- **Every row of up to three answers.** Five of eleven kinds of hubs lead on. All 311 rows that can happen are played, and compared with a table that takes nothing from the code.
- **The plan alone.** The generated plans of the [twentieth experiment](#tests-m10a) now draw the three new outcomes too. 20,000 seeds pass, and so do the 20,000 of its first proposal. The [cost](#cost-m10a) is the same.
- **The reader alone.** One more test in `handshake_tests.blood` has 18 blocks.

**What changed in older tests.** A 503 from A, and a 200 without Gnutella2, were expected to end the plan at A, and a 503 did so in the generated rows too. These follow the decision now. In the tests of the plan, five outcomes lead on and not two. All others changed only because the report has another form. No expectation of the seventeenth experiment changed, and its script of sockets now also keeps what each other end got.

### Deliberate defects (M10d)

The first eleven were chosen before the code, and the last one later. Each was put alone into a temporary copy. The numbers are failing tests, and each case of the scenario ran once:

| Defect | `verify.sh`, of 289 | Older tests, of 18 | New tests, of 8 | Scenario |
|---|---:|---:|---:|---|
| Stops at the 503 | 2 | 1 | 6 | found |
| C comes before B | 2 | 1 | 6 | found |
| D is put in | 2 | 1 | 6 | not run |
| C is dropped also at its turn | 2 | 1 | 2 | **passes** |
| Goes on before the end of the block | 0 | 0 | 2 | found |
| Goes on after every error | 2 | 6 | 3 | found |
| The stop is lost | 0 | 1 | 1 | **passes** |
| The code of A is lost | 0 | 1 | 6 | found |
| Success when the leaf returns | 0 | 6 | 1 | **passes** |
| Tries again after the activation | 3 | 12 | 5 | found |
| A 503 in doubt leads on | 1 | 0 | 2 | **passes** |
| A third block after a refusal | 9 | 0 | 1 | found |

- CI finds all twelve. The 12 tests of the seventeenth experiment find none, because its client has no second hub.
- The one that puts D in weakens the limit to permitted hubs, so it ran with scripted sockets only.
- The four that the scenario lets pass need a stop, a third hub, a doubtful 503 or a look at the plan from inside. It has none of these.

### Run it (M10d)

`scripts/gwc-second-hub.sh` runs both experiments. To repeat one case, build the client and name the case:

```sh
scripts/gwc-second-hub.sh --build /tmp/g2ctl-second-hub
scripts/alone.sh python3 -I second-hub/network.py /tmp/g2ctl-second-hub 10 tcp
```

### Limits (M10d)

- All hubs are programs of this project, and only the 503 was real. A node that is no hub and one without Gnutella2 were only simulated until the [next experiment](#twenty-third-experiment). So was a stop between two attempts, until the [one after that](#twenty-fourth-experiment). A connection that does not open in time still is.
- The leaf does not know why a hub says 503. If all three do, the first block of this leaf can be the reason.
- The client reads no hubs from a refusal. That holds as long as it asks a cache only once.
- If the system fails while the leaf waits, the report has no code, also if one had come.

## Twenty-third experiment

**Question (M10e).** How does the leaf tell a whole `200` that it cannot use from a malformed block? And which bytes does it owe to a node that says it is no hub, before it goes on to the next one?

- **The first line decides first.** A control character in it makes the whole block malformed, whatever else the block says, and the plan ends. Before, a `200` with one could open a session.
- **A node that says it is no hub gets a refusal,** a third block of 45 bytes with the code 503, and then the leaf asks the next hub. The client of the [twenty-first experiment](#twenty-first-experiment) did so in ten runs of ten.
- **Nobody else gets one.** For a node that does not say its role, and for one that does not agree on Gnutella2, no specification of Gnutella2 that was read says which block to send, and the clients differ.

### Who says what, and who owes it

The source is the page on the handshake of the Gnutella2 wiki, *TCP Stream Connection and Handshaking*, revision 2883. H1 to H8 in [`specifications/tcp-connection.md`](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/tcp-connection.md) sum it up. The next sentences are about the page itself, which says more than H4. Its section *Node State Negotiation* says that nodes that do not agree on their roles end the connection "at or prior to the third header block with an appropriate message". It then gives four first lines as examples, all with the code 503. The section on `Content-Type` says that a connection without Gnutella2 in both directions should end, and names no message. The draft of Gnutella 0.6 (`rfc-0_6-draft.html`, section 2.1, step 6) asks a node that does not want the connection for an error code in the third block, but it describes another network.

Two clients of different origin were read at the place where their leaf gets the second block. None was run. gtk-gnutella (commit `7a50b389416949221e149a7b481eb03dec4c9a9c`, `src/core/nodes.c`, `node_process_handshake_header`) answers with 403 when the role is `False` or not there, and with 406 when `Accept` does not offer Gnutella2 (`node_send_protocol_not_acceptable`). GnucDNA (commit `75633f57984e8dd43740a1e3f0438f084db383b7`, `G2Node.cpp`, `CG2Node::ParseOutboundHandshake`) answers with 503 when it is a leaf and the other node is one, and when Gnutella2 is not agreed.

| The second block, from A | The third block, from the leaf | Then | For the plan | The choice comes from |
|---|---|---|---|---|
| A whole `503` | None: the error of A is the last block | The leaf closes | The next hub | H1. Going on is a local rule |
| `200`, Gnutella2, role `False` | **`503` and the role of the leaf** | The leaf closes | The next hub | The wiki, for the need, the place and the role, and its examples, for the code. Going on is a local rule |
| `200`, Gnutella2, no role | None | The leaf closes | The next hub | Local. No specification that was read has this case, and the 403 is the habit of one client |
| `200`, no Gnutella2 in one direction or in both | None | The leaf closes | The next hub | H3 for the end. That it is silent is local |
| `200`, Gnutella2, role `True` | `200`, as before | Packets | The end, as a success | H1, H3 and H4 |
| Cut, contradictory, or malformed | None | The leaf closes | The end | Local |

The two 503 go in opposite directions. The one that A sends says that A does not take the leaf. The one that the leaf sends says that A took it and is of no use to it. All of the refusal is:

```text
GNUTELLA/0.6 503 Hub needed
X-Hub: False
```

Each line ends with CR LF, and an empty line follows. The examples of the wiki give the kind of first line, and the wiki asks for `X-Hub` in all three blocks. The text after the code is for people and is made up here. There is no `Content-Type`, because the leaf will send no packets, and no list of hubs, because it knows none from a session of its own.

Only this client refuses so. The other leaves, and the client of the [seventeenth experiment](#seventeenth-experiment) too, still close without a word.

### The first line

`read_code` in [`handshake.blood`](../handshake.blood) reads the line for all leaves. It asks for `GNUTELLA/0.6`, a space and three digits, and then for the end of the line or a space and a text. The first CR LF ends the line.

| In the first line | Before | Now |
|---|---|---|
| A byte from `00` to `1F`, or `7F`, and all else right, code 200 | Taken: a session could follow | `Malformed`, no code |
| The same with another code | A refusal with that code. This client saw a `503` with one as in doubt, but not if it was a tab | `Malformed`, no code |
| A lone CR or a lone LF | As any other control character | `Malformed`, no code |
| A tab in place of the space after the code | `Malformed` | The same |
| A byte from `80` up, more spaces, no text | Taken | The same |

A tab stays allowed in the *value* of a header. The check comes before the code, the role and the network, so nothing else in such a block counts. A report has the reason and never the text.

**For the other leaves** only the answers with such a byte change. A `200` with one is no longer taken, and another code with one is no longer given as the code of a refusal. If such a `200` also had another problem, the reason is now `Malformed` and not that one. The rest of their tests passes as it was.

### Sending the refusal

- **The plan waits for it.** The next hub is asked when the transport has the last byte and the sockets of A are closed. "Sent" means that the system took the bytes, and not that A has read them.
- **It has 4 seconds in all,** like the first and the third block. A byte that goes out does not start them again.
- **The leaf reads nothing more** from A, and no answer of A can make it active.

| While it goes out | In the report | For the plan |
|---|---|---|
| All of it is taken | `refusal=Refusal.Sent` | The next hub |
| A takes no bytes until the 4 seconds are over | `Refusal.TimedOut` | The next hub |
| A has reset or ended the connection | `Refusal.Gone` | The next hub |
| Another error of the system, or a write that takes nothing | `Refusal.Failed`, `why=Outcome.LocalError` | The end |
| A stop | `Refusal.Stopped`, `why=Outcome.Stopped` | The end |

A had declined before all of this, so its silence or its end changes nothing. The report keeps three things apart: what A said (`code=200 role=leaf`), why the attempt ended, and what became of the refusal. `role=unstated` is a node that did not say its role. Both still are `NoHub` for the plan, which did not change.

### The scenario (M10e)

The network is that of the [twenty-first experiment](#twenty-first-experiment). Each case changes one thing in the same answer of A, which waits for 0.15 seconds before its last two bytes. The blocks at A are those from A and those from the leaf:

| Answer of A | Runs | Asked | From A | From the leaf | Result |
|---|---:|---|---:|---|---|
| Takes the leaf | 1 | A | 1 | 2: the offer and a `200`. Then `/LNI` and a pong | Active with A |
| Role `False` | 10 | A, B | 1 | 2: the offer and the refusal, byte for byte | Active with B |
| No role | 1 | A, B | 1 | 1 | Active with B |
| No `Content-Type` | 1 | A, B | 1 | 1, and no packet | Active with B |
| A control character in the first line | 1 | A | 1 | 1 | Protocol error |
| Role `False` and the same character | 1 | A | 1 | 1 | Protocol error |
| The `503` of the experiment before | 10 | A, B | 1 | 1 | Active with B |
| The same without its end | 1 | A | 0 whole | 1 | Protocol error |
| The port refuses | 10 | B, after a try at A | none | none | Active with B |

In all of them the cache gets one request and C none, no datagram goes out, and nothing stays open. All 36 runs passed in the first round. The client before the change failed the three cases that should change: it sent no refusal, it took the `200` with the control character, and it gave the code of the other one. Its run without a role did the same as now, and only its report had another form.

**The order comes from the client.** [`second-hub/trace.py`](../second-hub/trace.py) now also writes down the size of each thing that the client sends. It shows the refusal of 45 bytes in one call, then the three sockets closing, and only then the sockets for B. The clocks of the hubs are not used for that.

From the last byte of the cache to the report, the median of that round was 174 ms with the refusal and 192 ms with the 503, each with the pause of 150 ms and the trace. Ten runs on a busy computer do not show that one is faster. The client had at most 2384 KiB.

### Tests (M10e)

The eight tests in [`second-hub/third_block_tests.blood`](../second-hub/third_block_tests.blood) compare all bytes at A. Seven use the real client with scripted sockets, and the one on the 4 seconds drives the session alone. CI runs them:

- **The answer.** It is cut in two at each place, ends at each place, and comes byte by byte. No byte of the refusal goes out before the last byte of the answer. A last byte after 9.999 seconds counts, and one after 10.001 does not.
- **The refusal.** It is cut at each place and goes out byte by byte. The socket is full after each number of bytes, for 3.999 seconds or for good. Interruptions, a reset, a connection that A has ended, two other errors, a write of nothing and a stop come before or during it. B is asked only in the cases of the table above. What A sends while the socket is full changes nothing.
- **The others.** A node without a role, one without Gnutella2, a `503`, another code, contradictory and malformed blocks get nothing after the first block.
- **The first line.** Each of the 256 bytes is put at the start, inside and at the end of the text, with the codes 200, 503 and 404.
- **Every row of up to three answers.** Six of fourteen kinds of hubs lead on now. All 560 rows that can happen are played.

20,000 seeds of the [generated session](#fourth-experiment) pass. The plan is the same, so its long runs were not repeated.

**What changed in older tests.** A `200` with a control character was taken, and is refused now. A `503` with a tab or a lone LF had a code, and has none now. A node that says it is a leaf got nothing, and gets the refusal. All others changed only because the report says more.

### Deliberate defects (M10e)

The first thirteen were chosen before the code, and the last three later. The ninth was written again after a review, because its first form ended the plan at A. That form is the last row. Each was put alone into a temporary copy. The numbers are failing tests, and each case of the scenario ran once:

| Defect | `verify.sh` | Other tests of this client | Its tests of the refusal | One attempt (M9c) | Scenario |
|---|---:|---:|---:|---:|---|
| A control character is taken in a `200` | 3 | 2 | 1 | 1 | found |
| It is refused only in a `200` | 2 | 1 | 0 | 1 | **passes** |
| It is looked at after the role | 2 | 2 | 1 | 1 | found |
| Success without Gnutella2 | 2 | 4 | 1 | 0 | found |
| The plan ends at the role | 0 | 4 | 7 | 0 | found |
| Goes on after a block without its end | 0 | 2 | 0 | 0 | found |
| A third block after the 503 of A | 0 | 6 | 1 | 0 | found |
| Active after its own refusal | 0 | 3 | 7 | 0 | found |
| B is asked after a part of the refusal | 0 | 0 | 4 | 0 | **passes** |
| A refusal also without a role | 0 | 4 | 1 | 0 | found |
| All leaves refuse | 0 | 0 | 0 | 1 | **passes** |
| Each byte starts the 4 seconds again | 0 | 0 | 2 | 0 | **passes** |
| A fault on this side leads on | 0 | 1 | 1 | 0 | **passes** |
| A stop during the refusal is reported as no hub | 0 | 0 | 1 | 0 | **passes** |
| The end of A counts as a fault here | 0 | 0 | 1 | 0 | **passes** |
| The refusal is queued and then dropped | 0 | 3 | 7 | 0 | found |

CI finds all sixteen. The seven that the scenario lets pass need a code, a leaf, a full socket, an error or a stop that it does not have. The ninth drops the rest of the refusal and closes the sockets of A first: the client has no way to hold both hubs at once.

### Limits (M10e)

- All hubs are programs of this project. No other client has read this refusal, and nothing shows that one needs it.
- With real sockets the refusal always went out in one call. A full socket, an error, the 4 seconds and a stop are simulated only.
- If A sends more after its answer, the system can reset the connection when the leaf closes it, and A may then not get the refusal.
- What a leaf should say to a node without a role or without Gnutella2 is [open](bootstrap-policy.md#open-questions).

## Twenty-fourth experiment

Done on 2 January 2027 (M10f). The question: when the leaf is done with A, and a stop is there before it looks for one, does it make no connection to B at all?

**Answer:** yes, in ten runs of ten. After the `503` of A the client looked once, found the stop and ended the plan. It made no call to connect to B or C. In the ten runs beside them, held at the same place but without a stop, it went on to B and had its session. The client is that of the [experiment before](#twenty-third-experiment): no source of it changed, and it builds to the same bytes.

This is about a stop that is there *when the client looks*. Looking and connecting are two steps, and a stop can come between them. [What is left](#what-is-left-open-m10f) says what happens then.

### The order of events

The stop signal is the standard input of the client. It looks by asking the system whether there is something to read, without waiting and without reading. So a byte counts, the end of the input counts too, and nobody uses the signal up. Nothing reads that input before the report.

| Step | Event | Known from |
|---:|---|---|
| 1 | The client reads the last byte of the `503` | The trace |
| 2 | The session ends, and the code is kept | The code: no call to the system shows it |
| 3 | The `close` of the connection to A returns 0. **Here the client is held** | The trace |
| 4 | In one run of each pair, one byte goes into the pipe that is its standard input | The program that writes it, and the kernel |
| 5 | The client goes on | The trace |
| 6 | It closes its UDP socket and its listener, which are its own and not part of the connection to A | The trace |
| 7 | The plan takes the end at A for a 503, which may lead on | The code, as in step 2 |
| 8 | **It looks for a stop** | The trace, with what it found |
| 9 | With a stop the plan ends, before B is even proposed. Without one B is proposed | The code, and the report |
| 10 | Without a stop: two new sockets that listen and wait on this computer, then the connection to B | The trace |

B was never proposed in the runs with a stop, so the report has no line for it. It is not refused, failed or connected.

### How the moment is hit

No time is waited and nothing is tried until it fits. [`second-hub/trace.py`](../second-hub/trace.py) already follows each call of the client, and each call stops it for a moment. With a port it now leaves it there once: when the `close` of its connection to that port has returned 0. It knows the connection by the port that it went to, because the next socket gets the same descriptor again.

While the client is held, [`second-hub/stop.py`](../second-hub/stop.py) checks that:

- the system shows it as held by its tracer;
- it has its listener and its UDP socket, and no connection;
- the kernel counted two connections, to the cache and to A, and no third;
- its input is empty and has not ended.

Then it writes the byte, or nothing. It checks that the pipe took one byte and holds one, that a wait would find data and no end, and that the client is still held. Only then does the client go on. The pipe stays open until the report is there.

A run in which one of these is not so is *invalid*: it does not answer the question, and is neither passed nor failed. That can also come from a client that is wrong before this place, or from a tracer that fails. What the client does wrong after it went on is a failure. No run is made again, and the command passes only if all runs do.

### The scenario (M10f)

The network and the answers are those of the case `503` of the [twenty-second experiment](#the-scenario-m10d). The cache names A, B and C once, all three are permitted, and A names C in its `503`. B and C listen until the client has ended.

| | Without a stop | With a stop |
|---|---|---|
| Runs: passed, failed, invalid | 10, 0, 0 | 10, 0, 0 |
| Connections that the client began | cache, A, B | cache, A |
| Connections started, taken and failed, in the counts of the kernel | 3, 3, 0 | 2, 2, 0 |
| What the look after A found | nothing | one byte, and no end |
| Report on A | code 503 | code 503 |
| End of the plan | active with B, one ping and its pong, clean end | stopped |
| Exit code | 0 | 1 |

In both the cache gets one request, A gets one block, no datagram goes out, and no connection waits at B or C after the end. The client has no socket when it ends. The system still remembers two or three closed connections in `TIME_WAIT`, which no process has.

The order of the two runs changes from pair to pair, and each run has new processes and ports. Before the pairs, the counts, the trace and the hold are tried on connections that are known. One more run gets its stop too early, before A answers, and has to be found invalid.

**Two criteria were changed.** The client looks for a stop once before A. A deliberate defect added a second look there, and the program called both runs invalid, as if the moment had been wrong. How often the client looks before the hold, and finds nothing, is now left to the other tests. Later a review found that a tracer that fails after the client went on was counted as a failure of the client. Such a run is invalid now. The table is the third series of ten pairs. One before the first change and one between the two passed too, all 20 runs of each.

Held, and with the trace, the client stood still for 3.5 ms in the median of both, and 5.2 ms at most. After that it took 13.4 ms to its end without a stop and 3.6 ms with one. These times have the trace and the checks in them. They are not how fast the client is.

### Tests (M10f)

Three tests in [`second-hub/stop_tests.blood`](../second-hub/stop_tests.blood) run the same client with scripted sockets and compare every call. CI runs them:

- **The stop is there at the look.** It comes with the close of the connection to A, or with the last close before the look. Nothing is asked after A, the code 503 is in the report, the plan ends once, and the client looked once.
- **No stop.** The client goes on to B.
- **The stop comes after the look,** before the connection to B or with it. The connection begins, and is given up at its first wait. B gets no byte, and C is not asked.

An older test, of the [twenty-second experiment](#tests-m10d), already had a stop between the `503` of A and B, at a time and not at a call. New are the two exact places before the look, the count of looks, and the stop after the look. Others have a stop before A, after a refused connection, during the handshake with B, and [while the refusal goes out](#tests-m10e).

### Deliberate defects (M10f)

All but the sixth were chosen before the first pair. Each was put alone into a temporary copy. The numbers are failing tests, and the pair ran once with each:

| Defect | Older tests | New tests | Scenarios before | Without a stop | With a stop |
|---|---:|---:|---|---|---|
| A stop after the 503 is ignored | 9 | 3 | pass | found | found: B gets the first block |
| The look comes after the connection to B | 7 | 2 | pass | found | found: the trace has the connection, closed at once |
| The code of A is lost with a stop | 2 | 2 | pass | passes | found |
| It always stops | 26 | 2 | found | found | passes |
| The look comes before the attempt at A | 6 | 2 | pass | passes | found |
| A stop counts as an error here | 3 | 1 | pass | passes | found |
| The look also reads the signal | no run | no run | pass | passes | found: a read before the report |

The older tests found the first six without real sockets. What the pairs add is that the system behaves as the script does, and a look at the calls themselves. In the seventh the client needs to read its input, and the tests do not give it one, so they do not compile. It was built without them.

### Run it (M10f)

```sh
scripts/second-hub-stop.sh
```

It builds the client and runs ten pairs, in 10 to 20 seconds. A number after the command changes how many. Neither CI nor `scripts/verify-gwc.sh` runs it.

### What is left open (M10f)

- **Between the look and the connection to B** the client makes its two sockets and its queue, and does not look again. A stop in that time lets the connection begin. The client gives it up at its first wait, and B may see a connection that closes. Another look would make this time shorter, and not remove it.
- The stop in that time, and one in the time of B, are simulated only.
- In this scenario the stop is a byte. The end of the input counts as a stop in the code, and was not tried here.
- The hold works on Linux on x86-64 only, and for a client with one thread. It had one in each run, when it was held.
- Only the way from a `503` was run. The [other answers that lead on](#what-an-answer-leads-to) come to the same look in the code.
- All hubs and the cache are programs of this project.
- A connection that does not open in time is still simulated only.

## Three kinds of evidence

Keep these apart in code, tests and reports:

| Kind | What it can show | Example |
|---|---|---|
| Synthetic expectation | That g2ctl does what this plan says | The byte strings above |
| Observation of an independent client | What one build did in one run | The [seventh](#seventh-experiment), [eighth](#eighth-experiment) and [ninth](#ninth-experiment) experiments, and [Run 1](https://github.com/gnutella2-community/gnutella2-spec/blob/12672e51edcd63ae82279a0f7b58e2b990bb383e/tests/run-1.md) of the reference |
| Statement of a specification | What a document says, at a given revision | The claims of the reference and the wiki that it cites |

A passing test of g2ctl is evidence of the first kind only. It says nothing about another client.

## Deferred

What a node that does not listen puts in `NA`, a handshake on the listener of the leaf, more than one packet on its way at a time, any use of UDP with another program, an `/LNI` that is sent again, a session longer than six minutes, the meaning of any other packet, a connection to any program other than that of the seventh, eighth and ninth experiments, a run of the leaf that listens with that program, the handshake of a hub, compression on TCP, a request to a GWebCache in use, searches, transfers and tests on a public network. Each needs a plan of its own.
