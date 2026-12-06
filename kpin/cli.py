#!/usr/bin/env python3
"""kpin - inject secrets from a KeePass (KDBX) vault into dev commands.

Resolves a per-project vault (via a local `.kpin` file or a global registry),
then reads/decrypts secrets and injects them into a child process without
printing values to stdout.

Requires: Python 3.9+, pykeepass. A KeePass-compatible client (e.g.
KeePassXC) is optional, for browsing or editing the vault.

Config resolution order:
  1. --config PATH
  2. $KPIN_CONFIG
  3. --project PROJECT (registry)
  4. `.kpin` file found by walking up from CWD
"""

from __future__ import annotations

import argparse
import getpass
import io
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

SETTING_KEYS = tuple(DEFAULT_SETTINGS)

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


class _HelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Layout hint for Python 3.10+/3.14 so wide subcommands stay on one line.

    Python 3.9 wraps at its own column width and labels `optional arguments:`.
    """

    def __init__(self, prog: str, **kwargs):
        kwargs.setdefault("max_help_position", 30)
        super().__init__(prog, **kwargs)

    def _format_args(self, action, default_metavar):
        if action.nargs == argparse.PARSER and not getattr(action, "required", False):
            get_metavar = self._metavar_formatter(action, default_metavar)
            return "[%s] ..." % get_metavar(1)
        return super()._format_args(action, default_metavar)


class _StrictParser(argparse.ArgumentParser):
    """ArgumentParser that refuses abbreviated long options.

    argparse abbreviates long options by default, so `--std` silently became
    `--stdin`. That flips a "missing value" error into "block on stdin until
    EOF", which reads as a hang. For a secrets tool, a flag must mean exactly
    what it says.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        self._last_command: str | None = None
        super().__init__(**kwargs)

    def parse_known_args(self, args=None, namespace=None):
        if self.prog == "kpin":
            self._last_command = None
        ns, extras = super().parse_known_args(args, namespace)
        if self.prog == "kpin":
            self._last_command = getattr(ns, "command", None)
        return ns, extras

    def error(self, message):
        """Redact potential secret values from parser errors on every subparser."""
        if self.prog == "kpin":
            match = re.search(r"invalid choice: '([^']+)'", message)
            if match:
                hint = _COMMAND_HINTS.get(match.group(1))
                if hint:
                    self.exit(2, f"{self.prog}: error: {hint}\n")

        if "invalid choice:" in message:
            redacted = re.sub(
                r"invalid choice: .*? \(choose from",
                "invalid choice: '***' (choose from",
                message,
                count=1,
                flags=re.DOTALL,
            )
            hint = ""
            if self.prog == "kpin mv":
                hint = "\nhint: put the <noun> before flags (e.g. kpin mv attribute OLD NEW --entry ENTRY)."
            elif self.prog in ("kpin add", "kpin get", "kpin rm"):
                hint = f"\nhint: put the <noun> before flags (e.g. {self.prog} attribute KEY --entry ENTRY)."
            elif self.prog == "kpin list":
                hint = "\nhint: choose entries, attributes, attachments, projects, trash, or all before flags (kpin list attributes --entry ENTRY)."
            self.exit(2, f"{self.prog}: error: {redacted}{hint}\n")

        if message.startswith("unrecognized arguments:"):
            # A stray non-flag token or --flag=VALUE may hold a secret: redact before stderr/log.
            extras = message.split(":", 1)[1].split()
            shown = " ".join(
                f"{t.split('=', 1)[0]}=***"
                if (t.startswith("-") and "=" in t)
                else (t if t.startswith("-") else "***")
                for t in extras
            )
            hint = (
                "hint: put positional arguments before the flags "
                "(kpin mv entry OLD NEW --force).\n"
            )
            if self._last_command == "add" or self.prog.startswith("kpin add"):
                hint += (
                    "      Values are not positional: use --value, --stdin, or omit "
                    "it to be prompted.\n"
                )
            self.exit(
                2,
                f"{self.prog}: error: unrecognized arguments: {shown}\n{hint}",
            )

        if "ignored explicit argument " in message:
            message = re.sub(
                r"ignored explicit argument .*",
                "ignored explicit argument '***'",
                message,
                flags=re.DOTALL,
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
    if _exists(path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise KpinError(f"Invalid registry JSON: {path}") from None
        if not isinstance(data, dict):
            raise KpinError(f"Registry must be a JSON object: {path}")
        return data
    return {}


def _save_registry(data: dict) -> None:
    path = registry_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError as exc:
        raise KpinError(f"Could not write registry '{path}': {exc}") from None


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
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("y", "yes")


def _find_local_file() -> Path | None:
    cur = Path.cwd()
    for parent in [cur, *cur.parents]:
        candidate = parent / LOCAL_FILE
        if candidate.is_file():
            return candidate
    return None


def _collapse_home(path: Path) -> str:
    """Format an arbitrary file path using ~/... when under the user's home directory."""
    try:
        resolved = path.resolve()
    except OSError:
        resolved = Path(os.path.abspath(str(path)))
    try:
        home = Path.home().resolve()
        rel = resolved.relative_to(home)
        return f"~/{rel.as_posix()}" if rel != Path(".") else "~"
    except (ValueError, RuntimeError, OSError):
        return str(resolved)


def _to_portable_path(raw_base: str, filename: str) -> str:
    """Format a base directory setting and filename preserving ~ when within user's home."""
    base = raw_base.strip()
    if base.startswith("~"):
        return f"{base.rstrip('/')}/{filename}"
    p = Path(base).expanduser()
    try:
        rel = p.resolve().relative_to(Path.home().resolve())
        prefix = f"~/{rel.as_posix()}" if rel != Path(".") else "~"
        return f"{prefix}/{filename}"
    except (ValueError, RuntimeError, OSError):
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


def _read_kpin_json(path: Path, label: str = ".kpin") -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KpinError(f"Invalid {label} JSON ({path}): {exc}") from None
    if not isinstance(data, dict):
        raise KpinError(f"{label} must be a JSON object: {path}")
    return data


def _write_kpin_json(path: Path, data: dict) -> None:
    if _is_symlink(path):
        raise KpinError(f"Refusing to write through symlink '{path}'")
    if _is_dir(path):
        raise KpinError(f"Refusing to overwrite directory '{path}'")
    try:
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError as exc:
        raise KpinError(f"Could not write '{path}': {exc}") from None


def _str_field(mapping: dict, key: str, source_label: str, default: str = "") -> str:
    val = mapping.get(key)
    if val is None:
        return default
    if not isinstance(val, str):
        raise KpinError(f"Invalid '{key}' in {source_label}: expected a string")
    return val


def resolve_config(project: str | None, config_path: str | None) -> ProjectConfig:
    if config_path:
        p = _resolve_portable_path(config_path)
        if not _is_file(p):
            raise KpinError(f"Config file not found: {p}")
        data = _read_kpin_json(p, "config")
        name = _str_field(data, "name", str(p), default="local") or "local"
        return _build(name, data)

    if os.environ.get("KPIN_CONFIG"):
        return resolve_config(None, os.environ["KPIN_CONFIG"])

    # Explicit flag before implicit discovery: a .kpin in the CWD must never
    # silently outrank --project, or `rm` could hit the wrong vault.
    if project:
        reg = _registry()
        if project in reg:
            entry_data = reg[project]
            if not isinstance(entry_data, dict):
                raise KpinError(f"Invalid registry entry for '{project}' in {registry_file()}")
            return _build(project, entry_data)
        raise KpinError(f"Project '{project}' not in registry {registry_file()}")

    local = _find_local_file()
    if local:
        data = _read_kpin_json(local)
        name = _str_field(data, "name", str(local), default=local.parent.name) or local.parent.name
        return _build(name, data)

    raise KpinError(
        "No vault configured. Run 'kpin init' in this directory or provide --project."
    )


def _build(name: str, data: dict) -> ProjectConfig:
    db_raw = _str_field(data, "db", f"config '{name}'")
    kf_raw = _str_field(data, "keyfile", f"config '{name}'")
    entry = _str_field(data, "entry", f"config '{name}'", default="default") or "default"
    db = _resolve_portable_path(db_raw)
    keyfile = _resolve_portable_path(kf_raw)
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


def _save_db(kp, db_path: Path) -> None:
    try:
        kp.save()
    except OSError as exc:
        raise KpinError(f"Could not save vault '{db_path}': {exc}") from None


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


def _check_live_entry(kp, entry_title: str, db_label: str, *, bin_hint: bool = True):
    live = _titled(kp, entry_title, live=True)
    if not live:
        if _titled(kp, entry_title, live=False):
            if bin_hint:
                raise KpinError(
                    f"Entry '{entry_title}' is in the KeePass Recycle Bin. Restore it with "
                    f"'kpin restore {entry_title}', or create a new one: kpin add entry {entry_title}"
                )
            raise KpinError(
                f"Entry '{entry_title}' is in the KeePass Recycle Bin in {db_label}"
            )
        raise KpinError(f"Entry '{entry_title}' not found in {db_label}")
    return _one(live, entry_title)


def _entry(kp, config: ProjectConfig, entry_name: str | None = None):
    if entry_name is not None and not entry_name.strip():
        raise KpinError("Empty entry name: --entry needs a title")
    title = config.entry if entry_name is None else entry_name
    return _check_live_entry(kp, title, str(config.db), bin_hint=True)


def _has_control_chars(value: str) -> bool:
    return any(
        ord(ch) < 32 or ord(ch) == 127 or 0x80 <= ord(ch) <= 0x9F for ch in value
    )


def _safe_attachment_name(name: str) -> str:
    """Stored names are joined to --output DIR or --attach NAME:@DIR, so they must be plain basenames."""
    bad = (
        not name
        or not name.strip()
        or name in (".", "..")
        or name.startswith("~")
        or "/" in name
        or "\\" in name
        or _has_control_chars(name)
    )
    if bad:
        raise KpinError(
            f"Unsafe attachment name {name!r}: use a plain filename with no "
            f"path separators"
        )
    _encodable(name)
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


def _verify_vault_pair(db: Path, keyfile: Path, entry_title: str) -> None:
    if not _is_file(db):
        raise KpinError(f"Database not found: {db}")
    if not _is_file(keyfile):
        raise KpinError(f"Keyfile not found: {keyfile}")
    PyKeePass = _import_pykeepass()
    try:
        kp = PyKeePass(str(db), keyfile=str(keyfile))
    except Exception as exc:
        raise KpinError(
            f"Could not unlock '{db}' with keyfile '{keyfile}': {exc}"
        ) from None
    _check_live_entry(kp, entry_title, str(db), bin_hint=False)


def _same_vault_target(a: dict, b: dict) -> bool:
    def _norm(raw) -> str:
        if not isinstance(raw, str) or not raw.strip():
            return ""
        p = _resolve_portable_path(raw)
        try:
            return os.path.normcase(str(p.resolve()))
        except (OSError, RuntimeError):
            return os.path.normcase(str(p))

    return (
        _norm(a.get("db")) == _norm(b.get("db"))
        and _norm(a.get("keyfile")) == _norm(b.get("keyfile"))
        and (a.get("entry") or "default") == (b.get("entry") or "default")
        and _parse_extra(a.get("clean_env_extra")) == _parse_extra(b.get("clean_env_extra"))
    )


def _check_writable_local(local: Path, expected: dict, *, force: bool = False) -> bool:
    """Validate local .kpin target before any side effects. Returns True if already identical."""
    if _is_symlink(local):
        raise KpinError(f"Refusing to write through symlink '{local}'")
    if _is_dir(local):
        raise KpinError(f"Refusing to overwrite directory '{local}'")
    if _exists(local):
        try:
            cur = _read_kpin_json(local)
            same = (
                _str_field(cur, "name", str(local)) == expected["name"]
                and _same_vault_target(cur, expected)
            )
        except KpinError:
            same = False
        if same:
            return True
        if not force:
            raise KpinError(
                f"Refusing to overwrite existing {local} (pass --force to replace)"
            )
    return False


def cmd_init(args) -> int:
    if args.project is not None and not args.project.strip():
        raise KpinError("Empty project name")
    name = args.project or Path.cwd().name
    local = Path.cwd() / LOCAL_FILE
    reg = _registry()
    if name in reg:
        existing = reg[name]
        if not isinstance(existing, dict):
            raise KpinError(f"Invalid registry entry for '{name}' in {registry_file()}")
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
        expected = dict(existing)
        expected.setdefault("name", name)
        already = _check_writable_local(local, expected, force=False)
        if not already:
            _write_kpin_json(local, existing)
            print(f"Created {local}")
        print(f"Linked to existing vault: {existing.get('db')}")
        return 0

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
        print(
            f"Vault already exists for '{name}' at {db} "
            f"(use 'kpin link --project {name}' to connect it)",
            file=sys.stderr,
        )
        return 1

    # Validate local .kpin before creating keyfile, KDBX, or registry entry
    _check_writable_local(local, data, force=False)

    db.parent.mkdir(parents=True, exist_ok=True)
    keyfile.parent.mkdir(parents=True, exist_ok=True)
    keyfile.write_bytes(os.urandom(64))
    keyfile.chmod(0o600)

    from pykeepass import create_database

    kp = create_database(str(db), keyfile=str(keyfile))
    kp.database_name = name
    kp.add_entry(kp.root_group, data["entry"], username="", password="")
    _save_db(kp, db)

    _write_kpin_json(local, data)
    print(f"Created {local}")
    reg[name] = data
    _save_registry(reg)

    print(f"Created vault: {db}")
    print(f"Keyfile: {keyfile} (keep secret, never sync)")
    print(f"Entry: '{data['entry']}'")
    return 0


def cmd_link(args) -> int:
    if (args.db is not None) != (args.keyfile is not None):
        raise KpinError("Pass both --db and --keyfile together")
    if args.db is not None and (not args.db.strip() or not args.keyfile.strip()):
        raise KpinError("Empty --db or --keyfile path")
    if args.project is not None and not args.project.strip():
        raise KpinError("Empty project name")
    if args.entry is not None and not args.entry.strip():
        raise KpinError("Empty entry name: --entry needs a title")

    reg = _registry()

    # Mode 1: `kpin link` with no --project/--db/--keyfile registers existing .kpin
    if args.project is None and args.db is None:
        local = _find_local_file()
        if local is None:
            raise KpinError(
                "No .kpin file found here. Pass --project NAME or --db PATH --keyfile PATH."
            )
        raw = _read_kpin_json(local)
        name = _str_field(raw, "name", str(local), default=local.parent.name) or local.parent.name
        cur_entry = _str_field(raw, "entry", str(local), default="default") or "default"
        entry = args.entry or cur_entry
        db_raw = _str_field(raw, "db", str(local))
        kf_raw = _str_field(raw, "keyfile", str(local))
        if not db_raw.strip() or not kf_raw.strip():
            raise KpinError(f"Missing 'db' or 'keyfile' in {local}")

        db = _resolve_portable_path(db_raw)
        keyfile = _resolve_portable_path(kf_raw)
        _verify_vault_pair(db, keyfile, entry)

        data = {
            "name": name,
            "db": db_raw,
            "keyfile": kf_raw,
            "entry": entry,
        }
        if "clean_env_extra" in raw:
            data["clean_env_extra"] = raw["clean_env_extra"]

        local_needs_update = entry != cur_entry
        if local_needs_update:
            if not args.force:
                raise KpinError(
                    f"{local} already specifies entry '{cur_entry}' (pass --force to update to '{entry}')"
                )
            _check_writable_local(local, data, force=True)

        existing = reg.get(name)
        if existing is not None:
            if not isinstance(existing, dict):
                raise KpinError(
                    f"Invalid registry entry for '{name}' in {registry_file()}"
                )
            if _same_vault_target(existing, data) and not local_needs_update:
                print(f"Already linked '{name}' in {registry_file()}")
                return 0
            if not _same_vault_target(existing, data) and not args.force:
                raise KpinError(
                    f"Project '{name}' is already registered at {existing.get('db')} "
                    "(pass --force to update)"
                )

        if local_needs_update:
            _write_kpin_json(local, data)
        reg[name] = data
        _save_registry(reg)
        print(f"Registered '{name}' in {registry_file()}")
        return 0

    # Mode 2: `--project NAME` and/or `--db PATH --keyfile PATH` writes ./.kpin and registers
    name = args.project or Path.cwd().name
    existing = reg.get(name)
    if existing is not None and not isinstance(existing, dict):
        raise KpinError(f"Invalid registry entry for '{name}' in {registry_file()}")

    if args.db is not None:
        db_p = Path(args.db).expanduser()
        kf_p = Path(args.keyfile).expanduser()
        entry = args.entry or "default"
        data = {
            "name": name,
            "db": _collapse_home(db_p),
            "keyfile": _collapse_home(kf_p),
            "entry": entry,
        }
        reg_data = dict(data)
    elif existing is not None:
        ex_entry = _str_field(existing, "entry", f"registry '{name}'", default="default") or "default"
        ex_db = _str_field(existing, "db", f"registry '{name}'")
        ex_kf = _str_field(existing, "keyfile", f"registry '{name}'")
        if not ex_db.strip() or not ex_kf.strip():
            raise KpinError(f"Registry entry '{name}' is missing 'db' or 'keyfile'")
        entry = args.entry or ex_entry
        data = {
            "name": name,
            "db": ex_db,
            "keyfile": ex_kf,
            "entry": entry,
        }
        if "clean_env_extra" in existing:
            data["clean_env_extra"] = existing["clean_env_extra"]
        reg_data = dict(data) if args.force else dict(existing)
    else:
        db_str = _to_portable_path(_setting("vault_dir"), f"{name}.kdbx")
        kf_str = _to_portable_path(_setting("key_dir"), f"{name}.key")
        db_p = _resolve_portable_path(db_str)
        kf_p = _resolve_portable_path(kf_str)
        if not _is_file(db_p) or not _is_file(kf_p):
            raise KpinError(
                f"Project '{name}' not in {registry_file()} and no vault found at {db_p}. "
                f"Pass --db and --keyfile, or run 'kpin init --project {name}'."
            )
        entry = args.entry or "default"
        data = {"name": name, "db": db_str, "keyfile": kf_str, "entry": entry}
        reg_data = dict(data)

    db = _resolve_portable_path(data["db"])
    keyfile = _resolve_portable_path(data["keyfile"])
    _verify_vault_pair(db, keyfile, entry)

    local = Path.cwd() / LOCAL_FILE
    local_same = _check_writable_local(local, data, force=args.force)

    reg_changed = False
    if existing is None:
        reg[name] = reg_data
        reg_changed = True
    elif not _same_vault_target(existing, reg_data):
        if not args.force:
            raise KpinError(
                f"Project '{name}' is already registered at {existing.get('db')} "
                "(pass --force to update)"
            )
        reg[name] = reg_data
        reg_changed = True

    if not local_same:
        _write_kpin_json(local, data)
    if reg_changed:
        _save_registry(reg)
        print(f"Registered '{name}' in {registry_file()}")

    if local_same:
        print(f"Already linked '{name}' at {local}")
    else:
        print(f"Linked '{name}' -> {local}")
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


def _git_root(directory: Path) -> Path | None:
    r = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=str(directory),
        capture_output=True,
        text=True,
    )
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return Path(r.stdout.strip())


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

    db_ok = _is_file(config.db)
    if not db_ok:
        results.append(("FAIL", f"vault database missing: {config.db}"))
        fail = 1
    else:
        results.append(("OK", f"vault database present: {config.db}"))

    kf_ok = _is_file(config.keyfile)
    if not kf_ok:
        results.append(("FAIL", f"keyfile missing: {config.keyfile}"))
        fail = 1
    else:
        results.append(("OK", f"keyfile present: {config.keyfile}"))
        if os.name != "nt":
            try:
                mode = config.keyfile.stat().st_mode & 0o777
            except OSError as exc:
                results.append(("WARN", f"could not read keyfile perms: {exc}"))
            else:
                if mode & 0o077:
                    results.append(("WARN", f"keyfile perms {mode:03o} — should be 600"))
                else:
                    results.append(("OK", f"keyfile perms {mode:03o} (600)"))

    if db_ok and kf_ok:
        PyKeePass = _import_pykeepass()
        try:
            kp = PyKeePass(str(config.db), keyfile=str(config.keyfile))
        except Exception as exc:
            results.append(("FAIL", f"vault cannot be unlocked with keyfile: {exc}"))
            fail = 1
        else:
            results.append(("OK", "vault unlocks with keyfile"))
            live = _titled(kp, config.entry, live=True)
            if len(live) == 1:
                results.append(("OK", f"entry '{config.entry}' found"))
            elif len(live) > 1:
                results.append(
                    ("FAIL", f"{len(live)} live entries titled '{config.entry}'")
                )
                fail = 1
            elif _titled(kp, config.entry, live=False):
                results.append(
                    ("FAIL", f"entry '{config.entry}' is in the Recycle Bin")
                )
                fail = 1
            else:
                results.append(("FAIL", f"entry '{config.entry}' not found"))
                fail = 1

    reg = _registry()
    if config.name not in reg:
        results.append(
            (
                "WARN",
                f"project '{config.name}' not in {registry_file()} "
                "(run 'kpin link' to register for --project)",
            )
        )
    else:
        reg_entry = reg[config.name]
        if not isinstance(reg_entry, dict):
            results.append(
                ("WARN", f"malformed registry entry '{config.name}' in {registry_file()}")
            )
        else:
            r_db = reg_entry.get("db")
            r_kf = reg_entry.get("keyfile")
            if (
                not isinstance(r_db, str)
                or not r_db.strip()
                or not isinstance(r_kf, str)
                or not r_kf.strip()
            ):
                results.append(
                    ("WARN", f"malformed registry entry '{config.name}' in {registry_file()}")
                )
            else:
                try:
                    reg_db = _resolve_portable_path(r_db).resolve()
                    reg_kf = _resolve_portable_path(r_kf).resolve()
                    same_reg = (
                        reg_db == config.db.resolve()
                        and reg_kf == config.keyfile.resolve()
                    )
                except (OSError, RuntimeError):
                    same_reg = False
                if same_reg:
                    results.append(
                        ("OK", f"project '{config.name}' registered in {registry_file()}")
                    )
                else:
                    results.append(
                        (
                            "WARN",
                            f"registry entry '{config.name}' in {registry_file()} points to a different vault/keyfile",
                        )
                    )

    local = _find_local_file()
    git_root = _git_root(Path.cwd())
    if git_root is None:
        if not args.silent:
            results.append(("SKIP", "not a git repo — skipping git checks"))
    else:
        tracked = _git_ls_files(git_root)
        local_rel: str | None = None
        if local is not None:
            try:
                local_rel = local.resolve().relative_to(git_root.resolve()).as_posix()
            except (ValueError, OSError):
                local_rel = None
        if local is not None and local_rel is None:
            if not args.silent:
                results.append(("SKIP", f".kpin sits outside git repo {git_root}"))
        elif local is not None and local_rel in tracked:
            results.append(("FAIL", f".kpin is tracked in git: {local}"))
            fail = 1
        elif local is not None and _git_ignored(git_root, local):
            results.append(("OK", ".kpin is gitignored"))
        elif local is not None:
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
    "project": "projects",
    "projects": "projects",
    "trash": "trash",
    "bin": "trash",
    "all": "all",
}


def _print_entry_summary(entry, *, bundle: bool = False) -> None:
    """Print an entry's title, password presence, and attribute/attachment names."""
    print(entry.title or "")
    if bundle and any(t.strip() == _OMIT_PASSWORD_TAG for t in (entry.tags or [])):
        pw_state = "omitted"
    else:
        pw_state = "set" if entry.password else "unset"
    print(f"  password: {pw_state}")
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


def _list_projects() -> int:
    reg = _registry()
    if not reg:
        print(f"No projects registered in {registry_file()}")
        return 0
    width = max(len(name) for name in reg)
    for name in sorted(reg):
        data = reg[name]
        if not isinstance(data, dict):
            print(f"{name:<{width}}  [invalid entry]")
            continue
        db_raw = data.get("db") if isinstance(data.get("db"), str) else ""
        kf_raw = data.get("keyfile") if isinstance(data.get("keyfile"), str) else ""
        missing = []
        if not db_raw.strip() or not _is_file(_resolve_portable_path(db_raw)):
            missing.append("missing db")
        if not kf_raw.strip() or not _is_file(_resolve_portable_path(kf_raw)):
            missing.append("missing keyfile")
        suffix = f"  [{', '.join(missing)}]" if missing else ""
        print(f"{name:<{width}}  {db_raw.strip() or '<unset>'}{suffix}")
    return 0


def _print_entry_kind(entry, kind: str) -> int:
    if kind == "attributes":
        for prop in entry.custom_properties:
            print(prop)
        return 0
    if kind == "attachments":
        for attachment in entry.attachments:
            print(attachment.filename)
        return 0
    raise KpinError(f"Unknown list target: {kind}")


def _validate_bundle_display(entry) -> None:
    """Validate untrusted bundle item names before printing them to stdout."""
    _validate_entry_title(entry.title or "", "bundle entry")
    for prop in entry.custom_properties:
        _validate_attr_key(prop, "bundle")
    for att in entry.attachments:
        _safe_attachment_name(att.filename)


def _list_bundle(args, kind: str) -> int:
    if args.project is not None or args.config is not None:
        print(
            "kpin: error: --project and --config cannot be used with --bundle",
            file=sys.stderr,
        )
        return 2
    if kind in ("projects", "trash"):
        print(
            f"kpin: error: --bundle cannot be used with 'list {kind}'",
            file=sys.stderr,
        )
        return 2
    if not args.bundle.strip() or "\x00" in args.bundle:
        raise KpinError("Invalid bundle path")
    bundle_path = Path(args.bundle).expanduser()
    if not _is_file(bundle_path):
        raise KpinError(f"Bundle not found: {bundle_path}")
    if args.entry is not None and not args.entry.strip():
        raise KpinError("Empty entry name: --entry needs a title")
    if not _stdin_is_tty():
        raise KpinError(
            "Listing a bundle requires an interactive terminal to prompt for the bundle passphrase"
        )

    passphrase = _encodable(_prompt_single_secret("Bundle passphrase"))
    bundle = _open_bundle(bundle_path, passphrase)
    live = _live_entries_unique(bundle, f"bundle '{bundle_path}'")
    for entry in live:
        _validate_entry_title(entry.title or "", "bundle entry")

    if kind == "entries":
        for entry in live:
            print(entry.title)
        return 0

    if kind == "all":
        if args.entry is not None:
            entries = [
                _check_live_entry(
                    bundle, args.entry, f"bundle '{bundle_path}'", bin_hint=False
                )
            ]
        else:
            entries = sorted(
                live, key=lambda e: ((e.title or "").lower(), e.title or "")
            )
        for entry in entries:
            _validate_bundle_display(entry)
        for entry in entries:
            _print_entry_summary(entry, bundle=True)
        return 0

    if args.entry is not None:
        entry = _check_live_entry(
            bundle, args.entry, f"bundle '{bundle_path}'", bin_hint=False
        )
    elif len(live) == 1:
        entry = live[0]
    elif not live:
        raise KpinError(f"No live entries found in bundle '{bundle_path}'")
    else:
        raise KpinError(
            f"Bundle '{bundle_path}' has {len(live)} entries; pass --entry to select one"
        )

    _validate_bundle_display(entry)
    return _print_entry_kind(entry, kind)


def cmd_list(args) -> int:
    kind = _LIST_KINDS[args.kind or "entries"]

    if getattr(args, "bundle", None) is not None:
        return _list_bundle(args, kind)

    if kind == "projects":
        if (
            args.project is not None
            or args.config is not None
            or args.entry is not None
        ):
            print(
                "kpin: error: --project, --config, and --entry cannot be used with 'list projects'",
                file=sys.stderr,
            )
            return 2
        return _list_projects()

    if kind == "trash" and args.entry is not None:
        print(
            "kpin: error: --entry cannot be used with 'list trash'",
            file=sys.stderr,
        )
        return 2

    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    if kind == "entries":
        for entry in kp.entries:
            if not _is_trashed(kp, entry):
                print(entry.title)
        return 0

    if kind == "trash":
        for entry in kp.entries:
            if _is_trashed(kp, entry):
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
    return _print_entry_kind(entry, kind)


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


def cmd_restore(args) -> int:
    title = _validate_entry_title(args.title, "restore")
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    trashed = _titled(kp, title, live=False)
    if not trashed:
        if _titled(kp, title, live=True):
            raise KpinError(
                f"Entry '{title}' is already active (not in the Recycle Bin)"
            )
        raise KpinError(f"Entry '{title}' not found in the Recycle Bin of {config.db}")
    entry = _one(trashed, title, state="trashed")

    if _titled(kp, title, live=True):
        raise KpinError(
            f"A live entry titled '{title}' already exists (remove or rename it first)"
        )

    kp.move_entry(entry, kp.root_group)
    _save_db(kp, config.db)
    print(f"Restored entry '{title}'")
    return 0


def cmd_prune(args) -> int:
    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    trashed = [e for e in kp.entries if _is_trashed(kp, e)]
    if not trashed:
        print("Recycle Bin is already empty")
        return 0

    if not args.force:
        if not _stdin_is_tty():
            raise KpinError(
                f"Refusing to purge {_plural(len(trashed), 'trashed entry', 'trashed entries')} "
                "without an interactive terminal (pass --force)"
            )
        if not _confirm(
            f"Permanently delete {_plural(len(trashed), 'entry', 'entries')} from the Recycle Bin? [y/N] "
        ):
            print("Aborted; nothing deleted", file=sys.stderr)
            return 1

    for entry in trashed:
        kp.delete_entry(entry)
    _save_db(kp, config.db)
    print(
        f"Purged {_plural(len(trashed), 'entry', 'entries')} from the Recycle Bin"
    )
    return 0


def cmd_mv(args) -> int:
    to_entry = getattr(args, "to_entry", None)
    if to_entry is not None and not to_entry.strip():
        raise KpinError("Empty entry name: --to needs a title")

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
        _save_db(kp, config.db)
        print(f"Renamed entry '{old}' to '{new}'")
        return 0

    if args.kind == "password":
        _entry(kp, config, args.entry)
        raise KpinError("A password has no name to rename")

    src = _entry(kp, config, args.entry)
    dst = _entry(kp, config, to_entry) if to_entry is not None else src
    same_entry = dst is src or dst.uuid == src.uuid

    if args.kind == "attribute":
        if args.old not in src.custom_properties:
            raise KpinError(
                f"Attribute '{args.old}' not found on entry '{src.title}'"
            )
        new_key = args.old if args.new is None else _validate_attr_key(args.new, "new")
        if same_entry and new_key == args.old:
            print(f"Unchanged {new_key} on '{src.title}'")
            return 0
        if new_key in dst.custom_properties:
            raise KpinError(
                f"Attribute '{new_key}' already exists on entry '{dst.title}'"
            )
        value = src.get_custom_property(args.old) or ""
        protected = src.is_custom_property_protected(args.old)
        dst.set_custom_property(new_key, value, protect=protected)
        src.delete_custom_property(args.old)
        _save_db(kp, config.db)
        if same_entry:
            print(f"Renamed {args.old} to {new_key} on '{src.title}'")
        elif new_key == args.old:
            print(f"Moved {args.old} from '{src.title}' to '{dst.title}'")
        else:
            print(f"Moved {args.old} as {new_key} from '{src.title}' to '{dst.title}'")
        return 0

    if args.kind == "attachment":
        attachment = _attachment(src, args.old)
        new_name = args.old if args.new is None else _safe_attachment_name(args.new)
        if same_entry and new_name == args.old:
            print(f"Unchanged attachment {new_name} on '{src.title}'")
            return 0
        if any(a.filename == new_name for a in dst.attachments):
            raise KpinError(
                f"Attachment '{new_name}' already exists on entry '{dst.title}'"
            )
        if same_entry:
            attachment.filename = new_name
        else:
            _read_attachment_bytes(attachment, src.title or "")
            dst.add_attachment(attachment.id, new_name)
            attachment.delete()
        _save_db(kp, config.db)
        if same_entry:
            print(f"Renamed attachment {args.old} to {new_name} on '{src.title}'")
        elif new_name == args.old:
            print(f"Moved attachment {args.old} from '{src.title}' to '{dst.title}'")
        else:
            print(
                f"Moved attachment {args.old} as {new_name} from '{src.title}' to '{dst.title}'"
            )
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
    return _read_kpin_json(path)


def _write_local_config(path: Path, data: dict) -> None:
    _write_kpin_json(path, data)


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


def _prompt_single_secret(label: str) -> str:
    """Prompt once with echo off; used when opening an existing encrypted bundle."""
    try:
        secret = getpass.getpass(f"{label}: ")
    except (EOFError, KeyboardInterrupt):
        raise KpinError("Aborted") from None
    if not secret:
        raise KpinError("Empty passphrase; aborted")
    return secret


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


def _dedupe_titles(names: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for name in names:
        if not name or not name.strip():
            raise KpinError("Empty entry name: --entry needs a title")
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def _is_symlink(path: Path) -> bool:
    try:
        return path.is_symlink()
    except OSError:
        return False


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _validate_entry_title(title: str, flag: str = "--as") -> str:
    if not title or not title.strip():
        raise KpinError(f"Empty entry name: {flag} needs a title")
    _encodable(title)
    if _has_control_chars(title):
        raise KpinError(f"Invalid characters in {flag} title")
    return title


def _read_attachment_bytes(att, entry_title: str) -> bytes:
    from pykeepass.exceptions import BinaryError

    try:
        return att.binary
    except BinaryError as exc:
        raise KpinError(
            f"Broken attachment '{att.filename}' on entry '{entry_title}': {exc}"
        ) from None


def _validate_export_output(raw_output: str, force: bool) -> Path:
    if not raw_output or not raw_output.strip() or "\x00" in raw_output:
        raise KpinError("Invalid output path: provide a file path")
    trailing_sep = raw_output.endswith("/") or (
        os.sep != "/" and raw_output.endswith(os.sep)
    )
    if trailing_sep:
        raise KpinError(
            f"Output path '{raw_output}' looks like a directory; provide a file path"
        )
    out = Path(raw_output).expanduser()
    if _is_symlink(out):
        raise KpinError(f"Refusing to write through symlink '{out}'")
    if _is_dir(out):
        raise KpinError(f"Output path '{out}' is a directory; provide a file path")
    if not force and _exists(out):
        raise KpinError(
            f"Refusing to overwrite existing file '{out}' (pass --force to replace)"
        )
    return out


def _validate_entry_attachments(entry) -> list[tuple[str, bytes]]:
    seen: set[str] = set()
    items: list[tuple[str, bytes]] = []
    for att in entry.attachments:
        name = _safe_attachment_name(att.filename)
        if name in seen:
            raise KpinError(
                f"Duplicate attachment '{name}' on entry '{entry.title}'. "
                f"Remove the duplicate in your KeePass client first."
            )
        seen.add(name)
        items.append((name, _read_attachment_bytes(att, entry.title or "")))
    return items


_OMIT_PASSWORD_TAG = "kpin:omit-password"
_RESERVED_ATTR_KEYS = frozenset(
    {"Title", "UserName", "Password", "URL", "Tags", "IconID", "Times", "History", "Notes", "otp"}
)


def _validate_attr_key(key: str, source: str = "--attr") -> str:
    if not key or not key.strip():
        raise KpinError(f"Empty attribute name: {source} needs a key")
    _encodable(key)
    if _has_control_chars(key) or '"' in key:
        raise KpinError(f"Invalid characters in {source} attribute key")
    if key in _RESERVED_ATTR_KEYS:
        raise KpinError(f"Reserved KeePass field name cannot be used as {source} attribute key: '{key}'")
    return key


def _parse_item_filters(
    args,
) -> tuple[list[str] | None, list[str] | None, bool, bool]:
    """Validate and deduplicate --attr, --attach, and --password filters."""
    raw_attrs = getattr(args, "attrs", None)
    attrs: list[str] | None = None
    if raw_attrs:
        seen_attrs: set[str] = set()
        attrs = []
        for raw in raw_attrs:
            key = _validate_attr_key(raw, "--attr")
            if key not in seen_attrs:
                seen_attrs.add(key)
                attrs.append(key)

    raw_attaches = getattr(args, "attaches", None)
    attaches: list[str] | None = None
    if raw_attaches:
        seen_attaches: set[str] = set()
        attaches = []
        for raw in raw_attaches:
            name = _safe_attachment_name(raw)
            if name not in seen_attaches:
                seen_attaches.add(name)
                attaches.append(name)

    include_pw = bool(getattr(args, "password", False))
    selective = attrs is not None or attaches is not None or include_pw
    return attrs, attaches, include_pw, selective


def _select_entry_payload(
    entry,
    attrs: list[str] | None,
    attaches: list[str] | None,
    selective: bool,
) -> tuple[list[tuple[str, str, bool]], list[tuple[str, bytes]]]:
    """Return selected attributes and attachments, failing fast on missing items."""
    entry_title = entry.title or ""
    if attrs is not None:
        missing = [key for key in attrs if key not in entry.custom_properties]
        if missing:
            raise KpinError(
                f"Attribute '{missing[0]}' not found on entry '{entry_title}'"
            )
        prop_names = attrs
    elif selective:
        prop_names = []
    else:
        prop_names = list(entry.custom_properties)

    props = [
        (
            prop,
            entry.get_custom_property(prop) or "",
            entry.is_custom_property_protected(prop),
        )
        for prop in prop_names
    ]

    if attaches is not None:
        attachments = [
            (name, _read_attachment_bytes(_attachment(entry, name), entry_title))
            for name in attaches
        ]
    elif selective:
        attachments = []
    else:
        attachments = _validate_entry_attachments(entry)

    return props, attachments


def _live_entries_unique(kp, label: str) -> list:
    entries = [e for e in kp.entries if not _is_trashed(kp, e)]
    counts: dict[str, int] = {}
    for entry in entries:
        title = entry.title or ""
        if not title.strip():
            raise KpinError(f"Found an untitled entry in {label}; give it a title first")
        _validate_entry_title(title, label)
        counts[title] = counts.get(title, 0) + 1
    dupes = [title for title, n in counts.items() if n > 1]
    if dupes:
        raise KpinError(
            f"Duplicate live entries titled '{dupes[0]}' in {label}. "
            f"Rename duplicates in your KeePass client first."
        )
    return entries


def _write_bundle_bytes(out: Path, payload: bytes, force: bool) -> None:
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise KpinError(
            f"Could not create output directory for '{out}': {exc}"
        ) from None

    if _is_symlink(out):
        raise KpinError(f"Refusing to write through symlink '{out}'")

    if not force:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        try:
            fd = os.open(str(out), flags, 0o600)
        except FileExistsError:
            raise KpinError(
                f"Refusing to overwrite existing file '{out}' (pass --force to replace)"
            ) from None
        except OSError as exc:
            raise KpinError(f"Could not write bundle '{out}': {exc}") from None
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
        except BaseException:
            try:
                os.unlink(str(out))
            except OSError:
                pass
            raise
        return

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=str(out.parent), prefix=".kpin-export-", suffix=".kdbx", delete=False
        ) as fh:
            tmp_path = fh.name
            fh.write(payload)
        os.chmod(tmp_path, 0o600)
        if _is_symlink(out):
            raise KpinError(f"Refusing to write through symlink '{out}'")
        os.replace(tmp_path, str(out))
        tmp_path = None
    except OSError as exc:
        raise KpinError(f"Could not write bundle '{out}': {exc}") from None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def cmd_export(args) -> int:
    if args.all_entries and args.entries:
        raise KpinError("Give either --entry or --all-entries, not both")

    attrs, attaches, include_pw, selective = _parse_item_filters(args)
    out = _validate_export_output(args.output, args.force)
    requested_titles = _dedupe_titles(args.entries) if args.entries else None
    if selective and (
        args.all_entries
        or (requested_titles is not None and len(requested_titles) != 1)
    ):
        raise KpinError(
            "--attr, --attach, and --password can only be used when exporting a single entry"
        )
    if not _stdin_is_tty():
        raise KpinError(
            "Export requires an interactive terminal to prompt for a bundle passphrase"
        )

    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    if args.all_entries:
        selected = _live_entries_unique(kp, str(config.db))
        if not selected:
            raise KpinError(f"No live entries to export in {config.db}")
    elif requested_titles is not None:
        selected = [_entry(kp, config, name) for name in requested_titles]
    else:
        selected = [_entry(kp, config, None)]

    prepared = [
        (src, *_select_entry_payload(src, attrs, attaches, selective))
        for src in selected
    ]
    passphrase = _encodable(_prompt_secret("Bundle passphrase"))

    from pykeepass import create_database

    bundle = create_database(io.BytesIO(), password=passphrase)
    bundle.database_name = "kpin-export"
    omit_pw = selective and not include_pw
    attr_count = 0
    att_count = 0
    for src, props, attachments in prepared:
        dst_pw = "" if omit_pw else (src.password or "")
        dst = bundle.add_entry(
            bundle.root_group,
            src.title,
            username="",
            password=dst_pw,
            tags=[_OMIT_PASSWORD_TAG] if omit_pw else None,
        )
        for prop, val, protect in props:
            dst.set_custom_property(prop, val, protect=protect)
            attr_count += 1
        for name, data in attachments:
            bin_id = bundle.add_binary(data)
            dst.add_attachment(bin_id, name)
            att_count += 1

    buf = io.BytesIO()
    bundle.save(buf)
    _write_bundle_bytes(out, buf.getvalue(), args.force)

    print(
        f"Exported {_plural(len(selected), 'entry', 'entries')} "
        f"({_plural(attr_count, 'attribute')}, {_plural(att_count, 'attachment')}) "
        f"to {out}"
    )
    return 0


def _open_bundle(bundle_path: Path, passphrase: str):
    PyKeePass = _import_pykeepass()
    try:
        return PyKeePass(str(bundle_path), password=passphrase)
    except Exception as exc:
        raise KpinError(f"Failed to open bundle '{bundle_path}': {exc}") from None


def _select_bundle_entries(bundle, bundle_path: Path, requested: list[str] | None) -> list:
    if requested:
        selected = []
        for name in requested:
            live = _titled(bundle, name, live=True)
            if not live:
                if _titled(bundle, name, live=False):
                    raise KpinError(
                        f"Entry '{name}' is in the bundle Recycle Bin in '{bundle_path}'"
                    )
                raise KpinError(f"Entry '{name}' not found in bundle '{bundle_path}'")
            selected.append(_one(live, name))
        return selected
    selected = _live_entries_unique(bundle, f"bundle '{bundle_path}'")
    if not selected:
        raise KpinError(f"No live entries found in bundle '{bundle_path}'")
    return selected


def _set_attachment_bytes(kp, entry, name: str, data: bytes, existing=None) -> None:
    if existing is not None:
        existing.delete()
    bin_id = kp.add_binary(data)
    entry.add_attachment(bin_id, name)


def cmd_import(args) -> int:
    if not args.bundle or not args.bundle.strip() or "\x00" in args.bundle:
        raise KpinError("Invalid bundle path")
    bundle_path = Path(args.bundle).expanduser()
    if not _is_file(bundle_path):
        raise KpinError(f"Bundle not found: {bundle_path}")

    attrs, attaches, include_pw, selective = _parse_item_filters(args)
    requested_titles = _dedupe_titles(args.entries) if args.entries else None
    if args.as_name is not None:
        _validate_entry_title(args.as_name, "--as")
        if requested_titles is not None and len(requested_titles) != 1:
            raise KpinError("--as can only be used when importing a single entry")
    if selective and requested_titles is not None and len(requested_titles) != 1:
        raise KpinError(
            "--attr, --attach, and --password can only be used when importing a single entry"
        )

    if not _stdin_is_tty():
        raise KpinError(
            "Import requires an interactive terminal to prompt for the bundle passphrase"
        )

    config = resolve_config(args.project, args.config)
    _require(config)
    kp = _open(config)

    passphrase = _encodable(_prompt_single_secret("Bundle passphrase"))
    bundle = _open_bundle(bundle_path, passphrase)

    selected = _select_bundle_entries(bundle, bundle_path, requested_titles)
    if args.as_name is not None and len(selected) != 1:
        raise KpinError("--as can only be used when importing a single entry")
    if selective and len(selected) != 1:
        raise KpinError(
            "--attr, --attach, and --password can only be used when importing a single entry"
        )

    plan: list[
        tuple[
            object,
            str,
            object | None,
            bool,
            list[tuple[str, str, bool]],
            list[tuple[str, bytes]],
        ]
    ] = []
    seen_targets: set[str] = set()
    for src in selected:
        src_title = _validate_entry_title(src.title or "", "bundle entry")
        target_title = src_title if args.as_name is None else args.as_name
        src_omit_pw = any(t.strip() == _OMIT_PASSWORD_TAG for t in (src.tags or []))
        if include_pw and src_omit_pw:
            raise KpinError(
                f"Bundle entry '{src_title}' does not contain a password "
                f"(export with --password to include it)"
            )
        props, attachments = _select_entry_payload(src, attrs, attaches, selective)
        for prop, _, _ in props:
            _validate_attr_key(prop, "bundle")
        omit_pw = src_omit_pw or (selective and not include_pw)
        if target_title in seen_targets:
            raise KpinError(f"Duplicate target entry title '{target_title}'")
        seen_targets.add(target_title)
        target_live = _titled(kp, target_title, live=True)
        if len(target_live) > 1:
            _one(target_live, target_title)
        dst_existing = target_live[0] if target_live else None
        if dst_existing is not None:
            for name, _ in attachments:
                matches = [a for a in dst_existing.attachments if a.filename == name]
                if len(matches) > 1:
                    raise KpinError(
                        f"{len(matches)} attachments on '{target_title}' are named '{name}'. "
                        f"Remove the duplicate in your KeePass client first."
                    )
                if matches:
                    _read_attachment_bytes(matches[0], target_title)
        plan.append((src, target_title, dst_existing, omit_pw, props, attachments))

    prefix = "[dry-run] " if args.dry_run else ""
    changed = False
    lines: list[str] = []

    for src, target_title, dst, omit_pw, props, attachments in plan:
        is_new = dst is None
        src_pw = "" if omit_pw else (src.password or "")

        if is_new:
            changed = True
            lines.append(f"{prefix}Created entry '{target_title}'")
            if not args.dry_run:
                dst = kp.add_entry(
                    kp.root_group, target_title, username="", password=src_pw
                )
            if not omit_pw and src_pw:
                lines.append(f"{prefix}Set password on '{target_title}'")
        elif not omit_pw:
            dst_pw = dst.password or ""
            if src_pw == dst_pw:
                lines.append(f"{prefix}Password unchanged on '{target_title}'")
            else:
                changed = True
                if not args.dry_run:
                    dst.password = src_pw
                verb = "Cleared" if not src_pw else "Set"
                lines.append(f"{prefix}{verb} password on '{target_title}'")

        for prop, src_val, src_prot in props:
            existed = False if is_new else (prop in dst.custom_properties)
            if existed and (dst.get_custom_property(prop) or "") == src_val:
                lines.append(f"{prefix}Unchanged {prop} on '{target_title}'")
            else:
                changed = True
                if not args.dry_run:
                    dst.set_custom_property(prop, src_val, protect=src_prot)
                verb = "Replaced" if existed else "Added"
                lines.append(f"{prefix}{verb} {prop} on '{target_title}'")

        for name, data in attachments:
            existing = (
                [] if is_new else [a for a in dst.attachments if a.filename == name]
            )
            if existing:
                if existing[0].binary == data:
                    lines.append(
                        f"{prefix}Unchanged attachment {name} on '{target_title}'"
                    )
                else:
                    changed = True
                    if not args.dry_run:
                        _set_attachment_bytes(kp, dst, name, data, existing=existing[0])
                    lines.append(
                        f"{prefix}Replaced attachment {name} on '{target_title}'"
                    )
            else:
                changed = True
                if not args.dry_run:
                    _set_attachment_bytes(kp, dst, name, data)
                lines.append(f"{prefix}Attached {name} to '{target_title}'")

    if changed and not args.dry_run:
        _save_db(kp, config.db)

    for line in lines:
        print(line)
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

Vault commands: init, link, config, status, env, run, validate, scan, export, import, restore, prune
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
    "link": cmd_link,
    "config": cmd_config,
    "status": cmd_status,
    "env": cmd_env,
    "run": cmd_run,
    "validate": cmd_validate,
    "scan": cmd_scan,
    "export": cmd_export,
    "import": cmd_import,
    "restore": cmd_restore,
    "prune": cmd_prune,
}


def build_parser() -> argparse.ArgumentParser:
    parser = _StrictParser(
        prog="kpin",
        description=__doc__,
        epilog=_TASKS,
        formatter_class=_HelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"kpin {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    def common(p, entry=True, suppress_default=False):
        kw = {"default": argparse.SUPPRESS} if suppress_default else {}
        p.add_argument("--project", help="project name (registry lookup)", **kw)
        p.add_argument(
            "--config", metavar="PATH", help="path to a .kpin config file", **kw
        )
        if entry:
            p.add_argument(
                "--entry", help="entry title (default: configured entry)", **kw
            )

    def add_cmd(parent, name: str, summary: str, *, epilog: str | None = None, aliases=()):
        kwargs = {
            "help": summary,
            "description": summary[:1].upper() + summary[1:] + ".",
            "formatter_class": _HelpFormatter,
        }
        if epilog:
            kwargs["epilog"] = epilog
        if aliases:
            kwargs["aliases"] = list(aliases)
        return parent.add_parser(name, **kwargs)

    p = add_cmd(
        sub,
        "add",
        "add an entry, or write/replace a value",
        epilog="Example: kpin add attribute KEY --entry prod",
    )
    common(p)
    add_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    ap = add_cmd(
        add_kind,
        "entry",
        "create an entry (refuses duplicates)",
        epilog="Example: kpin add entry prod",
    )
    common(ap, entry=False, suppress_default=True)
    ap.add_argument("title", metavar="TITLE", help="entry title")

    ap = add_cmd(
        add_kind,
        "attribute",
        "write or replace an attribute",
        aliases=["attr"],
        epilog="Example: kpin add attribute API_KEY --entry prod",
    )
    common(ap, suppress_default=True)
    ap.add_argument("key", metavar="KEY", help="attribute key")
    ap.add_argument(
        "--value", help="value on the command line (visible in shell history)"
    )
    ap.add_argument("--stdin", action="store_true", help="read value from stdin")

    ap = add_cmd(
        add_kind,
        "password",
        "write or replace the entry password",
        aliases=["pw"],
        epilog="Example: kpin add password --entry prod",
    )
    common(ap, suppress_default=True)
    ap.add_argument(
        "--value", help="value on the command line (visible in shell history)"
    )
    ap.add_argument("--stdin", action="store_true", help="read value from stdin")

    ap = add_cmd(
        add_kind,
        "attachment",
        "attach a file (replaces a same-named one)",
        aliases=["attach"],
        epilog="Example: kpin add attachment cert.pem --entry prod",
    )
    common(ap, suppress_default=True)
    ap.add_argument(
        "path", metavar="PATH", nargs="?", help="file to attach (omit to be prompted)"
    )
    ap.add_argument("--as", dest="as_name", metavar="NAME", help="stored filename")

    p = add_cmd(
        sub,
        "get",
        "reveal one value (human only)",
        epilog="Example: kpin get attribute KEY --entry prod",
    )
    common(p)
    get_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    gp = add_cmd(
        get_kind,
        "attribute",
        "print an attribute value",
        aliases=["attr"],
        epilog="Example: kpin get attribute API_KEY --entry prod",
    )
    common(gp, suppress_default=True)
    gp.add_argument("key", metavar="KEY", help="attribute key")

    gp = add_cmd(
        get_kind,
        "password",
        "print the entry password",
        aliases=["pw"],
        epilog="Example: kpin get password --entry prod",
    )
    common(gp, suppress_default=True)

    gp = add_cmd(
        get_kind,
        "attachment",
        "extract an attachment",
        aliases=["attach"],
        epilog="Example: kpin get attachment cert.pem --output ./certs/",
    )
    common(gp, suppress_default=True)
    gp.add_argument("name", metavar="NAME", help="stored attachment filename")
    gp.add_argument(
        "--output",
        help="write here (dir keeps stored name, or exact path); default: stdout",
    )

    p = add_cmd(
        sub,
        "list",
        "list names only (no values)",
        aliases=["ls"],
        epilog="Example: kpin list all --entry prod",
    )
    common(p)
    p.add_argument(
        "--bundle",
        metavar="BUNDLE",
        help="inspect an exported bundle file (.kdbx) instead of a project vault",
    )
    p.add_argument(
        "kind",
        nargs="?",
        metavar="<noun>",
        choices=[
            "entry",
            "entries",
            "attr",
            "attribute",
            "attributes",
            "attach",
            "attachment",
            "attachments",
            "project",
            "projects",
            "trash",
            "bin",
            "all",
        ],
        help="entries | attributes | attachments | projects | trash | all (default: entries)",
    )

    p = add_cmd(
        sub,
        "rm",
        "remove one exact thing",
        aliases=["remove", "del"],
        epilog="Example: kpin rm attribute KEY --entry prod",
    )
    common(p)
    rm_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    rp = add_cmd(
        rm_kind,
        "entry",
        "send an entry to the Recycle Bin",
        epilog="Example: kpin rm entry staging",
    )
    common(rp, entry=False, suppress_default=True)
    rp.add_argument("title", metavar="TITLE", help="entry title")
    rp.add_argument("--purge", action="store_true", help="delete permanently (no bin)")
    rp.add_argument(
        "--force", action="store_true", help="allow removing the configured entry"
    )

    rp = add_cmd(
        rm_kind,
        "attribute",
        "remove an attribute",
        aliases=["attr"],
        epilog="Example: kpin rm attribute API_KEY --entry prod",
    )
    common(rp, suppress_default=True)
    rp.add_argument("key", metavar="KEY", help="attribute key")

    rp = add_cmd(
        rm_kind,
        "attachment",
        "remove an attachment",
        aliases=["attach"],
        epilog="Example: kpin rm attachment cert.pem --entry prod",
    )
    common(rp, suppress_default=True)
    rp.add_argument("name", metavar="NAME", help="stored attachment filename")

    rp = add_cmd(
        rm_kind,
        "password",
        "not possible; explains",
        aliases=["pw"],
    )
    common(rp, suppress_default=True)

    p = add_cmd(
        sub,
        "mv",
        "rename an entry, attribute or attachment, or move items between entries",
        aliases=["rename"],
        epilog="Example: kpin mv attribute OLD NEW --entry prod",
    )
    common(p)
    mv_kind = p.add_subparsers(dest="kind", required=True, metavar="<noun>")

    mp = add_cmd(
        mv_kind,
        "entry",
        "rename an entry",
        epilog="Example: kpin mv entry staging prod",
    )
    common(mp, entry=False, suppress_default=True)
    mp.add_argument("old", metavar="OLD", help="current title")
    mp.add_argument("new", metavar="NEW", help="new title")
    mp.add_argument(
        "--force", action="store_true", help="allow renaming the configured entry"
    )

    mp = add_cmd(
        mv_kind,
        "attribute",
        "rename an attribute or move it to another entry",
        aliases=["attr"],
        epilog="Example: kpin mv attribute KEY --entry dev --to prod",
    )
    common(mp, suppress_default=True)
    mp.add_argument("old", metavar="OLD", help="current key")
    mp.add_argument(
        "new",
        nargs="?",
        metavar="NEW",
        help="new key (optional when --to is given)",
    )
    mp.add_argument(
        "--to",
        dest="to_entry",
        metavar="ENTRY",
        help="destination entry title (must already exist)",
    )

    mp = add_cmd(
        mv_kind,
        "attachment",
        "rename an attachment or move it to another entry",
        aliases=["attach"],
        epilog="Example: kpin mv attachment key.json --entry dev --to prod",
    )
    common(mp, suppress_default=True)
    mp.add_argument("old", metavar="OLD", help="current filename")
    mp.add_argument(
        "new",
        nargs="?",
        metavar="NEW",
        help="new filename (optional when --to is given)",
    )
    mp.add_argument(
        "--to",
        dest="to_entry",
        metavar="ENTRY",
        help="destination entry title (must already exist)",
    )

    mp = add_cmd(
        mv_kind,
        "password",
        "not possible; explains",
        aliases=["pw"],
    )
    common(mp, suppress_default=True)

    p = add_cmd(
        sub,
        "init",
        "create a new project vault",
        epilog="Example: kpin init --project my-app",
    )
    common(p, entry=False)

    p = add_cmd(
        sub,
        "link",
        "register an existing .kpin or connect an existing vault to this directory",
        epilog="Example: kpin link --project my-app",
    )
    p.add_argument("--project", help="project name (registry lookup or vault_dir)")
    p.add_argument("--db", help="path to an existing .kdbx database")
    p.add_argument("--keyfile", help="path to an existing .key keyfile")
    p.add_argument("--entry", help="entry title (default: configured or 'default')")
    p.add_argument(
        "--force",
        action="store_true",
        help="overwrite conflicting local .kpin or registry entry",
    )

    p = add_cmd(
        sub,
        "config",
        "get/set/show settings (git-config style)",
        epilog="Example: kpin config vault_dir ~/.kpin",
    )
    p.add_argument(
        "key",
        nargs="?",
        metavar="KEY",
        help="setting name (vault_dir, key_dir, clean_env_extra)",
    )
    p.add_argument("value", nargs="?", metavar="VALUE", help="new setting value")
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

    p = add_cmd(
        sub,
        "status",
        "show active vault",
        epilog="Example: kpin status --project my-app",
    )
    common(p, entry=False)

    p = add_cmd(
        sub,
        "env",
        "print all attributes as KEY=value (human only)",
        epilog="Example: kpin env --entry prod",
    )
    common(p)

    p = add_cmd(
        sub,
        "run",
        "run a command with secrets injected",
        epilog="Example: kpin run --entry prod -- ./deploy.sh",
    )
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
    p.add_argument(
        "cmd",
        nargs=argparse.REMAINDER,
        metavar="CMD",
        help="command and arguments (use -- before child flags)",
    )

    p = add_cmd(
        sub,
        "validate",
        "check required secrets are present",
        epilog="Example: kpin validate API_KEY --entry prod",
    )
    common(p)
    p.add_argument(
        "keys",
        nargs="*",
        metavar="KEY",
        help="required attribute keys (omit to check vault)",
    )

    p = add_cmd(
        sub,
        "scan",
        "audit the vault setup and shell history for secret sprawl",
        epilog="Example: kpin scan audit --project my-app",
    )
    common(p, entry=False)
    p.set_defaults(silent=False)
    scan_sub = p.add_subparsers(dest="scan_kind", metavar="<subcommand>")
    audit = add_cmd(
        scan_sub,
        "audit",
        "check vault/keyfile/.kpin/git hygiene (default)",
        epilog="Example: kpin scan audit --project my-app",
    )
    audit.add_argument("--silent", action="store_true", help="suppress SKIP lines")
    common(audit, entry=False, suppress_default=True)
    hist = add_cmd(
        scan_sub,
        "history",
        "check shell history for leaked values",
        epilog="Example: kpin scan history --shell zsh",
    )
    hist.add_argument(
        "--shell", choices=["bash", "zsh", "fish"], help="restrict to one shell"
    )
    common(hist, entry=False, suppress_default=True)

    def item_filters(target, verb: str, pw_action: str) -> None:
        target.add_argument(
            "--attr",
            dest="attrs",
            action="append",
            metavar="KEY",
            help=(
                f"attribute key to {verb} (repeatable; single entry only; "
                f"{pw_action} password unless --password)"
            ),
        )
        target.add_argument(
            "--attach",
            dest="attaches",
            action="append",
            metavar="NAME",
            help=(
                f"attachment filename to {verb} (repeatable; single entry only; "
                f"{pw_action} password unless --password)"
            ),
        )
        target.add_argument(
            "--password",
            action="store_true",
            help=(
                f"{verb} entry password when using --attr/--attach, "
                f"or {verb} only the password"
            ),
        )

    p = add_cmd(
        sub,
        "export",
        "export entries to a passphrase-encrypted KDBX bundle",
        epilog="Example: kpin export /tmp/prod.kdbx --entry prod",
    )
    p.add_argument("output", metavar="OUTPUT", help="bundle file path (.kdbx)")
    p.add_argument(
        "--entry",
        dest="entries",
        action="append",
        metavar="ENTRY",
        help="entry title to export (repeatable; default: configured entry)",
    )
    p.add_argument(
        "--all-entries",
        action="store_true",
        help="export all live entries in the vault",
    )
    item_filters(p, "export", "omits")
    p.add_argument(
        "--force", action="store_true", help="overwrite an existing output file"
    )
    common(p, entry=False)

    p = add_cmd(
        sub,
        "import",
        "import entries from a passphrase-encrypted KDBX bundle",
        epilog="Example: kpin import /tmp/prod.kdbx --project my-app --dry-run",
    )
    p.add_argument("bundle", metavar="BUNDLE", help="bundle file path (.kdbx)")
    p.add_argument(
        "--entry",
        dest="entries",
        action="append",
        metavar="ENTRY",
        help="entry title to import (repeatable; default: all live entries in bundle)",
    )
    p.add_argument(
        "--as",
        dest="as_name",
        metavar="TITLE",
        help="destination entry title (only valid when importing a single entry)",
    )
    item_filters(p, "import", "skips")
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="preview changes without modifying the target vault",
    )
    common(p, entry=False)

    p = add_cmd(
        sub,
        "restore",
        "restore a trashed entry from the Recycle Bin",
        epilog="Example: kpin restore staging",
    )
    p.add_argument("title", metavar="TITLE", help="entry title in the Recycle Bin")
    common(p, entry=False)

    p = add_cmd(
        sub,
        "prune",
        "permanently delete all entries in the Recycle Bin",
        epilog="Example: kpin prune --force",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="skip confirmation prompt",
    )
    common(p, entry=False)

    add_cmd(sub, "help", "show the task cheat sheet")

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
    if (
        command in ("add", "rm", "mv")
        and getattr(args, "kind", None) == "entry"
        and getattr(args, "entry", None) is not None
    ):
        print(
            f"kpin: error: --entry cannot be used with '{command} entry'",
            file=sys.stderr,
        )
        return 2
    if (
        command == "mv"
        and getattr(args, "kind", None) in ("attribute", "attachment")
        and getattr(args, "new", None) is None
        and getattr(args, "to_entry", None) is None
    ):
        print(
            f"kpin: error: NEW is required unless --to is provided ('mv {args.kind}')",
            file=sys.stderr,
        )
        return 2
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
