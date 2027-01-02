# g2ctl

Guidance for people and coding agents who change this repository. This file is the only source: a file for one tool, such as `CLAUDE.md`, only points here.

g2ctl is an alpha research CLI for Gnutella2, written in Blood. [README.md](README.md) says what works today, and [docs/research.md](docs/research.md) says what comes next.

## Toolchain

- Blood is pinned to an exact version in three places that change together: `mise.toml`, `toolchain:` in `package.blood`, and `mise.lock`. Never use `latest` or a range, here or in CI.
- Run Blood through `mise exec --`, never a compiler from elsewhere on `PATH`. Do not run `blood update`.
- `mise exec -- blood guide` prints the language guide of the pinned version. Read it instead of relying on memory: Blood changes with every release.
- Update the compiler in a commit of its own, with the lockfile and only the source changes that the update needs. The comment in `mise.toml` has the lockfile command.

## Verify a change

```sh
mise install --locked github:anomalyco/blood
scripts/verify.sh
```

Run it before every commit. After a change to `session.blood`, `handshake.blood`, `node_information.blood`, `gnd.blood`, `gnd_out.blood`, `frame.blood`, `tree.blood`, `packet.blood` or `loopback/`, run `scripts/loopback.sh`, `scripts/bind-first.sh`, `scripts/udp-gnd.sh`, `scripts/udp-send.sh` and `scripts/udp-zlib.sh` too. After a change to `gwc.blood`, `gwc_http.blood`, `main.blood`, `gwc-http/` or `loopback/wire_tests.blood`, run `scripts/gwc-http.sh`. After a change to any of these files but `main.blood`, to `discovery.blood`, `discovery/` or `bind-first/`, run `scripts/gwc-discovery.sh`, and after a change to any of those but `discovery.blood`, to `hub_plan.blood` or `second-hub/`, run `scripts/gwc-second-hub.sh` and `scripts/second-hub-stop.sh`. After a change to `gwc.blood`, `gwc_http.blood`, `main.blood`, `gwc-https/`, `gwc-http/cache.py`, `discovery/network.py` or `loopback/wire_tests.blood`, run `scripts/gwc-https.sh`. After a change to `bind-first/`, also run the last four of the first five, and after a change to `interop/`, `scripts/build-leaf.sh interop OUT` and `python3 -I interop/observe.py --self-test`. Neither CI nor `scripts/verify-gwc.sh` runs `scripts/second-hub-stop.sh`. CI runs none of the others, apart from what `scripts/verify-gwc.sh offline` has of the four `gwc` scripts: the builds and the tests without a connection. `scripts/verify-gwc.sh` runs those four completely: run it after a change to it, `scripts/alone.sh` or `scripts/all-tests.sh`. `blood test` alone is not enough: with Blood 0.0.26 it passes while `main` does not compile. When you add an option or change an exit code, change `main_tests.blood` and `scripts/smoke.sh` too.

Changes reach `main` through a pull request, never a direct push. `.repository-policy.yaml` declares this.

## Limits

- **Offline.** No code, test or script here contacts a G2 peer, hub or web cache. `caps` in `package.blood` enforces this for what `main` can reach: do not widen it, and do not add `ffi`, without the maintainer's agreement.
- **Ten exceptions, on this computer only.** `scripts/loopback.sh` opens TCP connections on `127.0.0.1` between two processes that it starts itself. `scripts/bind-first.sh` does too, and its leaf also opens a TCP listener and a UDP socket there, for one connection and one datagram of its test hub. `scripts/udp-gnd.sh` starts that same leaf with the port of one sender, and the two exchange Gnutella2 datagrams and acknowledgements while their TCP session runs. `scripts/udp-send.sh` also gives that leaf one packet, which it sends in parts to that one port. `scripts/udp-zlib.sh` lets the same leaf and its test hub exchange compressed packets. `scripts/gwc-http.sh` starts a client that sends one HTTP request to a test server, both on `127.0.0.1` in a network namespace without any other interface, which `scripts/alone.sh` makes and checks. `scripts/gwc-discovery.sh` starts a client that does the same and then runs one session with a test hub that the answer names. `scripts/gwc-second-hub.sh` starts a client that tries up to three such hubs, one after another, and goes on only when a connection is refused or does not open in time, or after a whole answer of the hub that has the code 503, does not agree on Gnutella2, or does not say that it is a hub. A hub that says it is none gets a refusal first. It never takes a hub from such an answer. `scripts/second-hub-stop.sh` starts that client too, holds it between two hubs and gives it a stop there. `second-hub/trace.py` follows the system calls of that client, and first those of a small process that tries it. `scripts/gwc-https.sh` starts a client in such a namespace that sends one request over TLS to a test server on `127.0.0.1`. Its name for the server is invented, and a list in the test stands for the resolver. `gwc-https/channel.py` can ask the real resolver and connect to a public address, so nothing here may call it with them. These programs have their own manifests, `loopback/package.blood`, `bind-first/package.blood`, `gwc-http/package.blood`, `discovery/package.blood`, `second-hub/package.blood` and `gwc-https/package.blood`. Do not give them another address, a host name or another protocol, do not point them at another program, and do not call them from `scripts/verify.sh` or CI, without the maintainer's agreement. CI has it for `scripts/verify-gwc.sh offline`, which opens no connection.
- **Only the code in `bind-first/` listens.** The builds of `bind-first/`, `discovery/` and `second-hub/` have it. Keep it out of the others. Never tell a process in another network namespace or on another machine that the leaf is at `127.0.0.1`.
- **Another program only by hand, and only when the maintainer says so.** `scripts/build-leaf.sh interop` builds the same leaf with its true name, an invented GUID and one `/LNI`, for the [ninth experiment](docs/research.md#ninth-experiment). It builds and does not connect. Each run with a program that this project did not write needs the maintainer's agreement for that run and the isolation that the experiment describes. No script here starts one.
- **Synthetic data only.** No real captures, addresses or identifiers of peers, and no secrets. From a run with another program, publish the names, sizes and relative times of packets and the forms of empty pings and pongs, and no record of the connection.
- **No placeholders.** Do not add a command, module or dependency before it does something.
- **Alpha status.** Keep it in the README, `--help`, `--version` and `SECURITY.md`.

## Evidence

- Keep synthetic expectations, observations of independent clients and statements of a specification apart, as [docs/research.md](docs/research.md#three-kinds-of-evidence) describes.
- Cite a source with its path and revision.
- Do not claim conformance, interoperability, memory safety or a passing test without evidence that a reader can check.
- Report a weakness in another program as [SECURITY.md](SECURITY.md) says, never in this repository.

## Writing

Use English for code, comments, messages, documentation and commits. Commits follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) and hold one change each.
