# Contributing

g2ctl is an alpha research project, so its scope is small on purpose. Open an [issue](https://github.com/gnutella2-community/g2ctl/issues) before you write code for a new function. A weakness goes through the [security policy](SECURITY.md), not an issue.

The project has [no licence yet](README.md#licence). Until it has one, the maintainer may hold a code contribution back.

## Make a change

1. Follow [Build and run it](README.md#build-and-run-it).
2. Read [AGENTS.md](AGENTS.md). Its rules are for people too.
3. Make one change, with a test that fails without it.
4. Run `scripts/verify.sh`.
5. Open a pull request that says what you changed and how you checked it.

## Report a result that others can reproduce

Give all of these:

- the commit of g2ctl, and the output of `mise exec -- blood --version`;
- the operating system and the output of `clang --version`;
- the exact command;
- the input as synthetic bytes in hexadecimal, such as `08 50 49`;
- the output, the stream it came from and the exit code.

Build the input by hand from a specification. Do not cut it from a capture. Never post real network traffic, addresses or identifiers of peers, or secrets.
