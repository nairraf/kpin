#!/usr/bin/env python3
"""kpin - inject secrets from a KeePass (KDBX) vault into dev commands.

Resolves a per-project vault (via a local `.kpin` file or a global registry),
then reads/decrypts secrets and injects them into a child process without
printing values to stdout.

Requires: Python 3.9+, pykeepass. A KeePass-compatible client (e.g.
KeePassXC) is optional, for browsing or editing the vault.

Config resolution order:
  1. --config <path>
  2. $KPIN_CONFIG
  3. --project NAME (registry)
  4. `.kpin` file found by walking up from CWD
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
from argparse import Namespace
from dataclasses import dataclass
from pathlib import Path

from . import __version__

LOCAL_FILE = ".kpin"

DEFAULT_SETTINGS = {
    "vault_dir": "~/.kpin",
    "key_dir": "~/.keys",
    "clean_env_extra": "",
}

SETTING_KEYS = tuple(DEFAULT_SETTINGS) + ("clean_env_extra",)

# `run --clean-env` allowlist. Core vars every child needs; toolchain vars
# are kept if set so Android/Flutter/Java builds work out of the box.
CLEAN_ENV_CORE = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TERM")
CLEAN_ENV_TOOLCHAIN = (
    "ANDROID_HOME",
    "ANDROID_SDK_ROOT",
    "ANDROID_USER_HOME",
    "ANDROID_NDK_HOME",
    "NDK_HOME",
    "JAVA_HOME",
    "JAVA_TOOL_OPTIONS",
    "GRADLE_HOME",
    "GRADLE_USER_HOME",
    "PUB_CACHE",
    "CHROME_EXECUTABLE",
)


class KpinError(RuntimeError):
    pass


class _StrictParser(argparse.ArgumentParser):
    """ArgumentParser that refuses abbreviated long options.

    argparse abbreviates long options by default, so `--std` silently became
    `--stdin`. That flips a "missing value" error into "block on stdin until
    EOF", which reads as a hang. For a secrets tool, a flag must mean exactly
    what it says.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(**kwargs)

    def error(self, message):
        """Turn a rejected top-level verb into a redirect, never echoing args."""
        if self.prog == "kpin":
            match = re.search(r"invalid choice: '([^']+)'", message)
            if match:
                hint = _COMMAND_HINTS.get(match.group(1))
                if hint:
                    self.exit(2, f"{self.prog}: error: {hint}\n")
            if message.startswith("unrecognized arguments:"):
                # A stray non-flag token may be a secret the user meant as a
                # value: redact it before it reaches stderr or a log.
                extras = message.split(":", 1)[1].split()
                shown = " ".join(
                    token if token.startswith("-") else "***" for token in extras
                )
                # argparse cannot resume positionals after a flag, and values
                # are not positional at all. Teach the two rules.
                self.exit(
                    2,
                    f"{self.prog}: error: unrecognized arguments: {shown}\n"
                    "hint: put positional arguments before the flags "
                    "(kpin mv entry OLD NEW --force).\n"
                    "      Values are not positional: use --value, --stdin, or omit "
                    "it to be prompted.\n",
                )
        super().error(message)


@dataclass(frozen=True)
class ProjectConfig:
    name: str
    db: Path
    keyfile: Path
    entry: str
    clean_env_extra: tuple[str, ...] = ()


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "kpin"


def registry_file() -> Path:
    return config_dir() / "projects.json"


def config_file() -> Path:
    return config_dir() / "config.json"


def _registry() -> dict:
    path = registry_file()
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            raise KpinError(f"Invalid registry JSON: {path}")
    return {}


def _save_registry(data: dict) -> None:
    path = registry_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _settings() -> dict:
    path = config_file()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            raise KpinError(f"Invalid settings JSON: {path}")
        if not isinstance(data, dict):
            raise KpinError(f"Settings must be a JSON object: {path}")
        return data
    return {}


def _save_settings(data: dict) -> None:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _setting(key: str) -> str:
    return str(_settings().get(key, DEFAULT_SETTINGS.get(key, "")))


def _confirm(prompt: str) -> bool:
    try:
        answer = input(prompt)
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes")


def _find_local_file() -> Path | None:
    cur = Path.cwd()
    for parent in [cur, *cur.parents]:
        candidate = parent / LOCAL_FILE
        if candidate.is_file():
            return candidate
    return None


def _to_portable_path(raw_base: str, filename: str) -> str:
    """Format a base directory setting and filename preserving ~ when within user's home."""
    base = raw_base.strip()
    if base.startswith("~"):
        return f"{base.rstrip('/')}/{filename}"
    p = Path(base).expanduser()
    try:
        rel = p.resolve().relative_to(Path.home().resolve())
        return f"~/{rel}/{filename}"
    except (ValueError, RuntimeError):
        return str(p / filename)


def _exists(path: Path) -> bool:
    """Path.exists() that never raises.

    Python 3.9 propagates PermissionError when a parent directory is not
    traversable (newer versions return False), which is exactly the case a
    cross-platform fallback path hits.
    """
    try:
        return path.exists()
    except OSError:
        return False


def _resolve_portable_path(raw: str) -> Path:
    """Resolve a path with ~ expansion and cross-platform OS home fallback."""
    if not raw:
        return Path("")
    p = Path(raw).expanduser()
    if _exists(p):
        return p
    # Cross-platform fallback: e.g. /home/<user>/... on macOS or /Users/<user>/... on Linux
    m = re.match(r"^/(?:home|Users)/[^/]+/(.+)$", raw)
    if m:
        candidate = (Path.home() / m.group(1)).resolve()
        if _exists(candidate):
            return candidate
    return p


def resolve_config(project: str | None, config_path: str | None) -> ProjectConfig:
    if config_path:
        p = _resolve_portable_path(config_path)
        if not p.is_file():
            raise KpinError(f"Config file not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        name = data.get("name", "local")
        return _build(name, data)

    if os.environ.get("KPIN_CONFIG"):
        return resolve_config(None, os.environ["KPIN_CONFIG"])

    # Explicit flag before implicit discovery: a .kpin in the CWD must never
    # silently outrank --project, or `rm` could hit the wrong vault.
    if project:
        reg = _registry()
        if project in reg:
            return _build(project, reg[project])
        raise KpinError(f"Project '{project}' not in registry {registry_file()}")

    local = _find_local_file()
    if local:
        data = json.loads(local.read_text(encoding="utf-8"))
        return _build(data.get("name", local.parent.name), data)

    raise KpinError(
        "No vault configured. Run 'kpin init' in this directory or provide --project."
    )


def _build(name: str, data: dict) -> ProjectConfig:
    db = _resolve_portable_path(data.get("db", ""))
    keyfile = _resolve_portable_path(data.get("keyfile", ""))
    entry = data.get("entry", "default")
    extra = _parse_extra(data.get("clean_env_extra"))
    return ProjectConfig(
        name=name, db=db, keyfile=keyfile, entry=entry, clean_env_extra=extra
    )


def _parse_extra(value) -> tuple[str, ...]:
    """Normalize a clean_env_extra value (list or comma-separated string)."""
    if value is None:
        return ()
    if isinstance(value, str):
        return tuple(v.strip() for v in value.split(",") if v.strip())
    if isinstance(value, (list, tuple)):
        return tuple(str(v).strip() for v in value if str(v).strip())
    raise KpinError("clean_env_extra must be a list or comma-separated string")


def _require(config: ProjectConfig) -> None:
    if not config.db.is_file():
        raise KpinError(f"Database not found: {config.db}")
    if not config.keyfile.is_file():
        raise KpinError(f"Keyfile not found: {config.keyfile}")


def _import_pykeepass() -> "module":
    try:
        from pykeepass import PyKeePass
    except ImportError:
        raise KpinError(
            "pykeepass is required. Install: pip install pykeepass"
        ) from None
    return PyKeePass


def _open(config: ProjectConfig):
    PyKeePass = _import_pykeepass()
    return PyKeePass(str(config.db), keyfile=str(config.keyfile))


def _recycle_bin_uuid(kp):
    group = kp.recyclebin_group
    return group.uuid if group is not None else None


def _is_trashed(kp, entry) -> bool:
    """True when the entry sits inside the KDBX Recycle Bin subtree.

    pykeepass returns trashed entries from both `kp.entries` and
    `find_entries()`, so every kpin lookup has to filter them out or `rm`
    would be cosmetic.
    """
    bin_uuid = _recycle_bin_uuid(kp)
    if bin_uuid is None:
        return False
    group = entry.parentgroup
    while group is not None:
        if group.uuid == bin_uuid:
            return True
        group = group.parentgroup
    return False


def _titled(kp, title: str, *, live: bool) -> list:
    return [
        entry
        for entry in kp.find_entries(title=title, first=False)
        if _is_trashed(kp, entry) != live
    ]


def _one(likewise: list, title: str, state: str = "live"):
    if len(likewise) > 1:
        raise KpinError(
            f"{len(likewise)} {state} entries are titled '{title}'. kpin addresses "
            f"entries by title, so rename the duplicates in your KeePass client first."
        )
    return likewise[0]


def _entry(kp, config: ProjectConfig, entry_name: str | None = None):
    if entry_name is not None and not entry_name.strip():
        raise KpinError("Empty entry name: --entry needs a title")
    title = config.entry if entry_name is None else entry_name
    live = _titled(kp, title, live=True)
    if not live:
        if _titled(kp, title, live=False):
            raise KpinError(
                f"Entry '{title}' is in the KeePass Recycle Bin. Restore it in "
                f"your KeePass client, or create a new one: kpin add entry {title}"
            )
        raise KpinError(f"Entry '{title}' not found in {config.db}")
    return _one(live, title)


def _safe_attachment_name(name: str) -> str:
    """Stored names are joined to --output DIR or --attach NAME:@DIR, so they must be plain basenames."""
    bad = (
        not name
        or name in (".", "..")
        or name.startswith("~")
        or "/" in name
        or "\\" in name
        or any(ord(char) < 32 for char in name)
    )
    if bad:
        raise KpinError(
            f"Unsafe attachment name {name!r}: use a plain filename with no "
            f"path separators"
        )
    return name


def _attachment(entry, name: str):
    _safe_attachment_name(name)
    matches = [a for a in entry.attachments if a.filename == name]
    if not matches:
        have = ", ".join(a.filename for a in entry.attachments) or "none"
        raise KpinError(
            f"Attachment '{name}' not found on entry '{entry.title}' (have: {have})"
        )
    if len(matches) > 1:
        raise KpinError(
            f"{len(matches)} attachments on '{entry.title}' are named '{name}'. "
            f"Remove the duplicate in your KeePass client first."
        )
    return matches[0]


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_init(args) -> int:
    name = args.project or Path.cwd().name
    vault_dir_setting = _setting("vault_dir")
    key_dir_setting = _setting("key_dir")
    data = {
        "name": name,
        "db": _to_portable_path(vault_dir_setting, f"{name}.kdbx"),
        "keyfile": _to_portable_path(key_dir_setting, f"{name}.key"),
        "entry": "default",
    }
    db, keyfile = Path(data["db"]).expanduser(), Path(data["keyfile"]).expanduser()
    if _exists(db) or _exists(keyfile):
        print(f"Vault already exists for '{name}' at {db}", file=sys.stderr)
        return 1

    reg = _registry()
    if name in reg:
        existing = reg[name]
        print(
            f"Project '{name}' is already registered at {existing.get('db')}",
            file=sys.stderr,
        )
        if not _confirm(
            f"Reuse that vault for this directory instead of creating a new one? [y/N] "
        ):
            print(
                "Aborted. Use 'kpin init --project <unique-name>' to create a separate vault.",
                file=sys.stderr,
            )
            return 1
        local = Path.cwd() / LOCAL_FILE
        if not local.exists():
            local.write_text(json.dumps(existing, indent=2))
            print(f"Created {local}")
        print(f"Linked to existing vault: {existing.get('db')}")
        return 0

    db.parent.mkdir(parents=True, exist_ok=True)
    keyfile.parent.mkdir(parents=True, exist_ok=True)
    keyfile.write_bytes(os.urandom(64))
    keyfile.chmod(0o600)

    from pykeepass import create_database

    kp = create_database(str(db), keyfile=str(keyfile))
    kp.database_name = name
    kp.add_entry(kp.root_group, data["entry"], username="", password="")
    kp.save()

    reg[name] = data
    _save_registry(reg)

    local = Path.cwd() / LOCAL_FILE
    if not local.exists():
        local.write_text(json.dumps(data, indent=2))
        print(f"Created {local}")

    print(f"Created vault: {db}")
    print(f"Keyfile: {keyfile} (keep secret, never sync)")
    print(f"Entry: '{data['entry']}'")
    return 0


_EMPTY_VALUE = "Empty value; nothing saved"


def _stdin_is_tty() -> bool:
    try:
        return sys.stdin is not None and sys.stdin.isatty()
    except (ValueError, OSError):
        return False


def _encodable(text: str) -> str:
    """Reject text KDBX/lxml cannot store (lone surrogates from bad stdin)."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise KpinError("Value is not valid UTF-8; nothing saved") from None
    return text


def _strip_one_eol(text: str) -> str:
    """Drop one trailing line terminator (the shell's Enter); keep the rest.

    Multi-line secrets (PEM blocks) must survive intact, and a Windows CRLF
    must not leave a stray ``\\r`` in the stored value.
    """
    if text.endswith("\r\n"):
        return text[:-2]
    if text.endswith("\n"):
        return text[:-1]
    return text


def _prompt_secret(label: str) -> str:
    """Prompt twice with echo off, so a typo cannot silently set a bad secret."""
    try:
        first = getpass.getpass(f"{label}: ")
        second = getpass.getpass(f"Repeat {label}: ")
    except (EOFError, KeyboardInterrupt):
        raise KpinError("Aborted; nothing saved") from None
    if first != second:
        raise KpinError("Values did not match; nothing saved")
    if not first:
        raise KpinError(_EMPTY_VALUE)
    return first


def _resolve_value(args, label: str) -> str:
    """Return the secret to store, or raise.

    Order: --value, then --stdin, then an interactive prompt. `--stdin` reads until EOF, which is not obvious when stdin is a
    terminal, so say so instead of appearing to hang. Empty input is refused
    on the stdin and prompt paths: a stray Enter or Ctrl-D must not overwrite
    a working secret. An explicit empty argument still works.
    """
    value = getattr(args, "value", None)
    use_stdin = getattr(args, "stdin", False)
    if value is not None and use_stdin:
        raise KpinError("Give either --value or --stdin, not both")
    if value is not None:
        return _encodable(value)

    if use_stdin:
        if sys.stdin is None:
            raise KpinError("No stdin to read from; nothing saved")
        if _stdin_is_tty():
            print(
                "Reading value from stdin — paste it, then press Ctrl-D "
                "(Ctrl-Z, Enter on Windows).",
                file=sys.stderr,
            )
        try:
            data = sys.stdin.read()
        except UnicodeDecodeError:
            raise KpinError("stdin was not valid UTF-8; nothing saved") from None
        except (KeyboardInterrupt, ValueError, OSError):
            raise KpinError("Could not read stdin; nothing saved") from None
        text = _strip_one_eol(_encodable(data))
        if not text:
            raise KpinError(_EMPTY_VALUE)
        return text

    if _stdin_is_tty():
        return _encodable(_prompt_secret(label))

    raise KpinError(
        "Missing value (use --value, --stdin, or run interactively)"
    )


def _prompt_path() -> str:
    try:
        raw = input("Path to attach: ")
    except (EOFError, KeyboardInterrupt):
        raise KpinError("Aborted; nothing saved") from None
    raw = raw.strip()
    if not raw:
        raise KpinError("No path given; nothing saved")
    return raw


def cmd_add(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    if args.kind == "entry":
        title = args.title
        if _titled(kp, title, live=True):
            print(
                f"Entry '{title}' already exists. Add secrets with: "
                f"kpin add attribute KEY --entry {title}",
                file=sys.stderr,
            )
            return 1
        kp.add_entry(kp.root_group, title, username="", password="")
        kp.save()
        print(f"Created entry '{title}'")
        return 0

    entry = _entry(kp, config, args.entry)

    if args.kind == "password":
        value = _resolve_value(args, "New password")
        if (entry.password or "") == value:
            print(f"Password unchanged on '{entry.title}'")
            return 0
        entry.password = value
        kp.save()
        print(f"Set password on '{entry.title}'")
        return 0

    if args.kind == "attribute":
        value = _resolve_value(args, f"Value for {args.key}")
        existed = args.key in entry.custom_properties
        if existed and (entry.get_custom_property(args.key) or "") == value:
            print(f"Unchanged {args.key} on '{entry.title}'")
            return 0
        entry.set_custom_property(args.key, value)
        kp.save()
        print(f"{'Replaced' if existed else 'Added'} {args.key} on '{entry.title}'")
        return 0

    if args.kind == "attachment":
        path_str = args.path
        if path_str is not None and not path_str.strip():
            path_str = None
        if path_str is None:
            if not _stdin_is_tty():
                raise KpinError(
                    "Missing PATH (pass it as an argument; prompting needs a terminal)"
                )
            path_str = _prompt_path()
        path = Path(path_str).expanduser()
        if not path.is_file():
            raise KpinError(f"File not found: {path}")
        name = _safe_attachment_name(
            path.name if args.as_name is None else args.as_name
        )
        data = path.read_bytes()
        existing = [a for a in entry.attachments if a.filename == name]
        if len(existing) > 1:
            raise KpinError(
                f"{len(existing)} attachments on '{entry.title}' are named '{name}'. "
                f"Remove the duplicate in your KeePass client first."
            )
        if existing:
            if existing[0].binary == data:
                print(f"Unchanged attachment {name} on '{entry.title}'")
                return 0
            existing[0].delete()
            binary_id = kp.add_binary(data)
            entry.add_attachment(binary_id, name)
            kp.save()
            print(f"Replaced attachment {name} on '{entry.title}'")
            return 0
        binary_id = kp.add_binary(data)
        entry.add_attachment(binary_id, name)
        kp.save()
        print(f"Attached {name} to '{entry.title}'")
        return 0

    raise KpinError(f"Unknown add target: {args.kind}")


def _resolve_output_path(output: str, filename: str) -> Path:
    out = Path(output).expanduser()
    trailing_sep = output.endswith("/") or (os.sep != "/" and output.endswith(os.sep))
    if (
        out.is_dir()
        or trailing_sep
        or (out.suffix == "" and not _exists(out) and not out.is_symlink())
    ):
        out = out / _safe_attachment_name(filename)
    return out


def _output_path(output: str, filename: str) -> Path:
    out = _resolve_output_path(output, filename)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def cmd_get(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)
    entry = _entry(kp, config, args.entry)

    if args.kind == "password":
        print(entry.password or "")
        return 0

    if args.kind == "attribute":
        if args.key not in entry.custom_properties:
            raise KpinError(
                f"Attribute '{args.key}' not found on entry '{entry.title}'"
            )
        print(entry.get_custom_property(args.key) or "")
        return 0

    if args.kind == "attachment":
        attachment = _attachment(entry, args.name)
        data = attachment.binary
        if not args.output:
            if sys.stdout.isatty():
                raise KpinError(
                    "Refusing to write binary attachment to a terminal. "
                    "Use --output DIR|PATH or pipe to a file."
                )
            sys.stdout.buffer.write(data)
            return 0
        out = _output_path(args.output, attachment.filename)
        out.write_bytes(data)
        out.chmod(0o600)
        print(out)
        return 0

    raise KpinError(f"Unknown get target: {args.kind}")


def cmd_env(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)
    entry = _entry(kp, config, args.entry)
    for prop in entry.custom_properties:
        value = entry.get_custom_property(prop)
        print(f"{prop}={value or ''}")
    return 0


def _clean_env(config: ProjectConfig) -> dict[str, str]:
    """Minimal child env for `run --clean-env`.

    Copies a fixed allowlist (core + toolchain vars) plus any user-configured
    extras (global `clean_env_extra` setting + per-project `clean_env_extra`),
    and drops everything else so nothing from the parent leaks into the child.
    """
    env: dict[str, str] = {}
    global_extra = _parse_extra(_settings().get("clean_env_extra"))
    env_extra = _parse_extra(os.environ.get("KPIN_CLEAN_ENV_EXTRA"))
    keys = (
        CLEAN_ENV_CORE
        + CLEAN_ENV_TOOLCHAIN
        + global_extra
        + config.clean_env_extra
        + env_extra
    )
    for key in keys:
        if key in os.environ:
            env[key] = os.environ[key]
    if "PATH" not in env:
        env["PATH"] = "/usr/local/bin:/usr/bin:/bin"
    return env


@dataclass(frozen=True)
class _AttachSpec:
    name: str
    kind: str  # "var" or "dest"
    target: str  # env var name or raw DEST string


def _parse_attach(spec: str) -> _AttachSpec:
    """Parse an --attach NAME:VAR or NAME:@DEST spec."""
    if ":" not in spec:
        raise KpinError(
            f"Invalid --attach '{spec}': expected NAME:VAR or NAME:@DEST"
        )
    name, _, rest = spec.partition(":")
    if not name:
        raise KpinError(f"Invalid --attach '{spec}': missing attachment name")
    if not rest:
        raise KpinError(
            f"Invalid --attach '{spec}': missing target (expected VAR or @DEST)"
        )
    if rest.startswith("@"):
        dest = rest[1:]
        if not dest or not dest.strip() or "\x00" in dest:
            raise KpinError(
                f"Invalid --attach '{spec}': missing or invalid destination path after '@'"
            )
        return _AttachSpec(name=name, kind="dest", target=dest)
    if ":" in rest:
        raise KpinError(
            f"Invalid --attach '{spec}': too many ':' (expected NAME:VAR or NAME:@DEST)"
        )
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", rest):
        raise KpinError(
            f"Invalid --attach '{spec}': '{rest}' is not a valid env var name"
        )
    return _AttachSpec(name=name, kind="var", target=rest)


def _materialize(attachment) -> str:
    """Write an attachment to a 0600 temp file, returning its path."""
    with tempfile.NamedTemporaryFile(delete=False, prefix="kpin-") as fh:
        fh.write(attachment.binary)
        return fh.name


def _materialize_at(attachment, dest: Path) -> str:
    """Write an attachment directly as a 0600 regular file at dest, refusing existing targets."""
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise KpinError(
            f"Could not write attachment '{attachment.filename}' to '{dest}': {exc}"
        ) from None
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(str(dest), flags, 0o600)
    except FileExistsError:
        raise KpinError(
            f"Refusing to overwrite existing path '{dest}' for --attach"
        ) from None
    except OSError as exc:
        raise KpinError(
            f"Could not write attachment '{attachment.filename}' to '{dest}': {exc}"
        ) from None
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(attachment.binary)
    except BaseException:
        try:
            os.unlink(str(dest))
        except OSError:
            pass
        raise
    return str(dest)


def cmd_run(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)
    entry = _entry(kp, config, args.entry)
    command = _strip_sep(args.cmd)
    if not command:
        print("Missing command to run", file=sys.stderr)
        return 1

    attaches = [_parse_attach(spec) for spec in args.attach or []]
    vars_seen: set[str] = set()
    dests_seen: set[str] = set()
    resolved: list[tuple[_AttachSpec, object, Path | None]] = []
    for spec in attaches:
        attachment = _attachment(entry, spec.name)
        if spec.kind == "var":
            if spec.target in vars_seen:
                raise KpinError(
                    f"Duplicate env var '{spec.target}' in --attach (would silently overwrite)"
                )
            vars_seen.add(spec.target)
            resolved.append((spec, attachment, None))
        else:
            dest_path = _resolve_output_path(spec.target, attachment.filename)
            if dest_path.is_symlink() or _exists(dest_path):
                raise KpinError(
                    f"Refusing to overwrite existing path '{dest_path}' for --attach "
                    "(remove it first or choose a different destination)"
                )
            norm_dest = os.path.normcase(str(dest_path.resolve()))
            if norm_dest in dests_seen:
                raise KpinError(
                    f"Duplicate destination path '{dest_path}' in --attach (would silently overwrite)"
                )
            dests_seen.add(norm_dest)
            resolved.append((spec, attachment, dest_path))

    env = _clean_env(config) if args.clean_env else dict(os.environ)
    for prop in entry.custom_properties:
        value = entry.get_custom_property(prop)
        env[prop] = value or ""
    if args.password:
        env["KPIN_PASSWORD"] = entry.password or ""

    proc: subprocess.Popen | None = None
    received_signal: int | None = None
    forwarded_signal = False
    prev_handlers: dict[int, object] = {}
    materialized_paths: list[str] = []

    def _on_signal(signum: int, _frame) -> None:
        nonlocal received_signal, forwarded_signal
        if received_signal is None:
            received_signal = signum
        if proc is not None and proc.poll() is None:
            forwarded_signal = True
            try:
                proc.send_signal(signum)
            except OSError:
                pass

    try:
        if threading.current_thread() is threading.main_thread():
            signals_to_handle = [signal.SIGTERM]
            sighup = getattr(signal, "SIGHUP", None)
            if sighup is not None:
                signals_to_handle.append(sighup)
            for sig in signals_to_handle:
                if signal.getsignal(sig) != signal.SIG_IGN:
                    prev_handlers[sig] = signal.signal(sig, _on_signal)

        for spec, attachment, dest_path in resolved:
            if received_signal is not None:
                return 128 + received_signal
            if spec.kind == "var":
                path = _materialize(attachment)
                materialized_paths.append(path)
                env[spec.target] = path
            else:
                assert dest_path is not None
                path = _materialize_at(attachment, dest_path)
                materialized_paths.append(path)

        if received_signal is not None:
            return 128 + received_signal

        proc = subprocess.Popen(command, env=env)
        if received_signal is not None and not forwarded_signal:
            forwarded_signal = True
            try:
                proc.send_signal(received_signal)
            except OSError:
                pass
        rc = proc.wait()
        if received_signal is not None:
            return 128 + received_signal
        return rc
    finally:
        try:
            if not args.keep:
                for path in materialized_paths:
                    try:
                        os.unlink(path)
                    except OSError:
                        pass
        finally:
            for sig, prev in prev_handlers.items():
                if prev is not None:
                    signal.signal(sig, prev)


def _strip_sep(command: list[str]) -> list[str]:
    if command and command[0] == "--":
        return command[1:]
    return command


def cmd_validate(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)
    entry = _entry(kp, config, args.entry)
    names = args.keys or [p for p in entry.custom_properties]
    missing = [k for k in names if not entry.get_custom_property(k)]
    for k in names:
        ok = k not in missing
        print(f"{k}: {'present' if ok else 'missing'}")
    return 1 if missing else 0


def _is_git_repo(directory: Path) -> bool:
    r = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=str(directory),
        capture_output=True,
        text=True,
    )
    return r.returncode == 0 and r.stdout.strip() == "true"


def _git_ls_files(directory: Path) -> set[str]:
    r = subprocess.run(
        ["git", "ls-files"],
        cwd=str(directory),
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        return set()
    return {line.strip() for line in r.stdout.splitlines()}


def _git_ignored(directory: Path, path: Path) -> bool:
    r = subprocess.run(
        ["git", "check-ignore", str(path)],
        cwd=str(directory),
        capture_output=True,
        text=True,
    )
    return r.returncode == 0


def cmd_scan(args) -> int:
    if args.scan_kind == "history":
        return cmd_scan_history(args)
    return cmd_scan_audit(args)


def cmd_scan_audit(args) -> int:
    config = resolve_config(args.project, args.config)
    results: list[tuple[str, str]] = []
    fail = 0

    if not config.db.is_file():
        results.append(("FAIL", f"vault database missing: {config.db}"))
        fail = 1
    else:
        results.append(("OK", f"vault database present: {config.db}"))

    if not config.keyfile.is_file():
        results.append(("FAIL", f"keyfile missing: {config.keyfile}"))
        fail = 1
    else:
        results.append(("OK", f"keyfile present: {config.keyfile}"))
        if os.name != "nt":
            mode = config.keyfile.stat().st_mode & 0o777
            if mode & 0o077:
                results.append(("WARN", f"keyfile perms {mode:03o} — should be 600"))
            else:
                results.append(("OK", f"keyfile perms {mode:03o} (600)"))

    local = _find_local_file()
    git_root = Path.cwd()
    if not _is_git_repo(git_root):
        if not args.silent:
            results.append(("SKIP", "not a git repo — skipping git checks"))
    else:
        tracked = _git_ls_files(git_root)
        if local and str(local.relative_to(git_root)) in tracked:
            results.append(("FAIL", f".kpin is tracked in git: {local}"))
            fail = 1
        elif local and _git_ignored(git_root, local):
            results.append(("OK", ".kpin is gitignored"))
        elif local:
            results.append(("WARN", ".kpin is neither tracked nor gitignored"))

        leaks = [f for f in tracked if f.endswith((".kdbx", ".key", ".keyx"))]
        if leaks:
            for f in leaks:
                results.append(("FAIL", f"vault/keyfile tracked in git: {f}"))
            fail = 1
        else:
            results.append(("OK", "no vault/keyfile files tracked"))

        env_tracked = [f for f in tracked if f == ".env" or f.startswith(".env.")]
        if env_tracked:
            for f in env_tracked:
                results.append(("FAIL", f".env-style file tracked in git: {f}"))
            fail = 1
        else:
            results.append(("OK", "no .env-style files tracked"))

    for status, message in results:
        print(f"{status}: {message}")
    return fail


def _history_files(shell: str | None) -> list[tuple[str, Path, str]]:
    home = Path.home()
    candidates = {
        "bash": [("bash", home / ".bash_history", "plain")],
        "zsh": [("zsh", home / ".zsh_history", "zsh_extended")],
        "fish": [("fish", home / ".local/share/fish/fish_history", "fish_yaml")],
    }
    if shell:
        return candidates[shell]
    return [entry for entries in candidates.values() for entry in entries]


def _read_history(path: Path, fmt: str) -> list[str]:
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lines = text.splitlines()
    if fmt == "zsh_extended":
        result = []
        for line in lines:
            if ";" in line:
                line = line.split(";", 1)[1]
            result.append(line)
        return result
    if fmt == "fish_yaml":
        result = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("- cmd:"):
                result.append(stripped[len("- cmd:") :].strip().strip("'").strip('"'))
        return result
    return lines


_SET_VALUE_FLAGS = ("--entry", "--config", "--project", "--as", "--value")
_SCAN_NOUNS = {
    "attr": "attribute",
    "attribute": "attribute",
    "pw": "password",
    "password": "password",
}


def _command_segments(line: str) -> list[str]:
    """Split a shell history line into simple commands.

    A leak can hide behind `cd x && kpin add …` or `sudo kpin …`, so scan
    segments rather than requiring the line to start with `kpin`.
    """
    import re

    segments = re.split(r"&&|\|\||[;|]", line)
    cleaned = []
    for segment in segments:
        segment = segment.strip()
        if segment.startswith("sudo "):
            segment = segment[len("sudo ") :].lstrip()
        cleaned.append(segment)
    return cleaned


def _set_positionals(rest: str) -> list[str]:
    """Positional arguments of a `kpin add|set …` command line.

    Flags and their arguments are never secrets, so the prompting form
    `kpin add attribute KEY [--entry NAME]` and the `--stdin` form must not be
    reported as leaks.
    """
    tokens = rest.split()
    positionals = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token == "--":
            positionals.extend(tokens[i + 1 :])
            break
        if token.startswith("-"):
            i += 2 if token in _SET_VALUE_FLAGS else 1
            continue
        positionals.append(token)
        i += 1
    return positionals


def _redact_kpin_history(lines: list[str]) -> tuple[int, list[str]]:
    import re

    hits = 0
    reports = []
    for line in lines:
        for segment in _command_segments(line):
            match = re.match(r"kpin\s+(?:add|set)\s+(\S+)(.*)", segment)
            if not match:
                continue
            noun_token, rest = match.groups()
            noun = _SCAN_NOUNS.get(noun_token)
            if noun is None:
                continue
            positionals = _set_positionals(rest)
            inline = any(
                token == "--value" or token.startswith("--value=")
                for token in rest.split()
            )
            if not positionals and not inline:
                continue
            if noun == "attribute":
                if positionals and not inline:
                    if len(positionals) < 2 and "=" not in positionals[0]:
                        continue
                key = positionals[0].split("=", 1)[0] if positionals else ""
            else:
                key = ""
            hits += 1
            verb = segment.split()[1]
            reports.append(f"kpin {verb} {noun}" + (f" {key}" if key else "") + " ***")
    return hits, reports


def cmd_scan_history(args) -> int:
    fail = 0
    for shell, path, fmt in _history_files(args.shell):
        lines = _read_history(path, fmt)
        if not lines:
            print(f"OK: no history entries in {path}")
            continue
        hits, reports = _redact_kpin_history(lines)
        if hits:
            fail = 1
            for report in reports:
                print(f"WARN {path}: {report}")
        else:
            print(f"OK: no leaked kpin secrets in {path}")
    return fail


_LIST_KINDS = {
    "entry": "entries",
    "entries": "entries",
    "attr": "attributes",
    "attribute": "attributes",
    "attributes": "attributes",
    "attach": "attachments",
    "attachment": "attachments",
    "attachments": "attachments",
    "all": "all",
}


def _print_entry_summary(entry) -> None:
    """Print an entry's title, password presence, and attribute/attachment names."""
    print(entry.title or "")
    print(f"  password: {'set' if entry.password else 'unset'}")
    props = sorted(entry.custom_properties, key=lambda s: (s.lower(), s))
    if props:
        print("  attributes:")
        for prop in props:
            print(f"    {prop}")
    attachments = sorted(
        entry.attachments, key=lambda a: (a.filename.lower(), a.filename)
    )
    if attachments:
        print("  attachments:")
        for attachment in attachments:
            print(f"    {attachment.filename}")


def cmd_list(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)
    kind = _LIST_KINDS[args.kind or "entries"]

    if kind == "entries":
        for entry in kp.entries:
            if not _is_trashed(kp, entry):
                print(entry.title)
        return 0

    if kind == "all":
        if args.entry is not None:
            entries = [_entry(kp, config, args.entry)]
        else:
            entries = sorted(
                (e for e in kp.entries if not _is_trashed(kp, e)),
                key=lambda e: (
                    e.title != config.entry,
                    (e.title or "").lower(),
                    e.title or "",
                ),
            )
        for entry in entries:
            _print_entry_summary(entry)
        return 0

    entry = _entry(kp, config, args.entry)

    if kind == "attributes":
        for prop in entry.custom_properties:
            print(prop)
        return 0

    if kind == "attachments":
        for attachment in entry.attachments:
            print(attachment.filename)
        return 0

    raise KpinError(f"Unknown list target: {kind}")


def cmd_rm(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    if args.kind == "entry":
        title = args.title
        live = _titled(kp, title, live=True)
        if live:
            entry = _one(live, title)
        else:
            trashed = _titled(kp, title, live=False)
            if not trashed:
                raise KpinError(f"Entry '{title}' not found in {config.db}")
            if not args.purge:
                raise KpinError(
                    f"Entry '{title}' is already in the Recycle Bin. "
                    f"Use --purge to delete it permanently."
                )
            entry = _one(trashed, title, state="trashed")
        if title == config.entry and not args.force:
            raise KpinError(
                f"Refusing to remove the configured entry '{title}': "
                f".kpin/the registry points at it and every later command would "
                f"fail. Pass --force if you mean it."
            )
        if args.purge:
            kp.delete_entry(entry)
            kp.save()
            print(f"Purged entry '{title}'")
            return 0
        kp.trash_entry(entry)
        kp.save()
        print(f"Moved entry '{title}' to the Recycle Bin")
        return 0

    entry = _entry(kp, config, args.entry)

    if args.kind == "password":
        raise KpinError(
            "A password cannot be removed; a KeePass entry always has the field. "
            'Blank it with: kpin add password ""'
        )

    if args.kind == "attribute":
        if args.key not in entry.custom_properties:
            raise KpinError(
                f"Attribute '{args.key}' not found on entry '{entry.title}'"
            )
        entry.delete_custom_property(args.key)
        kp.save()
        print(f"Removed {args.key} from '{entry.title}'")
        return 0

    if args.kind == "attachment":
        attachment = _attachment(entry, args.name)
        attachment.delete()
        kp.save()
        print(f"Removed attachment {args.name} from '{entry.title}'")
        return 0

    raise KpinError(f"Unknown rm target: {args.kind}")


def cmd_mv(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    if args.kind == "entry":
        entry = _entry(kp, config, args.old)
        new = args.new
        if new == entry.title:
            print(f"Unchanged entry '{new}'")
            return 0
        if _titled(kp, new, live=True):
            raise KpinError(f"An entry titled '{new}' already exists")
        if entry.title == config.entry and not args.force:
            raise KpinError(
                f"Refusing to rename the configured entry '{entry.title}': "
                f".kpin/the registry would point at a missing entry. Pass --force "
                f"if you mean it, then update that file."
            )
        old = entry.title
        entry.title = new
        kp.save()
        print(f"Renamed entry '{old}' to '{new}'")
        return 0

    entry = _entry(kp, config, args.entry)

    if args.kind == "password":
        raise KpinError("A password has no name to rename")

    if args.kind == "attribute":
        if args.old not in entry.custom_properties:
            raise KpinError(
                f"Attribute '{args.old}' not found on entry '{entry.title}'"
            )
        if args.old == args.new:
            print(f"Unchanged {args.new} on '{entry.title}'")
            return 0
        if args.new in entry.custom_properties:
            raise KpinError(
                f"Attribute '{args.new}' already exists on entry '{entry.title}'"
            )
        value = entry.get_custom_property(args.old) or ""
        entry.set_custom_property(args.new, value)
        entry.delete_custom_property(args.old)
        kp.save()
        print(f"Renamed {args.old} to {args.new} on '{entry.title}'")
        return 0

    if args.kind == "attachment":
        attachment = _attachment(entry, args.old)
        new = _safe_attachment_name(args.new)
        if args.old == new:
            print(f"Unchanged attachment {new} on '{entry.title}'")
            return 0
        if any(a.filename == new for a in entry.attachments):
            raise KpinError(
                f"Attachment '{new}' already exists on entry '{entry.title}'"
            )
        attachment.filename = new
        kp.save()
        print(f"Renamed attachment {args.old} to {new} on '{entry.title}'")
        return 0

    raise KpinError(f"Unknown mv target: {args.kind}")


def _local_config_path() -> Path:
    local = _find_local_file()
    if local is None:
        raise KpinError(
            "No .kpin found in this directory tree. Run 'kpin init' here or use --config PATH."
        )
    return local


def _read_local_config(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise KpinError(f"Invalid .kpin JSON: {path}")
    if not isinstance(data, dict):
        raise KpinError(f".kpin must be a JSON object: {path}")
    return data


def _write_local_config(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def cmd_config(args) -> int:
    local = args.local or bool(args.config)
    if local:
        path = Path(args.config).expanduser() if args.config else _local_config_path()
        if args.config and not path.is_file():
            raise KpinError(f"Config file not found: {path}")
        data = _read_local_config(path)
        if args.unset:
            if args.unset in data:
                del data[args.unset]
                _write_local_config(path, data)
                print(f"Unset {args.unset}")
            else:
                print(f"Setting '{args.unset}' is not set", file=sys.stderr)
                return 1
            return 0
        if args.show or (args.key == "show" and args.value is None):
            value = data.get("clean_env_extra", "")
            print(f"clean_env_extra={','.join(_parse_extra(value))}")
            return 0
        if not args.key:
            return cmd_config(
                Namespace(
                    show=True,
                    unset=None,
                    key=None,
                    value=None,
                    local=args.local,
                    config=args.config,
                )
            )
        if args.key != "clean_env_extra":
            print(
                f"Setting '{args.key}' is global-only; only clean_env_extra is project-scoped",
                file=sys.stderr,
            )
            return 1
        if args.value:
            data["clean_env_extra"] = _parse_extra(args.value)
            _write_local_config(path, data)
            print(f"{args.key}={args.value}")
            return 0
        print(",".join(_parse_extra(data.get("clean_env_extra"))))
        return 0

    if args.unset:
        data = _settings()
        if args.unset in data:
            del data[args.unset]
            _save_settings(data)
            print(f"Unset {args.unset}")
        else:
            print(f"Setting '{args.unset}' is not set", file=sys.stderr)
            return 1
        return 0
    if args.show or (args.key == "show" and args.value is None):
        data = dict(DEFAULT_SETTINGS)
        data.update(_settings())
        for key in SETTING_KEYS:
            value = data[key]
            if key == "clean_env_extra":
                value = ",".join(_parse_extra(value))
            print(f"{key}={value}")
        return 0
    if not args.key:
        return cmd_config(
            Namespace(
                show=True,
                unset=None,
                key=None,
                value=None,
                local=False,
                config=None,
            )
        )
    if args.key not in SETTING_KEYS:
        print(
            f"Unknown setting '{args.key}'. Known: {', '.join(SETTING_KEYS)}",
            file=sys.stderr,
        )
        return 1
    if args.value:
        data = _settings()
        if args.key == "clean_env_extra":
            data[args.key] = _parse_extra(args.value)
        else:
            data[args.key] = args.value
        _save_settings(data)
        print(f"{args.key}={args.value}")
        return 0
    if args.key == "clean_env_extra":
        print(",".join(_parse_extra(_settings().get("clean_env_extra"))))
        return 0
    print(_setting(args.key))
    return 0


def cmd_status(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    print(f"project: {config.name}")
    print(f"db:      {config.db}")
    print(f"keyfile: {config.keyfile}")
    print(f"entry:   {config.entry}")
    return 0


_TASKS = """Common tasks
  add a secret         kpin add attribute API_KEY
  rotate a secret      kpin add attribute API_KEY      (replaces; says Replaced)
  new entry            kpin add entry npm-nairraf
  attach a file        kpin add attachment cert.pem
  reveal a value       kpin get attribute API_KEY
  list names           kpin list attributes            (names only, never values)
  remove               kpin rm attribute API_KEY
  rename               kpin mv entry OLD NEW
  use in a command     kpin run -- node app.js

Vault commands: init, config, status, env, run, validate, scan
"""

_COMMAND_HINTS = {
    "set": "'set' was replaced. Use: kpin add attribute KEY  (also add password, add attachment PATH)",
    "entry": "'entry add' was replaced. Use: kpin add entry TITLE",
    "create": "unknown command 'create'. To create an entry: kpin add entry TITLE",
    "new": "unknown command 'new'. To create an entry: kpin add entry TITLE",
    "delete": "'delete' is now 'rm'. Try: kpin rm entry TITLE",
    "edit": "'edit' is now 'add'. Try: kpin add attribute KEY",
    "update": "'update' is now 'add'. Try: kpin add attribute KEY",
    "show": "'show' is now 'get'. Try: kpin get attribute KEY",
    "cat": "'cat' is now 'get'. Try: kpin get attribute KEY",
    "attach": "'attach' is the noun 'attachment'. Try: kpin add attachment PATH",
}

_VERB_ALIASES = {"ls": "list", "remove": "rm", "del": "rm", "rename": "mv"}
_NOUN_ALIASES = {"attr": "attribute", "attach": "attachment", "pw": "password"}

_HANDLERS = {
    "add": cmd_add,
    "get": cmd_get,
    "list": cmd_list,
    "rm": cmd_rm,
    "mv": cmd_mv,
    "init": cmd_init,
    "config": cmd_config,
    "status": cmd_status,
    "env": cmd_env,
    "run": cmd_run,
    "validate": cmd_validate,
    "scan": cmd_scan,
}


def build_parser() -> argparse.ArgumentParser:
    parser = _StrictParser(
        prog="kpin",
        description=__doc__,
        epilog=_TASKS,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"kpin {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<verb> <noun>")

    def common(p, entry=True):
        p.add_argument("--project", help="project name (registry lookup)")
        p.add_argument("--config", help="path to a .kpin config file")
        if entry:
            p.add_argument("--entry", help="entry title (default: configured entry)")

    p = sub.add_parser("add", help="add an entry, or write/replace a value")
    add_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    ap = add_kind.add_parser("entry", help="create an entry (refuses duplicates)")
    common(ap, entry=False)
    ap.add_argument("title", help="entry title")

    ap = add_kind.add_parser(
        "attribute", aliases=["attr"], help="write or replace an attribute"
    )
    common(ap)
    ap.add_argument("key", help="attribute key")
    ap.add_argument(
        "--value", help="value on the command line (visible in shell history)"
    )
    ap.add_argument("--stdin", action="store_true", help="read value from stdin")

    ap = add_kind.add_parser(
        "password", aliases=["pw"], help="write or replace the entry password"
    )
    common(ap)
    ap.add_argument(
        "--value", help="value on the command line (visible in shell history)"
    )
    ap.add_argument("--stdin", action="store_true", help="read value from stdin")

    ap = add_kind.add_parser(
        "attachment",
        aliases=["attach"],
        help="attach a file (replaces a same-named one)",
    )
    common(ap)
    ap.add_argument("path", nargs="?", help="file to attach (omit to be prompted)")
    ap.add_argument("--as", dest="as_name", metavar="NAME", help="stored filename")

    p = sub.add_parser("get", help="reveal one value (human only)")
    get_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    gp = get_kind.add_parser(
        "attribute", aliases=["attr"], help="print an attribute value"
    )
    common(gp)
    gp.add_argument("key", help="attribute key")

    gp = get_kind.add_parser(
        "password", aliases=["pw"], help="print the entry password"
    )
    common(gp)

    gp = get_kind.add_parser(
        "attachment", aliases=["attach"], help="extract an attachment"
    )
    common(gp)
    gp.add_argument("name", help="stored attachment filename")
    gp.add_argument(
        "--output",
        help="write here (dir keeps stored name, or exact path); default: stdout",
    )

    p = sub.add_parser("list", aliases=["ls"], help="list names only (no values)")
    common(p)
    p.add_argument(
        "kind",
        nargs="?",
        choices=[
            "entry",
            "entries",
            "attr",
            "attribute",
            "attributes",
            "attach",
            "attachment",
            "attachments",
            "all",
        ],
        help="what to list (default: entries)",
    )

    p = sub.add_parser("rm", aliases=["remove", "del"], help="remove one exact thing")
    rm_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    rp = rm_kind.add_parser("entry", help="send an entry to the Recycle Bin")
    common(rp, entry=False)
    rp.add_argument("title", help="entry title")
    rp.add_argument("--purge", action="store_true", help="delete permanently (no bin)")
    rp.add_argument(
        "--force", action="store_true", help="allow removing the configured entry"
    )

    rp = rm_kind.add_parser("attribute", aliases=["attr"], help="remove an attribute")
    common(rp)
    rp.add_argument("key", help="attribute key")

    rp = rm_kind.add_parser(
        "attachment", aliases=["attach"], help="remove an attachment"
    )
    common(rp)
    rp.add_argument("name", help="stored attachment filename")

    rp = rm_kind.add_parser("password", aliases=["pw"], help="not possible; explains")
    common(rp)

    p = sub.add_parser(
        "mv", aliases=["rename"], help="rename an entry, attribute or attachment"
    )
    mv_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    mp = mv_kind.add_parser("entry", help="rename an entry")
    common(mp, entry=False)
    mp.add_argument("old", help="current title")
    mp.add_argument("new", help="new title")
    mp.add_argument(
        "--force", action="store_true", help="allow renaming the configured entry"
    )

    mp = mv_kind.add_parser("attribute", aliases=["attr"], help="rename an attribute")
    common(mp)
    mp.add_argument("old", help="current key")
    mp.add_argument("new", help="new key")

    mp = mv_kind.add_parser(
        "attachment", aliases=["attach"], help="rename an attachment"
    )
    common(mp)
    mp.add_argument("old", help="current filename")
    mp.add_argument("new", help="new filename")

    mp = mv_kind.add_parser("password", aliases=["pw"], help="not possible; explains")
    common(mp)

    p = sub.add_parser("init", help="create a new project vault")
    common(p, entry=False)

    p = sub.add_parser("config", help="get/set/show settings (git-config style)")
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.add_argument("--unset", metavar="KEY", help="remove a setting")
    p.add_argument("--show", action="store_true", help="show all settings")
    p.add_argument(
        "--local",
        action="store_true",
        help="target the project's .kpin (walked up from CWD) instead of global settings",
    )
    p.add_argument(
        "--config",
        metavar="PATH",
        help="target a specific .kpin file (project-scoped settings)",
    )

    p = sub.add_parser("status", help="show active vault")
    common(p, entry=False)

    p = sub.add_parser("env", help="print all attributes as KEY=value (human only)")
    common(p)

    p = sub.add_parser("run", help="run a command with secrets injected")
    common(p)
    p.add_argument(
        "--attach",
        action="append",
        metavar="NAME:VAR|@DEST",
        help="materialize attachment NAME as a temp file ($VAR) or directly at DEST (repeatable)",
    )
    p.add_argument(
        "--keep", action="store_true", help="keep materialized attachment files on exit"
    )
    p.add_argument(
        "--clean-env",
        action="store_true",
        help="start the child from a minimal env (PATH/HOME/locale/TMPDIR/TERM + injected secrets) instead of inheriting the parent",
    )
    p.add_argument(
        "--password",
        action="store_true",
        help="also inject the entry password as $KPIN_PASSWORD (opt-in; leaks it into the child env)",
    )
    p.add_argument("cmd", nargs=argparse.REMAINDER)

    p = sub.add_parser("validate", help="check required secrets are present")
    common(p)
    p.add_argument("keys", nargs="*")

    p = sub.add_parser(
        "scan", help="audit the vault setup and shell history for secret sprawl"
    )
    p.set_defaults(silent=False, project=None, config=None)
    scan_sub = p.add_subparsers(dest="scan_kind")
    audit = scan_sub.add_parser(
        "audit", help="check vault/keyfile/.kpin/git hygiene (default)"
    )
    audit.add_argument("--silent", action="store_true", help="suppress SKIP lines")
    audit.add_argument("--project", help="project name (registry lookup)")
    audit.add_argument("--config", help="path to a .kpin config file")
    hist = scan_sub.add_parser("history", help="check shell history for leaked values")
    hist.add_argument(
        "--shell", choices=["bash", "zsh", "fish"], help="restrict to one shell"
    )
    hist.add_argument("--project", help="project name (registry lookup)")
    hist.add_argument("--config", help="path to a .kpin config file")

    sub.add_parser("help", help="show the task cheat sheet")

    return parser


def dispatch(args) -> int:
    command = _VERB_ALIASES.get(args.command or "", args.command)
    if command in (None, "help"):
        print(_TASKS)
        return 0
    handler = _HANDLERS.get(command)
    if handler is None:
        print(f"kpin: unknown command '{args.command}'", file=sys.stderr)
        return 2
    if getattr(args, "kind", None):
        args.kind = _NOUN_ALIASES.get(args.kind, args.kind)
    return handler(args)


def main() -> None:
    args = build_parser().parse_args()
    try:
        rc = dispatch(args)
    except KpinError as exc:
        print(f"kpin: {exc}", file=sys.stderr)
        rc = 1
    sys.exit(rc)


if __name__ == "__main__":
    main()
