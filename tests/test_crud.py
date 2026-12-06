"""Tests for the v9 verb-noun surface: add/get/list/rm/mv over the four nouns."""

import json
import sys
from pathlib import Path

from pykeepass import PyKeePass, create_database

from kpin import cli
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


def test_verb_help_mentions_noun_flags_and_rm_error_omits_value_hint(isolated_env, mock_vault):
    assert "<command>" in run_cli(["--help"])["out"]
    assert "[<subcommand>]" in run_cli(["scan", "--help"])["out"]
    assert "[<noun>]" in run_cli(["list", "--help"])["out"]
    assert "--entry ENTRY" in run_cli(["export", "--help"])["out"]
    assert "--entry ENTRY" in run_cli(["import", "--help"])["out"]

    for verb in ("add", "get", "rm", "mv"):
        r = run_cli([verb, "--help"])
        assert r["rc"] == 0
        assert "--entry ENTRY" in r["out"]
        assert "--project PROJECT" in r["out"]
        assert "--config PATH" in r["out"]
        assert "Example:" in r["out"]

    for cmd in ("init", "link", "config", "list", "status", "env", "run", "validate", "scan", "export", "import"):
        r = run_cli([cmd, "--help"])
        assert r["rc"] == 0
        assert "Example:" in r["out"]
    for cmd in ("init", "config", "list", "export", "import", "scan", "scan audit"):
        assert "--config PATH" in run_cli([*cmd.split(), "--help"])["out"]

    r_err = run_cli(["rm", "entry", "dev", "attribute", "SOME_KEY", "--config", cfg_of(mock_vault)])
    assert r_err["rc"] == 2
    assert "--value" not in r_err["err"]


def test_shared_flags_work_before_noun_and_entry_rejected_on_entry_noun(
    isolated_env, mock_vault
):
    cfg = cfg_of(mock_vault)
    # Flag-before-noun works across add, get, rm, mv
    assert run_cli(["add", "--config", cfg, "--entry", "other", "attribute", "PRE_K", "--value", "V1"])["rc"] == 0
    r_get = run_cli(["get", "--config", cfg, "--entry", "other", "attribute", "PRE_K"])
    assert r_get["rc"] == 0 and r_get["out"].strip() == "V1"
    assert run_cli(["mv", "--config", cfg, "--entry", "other", "attribute", "PRE_K", "PRE_K2"])["rc"] == 0
    assert run_cli(["rm", "--config", cfg, "--entry", "other", "attribute", "PRE_K2"])["rc"] == 0

    # --entry before `add/rm/mv entry` is rejected cleanly (exit 2)
    for verb, args in (
        ("add", ["entry", "x"]),
        ("rm", ["entry", "other"]),
        ("mv", ["entry", "other", "other2"]),
    ):
        r_bad = run_cli([verb, "--config", cfg, "--entry", "default", *args])
        assert r_bad["rc"] == 2
        assert "--entry cannot be used" in r_bad["err"]


def test_all_help_screens_are_consistent_and_vault_free(isolated_env, monkeypatch):
    """Verify every command/subcommand --help exits 0 without a vault and renders uniform sections."""
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("NO_COLOR", "1")
    screens = [
        [],
        ["add"], ["add", "entry"], ["add", "attribute"], ["add", "password"], ["add", "attachment"],
        ["get"], ["get", "attribute"], ["get", "password"], ["get", "attachment"],
        ["list"],
        ["rm"], ["rm", "entry"], ["rm", "attribute"], ["rm", "attachment"], ["rm", "password"],
        ["mv"], ["mv", "entry"], ["mv", "attribute"], ["mv", "attachment"], ["mv", "password"],
        ["init"], ["link"], ["config"], ["status"], ["env"], ["run"], ["validate"],
        ["scan"], ["scan", "audit"], ["scan", "history"],
        ["export"], ["import"], ["restore"], ["prune"], ["help"],
    ]
    for argv in screens:
        r = run_cli([*argv, "--help"])
        assert r["rc"] == 0, f"{argv} --help failed: {r['err']}"
        out = r["out"].replace("optional arguments:", "options:")
        assert "usage: kpin" in out
        assert "options:" in out
        if argv not in ([], ["help"], ["rm", "password"], ["mv", "password"]):
            assert "Example:" in out


def test_invalid_choice_redacts_secret_tokens_on_subparsers(isolated_env, mock_vault):
    r1 = run_cli(["add", "S3CRET_NOUN", "API_KEY"])
    assert r1["rc"] == 2
    assert "S3CRET_NOUN" not in r1["err"] + r1["out"]
    assert "invalid choice: '***'" in r1["err"]
    assert "put the <noun> before flags" in r1["err"]

    r2 = run_cli(["list", "S3CRET_VAL"])
    assert r2["rc"] == 2
    assert "S3CRET_VAL" not in r2["err"] + r2["out"]
    assert "invalid choice: '***'" in r2["err"]

    # Single-quote values trigger double-quoted repr() in argparse
    for argv in (
        ["add", "s'ecret"],
        ["list", "s'ecret"],
        ["s'ecret"],
        ["scan", "s'ecret"],
        ["scan", "history", "--shell", "s'ecret"],
    ):
        rq = run_cli(argv)
        assert rq["rc"] == 2
        assert "s'ecret" not in rq["err"] + rq["out"]
        assert "invalid choice: '***'" in rq["err"]

    rmv = run_cli(["mv", "BAD'NOUN"])
    assert rmv["rc"] == 2 and "OLD NEW" in rmv["err"]

    # --flag=SECRET in unrecognized arguments and store_true flags
    for argv in (
        ["add", "--value=TOPSECRET", "attribute", "K"],
        ["add", "attribute", "K", "--val=TOPSECRET"],
        ["add", "attribute", "K", "--stdin=TOPSECRET"],
        ["run", "--password=TOPSECRET", "--", "echo"],
    ):
        rf = run_cli(argv)
        assert rf["rc"] == 2
        assert "TOPSECRET" not in rf["err"] + rf["out"]
        assert "***" in rf["err"]


def test_list_projects_shows_registry_and_missing_files_without_vault(
    isolated_env, mock_vault, tmp_path
):
    # Empty registry works with no local .kpin
    r_empty = run_cli(["list", "projects"])
    assert r_empty["rc"] == 0
    assert "No projects registered" in r_empty["out"]

    # Register one valid project and one broken project
    missing_db = tmp_path / "gone.kdbx"
    missing_kf = tmp_path / "gone.key"
    cli._save_registry(
        {
            "zeta": {
                "name": "zeta",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "default",
            },
            "alpha": {
                "name": "alpha",
                "db": str(missing_db),
                "keyfile": str(missing_kf),
                "entry": "default",
            },
            "bad_type": "not-a-dict",
            "blank_db": {
                "name": "blank_db",
                "db": "   ",
                "keyfile": str(mock_vault["keyfile"]),
            },
            "only_kf_missing": {
                "name": "only_kf_missing",
                "db": str(mock_vault["db"]),
                "keyfile": str(missing_kf),
            },
        }
    )

    r = run_cli(["ls", "project"])
    assert r["rc"] == 0
    lines = r["out"].splitlines()
    assert len(lines) == 5
    assert lines[0].startswith("alpha ") and "[missing db, missing keyfile]" in lines[0]
    assert lines[1].startswith("bad_type ") and "[invalid entry]" in lines[1]
    assert lines[2].startswith("blank_db ") and "<unset>" in lines[2] and "[missing db]" in lines[2]
    assert lines[3].startswith("only_kf_missing ") and "[missing keyfile]" in lines[3]
    assert lines[4].startswith("zeta ") and "[" not in lines[4]
    assert "MOCK_VAL" not in r["out"]

    # Scoped vault flags are rejected on `list projects`
    for flag in (["--project", "zeta"], ["--config", cfg_of(mock_vault)], ["--entry", "default"]):
        r_bad = run_cli(["list", "projects", *flag])
        assert r_bad["rc"] == 2
        assert "cannot be used" in r_bad["err"]

    # Corrupt projects.json errors cleanly
    cli.registry_file().write_text("{not-json", encoding="utf-8")
    r_corrupt = run_cli(["list", "projects"])
    assert r_corrupt["rc"] == 1 and "Invalid registry JSON" in r_corrupt["err"]


def test_list_trash_restore_and_prune_lifecycle(isolated_env, mock_vault, tmp_path):
    cfg = cfg_of(mock_vault)
    # Empty Recycle Bin
    assert run_cli(["list", "trash", "--config", cfg])["out"] == ""
    r_empty = run_cli(["prune", "--config", cfg])
    assert r_empty["rc"] == 0 and "already empty" in r_empty["out"]

    # Trash an entry with a secret and verify list trash / restore
    assert run_cli(["add", "attribute", "BIN_SECRET", "--value", "KEEP_SECRET", "--entry", "other", "--config", cfg])["rc"] == 0
    assert run_cli(["rm", "entry", "other", "--config", cfg])["rc"] == 0

    r_tr = run_cli(["ls", "bin", "--config", cfg])
    assert r_tr["rc"] == 0 and r_tr["out"].splitlines() == ["other"]
    assert "KEEP_SECRET" not in r_tr["out"]
    assert run_cli(["list", "trash", "--entry", "default", "--config", cfg])["rc"] == 2

    # Conflict guard: live entry with same title blocks restore
    assert run_cli(["add", "entry", "other", "--config", cfg])["rc"] == 0
    r_conf = run_cli(["restore", "other", "--config", cfg])
    assert r_conf["rc"] == 1 and "already exists" in r_conf["err"]

    # Purge conflicting live entry, then restore trashed `other`
    assert run_cli(["rm", "entry", "other", "--purge", "--config", cfg])["rc"] == 0
    r_res = run_cli(["restore", "other", "--config", cfg])
    assert r_res["rc"] == 0 and "Restored entry 'other'" in r_res["out"]
    assert "KEEP_SECRET" not in r_res["out"]
    assert run_cli(["get", "attribute", "BIN_SECRET", "--entry", "other", "--config", cfg])["out"].strip() == "KEEP_SECRET"
    assert run_cli(["list", "trash", "--config", cfg])["out"] == ""

    # Prune guards: non-TTY without --force refuses, TTY 'n' aborts, TTY 'y' and --force purge
    assert run_cli(["rm", "entry", "other", "--config", cfg])["rc"] == 0
    r_nontty = run_cli(["prune", "--config", cfg])
    assert r_nontty["rc"] == 1 and "--force" in r_nontty["err"]
    assert run_cli(["list", "trash", "--config", cfg])["out"].splitlines() == ["other"]

    r_abort = run_cli(["prune", "--config", cfg], input="n\n", stdin_tty=True)
    assert r_abort["rc"] == 1 and "Aborted" in r_abort["err"]
    assert run_cli(["list", "trash", "--config", cfg])["out"].splitlines() == ["other"]

    r_yes = run_cli(["prune", "--config", cfg], input="y\n", stdin_tty=True)
    assert r_yes["rc"] == 0 and "Purged 1 entry" in r_yes["out"]
    assert run_cli(["list", "trash", "--config", cfg])["out"] == ""
    assert "default" in run_cli(["list", "entries", "--config", cfg])["out"].splitlines()

    # Prune --force handles multiple entries non-interactively
    assert run_cli(["add", "entry", "t1", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "entry", "t2", "--config", cfg])["rc"] == 0
    assert run_cli(["rm", "entry", "t1", "--config", cfg])["rc"] == 0
    assert run_cli(["rm", "entry", "t2", "--config", cfg])["rc"] == 0
    r_force = run_cli(["prune", "--force", "--config", cfg])
    assert r_force["rc"] == 0 and "Purged 2 entries" in r_force["out"]
    assert run_cli(["list", "trash", "--config", cfg])["out"] == ""
    assert run_cli(["list", "entries", "--config", cfg])["out"].splitlines() == ["default"]

    # Restore error guards: missing, already active, duplicate trashed, subgroup + attachments
    assert "not found in the Recycle Bin" in run_cli(["restore", "nope", "--config", cfg])["err"]
    assert "already active" in run_cli(["restore", "default", "--config", cfg])["err"]

    kp = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    bin_group = kp.recyclebin_group or kp.add_group(kp.root_group, "Recycle Bin")
    sub_bin = kp.add_group(bin_group, "nested")
    e_sub = kp.add_entry(sub_bin, "nested_entry", username="", password="")
    bid = kp.add_binary(b"bin-bytes")
    e_sub.add_attachment(bid, "nested.txt")
    kp.add_entry(bin_group, "dup_bin", username="", password="", force_creation=True)
    kp.add_entry(bin_group, "dup_bin", username="", password="", force_creation=True)
    kp.save()

    r_dup_bin = run_cli(["restore", "dup_bin", "--config", cfg])
    assert r_dup_bin["rc"] == 1 and "2 trashed entries" in r_dup_bin["err"]

    assert run_cli(["restore", "nested_entry", "--config", cfg])["rc"] == 0
    out_nested = tmp_path / "nested.txt"
    assert run_cli(["get", "attachment", "nested.txt", "--output", str(out_nested), "--entry", "nested_entry", "--config", cfg])["rc"] == 0
    assert out_nested.read_bytes() == b"bin-bytes"

    # Prune leaves a live entry with the same title (and its attachment) intact
    kp = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    e_live_same = kp.add_entry(kp.root_group, "dup_bin", username="", password="")
    bid2 = kp.add_binary(b"live-bytes")
    e_live_same.add_attachment(bid2, "live.txt")
    kp.save()

    r_prune_same = run_cli(["prune", "--force", "--config", cfg])
    assert r_prune_same["rc"] == 0 and "Purged 2 entries" in r_prune_same["out"]
    assert "dup_bin" in run_cli(["list", "entries", "--config", cfg])["out"].splitlines()
    out_live = tmp_path / "live.txt"
    assert run_cli(["get", "attachment", "live.txt", "--output", str(out_live), "--entry", "dup_bin", "--config", cfg])["rc"] == 0
    assert out_live.read_bytes() == b"live-bytes"


def test_mv_attribute_and_attachment_to_another_entry(isolated_env, mock_vault, tmp_path):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "entry", "src_mv", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "entry", "dst_mv", "--config", cfg])["rc"] == 0

    kp = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    e_src = kp.find_entries(title="src_mv", first=True)
    e_src.set_custom_property("PROT_KEY", "prot-val", protect=True)
    e_src.set_custom_property("PLAIN_KEY", "plain-val", protect=False)
    e_src.set_custom_property("INPLACE_PROT", "inplace-val", protect=True)
    e_src.add_attachment(kp.add_binary(b"payload-a"), "a.json")
    e_src.add_attachment(kp.add_binary(b"payload-b"), "b.json")
    kp.save()
    binaries_before = len(PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"])).binaries)

    # In-place rename preserves Protected flag
    r_in = run_cli(["mv", "attribute", "INPLACE_PROT", "INPLACE_RENAMED", "--entry", "src_mv", "--config", cfg])
    assert r_in["rc"] == 0 and "Renamed INPLACE_PROT to INPLACE_RENAMED" in r_in["out"]

    # Move attribute keeping key name
    r_attr1 = run_cli(["mv", "attribute", "PROT_KEY", "--entry", "src_mv", "--to", "dst_mv", "--config", cfg])
    assert r_attr1["rc"] == 0
    assert "Moved PROT_KEY from 'src_mv' to 'dst_mv'" in r_attr1["out"]
    assert "prot-val" not in r_attr1["out"]

    # Move and rename attribute in one step
    r_attr2 = run_cli(["mv", "attribute", "PLAIN_KEY", "NEW_PLAIN", "--entry", "src_mv", "--to", "dst_mv", "--config", cfg])
    assert r_attr2["rc"] == 0
    assert "Moved PLAIN_KEY as NEW_PLAIN from 'src_mv' to 'dst_mv'" in r_attr2["out"]

    # Move attachment keeping name and move+rename another without duplicating binaries
    r_att1 = run_cli(["mv", "attachment", "a.json", "--entry", "src_mv", "--to", "dst_mv", "--config", cfg])
    assert r_att1["rc"] == 0
    assert "Moved attachment a.json from 'src_mv' to 'dst_mv'" in r_att1["out"]

    r_att2 = run_cli(["mv", "attachment", "b.json", "b2.json", "--entry", "src_mv", "--to", "dst_mv", "--config", cfg])
    assert r_att2["rc"] == 0
    assert "Moved attachment b.json as b2.json from 'src_mv' to 'dst_mv'" in r_att2["out"]

    # Moving to same entry without NEW is a clean no-op
    r_same = run_cli(["mv", "attribute", "INPLACE_RENAMED", "--entry", "src_mv", "--to", "src_mv", "--config", cfg])
    assert r_same["rc"] == 0 and "Unchanged INPLACE_RENAMED on 'src_mv'" in r_same["out"]

    kp2 = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    s2 = kp2.find_entries(title="src_mv", first=True)
    d2 = kp2.find_entries(title="dst_mv", first=True)
    assert "PROT_KEY" not in s2.custom_properties
    assert "PLAIN_KEY" not in s2.custom_properties
    assert s2.is_custom_property_protected("INPLACE_RENAMED") is True
    assert d2.get_custom_property("PROT_KEY") == "prot-val"
    assert d2.is_custom_property_protected("PROT_KEY") is True
    assert d2.get_custom_property("NEW_PLAIN") == "plain-val"
    assert d2.is_custom_property_protected("NEW_PLAIN") is False
    assert s2.attachments == []
    assert {a.filename: a.binary for a in d2.attachments} == {
        "a.json": b"payload-a",
        "b2.json": b"payload-b",
    }
    assert len(kp2.binaries) == binaries_before


def test_mv_to_error_guards(isolated_env, mock_vault):
    cfg = cfg_of(mock_vault)
    assert run_cli(["add", "entry", "dst_guard", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "entry", "trashed_dst", "--config", cfg])["rc"] == 0
    assert run_cli(["rm", "entry", "trashed_dst", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "attribute", "COLLIDE", "--value", "src", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "attribute", "COLLIDE", "--value", "dst", "--entry", "dst_guard", "--config", cfg])["rc"] == 0

    # Omitting NEW without --to exits 2 cleanly for attribute and attachment
    r_missing_new = run_cli(["mv", "attribute", "COLLIDE", "--config", cfg])
    assert r_missing_new["rc"] == 2 and "NEW is required" in r_missing_new["err"]
    r_missing_att_new = run_cli(["mv", "attachment", "x.json", "--config", cfg])
    assert r_missing_att_new["rc"] == 2 and "NEW is required" in r_missing_att_new["err"]

    # Missing, trashed, or empty --to destination errors cleanly without deleting source
    r_no_dst = run_cli(["mv", "attribute", "COLLIDE", "--to", "missing_entry", "--config", cfg])
    assert r_no_dst["rc"] == 1 and "not found" in r_no_dst["err"]

    r_trash_dst = run_cli(["mv", "attribute", "COLLIDE", "--to", "trashed_dst", "--config", cfg])
    assert r_trash_dst["rc"] == 1 and "Recycle Bin" in r_trash_dst["err"]

    r_empty_to = run_cli(["mv", "attribute", "COLLIDE", "--to", "  ", "--config", cfg])
    assert r_empty_to["rc"] == 1 and "Empty entry name" in r_empty_to["err"]

    # Collision on destination leaves both entries untouched
    r_col = run_cli(["mv", "attribute", "COLLIDE", "--to", "dst_guard", "--config", cfg])
    assert r_col["rc"] == 1 and "already exists" in r_col["err"]
    assert run_cli(["get", "attribute", "COLLIDE", "--config", cfg])["out"].strip() == "src"
    assert run_cli(["get", "attribute", "COLLIDE", "--entry", "dst_guard", "--config", cfg])["out"].strip() == "dst"

    # Reserved KeePass field names are rejected cleanly as KpinError (not AssertionError)
    r_res = run_cli(["mv", "attribute", "COLLIDE", "Password", "--config", cfg])
    assert r_res["rc"] == 1 and "Reserved KeePass" in r_res["err"]

    # Attachment collision, broken attachment binary, and duplicate dst --to guards
    kp = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    e_def = kp.find_entries(title="default", first=True)
    e_dst = kp.find_entries(title="dst_guard", first=True)
    e_def.add_attachment(kp.add_binary(b"s"), "dup.json")
    e_dst.add_attachment(kp.add_binary(b"d"), "dup.json")
    bad_att = e_def.add_attachment(kp.add_binary(b"x"), "broken.bin")
    bad_att.id = 999
    kp.add_entry(kp.root_group, "ambig_dst", username="", password="", force_creation=True)
    kp.add_entry(kp.root_group, "ambig_dst", username="", password="", force_creation=True)
    kp.save()

    r_att_col = run_cli(["mv", "attachment", "dup.json", "--to", "dst_guard", "--config", cfg])
    assert r_att_col["rc"] == 1 and "already exists" in r_att_col["err"]

    r_att_brk = run_cli(["mv", "attachment", "broken.bin", "--to", "dst_guard", "--config", cfg])
    assert r_att_brk["rc"] == 1 and "Broken attachment" in r_att_brk["err"]

    r_dup_dst = run_cli(["mv", "attribute", "COLLIDE", "--to", "ambig_dst", "--config", cfg])
    assert r_dup_dst["rc"] == 1 and "2 live entries" in r_dup_dst["err"]

    # --to rejected on mv entry and mv password
    assert run_cli(["mv", "entry", "dst_guard", "x", "--to", "default", "--config", cfg])["rc"] == 2
    assert run_cli(["mv", "password", "--to", "dst_guard", "--config", cfg])["rc"] == 2
