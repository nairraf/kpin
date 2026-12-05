import json
import os
import subprocess
import stat

from tests.helpers import run_cli


def _write_cfg(isolated_env, mock_vault, name="scan"):
    cfg = mock_vault["home"] / f"{name}.json"
    cfg.write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": mock_vault["entry"],
            }
        )
    )
    return cfg


def _git(project, *args):
    subprocess.run(["git", "-C", str(project), *args], check=True)


def _init_git(project):
    _git(project, "init", "-q")


def test_scan_audit_healthy(isolated_env, mock_vault):
    cfg = _write_cfg(isolated_env, mock_vault)
    r = run_cli(["scan", "audit", "--config", str(cfg), "--silent"])
    assert r["rc"] == 0
    assert "OK" in r["out"]
    assert "FAIL" not in r["out"]


def test_scan_audit_missing_db(isolated_env, mock_vault):
    cfg = _write_cfg(isolated_env, mock_vault)
    mock_vault["db"].unlink()
    r = run_cli(["scan", "audit", "--config", str(cfg), "--silent"])
    assert r["rc"] == 1
    assert "vault database missing" in r["out"]


def test_scan_audit_missing_keyfile(isolated_env, mock_vault):
    cfg = _write_cfg(isolated_env, mock_vault)
    mock_vault["keyfile"].unlink()
    r = run_cli(["scan", "audit", "--config", str(cfg), "--silent"])
    assert r["rc"] == 1
    assert "keyfile missing" in r["out"]


def test_scan_audit_bad_keyfile_perms(isolated_env, mock_vault):
    cfg = _write_cfg(isolated_env, mock_vault)
    mock_vault["keyfile"].chmod(0o644)
    r = run_cli(["scan", "audit", "--config", str(cfg), "--silent"])
    assert r["rc"] == 0
    assert "keyfile perms" in r["out"]
    assert "WARN" in r["out"]


def test_scan_audit_not_git_repo(isolated_env, mock_vault):
    cfg = _write_cfg(isolated_env, mock_vault)
    r = run_cli(["scan", "audit", "--config", str(cfg)])
    assert r["rc"] == 0
    assert "SKIP: not a git repo" in r["out"]


def test_scan_audit_silent_hides_skip(isolated_env, mock_vault):
    cfg = _write_cfg(isolated_env, mock_vault)
    r = run_cli(["scan", "audit", "--config", str(cfg), "--silent"])
    assert r["rc"] == 0
    assert "SKIP" not in r["out"]


def test_scan_audit_kpin_tracked(isolated_env, mock_vault, monkeypatch):
    project = mock_vault["home"] / "proj"
    project.mkdir()
    (project / ".kpin").write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": mock_vault["entry"],
            }
        )
    )
    _init_git(project)
    _git(project, "add", ".kpin")
    monkeypatch.chdir(project)
    r = run_cli(["scan", "audit", "--silent"])
    assert r["rc"] == 1
    assert ".kpin is tracked" in r["out"]


def test_scan_audit_kpin_gitignored(isolated_env, mock_vault, monkeypatch):
    project = mock_vault["home"] / "proj"
    project.mkdir()
    (project / ".kpin").write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": mock_vault["entry"],
            }
        )
    )
    (project / ".gitignore").write_text(".kpin\n")
    _init_git(project)
    _git(project, "add", ".gitignore")
    monkeypatch.chdir(project)
    r = run_cli(["scan", "audit", "--silent"])
    assert r["rc"] == 0
    assert ".kpin is gitignored" in r["out"]


def test_scan_audit_env_and_vault_tracked(isolated_env, mock_vault, monkeypatch):
    project = mock_vault["home"] / "proj"
    project.mkdir()
    (project / ".kpin").write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": mock_vault["entry"],
            }
        )
    )
    (project / ".env").write_text("SECRET=x\n")
    (project / "vault.kdbx").write_bytes(b"fake")
    (project / ".key").write_bytes(b"fake")
    _init_git(project)
    _git(project, "add", ".kpin", ".env", "vault.kdbx", ".key")
    monkeypatch.chdir(project)
    r = run_cli(["scan", "audit", "--silent"])
    assert r["rc"] == 1
    assert ".env-style file tracked" in r["out"]
    assert "vault/keyfile tracked" in r["out"]


def test_scan_history_redacts_values(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text(
        "ls -la\n"
        "kpin set attribute API_KEY abcd1234\n"
        "kpin set password p@ssw0rd\n"
        "kpin run -- ./deploy.sh\n"
    )
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 1
    assert "WARN" in r["out"]
    assert "abcd1234" not in r["out"]
    assert "p@ssw0rd" not in r["out"]
    assert "kpin set attribute API_KEY ***" in r["out"]


def test_scan_history_stdin_not_flagged(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text(
        "printf 'x' | kpin set attribute API_KEY --stdin\nkpin run -- ./deploy.sh\n"
    )
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 0
    assert "no leaked kpin secrets" in r["out"]


def test_scan_history_prompting_forms_not_flagged(isolated_env, monkeypatch):
    """Flags are not secrets: the prompt form and a --std typo must stay quiet."""
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text(
        "kpin set attribute API_KEY\n"
        "kpin set attribute API_KEY --entry prod\n"
        "kpin set password --entry prod --config ./cfg.json\n"
        "kpin set attribute API_KEY --entry=prod\n"
        "kpin set attribute API_KEY --std\n"
    )
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 0, r["out"]
    assert "WARN" not in r["out"]


def test_scan_history_flags_still_flagged_after_flags(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text("kpin set attribute API_KEY --entry prod leakedvalue\n")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 1
    assert "leakedvalue" not in r["out"]
    assert "kpin set attribute API_KEY ***" in r["out"]


def test_scan_history_zsh_extended(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".zsh_history"
    hist.write_text(
        ": 1234567890:0;kpin set attribute ZSH_KEY zshsecret\n: 1234567891:0;ls\n"
    )
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "zsh"])
    assert r["rc"] == 1
    assert "zshsecret" not in r["out"]
    assert "kpin set attribute ZSH_KEY ***" in r["out"]


def test_scan_history_fish(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".local/share/fish/fish_history"
    hist.parent.mkdir(parents=True)
    hist.write_text("- cmd: kpin set attribute FISH_KEY fishsecret\n")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "fish"])
    assert r["rc"] == 1
    assert "fishsecret" not in r["out"]
    assert "kpin set attribute FISH_KEY ***" in r["out"]


def test_scan_history_missing_file_not_fatal(isolated_env, monkeypatch):
    home = isolated_env["home"]
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 0
    assert "OK" in r["out"]


def test_scan_history_flags_add_form(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text("kpin add attribute API_KEY abcd1234\n")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 1
    assert "kpin add attribute API_KEY ***" in r["out"]
    assert "abcd1234" not in r["out"]


def test_scan_history_add_safe_forms_are_quiet(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text(
        "kpin add attribute API_KEY\n"
        "kpin add entry npm-nairraf\n"
        "kpin add attachment cert.pem\n"
        "kpin add attachment cert.pem --as prod.pem\n"
        "printf x | kpin add attribute API_KEY --stdin\n"
        "kpin rm attribute API_KEY\n"
        "kpin mv entry a b\n"
    )
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 0, r["out"]


def test_scan_history_flags_aliases_and_compound_commands(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text(
        "cd /tmp && kpin add attr API_KEY leaked-one\n"
        "kpin add pw leaked-two\n"
    )
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 1
    assert "leaked-one" not in r["out"] and "leaked-two" not in r["out"]
    assert r["out"].count("***") == 2


def test_scan_history_flags_value_flag(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text(
        "kpin add attribute API_KEY --value leaked-one\n"
        "kpin add attribute OTHER --value=leaked-two\n"
        "kpin add pw --value leaked-three\n"
    )
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 1
    for leak in ("leaked-one", "leaked-two", "leaked-three"):
        assert leak not in r["out"]
    assert r["out"].count("***") == 3


def _write_local(project, mock_vault):
    project.mkdir()
    (project / ".kpin").write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": mock_vault["entry"],
            }
        )
    )


def test_scan_bare_matches_audit_clean_vault(isolated_env, mock_vault, monkeypatch):
    project = mock_vault["home"] / "proj"
    _write_local(project, mock_vault)
    monkeypatch.chdir(project)
    bare = run_cli(["scan"])
    audit = run_cli(["scan", "audit"])
    assert bare["rc"] == 0
    assert bare["err"] == ""
    assert bare == audit
    assert "OK: vault database present" in bare["out"]
    assert "OK: keyfile present" in bare["out"]
    assert "SKIP: not a git repo" in bare["out"]
    assert "FAIL" not in bare["out"]


def test_scan_bare_matches_audit_on_fail(isolated_env, mock_vault, monkeypatch):
    project = mock_vault["home"] / "proj"
    _write_local(project, mock_vault)
    mock_vault["db"].unlink()
    monkeypatch.chdir(project)
    bare = run_cli(["scan"])
    audit = run_cli(["scan", "audit"])
    assert bare["rc"] == 1
    assert bare["err"] == ""
    assert bare == audit
    assert "FAIL: vault database missing" in bare["out"]


def test_scan_bare_matches_audit_git_fail(isolated_env, mock_vault, monkeypatch):
    project = mock_vault["home"] / "proj"
    _write_local(project, mock_vault)
    _init_git(project)
    _git(project, "add", ".kpin")
    monkeypatch.chdir(project)
    bare = run_cli(["scan"])
    audit = run_cli(["scan", "audit"])
    assert bare["rc"] == 1
    assert bare["err"] == ""
    assert bare == audit
    assert ".kpin is tracked in git" in bare["out"]


def test_scan_bare_no_vault_matches_audit(isolated_env):
    bare = run_cli(["scan"])
    audit = run_cli(["scan", "audit"])
    assert bare["rc"] == 1
    assert bare["out"] == ""
    assert bare == audit
    assert "No vault configured" in bare["err"]


def test_scan_audit_silent_still_hides_skip(isolated_env, mock_vault, monkeypatch):
    project = mock_vault["home"] / "proj"
    _write_local(project, mock_vault)
    monkeypatch.chdir(project)
    loud = run_cli(["scan", "audit"])
    quiet = run_cli(["scan", "audit", "--silent"])
    assert loud["rc"] == 0
    assert "SKIP: not a git repo" in loud["out"]
    assert quiet["rc"] == 0
    assert "SKIP" not in quiet["out"]
    assert "OK: vault database present" in quiet["out"]


def test_scan_usage_errors_not_masked(isolated_env, write_registry):
    write_registry()
    r = run_cli(["scan", "bogus"])
    assert r["rc"] == 2 and "invalid choice" in r["err"]
    r = run_cli(["scan", "--silent"])
    assert r["rc"] == 2 and "unrecognized arguments" in r["err"]
    r = run_cli(["scan", "--project", "mock", "--silent"])
    assert r["rc"] == 2 and "unrecognized arguments" in r["err"]
    # --project and --config work directly on bare `scan` (defaults to audit)
    r_proj = run_cli(["scan", "--project", "mock"])
    assert r_proj["rc"] == 0 and "OK: vault unlocks" in r_proj["out"]
    r_cfg = run_cli(["scan", "--config", str(isolated_env["cfg_file"])])
    assert r_cfg["rc"] == 0 and "OK: vault unlocks" in r_cfg["out"]
    r = run_cli(["scan", "history", "--silent"])
    assert r["rc"] == 2 and "unrecognized arguments" in r["err"]
    r = run_cli(["scan", "--silent", "history"])
    assert r["rc"] == 2 and "unrecognized arguments" in r["err"]


def test_scan_history_unaffected_by_scan_defaults(isolated_env, monkeypatch):
    home = isolated_env["home"]
    hist = home / ".bash_history"
    hist.write_text("kpin add attribute API_KEY leaked-val\n")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    r = run_cli(["scan", "history", "--shell", "bash"])
    assert r["rc"] == 1
    assert "WARN" in r["out"]
    assert "leaked-val" not in r["out"]
    assert "kpin add attribute API_KEY ***" in r["out"]


def test_scan_audit_verifies_unlock_entry_and_registry(
    isolated_env, write_registry, mock_vault, tmp_path
):
    write_registry()
    cfg = _write_cfg(isolated_env, mock_vault)
    r_ok = run_cli(["scan", "audit", "--config", str(cfg), "--silent"])
    assert r_ok["rc"] == 0
    assert "OK: vault unlocks with keyfile" in r_ok["out"]
    assert "OK: entry 'default' found" in r_ok["out"]
    assert "OK: project 'mock' registered" in r_ok["out"]

    # Missing entry fails
    bad_entry_cfg = mock_vault["home"] / "bad_entry.json"
    bad_entry_cfg.write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "missing_entry",
            }
        )
    )
    r_missing = run_cli(["scan", "audit", "--config", str(bad_entry_cfg), "--silent"])
    assert r_missing["rc"] == 1
    assert "FAIL: entry 'missing_entry' not found" in r_missing["out"]

    # Wrong keyfile fails unlock
    bad_key = tmp_path / "bad.key"
    bad_key.write_bytes(os.urandom(64))
    bad_key.chmod(0o600)
    bad_key_cfg = mock_vault["home"] / "bad_key.json"
    bad_key_cfg.write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(bad_key),
                "entry": "default",
            }
        )
    )
    r_unlock = run_cli(["scan", "audit", "--config", str(bad_key_cfg), "--silent"])
    assert r_unlock["rc"] == 1
    assert "FAIL: vault cannot be unlocked with keyfile" in r_unlock["out"]

    # Corrupt .kdbx fails unlock
    corrupt_db = tmp_path / "corrupt.kdbx"
    corrupt_db.write_bytes(b"corrupt")
    corrupt_cfg = mock_vault["home"] / "corrupt.json"
    corrupt_cfg.write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(corrupt_db),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "default",
            }
        )
    )
    r_corrupt = run_cli(["scan", "audit", "--config", str(corrupt_cfg), "--silent"])
    assert r_corrupt["rc"] == 1
    assert "FAIL: vault cannot be unlocked" in r_corrupt["out"]

    # Recycle Bin entry fails
    assert run_cli(["add", "entry", "trashed_e", "--config", str(cfg)])["rc"] == 0
    assert run_cli(["rm", "entry", "trashed_e", "--config", str(cfg)])["rc"] == 0
    trashed_cfg = mock_vault["home"] / "trashed.json"
    trashed_cfg.write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "trashed_e",
            }
        )
    )
    r_tr = run_cli(["scan", "audit", "--config", str(trashed_cfg), "--silent"])
    assert r_tr["rc"] == 1
    assert "Recycle Bin" in r_tr["out"]

    # Duplicate live entry fails
    from pykeepass import PyKeePass

    kp = PyKeePass(str(mock_vault["db"]), keyfile=str(mock_vault["keyfile"]))
    kp.add_entry(kp.root_group, "dup_e", username="", password="")
    kp.add_entry(kp.root_group, "dup_e", username="", password="", force_creation=True)
    kp.save()
    dup_cfg = mock_vault["home"] / "dup.json"
    dup_cfg.write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "dup_e",
            }
        )
    )
    r_dup = run_cli(["scan", "audit", "--config", str(dup_cfg), "--silent"])
    assert r_dup["rc"] == 1
    assert "2 live entries" in r_dup["out"]

    # Registry mismatch emits WARN with rc == 0
    other_db = tmp_path / "other.kdbx"
    other_db.write_bytes(mock_vault["db"].read_bytes())
    mismatch_cfg = mock_vault["home"] / "mismatch.json"
    mismatch_cfg.write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(other_db),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "default",
            }
        )
    )
    r_mm = run_cli(["scan", "audit", "--config", str(mismatch_cfg), "--silent"])
    assert r_mm["rc"] == 0
    assert "WARN: registry entry 'mock'" in r_mm["out"]


def test_scan_audit_from_git_subdirectory_with_walked_up_kpin(
    isolated_env, write_registry, mock_vault, monkeypatch
):
    write_registry()
    project = mock_vault["home"] / "subrepo"
    sub = project / "nested" / "dir"
    sub.mkdir(parents=True)
    (project / ".kpin").write_text(
        json.dumps(
            {
                "name": "mock",
                "db": str(mock_vault["db"]),
                "keyfile": str(mock_vault["keyfile"]),
                "entry": "default",
            }
        )
    )
    (project / ".gitignore").write_text(".kpin\n")
    _init_git(project)
    _git(project, "add", ".gitignore")
    monkeypatch.chdir(sub)
    r = run_cli(["scan", "audit", "--silent"])
    assert r["rc"] == 0, r["out"]
    assert ".kpin is gitignored" in r["out"]
