# kpin

[![CI status](https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nairraf/kpin/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/nairraf/kpin)](LICENSE)

Inject secrets from a KeePass (KDBX) vault into dev commands — without printing them to stdout.

`kpin` gives each project its own KeePass vault — a standard `.kdbx` file — and keyfile, then injects secrets into one child process. Values never land in shell history, logs, or an agent's context.

- Secrets **and** binary files (keystores, certificates, Firebase configs)
- Injected into a single child process, never printed
- Per-project isolation that is structural: separate vault, separate keyfile

![kpin terminal demo: init vault, add secret via stdin, inject into a child command without printing it](docs/demo.gif)

## Install

```bash
uv tool install git+https://github.com/nairraf/kpin.git
kpin --version
```

```text
kpin 0.3.0
```

Requires Python 3.9+ and `uv` (pykeepass is installed automatically; Linux and macOS tested in CI, Windows untested). No GUI is needed: the vault is a standard KDBX 4 file, so any KeePass-compatible client opens it (KeePassXC, KeePass 2.x, MacPass, KeePassDX, Strongbox).

Upgrade or remove the CLI:

```bash
uv tool upgrade kpin
uv tool uninstall kpin
```

`uv tool uninstall kpin` removes only the CLI; your vaults (`~/.kpin/`), keyfiles (`~/.keys/`), global config (`~/.config/kpin/`), and project `.kpin` files remain intact unless you delete them manually.

`pipx install git+https://github.com/nairraf/kpin.git` is an untested alternative. PyPI publishing is planned; install from GitHub until then.

## Quick start

Run this inside a project directory. Attributes are stored on the vault's **default** entry, so you rarely need to name an entry. An attribute's name becomes its environment variable name.

```bash
kpin init
printf '.kpin\n' >> .gitignore
printf %s "my-secret" | kpin add attribute API_KEY --stdin
kpin run -- sh -c 'test -n "$API_KEY" && echo OK'
kpin list attributes
kpin validate API_KEY
```

`kpin init` creates `~/.kpin/<project>.kdbx`, a `0600` keyfile in `~/.keys/`, a registry entry, and a machine-local `./.kpin` pointer. Add `.kpin` to `.gitignore`; it holds paths, not secrets.

Without `--stdin`, `kpin add attribute API_KEY` prompts twice with no echo, so the value stays out of shell history. `--stdin` reads to EOF: from a terminal, paste then press **Ctrl-D** (Ctrl-Z, Enter on Windows) rather than Enter.

`kpin run` prints nothing about secrets; the child sees `API_KEY` in its environment. (`sh -c` assumes a POSIX shell.) `kpin list` and `kpin validate` report names and presence only.

## Environments (named entries)

Create one entry per environment and select it with `--entry`; omit `--entry` to use the default entry.

```bash
kpin add entry prod
kpin add entry qa
printf %s "prod-secret" | \
  kpin add attribute API_KEY --entry prod --stdin
printf %s "qa-secret" | \
  kpin add attribute API_KEY --entry qa --stdin
```

Pick one at run time, for example `kpin run --entry prod -- ./deploy.sh` (your command). Passwords are opt-in: `kpin add password --entry prod` writes the entry's password field, and `kpin run --password --entry prod -- ./deploy.sh` exposes it to the child as `$KPIN_PASSWORD`.

## Files & attachments

Attachments hold binary secrets. Reference them by stored filename; `--as` sets that name. Use your own file paths.

```bash
kpin add attachment server.pem
kpin add attachment keystore.jks
kpin add attachment google-services.json
```

`kpin run --name server.pem -- ./start.sh` (your command) writes the attachment to a `0600` temp file, sets `$KPIN_FILE`, and deletes it when the child exits unless you pass `--keep`. `--name server.pem --output DIR` writes to your own path instead and leaves it there.

For several files, use repeatable `--attach NAME:VAR`:

```bash
kpin run \
  --attach keystore.jks:KPIN_KEYSTORE \
  --attach google-services.json:KPIN_GS \
  -- ./gradlew assembleDebug
```

`./gradlew assembleDebug` is your build command.

Each attachment gets its own `0600` temp file and variable; all are removed on exit unless `--keep`. `--output` is not compatible with `--attach`. `kpin get attachment NAME --output DIR|PATH` extracts a copy and refuses to write raw bytes to an interactive terminal without `--output`.

## Everyday commands & agent safety

**Agent safety:** agents may run `kpin run`, `kpin list`, `kpin validate`, `kpin status`, and `kpin scan audit`; never `kpin get` or `kpin env` — both print secrets.

| Command | Purpose | Agent-safe? |
|---|---|---|
| `kpin init` | Create vault and `.kpin` | Human |
| `kpin add attribute KEY` | Add or rotate | Human / pipe |
| `kpin add attachment PATH` | Attach a file | Human |
| `kpin add entry TITLE` | Create a named entry | Human |
| `kpin run -- CMD` | Inject secrets and files | **Yes** |
| `kpin list [NOUN]` | List names only | **Yes** |
| `kpin validate [KEY...]` | Check secrets | **Yes** |
| `kpin get` / `kpin env` | Print values | **Never** |

Use `kpin help` for tasks, `kpin --help` for commands, and `kpin <command> --help` or `kpin <verb> <noun> --help` for flags.

Operations are `<verb> <noun>` over `entry`, `attribute`, `attachment` and `password`. Positionals precede flags. `add attribute` upserts and prints `Added`, `Replaced`, or `Unchanged`; `add entry` is create-only. Values are never positional. `rm entry` uses the Recycle Bin (`--purge` deletes permanently). Aliases: `ls`, `remove`/`del`, `rename` (for `mv`), `attr`, `attach`, `pw`.

Exit codes: `0` success, `1` error or missing secret, `2` usage error; `kpin run` returns the child's code. In scripts, put `--` before a child command with its own flags (`kpin run -- pytest -q`), and run `kpin validate` first to catch a missing secret. Outside a `.kpin` tree, use `--config`, `$KPIN_CONFIG`, or `--project`.

## Clean environments & auditing

`kpin run --clean-env` starts the child from a minimal environment: `PATH`, `HOME`, `LANG`, `LC_ALL`, `LC_CTYPE`, `TMPDIR`, `TERM`, plus these toolchain variables when set: `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `ANDROID_USER_HOME`, `ANDROID_NDK_HOME`, `NDK_HOME`, `JAVA_HOME`, `JAVA_TOOL_OPTIONS`, `GRADLE_HOME`, `GRADLE_USER_HOME`, `PUB_CACHE`, `CHROME_EXECUTABLE`. Vault secrets are always injected; everything else is dropped.

Extend the allowlist globally, per project, or once:

```bash
kpin config clean_env_extra "MY_TOOL_VAR"
kpin config --local clean_env_extra "MY_TOOL_VAR"
```

The list is the union of built-ins, the global setting, the project's `.kpin`, and `KPIN_CLEAN_ENV_EXTRA` (`MY_TOOL_VAR=ok KPIN_CLEAN_ENV_EXTRA=MY_TOOL_VAR kpin run --clean-env -- ./build.sh`, your command).

`kpin scan audit [--silent]` checks the vault and keyfile exist, the keyfile is `0600`, `.kpin` is gitignored, and no `.kdbx`, `.key`, `.keyx`, or `.env` files are tracked. `kpin scan history [--shell bash|zsh|fish]` reports leaked values **redacted** as `***`. Audit exits `1` on a `FAIL`; history exits `1` on a leak.

## Vault layout, config & security

`kpin` resolves the vault: `--config PATH`, then `$KPIN_CONFIG`, then `--project NAME` (registry at `~/.config/kpin/projects.json`), then `.kpin` walked up from the current directory. `--project` beats a `.kpin` in the tree.

`.kpin` is machine-local JSON with portable `~` paths and no secrets:

```json
{
  "name": "my-project",
  "db": "~/.kpin/my-project.kdbx",
  "keyfile": "~/.keys/my-project.key",
  "entry": "default"
}
```

`kpin config` manages global settings in `~/.config/kpin/config.json` (all platforms today):

```bash
kpin config vault_dir "~/.kpin"
kpin config key_dir "~/.keys"
kpin config --unset key_dir
```

Vaults are keyfile-only: the keyfile **is** the key. Losing `~/.keys/<project>.key` permanently locks the `.kdbx`, and `kpin init` will not overwrite an existing vault. Back keyfiles up offline; never sync them to cloud or git. A teammate or second machine runs `kpin init`, or receives the `.kdbx` and `.key` out-of-band and creates a local `.kpin`.

To report a security vulnerability, see [SECURITY.md](SECURITY.md).

## Development & license

```bash
git clone https://github.com/nairraf/kpin.git
cd kpin
uv tool install --editable .
uv run pytest -q
```

From a checkout, `python -m kpin` also works. MIT licensed.

Release history lives in [CHANGELOG.md](CHANGELOG.md).
