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


def _make_dev_source_and_target(tmp_path: Path):
    src = _make_target_vault(tmp_path, name="src_dev")
    kp_s = PyKeePass(str(src["db"]), keyfile=str(src["keyfile"]))
    e_s = kp_s.add_entry(kp_s.root_group, "dev", username="", password="src-dev-pw")
    e_s.set_custom_property("BACKEND_KEY", "backend-secret", protect=True)
    e_s.set_custom_property("FLUTTER_API", "flutter-secret")
    e_s.add_attachment(kp_s.add_binary(b'{"sa":1}'), "service-account.json")
    e_s.add_attachment(kp_s.add_binary(b'{"gs":2}'), "google-services.json")
    kp_s.add_entry(kp_s.root_group, "other", username="", password="other-pw")
    kp_s.save()

    dst = _make_target_vault(tmp_path, name="dst_dev")
    kp_d = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    e_d = kp_d.add_entry(kp_d.root_group, "dev", username="", password="dst-keep-pw")
    e_d.set_custom_property("BACKEND_KEY", "old-backend")
    e_d.set_custom_property("SERVER_ONLY", "keep-server")
    e_d.add_attachment(kp_d.add_binary(b"local"), "local.json")
    kp_d.save()
    return src, dst


def test_export_selective_attr_attach_omits_password_and_preserves_target(
    isolated_env, tmp_path, monkeypatch
):
    src, dst = _make_dev_source_and_target(tmp_path)
    bundle = tmp_path / "partial.kdbx"

    _mock_prompts(monkeypatch, ["transfer-pw", "transfer-pw"])
    r_exp = run_cli(
        [
            "export",
            str(bundle),
            "--config",
            src["cfg"],
            "--entry",
            "dev",
            "--attr",
            "BACKEND_KEY",
            "--attr",
            "BACKEND_KEY",  # duplicate deduplicated
            "--attach",
            "service-account.json",
            "--attach",
            "service-account.json",  # duplicate deduplicated
        ],
        stdin_tty=True,
    )
    assert r_exp["rc"] == 0, r_exp["err"]
    assert "Exported 1 entry (1 attribute, 1 attachment)" in r_exp["out"]
    for secret in ("src-dev-pw", "backend-secret", "flutter-secret", "transfer-pw"):
        assert secret not in r_exp["out"] and secret not in r_exp["err"]

    kp_b = PyKeePass(str(bundle), password="transfer-pw")
    assert [e.title for e in kp_b.entries] == ["dev"]
    b_entry = kp_b.entries[0]
    assert (b_entry.password or "") == ""
    assert "kpin:omit-password" in (b_entry.tags or [])
    assert list(b_entry.custom_properties.keys()) == ["BACKEND_KEY"]
    assert b_entry.is_custom_property_protected("BACKEND_KEY") is True
    assert [a.filename for a in b_entry.attachments] == ["service-account.json"]

    # Dry-run selective import leaves target untouched and omits password changes
    dst_bytes_before = dst["db"].read_bytes()
    _mock_prompts(monkeypatch, ["transfer-pw"])
    r_dry = run_cli(
        ["import", str(bundle), "--config", dst["cfg"], "--attr", "BACKEND_KEY", "--dry-run"],
        stdin_tty=True,
    )
    assert r_dry["rc"] == 0, r_dry["err"]
    assert "[dry-run] Replaced BACKEND_KEY on 'dev'" in r_dry["out"]
    assert "service-account.json" not in r_dry["out"]
    assert "password" not in r_dry["out"].lower()
    assert dst["db"].read_bytes() == dst_bytes_before

    # Import into existing entry without flags: preserves target password and unrelated items
    _mock_prompts(monkeypatch, ["transfer-pw"])
    r_imp = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_imp["rc"] == 0, r_imp["err"]
    assert "Cleared password" not in r_imp["out"]
    assert "Set password" not in r_imp["out"]
    assert "Replaced BACKEND_KEY on 'dev'" in r_imp["out"]
    assert "Attached service-account.json to 'dev'" in r_imp["out"]

    kp_d = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    d_entry = kp_d.find_entries(title="dev", first=True)
    assert d_entry.password == "dst-keep-pw"
    assert d_entry.get_custom_property("BACKEND_KEY") == "backend-secret"
    assert d_entry.is_custom_property_protected("BACKEND_KEY") is True
    assert d_entry.get_custom_property("SERVER_ONLY") == "keep-server"
    assert "FLUTTER_API" not in d_entry.custom_properties
    assert sorted(a.filename for a in d_entry.attachments) == [
        "local.json",
        "service-account.json",
    ]
    assert "kpin:omit-password" not in (d_entry.tags or [])

    # Re-import partial bundle: zero changes, no password noise
    _mock_prompts(monkeypatch, ["transfer-pw"])
    r_imp2 = run_cli(["import", str(bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_imp2["rc"] == 0
    assert "Unchanged BACKEND_KEY on 'dev'" in r_imp2["out"]
    assert "Unchanged attachment service-account.json on 'dev'" in r_imp2["out"]
    assert "password" not in r_imp2["out"].lower()

    # Import into a brand new entry via --as: created with empty password and no tags
    _mock_prompts(monkeypatch, ["transfer-pw"])
    r_new = run_cli(
        ["import", str(bundle), "--config", dst["cfg"], "--as", "server-dev"],
        stdin_tty=True,
    )
    assert r_new["rc"] == 0, r_new["err"]
    assert "Created entry 'server-dev'" in r_new["out"]
    assert "Set password" not in r_new["out"]
    kp_d2 = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    new_entry = kp_d2.find_entries(title="server-dev", first=True)
    assert (new_entry.password or "") == ""
    assert "kpin:omit-password" not in (new_entry.tags or [])
    assert new_entry.get_custom_property("BACKEND_KEY") == "backend-secret"


def test_export_selective_with_password_and_password_only(
    isolated_env, tmp_path, monkeypatch
):
    src, dst = _make_dev_source_and_target(tmp_path)
    pw_bundle = tmp_path / "pw_only.kdbx"

    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    r_exp = run_cli(
        ["export", str(pw_bundle), "--config", src["cfg"], "--entry", "dev", "--password"],
        stdin_tty=True,
    )
    assert r_exp["rc"] == 0, r_exp["err"]
    assert "Exported 1 entry (0 attributes, 0 attachments)" in r_exp["out"]

    kp_b = PyKeePass(str(pw_bundle), password="pw1")
    assert kp_b.entries[0].password == "src-dev-pw"
    assert "kpin:omit-password" not in (kp_b.entries[0].tags or [])
    assert kp_b.entries[0].custom_properties == {}
    assert kp_b.entries[0].attachments == []

    _mock_prompts(monkeypatch, ["pw1"])
    r_imp = run_cli(["import", str(pw_bundle), "--config", dst["cfg"]], stdin_tty=True)
    assert r_imp["rc"] == 0, r_imp["err"]
    assert "Set password on 'dev'" in r_imp["out"]

    kp_d = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    d_entry = kp_d.find_entries(title="dev", first=True)
    assert d_entry.password == "src-dev-pw"
    assert d_entry.get_custom_property("BACKEND_KEY") == "old-backend"
    assert d_entry.get_custom_property("SERVER_ONLY") == "keep-server"


def test_import_selective_pulls_from_full_bundle(
    isolated_env, tmp_path, monkeypatch
):
    src, dst = _make_dev_source_and_target(tmp_path)
    full_bundle = tmp_path / "full.kdbx"

    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    r_exp = run_cli(
        ["export", str(full_bundle), "--config", src["cfg"], "--all-entries"],
        stdin_tty=True,
    )
    assert r_exp["rc"] == 0, r_exp["err"]

    # Pull only BACKEND_KEY + service-account.json from 'dev' (skipping password and FLUTTER_API)
    _mock_prompts(monkeypatch, ["pw1"])
    r_imp = run_cli(
        [
            "import",
            str(full_bundle),
            "--config",
            dst["cfg"],
            "--entry",
            "dev",
            "--attr",
            "BACKEND_KEY",
            "--attach",
            "service-account.json",
        ],
        stdin_tty=True,
    )
    assert r_imp["rc"] == 0, r_imp["err"]
    assert "Set password" not in r_imp["out"]
    assert "FLUTTER_API" not in r_imp["out"]
    assert "google-services.json" not in r_imp["out"]
    assert "Replaced BACKEND_KEY on 'dev'" in r_imp["out"]
    assert "Attached service-account.json to 'dev'" in r_imp["out"]

    kp_d = PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"]))
    d_entry = kp_d.find_entries(title="dev", first=True)
    assert d_entry.password == "dst-keep-pw"
    assert d_entry.get_custom_property("BACKEND_KEY") == "backend-secret"
    assert "FLUTTER_API" not in d_entry.custom_properties
    assert [a.filename for a in d_entry.attachments] == [
        "local.json",
        "service-account.json",
    ]

    # Now pull only password explicitly from full bundle
    _mock_prompts(monkeypatch, ["pw1"])
    r_pw = run_cli(
        ["import", str(full_bundle), "--config", dst["cfg"], "--entry", "dev", "--password"],
        stdin_tty=True,
    )
    assert r_pw["rc"] == 0, r_pw["err"]
    assert "Set password on 'dev'" in r_pw["out"]
    assert PyKeePass(str(dst["db"]), keyfile=str(dst["keyfile"])).find_entries(
        title="dev", first=True
    ).password == "src-dev-pw"


def test_selective_export_and_import_error_guards(
    isolated_env, tmp_path, monkeypatch
):
    src, dst = _make_dev_source_and_target(tmp_path)
    out = tmp_path / "never.kdbx"

    # Export: --all-entries or multi --entry rejected with selective flags (before prompting)
    _mock_prompts(monkeypatch, [])
    r1 = run_cli(
        ["export", str(out), "--config", src["cfg"], "--all-entries", "--attr", "BACKEND_KEY"],
        stdin_tty=True,
    )
    assert r1["rc"] == 1 and "single entry" in r1["err"]

    r2 = run_cli(
        [
            "export",
            str(out),
            "--config",
            src["cfg"],
            "--entry",
            "dev",
            "--entry",
            "other",
            "--attach",
            "service-account.json",
        ],
        stdin_tty=True,
    )
    assert r2["rc"] == 1 and "single entry" in r2["err"]

    # Export: empty --attr or unsafe --attach rejected before prompting
    r3 = run_cli(
        ["export", str(out), "--config", src["cfg"], "--entry", "dev", "--attr", "  "],
        stdin_tty=True,
    )
    assert r3["rc"] == 1 and "Empty attribute" in r3["err"]

    r4 = run_cli(
        ["export", str(out), "--config", src["cfg"], "--entry", "dev", "--attach", "../bad"],
        stdin_tty=True,
    )
    assert r4["rc"] == 1 and "Unsafe attachment name" in r4["err"]

    # Export: missing --attr / --attach fails fast before prompt/write
    r5 = run_cli(
        ["export", str(out), "--config", src["cfg"], "--entry", "dev", "--attr", "MISSING"],
        stdin_tty=True,
    )
    assert r5["rc"] == 1 and "Attribute 'MISSING' not found" in r5["err"]

    r6 = run_cli(
        ["export", str(out), "--config", src["cfg"], "--entry", "dev", "--attach", "nope.bin"],
        stdin_tty=True,
    )
    assert r6["rc"] == 1 and "Attachment 'nope.bin' not found" in r6["err"]
    assert not out.exists()

    # Build a 2-entry full bundle and a 1-entry omitted-password bundle
    full = tmp_path / "full2.kdbx"
    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    assert run_cli(["export", str(full), "--config", src["cfg"], "--all-entries"], stdin_tty=True)["rc"] == 0

    partial = tmp_path / "partial1.kdbx"
    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    assert (
        run_cli(
            ["export", str(partial), "--config", src["cfg"], "--entry", "dev", "--attr", "BACKEND_KEY"],
            stdin_tty=True,
        )["rc"]
        == 0
    )

    dst_before = dst["db"].read_bytes()

    # Import: multi --entry with selective flag rejected before prompting
    _mock_prompts(monkeypatch, [])
    r7 = run_cli(
        ["import", str(full), "--config", dst["cfg"], "--entry", "dev", "--entry", "other", "--attr", "BACKEND_KEY"],
        stdin_tty=True,
    )
    assert r7["rc"] == 1 and "single entry" in r7["err"]

    # Import: multi-entry bundle without --entry + selective flag rejected cleanly
    _mock_prompts(monkeypatch, ["pw1"])
    r8 = run_cli(
        ["import", str(full), "--config", dst["cfg"], "--attr", "BACKEND_KEY"],
        stdin_tty=True,
    )
    assert r8["rc"] == 1 and "single entry" in r8["err"]

    # Import: --password on bundle exported without password rejected cleanly
    _mock_prompts(monkeypatch, ["pw1"])
    r9 = run_cli(
        ["import", str(partial), "--config", dst["cfg"], "--password"],
        stdin_tty=True,
    )
    assert r9["rc"] == 1 and "does not contain a password" in r9["err"]

    # Import: missing --attr / --attach rejected cleanly
    _mock_prompts(monkeypatch, ["pw1"])
    r10 = run_cli(
        ["import", str(partial), "--config", dst["cfg"], "--attr", "FLUTTER_API"],
        stdin_tty=True,
    )
    assert r10["rc"] == 1 and "Attribute 'FLUTTER_API' not found" in r10["err"]

    _mock_prompts(monkeypatch, ["pw1"])
    r11 = run_cli(
        ["import", str(full), "--config", dst["cfg"], "--entry", "dev", "--attach", "missing.json"],
        stdin_tty=True,
    )
    assert r11["rc"] == 1 and "Attachment 'missing.json' not found" in r11["err"]

    # Surrogate / control chars in --attr rejected cleanly before prompt
    _mock_prompts(monkeypatch, [])
    r12 = run_cli(
        ["export", str(out), "--config", src["cfg"], "--entry", "dev", "--attr", "BAD\ud800KEY"],
        stdin_tty=True,
    )
    assert r12["rc"] == 1 and "valid UTF-8" in r12["err"]

    r13 = run_cli(
        ["export", str(out), "--config", src["cfg"], "--entry", "dev", "--attr", "BAD\x00KEY"],
        stdin_tty=True,
    )
    assert r13["rc"] == 1 and "Invalid characters" in r13["err"]

    # Control characters in third-party bundle attribute key rejected before target mutation
    bad_attr_bundle = tmp_path / "bad_attr.kdbx"
    kp_bad_attr = create_database(str(bad_attr_bundle), password="pw1")
    eb = kp_bad_attr.add_entry(kp_bad_attr.root_group, "dev", username="", password="p")
    eb.set_custom_property("BAD\x7fKEY", "val")
    kp_bad_attr.save()
    _mock_prompts(monkeypatch, ["pw1"])
    r14 = run_cli(
        ["import", str(bad_attr_bundle), "--config", dst["cfg"]],
        stdin_tty=True,
    )
    assert r14["rc"] == 1 and "Invalid characters" in r14["err"]

    assert dst["db"].read_bytes() == dst_before


def test_list_bundle_inspects_without_project_vault(
    isolated_env, tmp_path, monkeypatch
):
    src, _ = _make_dev_source_and_target(tmp_path)
    full = tmp_path / "inspect_full.kdbx"
    partial = tmp_path / "inspect_partial.kdbx"

    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    assert run_cli(["export", str(full), "--config", src["cfg"], "--all-entries"], stdin_tty=True)["rc"] == 0

    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    assert (
        run_cli(
            ["export", str(partial), "--config", src["cfg"], "--entry", "dev", "--attr", "BACKEND_KEY", "--attach", "service-account.json"],
            stdin_tty=True,
        )["rc"]
        == 0
    )

    # Works with NO .kpin and NO config in isolated_env
    _mock_prompts(monkeypatch, ["pw1"])
    r_entries = run_cli(["ls", "--bundle", str(full)], stdin_tty=True)
    assert r_entries["rc"] == 0, r_entries["err"]
    assert set(r_entries["out"].splitlines()) == {"default", "dev", "other"}

    _mock_prompts(monkeypatch, ["pw1"])
    r_all = run_cli(["ls", "all", "--bundle", str(full)], stdin_tty=True)
    assert r_all["rc"] == 0, r_all["err"]
    assert "dev\n  password: set\n  attributes:\n    BACKEND_KEY\n    FLUTTER_API\n  attachments:\n    google-services.json\n    service-account.json" in r_all["out"]
    assert "default\n  password: unset" in r_all["out"]
    for secret in ("src-dev-pw", "backend-secret", "flutter-secret", "other-pw", "pw1"):
        assert secret not in r_all["out"] + r_all["err"]

    # Partial bundle reports 'password: omitted' and supports sole-entry attr/attach without --entry
    _mock_prompts(monkeypatch, ["pw1"])
    r_part = run_cli(["list", "all", "--bundle", str(partial)], stdin_tty=True)
    assert r_part["rc"] == 0, r_part["err"]
    assert "password: omitted" in r_part["out"]
    assert "BACKEND_KEY" in r_part["out"] and "FLUTTER_API" not in r_part["out"]

    _mock_prompts(monkeypatch, ["pw1"])
    r_attr = run_cli(["ls", "attr", "--bundle", str(partial)], stdin_tty=True)
    assert r_attr["rc"] == 0 and r_attr["out"].splitlines() == ["BACKEND_KEY"]

    _mock_prompts(monkeypatch, ["pw1"])
    r_att = run_cli(["ls", "attach", "--bundle", str(full), "--entry", "dev"], stdin_tty=True)
    assert r_att["rc"] == 0 and set(r_att["out"].splitlines()) == {
        "service-account.json",
        "google-services.json",
    }


def test_list_bundle_error_guards(isolated_env, tmp_path, monkeypatch):
    src, _ = _make_dev_source_and_target(tmp_path)
    full = tmp_path / "guard_full.kdbx"
    _mock_prompts(monkeypatch, ["pw1", "pw1"])
    assert run_cli(["export", str(full), "--config", src["cfg"], "--all-entries"], stdin_tty=True)["rc"] == 0

    _mock_prompts(monkeypatch, [])
    assert run_cli(["ls", "--bundle", str(full), "--config", src["cfg"]], stdin_tty=True)["rc"] == 2
    assert run_cli(["ls", "--bundle", str(full), "--project", "p"], stdin_tty=True)["rc"] == 2
    assert run_cli(["ls", "projects", "--bundle", str(full)], stdin_tty=True)["rc"] == 2
    assert run_cli(["ls", "trash", "--bundle", str(full)], stdin_tty=True)["rc"] == 2
    assert run_cli(["ls", "--bundle", str(tmp_path / "missing.kdbx")], stdin_tty=True)["rc"] == 1
    assert run_cli(["ls", "--bundle", str(full)], stdin_tty=False)["rc"] == 1

    # Multi-entry bundle attr/attach requires --entry
    _mock_prompts(monkeypatch, ["pw1"])
    r_ambig = run_cli(["ls", "attr", "--bundle", str(full)], stdin_tty=True)
    assert r_ambig["rc"] == 1 and "pass --entry" in r_ambig["err"]

    # Wrong passphrase fails cleanly
    _mock_prompts(monkeypatch, ["wrong-pw"])
    assert run_cli(["ls", "--bundle", str(full)], stdin_tty=True)["rc"] == 1

    # Hostile bundle attribute control char rejected before printing
    bad_bundle = tmp_path / "hostile_ls.kdbx"
    kp_b = create_database(str(bad_bundle), password="pw1")
    eb = kp_b.add_entry(kp_b.root_group, "dev", username="", password="p")
    eb.set_custom_property("EVIL\x7f\nKEY", "v")
    kp_b.save()
    _mock_prompts(monkeypatch, ["pw1"])
    r_evil = run_cli(["ls", "all", "--bundle", str(bad_bundle)], stdin_tty=True)
    assert r_evil["rc"] == 1 and "Invalid characters" in r_evil["err"]
    assert "\x7f" not in r_evil["out"] + r_evil["err"]

    # Hostile duplicate bundle entry titles rejected BEFORE printing duplicate title
    dup_ctrl_bundle = tmp_path / "dup_ctrl.kdbx"
    kp_dc = create_database(str(dup_ctrl_bundle), password="pw1")
    kp_dc.add_entry(kp_dc.root_group, "BAD\x7fTITLE", username="", password="p", force_creation=True)
    kp_dc.add_entry(kp_dc.root_group, "BAD\x7fTITLE", username="", password="p", force_creation=True)
    kp_dc.save()
    _mock_prompts(monkeypatch, ["pw1"])
    r_dc = run_cli(["ls", "all", "--bundle", str(dup_ctrl_bundle)], stdin_tty=True)
    assert r_dc["rc"] == 1 and "Invalid characters" in r_dc["err"]
    assert "\x7f" not in r_dc["out"] + r_dc["err"]

    # Hostile bundle attachment name with DEL rejected before printing
    bad_att_bundle = tmp_path / "bad_att_ls.kdbx"
    kp_ba = create_database(str(bad_att_bundle), password="pw1")
    ea = kp_ba.add_entry(kp_ba.root_group, "dev", username="", password="p")
    ea.add_attachment(kp_ba.add_binary(b"x"), "evil\x7f.json")
    kp_ba.save()
    _mock_prompts(monkeypatch, ["pw1"])
    r_ba = run_cli(["ls", "attach", "--bundle", str(bad_att_bundle)], stdin_tty=True)
    assert r_ba["rc"] == 1 and "Unsafe attachment name" in r_ba["err"]
    assert "\x7f" not in r_ba["out"] + r_ba["err"]

    # Directory --bundle rejected and empty (0-live-entry) bundle handled cleanly
    dir_bundle = tmp_path / "dir_bundle"
    dir_bundle.mkdir()
    _mock_prompts(monkeypatch, [])
    assert run_cli(["ls", "--bundle", str(dir_bundle)], stdin_tty=True)["rc"] == 1

    empty_bundle = tmp_path / "empty.kdbx"
    create_database(str(empty_bundle), password="pw1").save()
    _mock_prompts(monkeypatch, ["pw1"])
    r_emp_list = run_cli(["ls", "all", "--bundle", str(empty_bundle)], stdin_tty=True)
    assert r_emp_list["rc"] == 0 and r_emp_list["out"] == ""
    _mock_prompts(monkeypatch, ["pw1"])
    r_emp_attr = run_cli(["ls", "attr", "--bundle", str(empty_bundle)], stdin_tty=True)
    assert r_emp_attr["rc"] == 1 and "No live entries" in r_emp_attr["err"]
