"""Tests for the v9 verb-noun surface: add/get/list/rm/mv over the four nouns."""

import json
import sys
from pathlib import Path

from pykeepass import PyKeePass, create_database

from tests.helpers import run_cli


def cfg_of(mock_vault):
    return str(mock_vault["home"] / "cfg.json")


def test_add_attribute_reports_added_replaced_unchanged(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["add", "attribute", "TOK", "--value", "v1", "--config", cfg])
    assert r["rc"] == 0 and "Added TOK" in r["out"]
    r = run_cli(["add", "attribute", "TOK", "--value", "v1", "--config", cfg])
    assert r["rc"] == 0 and "Unchanged TOK" in r["out"]
    r = run_cli(["add", "attribute", "TOK", "--value", "v2", "--config", cfg])
    assert r["rc"] == 0 and "Replaced TOK" in r["out"]
    assert run_cli(["get", "attribute", "TOK", "--config", cfg])["out"].strip() == "v2"


def test_add_attribute_never_prints_the_value(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    for _ in range(3):
        r = run_cli(["add", "attribute", "TOK", "--value", "s3cr3t-value", "--config", cfg])
        assert "s3cr3t-value" not in r["out"] + r["err"]


def test_add_password_reports_and_blank_password_reads_empty(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["add", "password", "--value", "pw-one", "--config", cfg])
    assert r["rc"] == 0 and "Set password" in r["out"]
    r = run_cli(["add", "password", "--value", "pw-one", "--config", cfg])
    assert "Password unchanged" in r["out"]
    r = run_cli(["add", "password", "--value", "", "--config", cfg])
    assert r["rc"] == 0
    r = run_cli(["get", "password", "--config", cfg])
    assert r["rc"] == 0 and r["out"] == "\n"


def test_add_entry_creates_empty_password_not_placeholder(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "entry", "fresh", "--config", cfg])["rc"] == 0
    r = run_cli(["get", "password", "--entry", "fresh", "--config", cfg])
    assert r["rc"] == 0
    assert r["out"] == "\n"
    assert "placeholder" not in r["out"]


def test_add_entry_duplicate_points_at_add_attribute(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["add", "entry", mock_vault["entry"], "--config", cfg])
    assert r["rc"] == 1
    assert "already exists" in r["err"]
    assert "kpin add attribute KEY --entry" in r["err"]


def test_add_attachment_reports_and_as_name(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    src = mock_vault["home"] / "payload.bin"
    src.write_bytes(b"payload-1")
    r = run_cli(["add", "attachment", str(src), "--config", cfg])
    assert r["rc"] == 0 and "Attached payload.bin" in r["out"]
    r = run_cli(["add", "attachment", str(src), "--config", cfg])
    assert "Unchanged attachment payload.bin" in r["out"]
    src.write_bytes(b"payload-2")
    r = run_cli(["add", "attachment", str(src), "--config", cfg])
    assert "Replaced attachment payload.bin" in r["out"]
    r = run_cli(["add", "attachment", str(src), "--as", "prod.bin", "--config", cfg])
    assert r["rc"] == 0 and "Attached prod.bin" in r["out"]
    names = run_cli(["list", "attachments", "--config", cfg])["out"].split()
    assert "prod.bin" in names


def test_add_attachment_rejects_unsafe_names(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    src = mock_vault["home"] / "payload.bin"
    src.write_bytes(b"x")
    for bad in ("../evil.bin", "sub/evil.bin", "..", "~/.ssh/id_rsa"):
        r = run_cli(["add", "attachment", str(src), "--as", bad, "--config", cfg])
        assert r["rc"] == 1, bad
        assert "Unsafe attachment name" in r["err"]


def test_add_attachment_without_path_non_interactive_errors(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["add", "attachment", "--config", cfg], input="")
    assert r["rc"] == 1
    assert "Missing PATH" in r["err"]


def test_rm_attribute_then_get_fails(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "attribute", "GONE", "--value", "s3cr3t-v", "--config", cfg])["rc"] == 0
    r = run_cli(["rm", "attribute", "GONE", "--config", cfg])
    assert r["rc"] == 0 and "Removed GONE" in r["out"]
    assert "s3cr3t-v" not in r["out"] + r["err"]
    r = run_cli(["get", "attribute", "GONE", "--config", cfg])
    assert r["rc"] == 1


def test_rm_password_is_refused_with_guidance(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["rm", "password", "--config", cfg])
    assert r["rc"] == 1
    assert 'kpin add password ""' in r["err"]


def test_rm_attachment(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["rm", "attachment", mock_vault["att_name"], "--config", cfg])
    assert r["rc"] == 0
    names = run_cli(["list", "attachments", "--config", cfg])["out"]
    assert mock_vault["att_name"] not in names


def test_rm_entry_trashes_hides_and_allows_recreation(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "entry", "temp", "--config", cfg])["rc"] == 0
    r = run_cli(["rm", "entry", "temp", "--config", cfg])
    assert r["rc"] == 0 and "Recycle Bin" in r["out"]
    assert "temp" not in run_cli(["list", "entries", "--config", cfg])["out"].split()
    r = run_cli(["get", "password", "--entry", "temp", "--config", cfg])
    assert r["rc"] == 1 and "Recycle Bin" in r["err"]
    # a trashed title does not block a new entry
    assert run_cli(["add", "entry", "temp", "--config", cfg])["rc"] == 0
    # purge removes the live one permanently
    assert run_cli(["rm", "entry", "temp", "--purge", "--config", cfg])["rc"] == 0
    assert "temp" not in run_cli(["list", "entries", "--config", cfg])["out"].split()
    # the earlier trashed copy is still purgable by title
    r = run_cli(["rm", "entry", "temp", "--purge", "--config", cfg])
    assert r["rc"] == 0 and "Purged" in r["out"]


def test_rm_entry_refuses_configured_default_without_force(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["rm", "entry", mock_vault["entry"], "--config", cfg])
    assert r["rc"] == 1
    assert "--force" in r["err"]
    assert run_cli(["get", "password", "--config", cfg])["rc"] == 0
    r = run_cli(["rm", "entry", mock_vault["entry"], "--force", "--config", cfg])
    assert r["rc"] == 0


def test_mv_entry_attribute_attachment(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "entry", "old", "--config", cfg])["rc"] == 0
    r = run_cli(["mv", "entry", "old", "new", "--config", cfg])
    assert r["rc"] == 0 and "Renamed entry 'old' to 'new'" in r["out"]
    assert "new" in run_cli(["list", "entries", "--config", cfg])["out"].split()

    assert run_cli(["add", "attribute", "A", "--value", "val", "--config", cfg])["rc"] == 0
    r = run_cli(["mv", "attribute", "A", "B", "--config", cfg])
    assert r["rc"] == 0
    assert run_cli(["get", "attribute", "B", "--config", cfg])["out"].strip() == "val"

    r = run_cli(
        ["mv", "attachment", mock_vault["att_name"], "renamed.json", "--config", cfg]
    )
    assert r["rc"] == 0
    names = run_cli(["list", "attachments", "--config", cfg])["out"]
    assert "renamed.json" in names and mock_vault["att_name"] not in names


def test_mv_collisions_are_refused(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "entry", "one", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "entry", "two", "--config", cfg])["rc"] == 0
    r = run_cli(["mv", "entry", "one", "two", "--config", cfg])
    assert r["rc"] == 1 and "already exists" in r["err"]

    assert run_cli(["add", "attribute", "K1", "--value", "v", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "attribute", "K2", "--value", "v", "--config", cfg])["rc"] == 0
    r = run_cli(["mv", "attribute", "K1", "K2", "--config", cfg])
    assert r["rc"] == 1 and "already exists" in r["err"]


def test_mv_configured_entry_needs_force(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["mv", "entry", mock_vault["entry"], "fresh-name", "--config", cfg])
    assert r["rc"] == 1 and "--force" in r["err"]


def test_legacy_commands_redirect_without_echoing_values(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    for old in (
        ["set", "attribute", "K", "TOPSECRET"],
        ["entry", "add", "x"],
        ["create", "entry", "x"],
    ):
        r = run_cli(old + ["--config", cfg])
        assert r["rc"] == 2, old
        assert "kpin" in r["err"]
        assert "TOPSECRET" not in r["err"]


def test_unknown_verb_hint(isolated_env, mock_vault):
    r = run_cli(["create", "entry", "x"])
    assert r["rc"] == 2
    assert "kpin add entry TITLE" in r["err"]


def test_aliases_work(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    src = mock_vault["home"] / "a.bin"
    src.write_bytes(b"a")
    assert run_cli(["add", "attr", "AL", "--value", "v", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "pw", "--value", "p", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "attach", str(src), "--config", cfg])["rc"] == 0
    assert "AL" in run_cli(["ls", "attr", "--config", cfg])["out"].split()
    assert run_cli(["get", "attr", "AL", "--config", cfg])["out"].strip() == "v"
    assert run_cli(["rm", "attr", "AL", "--config", cfg])["rc"] == 0
    assert run_cli(["remove", "attach", "a.bin", "--config", cfg])["rc"] == 0
    assert (
        run_cli(
            ["rename", "entry", mock_vault["entry"], "d2", "--force", "--config", cfg]
        )["rc"]
        == 0
    )


def test_bare_kpin_and_help_print_cheatsheet(isolated_env):
    r = run_cli([])
    assert r["rc"] == 0 and "kpin add attribute" in r["out"]
    r = run_cli(["help"])
    assert r["rc"] == 0 and "kpin rm attribute" in r["out"]


def _duplicate_title_vault(home: Path):
    db = home / "dup.kdbx"
    key = home / "dup.key"
    key.write_bytes(b"k" * 64)
    kp = create_database(str(db), keyfile=str(key))
    kp.add_entry(kp.root_group, "dup", username="u", password="1")
    kp.add_entry(
        kp.root_group, "dup", username="u", password="2", force_creation=True
    )
    kp.save()
    cfg = home / "dup.json"
    cfg.write_text(
        json.dumps({"name": "dup", "db": str(db), "keyfile": str(key), "entry": "dup"})
    )
    return str(cfg)


def test_duplicate_live_titles_are_an_error(isolated_env, mock_vault):
    cfg = _duplicate_title_vault(mock_vault["home"])
    r = run_cli(["get", "password", "--config", cfg])
    assert r["rc"] == 1
    assert "2 live entries" in r["err"]


def test_duplicate_attachment_names_are_an_error(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    kp = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    entry = kp.find_entries(title=mock_vault["entry"], first=True)
    entry.add_attachment(kp.add_binary(b"one"), "dup.bin")
    entry.add_attachment(kp.add_binary(b"two"), "dup.bin")
    kp.save()
    r = run_cli(["get", "attachment", "dup.bin", "--config", cfg])
    assert r["rc"] == 1
    assert "2 attachments" in r["err"]


def test_stored_attachment_name_with_traversal_is_refused(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    kp = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    entry = kp.find_entries(title=mock_vault["entry"], first=True)
    entry.add_attachment(kp.add_binary(b"x"), "../escape.bin")
    kp.save()
    out = mock_vault["home"] / "outdir"
    r = run_cli(
        ["get", "attachment", "../escape.bin", "--output", str(out), "--config", cfg]
    )
    assert r["rc"] == 1
    assert "Unsafe attachment name" in r["err"]
    assert not (mock_vault["home"] / "escape.bin").exists()


def test_stdin_closed_is_an_error_not_a_crash(isolated_env, mock_vault, monkeypatch):
    cfg = cfg_of(mock_vault)
    monkeypatch.setattr("kpin.cli.sys.stdin", None)
    r = run_cli(["add", "attribute", "K", "--stdin", "--config", cfg])
    assert r["rc"] == 1
    assert "No stdin" in r["err"]
    assert "Traceback" not in r["err"]


def test_stdin_with_lone_surrogates_is_refused(isolated_env, mock_vault):
    """POSIX stdin decodes bad bytes to surrogates without raising."""
    cfg = cfg_of(mock_vault)
    r = run_cli(
        ["add", "attribute", "K", "--stdin", "--config", cfg], input="\udcff\udcfe\n"
    )
    assert r["rc"] == 1
    assert "not valid UTF-8" in r["err"]
    assert "Traceback" not in r["err"]
    assert run_cli(["get", "attribute", "K", "--config", cfg])["rc"] == 1


def test_empty_entry_flag_does_not_fall_back_to_default(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["get", "password", "--entry", "", "--config", cfg])
    assert r["rc"] == 1
    assert "Empty entry name" in r["err"]


def test_empty_as_name_is_rejected(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    src = mock_vault["home"] / "f.bin"
    src.write_bytes(b"x")
    r = run_cli(["add", "attachment", str(src), "--as", "", "--config", cfg])
    assert r["rc"] == 1
    assert "Unsafe attachment name" in r["err"]


def test_mv_same_name_reports_unchanged(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "attribute", "SAME", "--value", "v", "--config", cfg])["rc"] == 0
    r = run_cli(["mv", "attribute", "SAME", "SAME", "--config", cfg])
    assert r["rc"] == 0 and "Unchanged SAME" in r["out"]
    r = run_cli(
        ["mv", "attachment", mock_vault["att_name"], mock_vault["att_name"],
         "--config", cfg]
    )
    assert r["rc"] == 0 and "Unchanged attachment" in r["out"]


def test_stray_value_argument_is_redacted(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["add", "attribute", "K", "TOPSECRET", "--config", cfg])
    assert r["rc"] == 2
    assert "TOPSECRET" not in r["err"] + r["out"]
    assert "***" in r["err"]
    assert "--value" in r["err"]


def test_mv_missing_attribute_same_name_is_not_unchanged(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    r = run_cli(["mv", "attribute", "NOPE", "NOPE", "--config", cfg])
    assert r["rc"] == 1
    assert "not found" in r["err"]
