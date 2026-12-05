# Security Policy

`kpin` handles secret material locally; this document states what is supported,
how to report a vulnerability privately, and what is in and out of scope.

## Supported Versions

| Version | Supported |
| --- | --- |
| Latest `0.x` (`main`) | Yes (best-effort) |
| Older `0.x` | No |

`kpin` is pre-1.0, maintained by a single maintainer on a best-effort basis,
with no formal SLA and no bug bounty program.

## Reporting a Vulnerability

Please report security vulnerabilities privately using **GitHub Private
Vulnerability Reporting** on this repository:

**https://github.com/nairraf/kpin/security/advisories/new**

(Or open the repository's **Security** tab → **Advisories** → **Report a
vulnerability**.)

**Do not open a public GitHub issue** for a security vulnerability.

Please include:

- `kpin --version`, your Python version, and your operating system.
- Minimal reproduction steps using **mock/dummy data only** — never send real
  secrets, `.kdbx` vaults, or `.key` files.
- The observed versus expected security impact, and any suggested fix.

This is a single-maintainer project: triage and remediation are best-effort,
and disclosure is coordinated once a fix is available. There is no bug bounty.

## Scope

### In Scope

- **Secrets reaching stdout, stderr, logs, or agent context** from non-reveal
  commands (`run`, `add`, `rm`, `mv`, `list`, `validate`, `status`, `init`,
  `config`, `scan`, `link`, `export`, `import`, `restore`, `prune`), error or
  usage messages, and redacted outputs.
- **Keyfile and vault path handling:** keyfile permissions (must be created
  `0600` on POSIX), attachment filename traversal, `--output` directory
  escapes, `--attach NAME:@DEST` destination escapes or existing-file/symlink
  overwrite bugs, and symlink or config-resolution bugs (`--config`,
  `$KPIN_CONFIG`, `--project`, `.kpin` walk-up, portable-path fallback).
- **Injection into the child environment:** unintended exposure of the entry
  password without `--password`, `--clean-env` allowlist bypasses leaking
  parent environment variables, and `--attach NAME:VAR|@DEST` env-var/target
  validation or overwrite bugs.
- **Materialized-file lifetime and permissions for attachments:** materialized
  attachments (`run --attach NAME:VAR|@DEST`) written with loose permissions,
  predictable temp paths, silent overwrites of existing paths/symlinks, or
  left on disk after exit (including `SIGTERM`/`SIGHUP`) when `--keep` is not
  set.
- **Unsafe defaults:** destructive commands targeting the wrong vault, silent
  vault or entry overwrites, flag-abbreviation ambiguity, or fabricated default
  secrets.
- **Audit and history-scanner blind spots (`kpin scan`):** `kpin scan audit`
  missing tracked vault, keyfile, or `.env` leaks or bad keyfile permissions, or
  `kpin scan history` emitting unredacted values or missing `kpin add|set`
  inline secret leaks.
- **Bundles (`kpin export` / `kpin import`):** an exported bundle is a
  passphrase-encrypted copy of the selected entries — password, attributes
  (including protected flags), and attachments — so in scope is: a bundle
  written with loose permissions or through a symlink, an existing file
  overwritten without `--force`, a partial bundle left behind when the write
  fails, the passphrase accepted from argv, an environment variable or a file
  instead of the interactive prompt, an empty passphrase accepted, a bundle
  attachment name escaping its basename on import, an import that writes
  outside the target vault, and an import that replaces a same-titled entry's
  password, attributes, or attachments without reporting it (the per-entry
  `Added`/`Replaced`/`Unchanged` lines and `--dry-run` exist to make that
  visible).

### Out of Scope

- **An already-compromised machine or user account:** `kpin` runs as the local
  user with access to local vault and keyfile files; defending against malware
  or an attacker already executing as the user is outside `kpin`'s threat model.
- **Memory scraping and process inspection:** reading secrets from process
  memory, `/proc/<pid>/environ`, `ps e`, or swap/core dumps by a privileged or
  same-UID process.
- **KDBX cryptography and the file format itself:** KDBX 4 encryption, the
  Argon2 KDF, and container parsing are provided by upstream `pykeepass` and the
  KeePass specification; report KDBX crypto or parser issues upstream.
- **Physical access** to an unlocked device or backup media containing both a
  `.kdbx` vault and its `.key` file.
- **Intentional reveal commands and CLI flags:** `kpin get` and `kpin env` exist
  to print values for a human operator; passing secrets via `--value` exposes
  them in process arguments and shell history by design (use `--stdin` or
  interactive prompting instead).
- **Keyfile loss or user-initiated syncing:** vaults are keyfile-only; syncing
  `~/.keys/*.key` to cloud storage or git is a deployment error, not a
  vulnerability in `kpin`.
- **Bundle passphrase strength and the bundle's life after export:** `kpin
  export` encrypts with the passphrase typed at the interactive prompt (the
  KDBX crypto itself is upstream, above), but `kpin` cannot judge how strong
  that passphrase is, cannot control how the file is transported, and cannot
  delete a bundle the operator leaves on disk. A weak passphrase, a bundle sent
  over chat or committed to git, or one left in a shared directory is an
  operational decision — and a leaked bundle is a leaked copy of those entries.

## Security Model Summary

- One `.kdbx` vault plus a machine-local `0600` `.key` file per project.
- No network calls and no telemetry.
- Secrets are injected into one child process only.
- Bundles (`kpin export`) are the one place `kpin` writes secret material
  outside a vault: encrypted with a passphrase prompted on the terminal, `0600`,
  never through a symlink, never overwritten without `--force`. Treat an
  exported bundle as the entries themselves, not as a redacted artefact.
