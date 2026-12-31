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

Run it before every commit. After a change to `session.blood`, `handshake.blood`, `frame.blood`, `packet.blood` or `loopback/`, run `scripts/loopback.sh` too: CI does not. `blood test` alone is not enough: with Blood 0.0.26 it passes while `main` does not compile. When you add an option or change an exit code, change `main_tests.blood` and `scripts/smoke.sh` too.

Changes reach `main` through a pull request, never a direct push. `.repository-policy.yaml` declares this.

## Limits

- **Offline.** No code, test or script here contacts a G2 peer, hub or web cache. `caps` in `package.blood` enforces this for what `main` can reach: do not widen it, and do not add `ffi`, without the maintainer's agreement.
- **One exception, on this computer only.** `scripts/loopback.sh` opens TCP connections on `127.0.0.1` between two processes that it starts itself. Its leaf has its own manifest, `loopback/package.blood`. Do not give it another address, a host name or another protocol, do not point it at another program, and do not call it from `scripts/verify.sh` or CI, without the maintainer's agreement.
- **Synthetic data only.** No real captures, addresses or identifiers of peers, and no secrets.
- **No placeholders.** Do not add a command, module or dependency before it does something.
- **Alpha status.** Keep it in the README, `--help`, `--version` and `SECURITY.md`.

## Evidence

- Keep synthetic expectations, observations of independent clients and statements of a specification apart, as [docs/research.md](docs/research.md#three-kinds-of-evidence) describes.
- Cite a source with its path and revision.
- Do not claim conformance, interoperability, memory safety or a passing test without evidence that a reader can check.
- Report a weakness in another program as [SECURITY.md](SECURITY.md) says, never in this repository.

## Writing

Use English for code, comments, messages, documentation and commits. Commits follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) and hold one change each.
