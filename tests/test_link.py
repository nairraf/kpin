import json
import os
from pathlib import Path

import pytest
from pykeepass import create_database

from tests.helpers import run_cli


def test_link_from_existing_local_kpin_registers_project(
    isolated_env, mock_vault, monkeypatch
):
    proj = mock_vault["home"] / "repo_a"
    proj.mkdir()
    (proj / ".kpin").write_text(
        json.dumps(
            {
                "name": "repo_a",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "default",
            }
        )
    )
    monkeypatch.chdir(proj)

    r = run_cli(["link"])
    assert r["rc"] == 0, r["err"]
    assert "Registered 'repo_a'" in r["out"]

    # Now --project works from outside the repo (e.g. home or /tmp)
    monkeypatch.chdir(mock_vault["home"])
    r_run = run_cli(["list", "attributes", "--project", "repo_a"])
    assert r_run["rc"] == 0
    assert "MOCK_SECRET" in r_run["out"]

    # Re-running is idempotent
    monkeypatch.chdir(proj)
    r_again = run_cli(["link"])
    assert r_again["rc"] == 0
    assert "Already linked 'repo_a'" in r_again["out"]


def test_link_creates_local_kpin_from_registry_and_vault_dir(
    isolated_env, write_registry, mock_vault, tmp_path, monkeypatch
):
    write_registry()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.chdir(scratch)

    r = run_cli(["link", "--project", "mock"])
    assert r["rc"] == 0, r["err"]
    local = scratch / ".kpin"
    assert local.is_file()
    data = json.loads(local.read_text())
    assert data["name"] == "mock"
    assert data["db"] == str(mock_vault["db"])

    # --entry prod overrides local .kpin without clobbering registry unless --force
    scratch2 = tmp_path / "scratch2"
    scratch2.mkdir()
    monkeypatch.chdir(scratch2)
    r2 = run_cli(["link", "--project", "mock", "--entry", "other"])
    assert r2["rc"] == 0, r2["err"]
    assert json.loads((scratch2 / ".kpin").read_text())["entry"] == "other"
    reg = json.loads((mock_vault["config_dir"] / "projects.json").read_text())
    assert reg["mock"]["entry"] == "default"

    # Adopting an unregistered vault sitting in default ~/.kpin + ~/.keys
    vdir = mock_vault["home"] / ".kpin"
    kdir = mock_vault["home"] / ".keys"
    vdir.mkdir(exist_ok=True)
    kdir.mkdir(exist_ok=True)
    kf = kdir / "synced.key"
    kf.write_bytes(os.urandom(64))
    kf.chmod(0o600)
    db = vdir / "synced.kdbx"
    kp = create_database(str(db), keyfile=str(kf))
    kp.add_entry(kp.root_group, "default", username="", password="")
    kp.save()

    scratch3 = tmp_path / "scratch3"
    scratch3.mkdir()
    monkeypatch.chdir(scratch3)
    r3 = run_cli(["link", "--project", "synced"])
    assert r3["rc"] == 0, r3["err"]
    assert "Registered 'synced'" in r3["out"]
    assert "Linked 'synced'" in r3["out"]
    assert json.loads((scratch3 / ".kpin").read_text())["db"] == "~/.kpin/synced.kdbx"


def test_link_explicit_db_and_keyfile_and_error_guards(
    isolated_env, mock_vault, tmp_path, monkeypatch
):
    ext_dir = tmp_path / "ext"
    ext_dir.mkdir()
    monkeypatch.chdir(ext_dir)

    # Missing .kpin with no args
    r_none = run_cli(["link"])
    assert r_none["rc"] == 1
    assert "No .kpin" in r_none["err"]

    # --db without --keyfile
    r_half = run_cli(["link", "--db", str(mock_vault["db"])])
    assert r_half["rc"] == 1 and "both --db and --keyfile" in r_half["err"]

    # Explicit --db + --keyfile
    r_ok = run_cli(
        [
            "link",
            "--project",
            "explicit_proj",
            "--db",
            str(mock_vault["db"]),
            "--keyfile",
            str(mock_vault["keyfile"]),
        ]
    )
    assert r_ok["rc"] == 0, r_ok["err"]
    assert (ext_dir / ".kpin").is_file()

    # Wrong keyfile fails unlock check and writes nothing
    bad_dir = tmp_path / "bad_dir"
    bad_dir.mkdir()
    bad_key = tmp_path / "wrong.key"
    bad_key.write_bytes(os.urandom(64))
    monkeypatch.chdir(bad_dir)
    r_bad = run_cli(
        [
            "link",
            "--project",
            "bad_proj",
            "--db",
            str(mock_vault["db"]),
            "--keyfile",
            str(bad_key),
        ]
    )
    assert r_bad["rc"] == 1
    assert "Could not unlock" in r_bad["err"]
    assert not (bad_dir / ".kpin").exists()

    # Missing entry fails and writes nothing
    r_entry = run_cli(
        [
            "link",
            "--project",
            "bad_entry",
            "--db",
            str(mock_vault["db"]),
            "--keyfile",
            str(mock_vault["keyfile"]),
            "--entry",
            "nope",
        ]
    )
    assert r_entry["rc"] == 1
    assert "not found" in r_entry["err"]
    assert not (bad_dir / ".kpin").exists()

    # Conflicting .kpin or registry requires --force
    monkeypatch.chdir(ext_dir)
    r_conflict = run_cli(["link", "--project", "mock"])
    assert r_conflict["rc"] == 1

    # --force replaces conflicting .kpin
    write_reg = run_cli(["link", "--project", "explicit_proj", "--entry", "other", "--force"])
    assert write_reg["rc"] == 0, write_reg["err"]
    assert json.loads((ext_dir / ".kpin").read_text())["entry"] == "other"

    # --db + --keyfile without --project uses cwd name and collapses relative path to ~ or abs
    rel_dir = tmp_path / "rel_dir"
    rel_dir.mkdir()
    monkeypatch.chdir(rel_dir)
    rel_db = os.path.relpath(mock_vault["db"], rel_dir)
    rel_kf = os.path.relpath(mock_vault["keyfile"], rel_dir)
    r_rel = run_cli(["link", "--db", rel_db, "--keyfile", rel_kf])
    assert r_rel["rc"] == 0, r_rel["err"]
    rel_data = json.loads((rel_dir / ".kpin").read_text())
    assert rel_data["name"] == "rel_dir"
    assert not rel_data["db"].startswith(".")

    # Empty flags rejected cleanly
    assert run_cli(["link", "--project", ""])["rc"] == 1
    assert run_cli(["link", "--db", "", "--keyfile", ""])["rc"] == 1

    # Trashed or duplicate entry rejected and writes nothing
    dup_dir = tmp_path / "dup_dir"
    dup_dir.mkdir()
    monkeypatch.chdir(dup_dir)
    assert run_cli(["add", "entry", "binned", "--config", str(mock_vault["cfg_file"])])["rc"] == 0
    assert run_cli(["rm", "entry", "binned", "--config", str(mock_vault["cfg_file"])])["rc"] == 0
    r_tr = run_cli(
        [
            "link",
            "--project",
            "tr_proj",
            "--db",
            str(mock_vault["db"]),
            "--keyfile",
            str(mock_vault["keyfile"]),
            "--entry",
            "binned",
        ]
    )
    assert r_tr["rc"] == 1 and "Recycle Bin" in r_tr["err"]
    assert not (dup_dir / ".kpin").exists()

    # Directory .kpin with --force fails before modifying projects.json
    dir_kpin = tmp_path / "dir_kpin"
    dir_kpin.mkdir()
    (dir_kpin / ".kpin").mkdir()
    monkeypatch.chdir(dir_kpin)
    reg_before = (mock_vault["config_dir"] / "projects.json").read_text()
    r_dir = run_cli(
        [
            "link",
            "--project",
            "never_saved",
            "--db",
            str(mock_vault["db"]),
            "--keyfile",
            str(mock_vault["keyfile"]),
            "--force",
        ]
    )
    assert r_dir["rc"] == 1
    assert (mock_vault["config_dir"] / "projects.json").read_text() == reg_before


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlinks")
def test_link_refuses_symlink_kpin(isolated_env, write_registry, tmp_path, monkeypatch):
    write_registry()
    d = tmp_path / "symdir"
    d.mkdir()
    (d / ".kpin").symlink_to(tmp_path / "nonexistent")
    monkeypatch.chdir(d)
    r = run_cli(["link", "--project", "mock", "--force"])
    assert r["rc"] == 1
    assert "symlink" in r["err"]
