# Security policy

**ALPHA · EXPERIMENTAL RESEARCH SOFTWARE.** Do not use g2ctl in production, and do not connect it to public peers. Use it in an isolated environment, with synthetic data only.

## What to expect

- There are no releases and no supported versions. A fix goes into `main`.
- g2ctl makes no promise of memory safety. Its compiler, Blood, is early pre-alpha, and [Blood's security policy](https://github.com/anomalyco/blood/blob/v0.0.26/.github/SECURITY.md) lists known gaps in its ownership checker.
- The limits on what the program can use, in `package.blood`, are checked by the compiler. They are not a sandbox.

## Report a weakness in g2ctl

Do not open an issue for it. Use the [private report form](https://github.com/gnutella2-community/g2ctl/security/advisories/new) on GitHub, which needs a GitHub account. Say what you found and how to reproduce it, with synthetic data. The report stays private until an advisory is published: you, the maintainers and anyone they add to it can read it.

## Report a weakness elsewhere

- **In Blood:** follow [Blood's security policy](https://github.com/anomalyco/blood/blob/v0.0.26/.github/SECURITY.md).
- **In a Gnutella2 client or in the protocol:** follow the [security policy of the Gnutella2 Protocol Reference](https://github.com/gnutella2-community/gnutella2-spec/blob/main/SECURITY.md).

Do not describe either in this repository.
