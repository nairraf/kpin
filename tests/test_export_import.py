import os
import stat
from pathlib import Path

import pytest
from pykeepass import PyKeePass, create_database

from kpin import cli
from tests.helpers import run_cli


def _make_target_vault(tmp_path: Path, name: str = "target") -> dict:
    vault_dir = tmp_path / f"{name}_vault"
    vault_dir.mkdir()
    keyfile = vault_dir / f"{name}.key"
    keyfile.write_bytes(os.urandom(64))
    keyfile.chmod(0o600)
    db = vault_dir / f"{name}.kdbx"
    kp = create_database(str(db), keyfile=str(keyfile))
    kp.database_name = name
    kp.add_entry(
        kp.root_group,
        "default",
        username="keep-user",
        password="",
        url="https://example.invalid",
        notes="keep-notes",
    )
    kp.save()

    cfg = tmp_path / f"{name}_cfg.json"
    cfg.write_text(
        f'{{"name": "{name}", "db": "{db}", "keyfile": "{keyfile}", "entry": "default"}}'
    )
    return {"db": db, "keyfile": keyfile, "cfg": str(cfg)}


def _mock_prompts(monkeypatch, responses: list[str]):
    it = iter(responses)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(it))


def test_export_and_import_default_entry_roundtrip(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    src_cfg = str(mock_vault["cfg_file"])
    # Mark one custom property protected on source to verify preservation
    kp_src = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    e_src = kp_src.find_entries(title="default", first=True)
    e_src.set_custom_property("MOCK_PROTECTED", "PROT_VAL", protect=True)
    kp_src.save()

    dst = _make_target_vault(tmp_path)
    bundle = tmp_path / "out" / "bundle.kdbx"

    _mock_prompts(monkeypatch, ["transfer-pw", "transfer-pw"])
    r_exp = run_cli(["export", str(bundle), "--config", src_cfg], stdin_tty=True)
    assert r_exp["rc"] == 0, r_exp["err"]
    assert bundle.is_file()
    if os.name != "nt":
        assert stat.S_IMODE(bundle.stat().st_mode) == 0o600
    assert "Exported 1 entry (4 attributes, 2 attachments)" in r_exp["out"]
    for needle in ("MOCK_VAL", "PROT_VAL", "tok-12345", "transfer-pw", "placeholder"):
        assert needle not in r_exp["out"] and needle not in r_exp["err"]

    _mock_prompts(monkeypatch, ["transfer-pw"])
    r_imp = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_imp["rc"] == 0, r_imp["err"]
    assert "Set password on 'default'" in r_imp["out"]
    assert "Added MOCK_SECRET on 'default'" in r_imp["out"]
    assert "Attached mock.json to 'default'" in r_imp["out"]
    for needle in ("MOCK_VAL", "PROT_VAL", "tok-12345", "transfer-pw", "placeholder"):
        assert needle not in r_imp["out"] and needle not in r_imp["err"]

    # Verify target vault contents using target keyfile (not source keyfile)
    assert run_cli(["get", "password", "--config", dst["cfg"]])["out"].strip() == "placeholder"
    assert run_cli(["get", "attribute", "MOCK_SECRET", "--config", dst["cfg"]])["out"].strip() == "MOCK_VAL"
    assert run_cli(["get", "attribute", "MOCK_EMPTY", "--config", dst["cfg"]])["out"].rstrip("\n") == ""
    kp_dst = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    e_dst = kp_dst.find_entries(title="default", first=True)
    assert e_dst.get_custom_property("MOCK_PROTECTED") == "PROT_VAL"
    assert e_dst.is_custom_property_protected("MOCK_PROTECTED") is True

    out_att = tmp_path / "extracted.json"
    r_att = run_cli(["get", "attachment", "mock.json", "--output", str(out_att), "--config", dst["cfg"]])
    assert r_att["rc"] == 0
    assert out_att.read_bytes() == mock_vault["att_bytes"]


def test_export_selective_entries_dedupe_and_empty_vault(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    src_cfg = str(mock_vault["cfg_file"])
    bundle = tmp_path / "sel.kdbx"
    _mock_prompts(monkeypatch, ["pw", "pw"])
    r = run_cli(
        [
            "export",
            str(bundle),
            "--entry",
            "other",
            "--entry",
            "other",
            "--entry",
            "default",
            "--config",
            src_cfg,
        ],
        stdin_tty=True,
    )
    assert r["rc"] == 0, r["err"]
    assert "Exported 2 entries" in r["out"]
    kp_b = PyKeePass(str(bundle), password="pw")
    assert [e.title for e in kp_b.entries] == ["other", "default"]

    # Missing/empty --entry rejected before prompt
    assert run_cli(["export", str(tmp_path / "bad.kdbx"), "--entry", "", "--config", src_cfg], stdin_tty=True)["rc"] == 1
    assert run_cli(["export", str(tmp_path / "bad2.kdbx"), "--entry", "nope", "--config", src_cfg], stdin_tty=True)["rc"] == 1

    # --all-entries on vault with 0 live entries fails
    empty_dst = _make_target_vault(tmp_path, name="empty")
    assert run_cli(["rm", "entry", "default", "--force", "--config", empty_dst["cfg"]])["rc"] == 0
    r_empty = run_cli(["export", str(tmp_path / "none.kdbx"), "--all-entries", "--config", empty_dst["cfg"]], stdin_tty=True)
    assert r_empty["rc"] == 1
    assert "No live entries" in r_empty["err"]


def test_export_all_entries_skips_trashed_and_import_preserves_target_metadata(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    src_cfg = str(mock_vault["cfg_file"])
    assert run_cli(["add", "entry", "trashed_one", "--config", src_cfg])["rc"] == 0
    assert run_cli(["add", "attribute", "DEAD", "--value", "nope", "--entry", "trashed_one", "--config", src_cfg])["rc"] == 0
    assert run_cli(["rm", "entry", "trashed_one", "--config", src_cfg])["rc"] == 0

    dst = _make_target_vault(tmp_path)
    assert run_cli(["add", "attribute", "LOCAL_ONLY", "--value", "keep-me", "--config", dst["cfg"]])["rc"] == 0
    extra_file = tmp_path / "local.txt"
    extra_file.write_text("local-cert")
    assert run_cli(["add", "attachment", str(extra_file), "--config", dst["cfg"]])["rc"] == 0

    bundle = tmp_path / "all.kdbx"
    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    r_exp = run_cli(["export", str(bundle), "--all-entries", "--config", src_cfg], stdin_tty=True)
    assert r_exp["rc"] == 0, r_exp["err"]
    assert "Exported 2 entries" in r_exp["out"]

    _mock_prompts(monkeypatch, ["pw1"])
    r_imp = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_imp["rc"] == 0, r_imp["err"]
    assert "Created entry 'other'" in r_imp["out"]

    ls = run_cli(["list", "entries", "--config", dst["cfg"]])["out"].splitlines()
    assert set(ls) == {"default", "other"}

    # Target-only attribute, attachment, username, url, and notes preserved
    assert run_cli(["get", "attribute", "LOCAL_ONLY", "--config", dst["cfg"]])["out"].strip() == "keep-me"
    out_local = tmp_path / "local_out.txt"
    assert run_cli(["get", "attachment", "local.txt", "--output", str(out_local), "--config", dst["cfg"]])["rc"] == 0
    assert out_local.read_text() == "local-cert"
    kp_dst = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    e_dst = kp_dst.find_entries(title="default", first=True)
    assert e_dst.username == "keep-user"
    assert e_dst.url == "https://example.invalid"
    assert e_dst.notes == "keep-notes"


def test_import_upsert_unchanged_skips_save_and_replaces_safely(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    src_cfg = str(mock_vault["cfg_file"])
    dst = _make_target_vault(tmp_path)
    bundle = tmp_path / "b.kdbx"

    _mock_prompts(monkeypatch, ["pw", "pw"])
    assert run_cli(["export", str(bundle), "--config", src_cfg], stdin_tty=True)["rc"] == 0

    _mock_prompts(monkeypatch, ["pw"])
    assert run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)["rc"] == 0

    # Re-import identical bundle -> all unchanged and target .kdbx is not rewritten
    before_unchanged = dst["db"].read_bytes()
    _mock_prompts(monkeypatch, ["pw"])
    r_same = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_same["rc"] == 0
    assert "Password unchanged on 'default'" in r_same["out"]
    assert "Unchanged MOCK_SECRET on 'default'" in r_same["out"]
    assert "Unchanged attachment mock.json on 'default'" in r_same["out"]
    assert dst["db"].read_bytes() == before_unchanged

    # Mutate source and export with --force
    assert run_cli(["add", "attribute", "MOCK_SECRET", "--value", "NEW_VAL", "--config", src_cfg])["rc"] == 0
    assert run_cli(["add", "password", "--value", "", "--config", src_cfg])["rc"] == 0
    new_att = tmp_path / "mock.json"
    new_att.write_bytes(b'{"client": "updated"}')
    assert run_cli(["add", "attachment", str(new_att), "--config", src_cfg])["rc"] == 0

    _mock_prompts(monkeypatch, ["pw", "pw"])
    assert run_cli(["export", str(bundle), "--force", "--config", src_cfg], stdin_tty=True)["rc"] == 0

    before_dry = dst["db"].read_bytes()
    _mock_prompts(monkeypatch, ["pw"])
    r_dry = run_cli(["import", str(bundle), "--dry-run", "--config", dst["cfg"]], stdin_tty=True)
    assert r_dry["rc"] == 0
    assert "[dry-run] Cleared password on 'default'" in r_dry["out"]
    assert "[dry-run] Replaced MOCK_SECRET on 'default'" in r_dry["out"]
    assert "[dry-run] Replaced attachment mock.json on 'default'" in r_dry["out"]
    assert "NEW_VAL" not in r_dry["out"] and "NEW_VAL" not in r_dry["err"]
    assert dst["db"].read_bytes() == before_dry

    # Real import applies updates and preserves sibling attachment binary references
    _mock_prompts(monkeypatch, ["pw"])
    r_real = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_real["rc"] == 0
    assert run_cli(["get", "attribute", "MOCK_SECRET", "--config", dst["cfg"]])["out"].strip() == "NEW_VAL"
    assert run_cli(["get", "password", "--config", dst["cfg"]])["out"].rstrip("\n") == ""
    out_pem = tmp_path / "out.pem"
    assert run_cli(["get", "attachment", "mock.pem", "--output", str(out_pem), "--config", dst["cfg"]])["rc"] == 0
    assert out_pem.read_bytes() == mock_vault["att_bytes2"]


def test_import_trashed_target_entry_creates_new_live_entry(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    src_cfg = str(mock_vault["cfg_file"])
    dst = _make_target_vault(tmp_path)
    assert run_cli(["add", "entry", "other", "--config", dst["cfg"]])["rc"] == 0
    assert run_cli(["rm", "entry", "other", "--config", dst["cfg"]])["rc"] == 0

    bundle = tmp_path / "other.kdbx"
    _mock_prompts(monkeypatch, ["pw", "pw"])
    assert run_cli(["export", str(bundle), "--entry", "other", "--config", src_cfg], stdin_tty=True)["rc"] == 0

    _mock_prompts(monkeypatch, ["pw"])
    r_imp = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_imp["rc"] == 0, r_imp["err"]
    assert "Created entry 'other'" in r_imp["out"]
    assert run_cli(["get", "attribute", "MOCK_OTHER", "--entry", "other", "--config", dst["cfg"]])["out"].strip() == "OTHER_VAL"

    kp_dst = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    trashed = [e for e in kp_dst.entries if e.title == "other" and cli._is_trashed(kp_dst, e)]
    assert len(trashed) == 1


def test_import_as_and_selective_entry(isolated_env, mock_vault, tmp_path, monkeypatch):
    src_cfg = str(mock_vault["cfg_file"])
    dst = _make_target_vault(tmp_path)
    bundle = tmp_path / "multi.kdbx"

    _mock_prompts(monkeypatch, ["pw", "pw"])
    assert run_cli(["export", str(bundle), "--all-entries", "--config", src_cfg], stdin_tty=True)["rc"] == 0

    # --as with multiple explicit --entry flags rejected before prompt
    assert run_cli(
        ["import", str(bundle), "--entry", "default", "--entry", "other", "--as", "prod", "--config", dst["cfg"]],
        stdin_tty=True,
    )["rc"] == 1
    assert run_cli(["import", str(bundle), "--as", "", "--config", dst["cfg"]], stdin_tty=True)["rc"] == 1
    assert run_cli(["import", str(bundle), "--as", "bad\x00title", "--config", dst["cfg"]], stdin_tty=True)["rc"] == 1

    # --as with multiple entries in bundle fails after decryption
    _mock_prompts(monkeypatch, ["pw"])
    r_bad = run_cli(["import", str(bundle), "--as", "prod", "--config", dst["cfg"]], stdin_tty=True)
    assert r_bad["rc"] == 1
    assert "--as" in r_bad["err"]

    # --entry + --as imports single entry under new title
    _mock_prompts(monkeypatch, ["pw"])
    r_ok = run_cli(
        ["import", str(bundle), "--entry", "other", "--as", "prod", "--config", dst["cfg"]],
        stdin_tty=True,
    )
    assert r_ok["rc"] == 0, r_ok["err"]
    assert "Created entry 'prod'" in r_ok["out"]
    assert run_cli(["get", "attribute", "MOCK_OTHER", "--entry", "prod", "--config", dst["cfg"]])["out"].strip() == "OTHER_VAL"


def test_export_and_import_guards_and_error_cases(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    src_cfg = str(mock_vault["cfg_file"])
    dst = _make_target_vault(tmp_path)

    # Non-TTY refused before reading/prompting
    r_tty = run_cli(["export", str(tmp_path / "x.kdbx"), "--config", src_cfg])
    assert r_tty["rc"] == 1
    assert "interactive terminal" in r_tty["err"]

    # Empty/whitespace/directory targets refused
    assert run_cli(["export", "   ", "--config", src_cfg], stdin_tty=True)["rc"] == 1
    r_dir_slash = run_cli(["export", str(tmp_path) + "/", "--config", src_cfg], stdin_tty=True)
    assert r_dir_slash["rc"] == 1 and "directory" in r_dir_slash["err"]
    r_dir_plain = run_cli(["export", str(tmp_path), "--config", src_cfg], stdin_tty=True)
    assert r_dir_plain["rc"] == 1 and "directory" in r_dir_plain["err"]

    # Existing file refused without --force
    existing = tmp_path / "existing.kdbx"
    existing.write_bytes(b"keep")
    r_exists = run_cli(["export", str(existing), "--config", src_cfg], stdin_tty=True)
    assert r_exists["rc"] == 1 and "--force" in r_exists["err"]
    assert existing.read_bytes() == b"keep"

    # Both --entry and --all-entries refused
    assert run_cli(
        ["export", str(tmp_path / "z.kdbx"), "--entry", "default", "--all-entries", "--config", src_cfg],
        stdin_tty=True,
    )["rc"] == 1

    # Passphrase mismatch / empty saves nothing
    out_mismatch = tmp_path / "mismatch.kdbx"
    _mock_prompts(monkeypatch, ["a", "b"])
    assert run_cli(["export", str(out_mismatch), "--config", src_cfg], stdin_tty=True)["rc"] == 1
    assert not out_mismatch.exists()

    _mock_prompts(monkeypatch, ["", ""])
    assert run_cli(["export", str(out_mismatch), "--config", src_cfg], stdin_tty=True)["rc"] == 1
    assert not out_mismatch.exists()

    # Build a valid bundle for import error checks
    bundle = tmp_path / "ok.kdbx"
    _mock_prompts(monkeypatch, ["right-pw", "right-pw"])
    assert run_cli(["export", str(bundle), "--config", src_cfg], stdin_tty=True)["rc"] == 0

    # Import non-TTY, missing file, directory, empty passphrase, wrong passphrase, corrupt/empty bundle
    assert run_cli(["import", str(bundle), "--config", dst["cfg"]])["rc"] == 1
    assert run_cli(["import", str(tmp_path / "missing.kdbx"), "--config", dst["cfg"]], stdin_tty=True)["rc"] == 1
    assert run_cli(["import", str(tmp_path), "--config", dst["cfg"]], stdin_tty=True)["rc"] == 1

    _mock_prompts(monkeypatch, [""])
    assert run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)["rc"] == 1

    _mock_prompts(monkeypatch, ["wrong-pw"])
    r_wrong = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_wrong["rc"] == 1
    assert "Failed to open bundle" in r_wrong["err"]
    assert "wrong-pw" not in r_wrong["err"]

    corrupt = tmp_path / "corrupt.kdbx"
    corrupt.write_bytes(b"not-a-kdbx-file")
    _mock_prompts(monkeypatch, ["pw"])
    r_corrupt = run_cli(["import", str(corrupt), "--config", dst["cfg"]], stdin_tty=True)
    assert r_corrupt["rc"] == 1 and "Failed to open bundle" in r_corrupt["err"]

    empty_file = tmp_path / "zero.kdbx"
    empty_file.write_bytes(b"")
    _mock_prompts(monkeypatch, ["pw"])
    r_zero = run_cli(["import", str(empty_file), "--config", dst["cfg"]], stdin_tty=True)
    assert r_zero["rc"] == 1 and "Failed to open bundle" in r_zero["err"]

    # Bundle with 0 live entries, missing/trashed --entry, duplicate live titles
    no_live = tmp_path / "nolive.kdbx"
    kp_nl = create_database(str(no_live), password="pw")
    e_nl = kp_nl.add_entry(kp_nl.root_group, "binned", username="", password="p")
    kp_nl.trash_entry(e_nl)
    kp_nl.save()

    _mock_prompts(monkeypatch, ["pw"])
    assert run_cli(["import", str(no_live), "--config", dst["cfg"]], stdin_tty=True)["rc"] == 1
    _mock_prompts(monkeypatch, ["pw"])
    r_tr = run_cli(["import", str(no_live), "--entry", "binned", "--config", dst["cfg"]], stdin_tty=True)
    assert r_tr["rc"] == 1 and "Recycle Bin" in r_tr["err"]
    _mock_prompts(monkeypatch, ["pw"])
    assert run_cli(["import", str(bundle), "--entry", "missing", "--config", dst["cfg"]], stdin_tty=True)["rc"] == 1

    # Duplicate live titles in bundle
    dup_bundle = tmp_path / "dup.kdbx"
    kp_dup = create_database(str(dup_bundle), password="pw")
    kp_dup.add_entry(kp_dup.root_group, "same", username="", password="1")
    kp_dup.add_entry(
        kp_dup.root_group, "same", username="", password="2", force_creation=True
    )
    kp_dup.save()
    _mock_prompts(monkeypatch, ["pw"])
    r_dup = run_cli(["import", str(dup_bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_dup["rc"] == 1 and "Duplicate live entries" in r_dup["err"]

    # Unsafe attachment name inside a crafted bundle rejected before target mutation
    bad_bundle = tmp_path / "bad_att.kdbx"
    kp_bad = create_database(str(bad_bundle), password="pw")
    e_bad = kp_bad.add_entry(kp_bad.root_group, "evil", username="", password="p")
    bid = kp_bad.add_binary(b"x")
    e_bad.add_attachment(bid, "../escape.txt")
    kp_bad.save()

    _mock_prompts(monkeypatch, ["pw"])
    r_evil = run_cli(["import", str(bad_bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_evil["rc"] == 1
    assert "Unsafe attachment name" in r_evil["err"]
    assert "evil" not in run_cli(["list", "entries", "--config", dst["cfg"]])["out"].splitlines()


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlinks")
def test_export_refuses_symlinks(isolated_env, mock_vault, tmp_path):
    src_cfg = str(mock_vault["cfg_file"])
    existing = tmp_path / "existing.kdbx"
    existing.write_bytes(b"keep")
    existing_dir = tmp_path / "real_dir"
    existing_dir.mkdir()

    for name, target in (
        ("sym_file.kdbx", existing),
        ("sym_dir.kdbx", existing_dir),
        ("dangling.kdbx", tmp_path / "nonexistent.kdbx"),
    ):
        sym = tmp_path / name
        sym.symlink_to(target)
        r = run_cli(["export", str(sym), "--force", "--config", src_cfg], stdin_tty=True)
        assert r["rc"] == 1
        assert "symlink" in r["err"]
    assert existing.read_bytes() == b"keep"


def test_import_rejects_duplicate_target_entries_attachments_and_broken_binary(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    src_cfg = str(mock_vault["cfg_file"])
    bundle = tmp_path / "b.kdbx"
    _mock_prompts(monkeypatch, ["pw", "pw"])
    assert run_cli(["export", str(bundle), "--config", src_cfg], stdin_tty=True)["rc"] == 0

    # Duplicate live entry on target
    dst_dup_entry = _make_target_vault(tmp_path, name="dup_entry")
    kp_de = PyKeePass(str(dst_dup_entry["db"]), keyfile=str(dst_dup_entry["keyfile"]))
    kp_de.add_entry(
        kp_de.root_group, "default", username="", password="", force_creation=True
    )
    kp_de.save()
    _mock_prompts(monkeypatch, ["pw"])
    r_de = run_cli(["import", str(bundle), "--config", dst_dup_entry["cfg"]], stdin_tty=True)
    assert r_de["rc"] == 1 and "2 live entries" in r_de["err"]

    # Duplicate attachment name on target entry
    dst_dup_att = _make_target_vault(tmp_path, name="dup_att")
    kp_da = PyKeePass(str(dst_dup_att["db"]), keyfile=str(dst_dup_att["keyfile"]))
    e_da = kp_da.find_entries(title="default", first=True)
    b1 = kp_da.add_binary(b"a")
    b2 = kp_da.add_binary(b"b")
    e_da.add_attachment(b1, "mock.json")
    e_da.add_attachment(b2, "mock.json")
    kp_da.save()
    _mock_prompts(monkeypatch, ["pw"])
    r_da = run_cli(["import", str(bundle), "--config", dst_dup_att["cfg"]], stdin_tty=True)
    assert r_da["rc"] == 1 and "2 attachments" in r_da["err"]

    # Broken attachment binary ref on source raises KpinError cleanly
    broken = tmp_path / "broken.kdbx"
    kp_brk = create_database(str(broken), password="pw")
    e_brk = kp_brk.add_entry(kp_brk.root_group, "broken", username="", password="p")
    bid = kp_brk.add_binary(b"x")
    att_brk = e_brk.add_attachment(bid, "broken.bin")
    att_brk.id = 99
    kp_brk.save()

    _mock_prompts(monkeypatch, ["pw"])
    r_brk = run_cli(["import", str(broken), "--config", _make_target_vault(tmp_path, name="brk_dst")["cfg"]], stdin_tty=True)
    assert r_brk["rc"] == 1
    assert "Broken attachment" in r_brk["err"]

    # Hostile bundle entry title with XML-valid control characters (DEL / newline) rejected
    ctrl_bundle = tmp_path / "ctrl.kdbx"
    kp_ctrl = create_database(str(ctrl_bundle), password="pw")
    kp_ctrl.add_entry(kp_ctrl.root_group, "bad\x7ftitle\nline", username="", password="p")
    kp_ctrl.save()

    ctrl_dst = _make_target_vault(tmp_path, name="ctrl_dst")
    _mock_prompts(monkeypatch, ["pw"])
    r_ctrl = run_cli(["import", str(ctrl_bundle), "--config", ctrl_dst["cfg"]], stdin_tty=True)
    assert r_ctrl["rc"] == 1
    assert "Invalid characters" in r_ctrl["err"]
    assert "\x7f" not in r_ctrl["out"] + r_ctrl["err"]
