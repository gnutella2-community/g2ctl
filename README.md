# g2ctl

> [!WARNING]
> **ALPHA · EXPERIMENTAL RESEARCH SOFTWARE**
>
> g2ctl is an early prototype for studying Gnutella2 and evaluating the Blood toolchain. It is not a reference implementation or a conformance authority. Commands, output formats and build requirements may change without notice. Use isolated environments and synthetic data only. Do not use this software in production or connect it to public peers.

g2ctl is a command-line experiment with two aims:

- **Study Gnutella2 (G2).** Look at how G2 packets are encoded and what that means for interoperability, offline and with synthetic bytes.
- **Evaluate Blood.** Find out how [Blood](https://github.com/anomalyco/blood), a young programming language, holds up on a small protocol tool that people and coding agents both change.

[Research](docs/research.md) has the two questions, and the first experiment with its results.

## What works today

| State | Functions |
|---|---|
| Available | `packet decode`, which reads one empty ping or pong and rebuilds its bytes; `--help` and `--version` |
| Planned | Nothing beyond the [first experiment](docs/research.md#first-experiment) has a plan yet |
| Out of scope for now | Handshakes, GWebCache, UDP, searches, transfers and any test on a public network |

The command takes the bytes as one argument, in hexadecimal pairs with one space between them:

```console
$ ./g2ctl packet decode "08 50 49"
name=/PI length_octets=0 payload_length=0 reencoded=08 50 49
$ ./g2ctl packet decode "48 00 50 49"
name=/PI length_octets=1 payload_length=0 reencoded=48 00 50 49
```

Both lines are the same ping, `/PI`. The first form leaves out the length field, and the second has a length field of one zero byte. The same two forms of the pong, `/PO`, are the only other input that the command reads. For anything else it writes an error to stderr and exits with code 2. The error names the first problem met: text that is not hexadecimal pairs, bytes that are not a valid packet, or something outside this experiment.

g2ctl reads no other packet, and it cannot send or receive one. The experiment uses synthetic bytes, so no interoperability result follows from it. Nothing has been released, and there are no binaries to download.

## Build and run it

You need Linux on x86-64, or Ubuntu under WSL2 on Windows, with:

- [mise](https://mise.jdx.dev/getting-started.html), which installs the pinned Blood compiler. Tested with mise 2026.12.15.
- Clang 16 or later on `PATH`. On Ubuntu 24.04: `sudo apt-get install --no-install-recommends clang`.
- An Intel Haswell or AMD Zen processor, or a newer one, and glibc 2.27 or later. These are [Blood's requirements](https://github.com/anomalyco/blood/tree/v0.0.26#get-started).

```sh
git clone https://github.com/gnutella2-community/g2ctl.git
cd g2ctl
mise install --locked github:anomalyco/blood
mise exec -- blood build
./g2ctl --help
```

The installation downloads the compiler from its GitHub release and checks it against `mise.lock`. g2ctl itself uses no network: `package.blood` allows it only its arguments, the environment and the standard streams, and `blood check` refuses a `main` that needs another service.

Only Linux x86-64 is tested. The lockfile also lists Blood's compilers for Linux arm64, macOS arm64 and Windows x64, which nobody has tried here.

## Test it

```sh
scripts/verify.sh
```

The script runs these steps with the pinned compiler and stops at the first failure. CI runs the same script.

| Step | What it checks |
|---|---|
| `blood check` | Types, ownership and the permitted services |
| `blood lint` | Blood's own lint rules |
| `blood test` | The packet codec, in [`packet_tests.blood`](packet_tests.blood), and the command line, in [`main_tests.blood`](main_tests.blood) |
| `blood build` | The program compiles to a native executable |
| [`scripts/smoke.sh`](scripts/smoke.sh) | The executable's text, stream and exit code for each kind of invocation |

To run a step alone, put `mise exec --` before the `blood` command.

## The maturity of Blood

The alpha status above is that of g2ctl. The compiler has its own: Blood 0.0.26, the pinned version, calls itself early pre-alpha, with no backward compatibility before 1.0. Its [security policy](https://github.com/anomalyco/blood/blob/v0.0.26/.github/SECURITY.md) says that the ownership checker still accepts some unsafe programs and that its cryptography and TLS are unaudited. g2ctl uses neither, and makes no promise of memory safety, interoperability or stability.

## Next milestone

Choose and plan the second experiment. The [deferred work](docs/research.md#deferred) lists the candidates.

## Related work

- [Gnutella2 Protocol Reference](https://github.com/gnutella2-community/gnutella2-spec): the community's working draft on G2, and the source of the first test vectors.
- [Contributing](CONTRIBUTING.md) and [security policy](SECURITY.md).

g2ctl is an independent experiment of [Gnutella2 Community](https://github.com/gnutella2-community). The authors of Blood have not reviewed or endorsed it.

## Licence

[MIT](LICENSE).
