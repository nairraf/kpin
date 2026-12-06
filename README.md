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
kpin 0.4.3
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

Use repeatable `--attach` to materialize attachments for the child process. Two target forms are supported:

- `--attach NAME:VAR` writes attachment `NAME` to a `0600` temp file and sets `$VAR` to its path.
- `--attach NAME:@DEST` writes attachment `NAME` directly as a `0600` regular file at `DEST` (`@DIR/`, an existing directory, or an extensionless non-existing path uses `DIR/<NAME>`, matching `get attachment --output`; otherwise `DEST` is the exact file path, creating parent directories as needed). If `DEST` already exists or is a symlink, `kpin` refuses to overwrite it.

```bash
kpin run \
  --attach keystore.jks:KPIN_KEYSTORE \
  --attach google-services.json:@android/app/ \
  -- ./gradlew assembleDebug
```

`./gradlew assembleDebug` is your build command.

All materialized files (both `$VAR` temp files and `@DEST` files) are deleted when the child exits — including on `SIGTERM` or `SIGHUP` — unless you pass `--keep`. For persistent extraction outside `kpin run`, use `kpin get attachment NAME --output DIR|PATH` (refuses to write raw bytes to an interactive terminal without `--output`).

## Everyday commands & agent safety

**Agent safety:** agents may run `kpin run`, `kpin list`, `kpin validate`, `kpin status`, and `kpin scan audit`; never `kpin get` or `kpin env` — both print secrets.

| Command | Purpose | Agent-safe? |
|---|---|---|
| `kpin init` | Create vault and `.kpin` | Human |
| `kpin link` | Register `.kpin` or connect existing vault | Human |
| `kpin add attribute KEY` | Add or rotate | Human / pipe |
| `kpin add attachment PATH` | Attach a file | Human |
| `kpin add entry TITLE` | Create a named entry | Human |
| `kpin run -- CMD` | Inject secrets and files | **Yes** |
| `kpin list [<noun>]` | List names (`entries`, `attributes`, `attachments`, `projects`, `trash`, `all`; or `--bundle BUNDLE`) | **Yes** |
| `kpin validate [KEY...]` | Check secrets | **Yes** |
| `kpin export` / `kpin import` | Copy entries via encrypted `.kdbx` bundle | Human |
| `kpin get` / `kpin env` | Print values | **Never** |

Use `kpin help` for tasks, `kpin --help` for commands, and `kpin <command> --help` or `kpin <verb> <noun> --help` for flags.

Operations are `<verb> <noun>` over `entry`, `attribute`, `attachment` and `password`. Positionals precede flags (shared flags `--project`, `--config`, and `--entry` also work before `<noun>`). `add attribute` upserts and prints `Added`, `Replaced`, or `Unchanged`; `add entry` is create-only. Values are never positional. `rm entry` uses the Recycle Bin (`--purge` deletes permanently; inspect/recover/empty the bin with `kpin list trash`, `kpin restore TITLE`, and `kpin prune [--force]`). Aliases: `ls`, `remove`/`del`, `rename` (for `mv`), `attr`, `attach`, `pw`, `bin` (for `trash`).

Exit codes: `0` success, `1` error or missing secret, `2` usage error; `kpin run` returns the child's code (or `128 + signum` on `SIGTERM`/`SIGHUP`). In scripts, put `--` before a child command with its own flags (`kpin run -- pytest -q`), and run `kpin validate` first to catch a missing secret. Outside a `.kpin` tree, use `--config`, `$KPIN_CONFIG`, or `--project`.

## Clean environments & auditing

`kpin run --clean-env` starts the child from a minimal environment: `PATH`, `HOME`, `LANG`, `LC_ALL`, `LC_CTYPE`, `TMPDIR`, `TERM`, plus these toolchain variables when set: `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `ANDROID_USER_HOME`, `ANDROID_NDK_HOME`, `NDK_HOME`, `JAVA_HOME`, `JAVA_TOOL_OPTIONS`, `GRADLE_HOME`, `GRADLE_USER_HOME`, `PUB_CACHE`, `CHROME_EXECUTABLE`. Vault secrets are always injected; everything else is dropped.

Extend the allowlist globally, per project, or once:

```bash
kpin config clean_env_extra "MY_TOOL_VAR"
kpin config --local clean_env_extra "MY_TOOL_VAR"
```

The list is the union of built-ins, the global setting, the project's `.kpin`, and `KPIN_CLEAN_ENV_EXTRA` (`MY_TOOL_VAR=ok KPIN_CLEAN_ENV_EXTRA=MY_TOOL_VAR kpin run --clean-env -- ./build.sh`, your command).

`kpin scan audit [--silent]` checks the vault and keyfile exist, the keyfile is `0600` and unlocks the vault, the configured entry exists, the project is registered in `projects.json`, `.kpin` is gitignored, and no `.kdbx`, `.key`, `.keyx`, or `.env` files are tracked. `kpin scan history [--shell bash|zsh|fish]` reports leaked values **redacted** as `***`. Audit exits `1` on a `FAIL`; history exits `1` on a leak.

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

Vaults are keyfile-only: the keyfile **is** the key. Losing `~/.keys/<project>.key` permanently locks the `.kdbx`, and `kpin init` will not overwrite an existing vault. Back keyfiles up offline; never sync them to cloud or git. On a second machine or in a new directory, run `kpin link` inside a repo with `.kpin` to register it for `--project`, or `kpin link --project NAME` (or `--db PATH --keyfile PATH`) to connect an existing vault and write a local `.kpin`.

To move specific entries between separate vaults (or onto a server without syncing keyfiles or cloud folders), use passphrase-encrypted transfer bundles:

```bash
kpin export /tmp/prod.kdbx --entry prod
kpin export /tmp/dev-backend.kdbx --entry dev --attr DB_URL --attach service-account.json
kpin list all --bundle /tmp/dev-backend.kdbx
scp /tmp/prod.kdbx server:/tmp/prod.kdbx
ssh server 'kpin import /tmp/prod.kdbx --project myapp && rm /tmp/prod.kdbx'
```

`kpin import` creates missing entries and upserts password, attributes (including protected flags), and attachments non-destructively (preserving extra target items; use `--dry-run` to preview or `--as TITLE` to rename a single imported entry). Use `kpin list [<noun>] --bundle BUNDLE` (for example `kpin ls all --bundle /tmp/dev-backend.kdbx`) to inspect a bundle's entries, password status (`set`, `unset`, or `omitted`), attribute keys, and attachment names before importing. Within a vault, `kpin mv attribute|attachment OLD [NEW] [--entry SRC] --to DST` moves items between existing entries while preserving `Protected` flags. On either `export` or `import`, pass repeatable `--attr KEY`, `--attach NAME`, and/or `--password` to transfer only specific items from a single entry — omitting `--password` with `--attr`/`--attach` keeps the target entry's existing password untouched. Entry metadata outside `kpin`'s model (`username`, `URL`, `notes`, `tags`, and history) is not transferred.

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
