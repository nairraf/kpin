import sys
from pathlib import Path

from kpin import cli
from tests.helpers import run_cli


def test_set_get_attribute_roundtrip(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["add", "attribute", "MOCK_SET_1", "--value", "V1", "--config", cfg])
    assert r["rc"] == 0
    assert "MOCK_SET_1" in r["out"]
    r2 = run_cli(["get", "attribute", "MOCK_SET_1", "--config", cfg])
    assert r2["rc"] == 0
    assert r2["out"].strip() == "V1"


def test_get_missing_attribute(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["get", "attribute", "NOPE", "--config", cfg])
    assert r["rc"] == 1
    assert "NOPE" in r["err"]


def test_set_attribute_stdin(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["add", "attribute", "MOCK_STDIN", "--stdin", "--config", cfg],
        input="from-stdin\n",
    )
    assert r["rc"] == 0
    r2 = run_cli(["get", "attribute", "MOCK_STDIN", "--config", cfg])
    assert r2["out"].strip() == "from-stdin"


def test_abbreviated_long_flag_is_rejected(isolated_env, mock_vault):
    """`--std` used to abbreviate to `--stdin` and block silently on a TTY."""
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["add", "attribute", "MOCK_ABBREV", "--std", "--config", cfg])
    assert r["rc"] == 2
    assert "--std" in r["err"]
    r2 = run_cli(["get", "attribute", "MOCK_ABBREV", "--config", cfg])
    assert r2["rc"] == 1


def test_set_attribute_stdin_tty_explains_eof(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["add", "attribute", "MOCK_TTY_STDIN", "--stdin", "--config", cfg],
        input="from-pipe\n",
        stdin_tty=True,
    )
    assert r["rc"] == 0
    assert "Ctrl-D" in r["err"]
    r2 = run_cli(["get", "attribute", "MOCK_TTY_STDIN", "--config", cfg])
    assert r2["out"].strip() == "from-pipe"


def test_set_attribute_prompts_when_interactive(isolated_env, mock_vault, monkeypatch):
    cfg = str(mock_vault["home"] / "cfg.json")
    answers = iter(["prompted-value", "prompted-value"])
    prompts = []

    def fake_getpass(prompt=""):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr(cli.getpass, "getpass", fake_getpass)
    r = run_cli(["add", "attribute", "MOCK_PROMPT", "--config", cfg], stdin_tty=True)
    assert r["rc"] == 0
    assert len(prompts) == 2 and "MOCK_PROMPT" in prompts[0]
    r2 = run_cli(["get", "attribute", "MOCK_PROMPT", "--config", cfg])
    assert r2["out"].strip() == "prompted-value"


def test_set_attribute_prompt_mismatch_saves_nothing(
    isolated_env, mock_vault, monkeypatch
):
    cfg = str(mock_vault["home"] / "cfg.json")
    answers = iter(["one", "two"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))
    r = run_cli(["add", "attribute", "MOCK_TYPO", "--config", cfg], stdin_tty=True)
    assert r["rc"] == 1
    assert "did not match" in r["err"]
    r2 = run_cli(["get", "attribute", "MOCK_TYPO", "--config", cfg])
    assert r2["rc"] == 1


def test_set_password_prompts_when_interactive(isolated_env, mock_vault, monkeypatch):
    cfg = str(mock_vault["home"] / "cfg.json")
    answers = iter(["pw-one", "pw-one"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))
    r = run_cli(["add", "password", "--config", cfg], stdin_tty=True)
    assert r["rc"] == 0
    r2 = run_cli(["get", "password", "--config", cfg])
    assert r2["out"].strip() == "pw-one"


def test_set_attribute_missing_value_non_interactive(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["add", "attribute", "MOCK_NO_VALUE", "--config", cfg], input="")
    assert r["rc"] == 1
    assert "Missing value" in r["err"]


def test_set_value_and_stdin_together_is_rejected(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["add", "attribute", "MOCK_BOTH", "--value", "arg-value", "--stdin", "--config", cfg],
        input="piped-value\n",
    )
    assert r["rc"] == 1
    assert "not both" in r["err"]
    r2 = run_cli(["get", "attribute", "MOCK_BOTH", "--config", cfg])
    assert r2["rc"] == 1


def test_set_attribute_stdin_strips_one_newline(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["add", "attribute", "MOCK_CRLF", "--stdin", "--config", cfg],
        input="windows-value\r\n",
    )
    assert r["rc"] == 0
    r2 = run_cli(["get", "attribute", "MOCK_CRLF", "--config", cfg])
    assert r2["out"].strip() == "windows-value"


def test_set_attribute_stdin_keeps_multiline_value(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    pem = "-----BEGIN-----\nMOCK\n-----END-----\n"
    r = run_cli(
        ["add", "attribute", "MOCK_PEM", "--stdin", "--config", cfg],
        input=pem,
    )
    assert r["rc"] == 0
    r2 = run_cli(["get", "attribute", "MOCK_PEM", "--config", cfg])
    assert r2["out"] == pem


def test_set_attribute_empty_stdin_saves_nothing(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["add", "attribute", "MOCK_EMPTY_STDIN", "--stdin", "--config", cfg],
        input="\n",
    )
    assert r["rc"] == 1
    assert "Empty value" in r["err"]
    r2 = run_cli(["get", "attribute", "MOCK_EMPTY_STDIN", "--config", cfg])
    assert r2["rc"] == 1


def test_set_attribute_explicit_empty_value_is_allowed(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["add", "attribute", "MOCK_EXPLICIT_EMPTY", "--value", "", "--config", cfg])
    assert r["rc"] == 0
    # pykeepass reads an empty property back as None, so check via `env`,
    # which normalizes with `value or ""`.
    r2 = run_cli(["env", "--config", cfg])
    assert "MOCK_EXPLICIT_EMPTY=" in r2["out"]


def test_set_prompt_abort_saves_nothing(isolated_env, mock_vault, monkeypatch):
    cfg = str(mock_vault["home"] / "cfg.json")

    def raise_eof(prompt=""):
        raise EOFError

    monkeypatch.setattr(cli.getpass, "getpass", raise_eof)
    r = run_cli(["add", "attribute", "MOCK_ABORT", "--config", cfg], stdin_tty=True)
    assert r["rc"] == 1
    assert "Aborted" in r["err"]
    assert "Traceback" not in r["err"]
    r2 = run_cli(["get", "attribute", "MOCK_ABORT", "--config", cfg])
    assert r2["rc"] == 1


def test_set_password_prompt_mismatch_saves_nothing(
    isolated_env, mock_vault, monkeypatch
):
    cfg = str(mock_vault["home"] / "cfg.json")
    answers = iter(["one", "two"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))
    r = run_cli(["add", "password", "--config", cfg], stdin_tty=True)
    assert r["rc"] == 1
    r2 = run_cli(["get", "password", "--config", cfg])
    assert r2["out"].strip() == "placeholder"


def test_python_m_entrypoint_runs(isolated_env):
    import subprocess

    r = subprocess.run(
        [sys.executable, "-m", "kpin", "--version"],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    assert r.returncode == 0
    assert "kpin " in r.stdout


def test_get_password_default_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["get", "password", "--config", cfg])
    assert r["rc"] == 0
    assert r["out"].strip() == "placeholder"


def test_set_password(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["add", "password", "--value", "s3cret", "--config", cfg])
    assert r["rc"] == 0
    r2 = run_cli(["get", "password", "--config", cfg])
    assert r2["out"].strip() == "s3cret"


def test_env_lists_attributes(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["env", "--config", cfg])
    assert r["rc"] == 0
    assert "MOCK_SECRET=MOCK_VAL" in r["out"]
    assert "MOCK_TOKEN=tok-12345" in r["out"]
    assert "MOCK_EMPTY=" in r["out"]


def test_validate_all_present(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["validate", "--config", cfg])
    assert r["rc"] == 1
    assert "MOCK_SECRET: present" in r["out"]
    assert "MOCK_EMPTY: missing" in r["out"]


def test_validate_specific_missing(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["validate", "MOCK_SECRET", "MOCK_GONE", "--config", cfg])
    assert r["rc"] == 1
    assert "MOCK_GONE: missing" in r["out"]


def test_validate_named_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["validate", "--entry", mock_vault["other"], "--config", cfg])
    assert r["rc"] == 0
    assert "MOCK_OTHER: present" in r["out"]
    assert "MOCK_SECRET" not in r["out"]


def test_validate_named_entry_missing(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["validate", "--entry", mock_vault["other"], "MOCK_GONE", "--config", cfg]
    )
    assert r["rc"] == 1
    assert "MOCK_GONE: missing" in r["out"]


def test_get_attachment_to_output_dir_keeps_name(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    out_dir = mock_vault["home"] / "certs"
    r = run_cli(
        [
            "get",
            "attachment",
            mock_vault["att_name"],
            "--output",
            str(out_dir),
            "--config",
            cfg,
        ]
    )
    assert r["rc"] == 0
    written = out_dir / mock_vault["att_name"]
    assert written.read_bytes() == mock_vault["att_bytes"]
    assert r["out"].strip() == str(written)
    assert (written.stat().st_mode & 0o777) == 0o600


def test_get_attachment_output_exact_path_0600(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    exact = str(mock_vault["home"] / "renamed.json")
    r = run_cli(
        [
            "get",
            "attachment",
            mock_vault["att_name"],
            "--output",
            exact,
            "--config",
            cfg,
        ]
    )
    assert r["rc"] == 0
    assert Path(exact).read_bytes() == mock_vault["att_bytes"]
    assert (Path(exact).stat().st_mode & 0o777) == 0o600


def test_get_attachment_without_name_is_usage_error(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["get", "attachment", "--config", cfg])
    assert r["rc"] == 2
    assert "name" in r["err"]


def test_get_attachment_missing_name(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["get", "attachment", "nope.pem", "--config", cfg])
    assert r["rc"] == 1
    assert "nope.pem" in r["err"]


def test_get_attachment_refuses_tty_without_output(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["get", "attachment", mock_vault["att_name"], "--config", cfg],
        tty=True,
    )
    assert r["rc"] == 1
    assert "terminal" in r["err"]
    assert r["out"] == ""


def test_entry_add(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["add", "entry", "API_KEY", "--config", cfg])
    assert r["rc"] == 0
    assert "API_KEY" in r["out"]
    r2 = run_cli(["add", "entry", "AI Providers", "--config", cfg])
    assert r2["rc"] == 0
    r3 = run_cli(["list", "entries", "--config", cfg])
    assert r3["rc"] == 0
    titles = r3["out"].splitlines()
    assert mock_vault["entry"] in titles
    assert "API_KEY" in titles
    assert "AI Providers" in titles


def test_entry_add_duplicate_rejected(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["add", "entry", mock_vault["entry"], "--config", cfg])
    assert r["rc"] == 1
    assert "already exists" in r["err"]


def test_list_entries(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["list", "entries", "--config", cfg])
    assert r["rc"] == 0
    titles = r["out"].splitlines()
    assert mock_vault["entry"] in titles
    assert mock_vault["other"] in titles


def test_list_attributes_default_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["list", "attributes", "--config", cfg])
    assert r["rc"] == 0
    names = r["out"].splitlines()
    assert "MOCK_SECRET" in names
    assert "MOCK_TOKEN" in names
    assert "MOCK_EMPTY" in names
    assert "MOCK_OTHER" not in names
    assert "MOCK_VAL" not in r["out"]


def test_list_attributes_named_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["list", "attributes", "--entry", mock_vault["other"], "--config", cfg])
    assert r["rc"] == 0
    names = r["out"].splitlines()
    assert "MOCK_OTHER" in names
    assert "MOCK_SECRET" not in names


def test_list_attachments_default_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["list", "attachments", "--config", cfg])
    assert r["rc"] == 0
    assert mock_vault["att_name"] in r["out"].split()


def test_list_attachments_named_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["list", "attachments", "--entry", mock_vault["other"], "--config", cfg]
    )
    assert r["rc"] == 0
    assert r["out"].strip() == ""


def test_list_all_full_vault_and_no_secret_values(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    assert run_cli(["add", "entry", "alpha", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "entry", "empty_entry", "--config", cfg])["rc"] == 0
    assert run_cli(["add", "entry", "trashed_entry", "--config", cfg])["rc"] == 0
    assert run_cli(["rm", "entry", "trashed_entry", "--config", cfg])["rc"] == 0

    r = run_cli(["list", "all", "--config", cfg])
    assert r["rc"] == 0
    r_alias = run_cli(["ls", "all", "--config", cfg])
    assert r_alias["rc"] == 0
    assert r_alias["out"] == r["out"]

    expected = "\n".join(
        [
            mock_vault["entry"],
            "  password: set",
            "  attributes:",
            "    MOCK_EMPTY",
            "    MOCK_SECRET",
            "    MOCK_TOKEN",
            "  attachments:",
            f"    {mock_vault['att_name']}",
            f"    {mock_vault['att_name2']}",
            "alpha",
            "  password: unset",
            "empty_entry",
            "  password: unset",
            mock_vault["other"],
            "  password: set",
            "  attributes:",
            "    MOCK_OTHER",
            "",
        ]
    )
    assert r["out"] == expected
    assert "trashed_entry" not in r["out"]
    for secret in (
        "placeholder",
        "MOCK_VAL",
        "tok-12345",
        "OTHER_VAL",
        "BEGIN CERT",
        '"client"',
    ):
        assert secret not in r["out"]
        assert secret not in r["err"]


def test_list_all_scoped_to_single_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(["list", "all", "--entry", mock_vault["other"], "--config", cfg])
    assert r["rc"] == 0
    assert r["out"] == "\n".join(
        [
            mock_vault["other"],
            "  password: set",
            "  attributes:",
            "    MOCK_OTHER",
            "",
        ]
    )

    r_missing = run_cli(["list", "all", "--entry", "nonexistent", "--config", cfg])
    assert r_missing["rc"] == 1

    r_empty = run_cli(["list", "all", "--entry", "", "--config", cfg])
    assert r_empty["rc"] == 1


def test_get_attribute_from_named_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        [
            "get",
            "attribute",
            "MOCK_OTHER",
            "--entry",
            mock_vault["other"],
            "--config",
            cfg,
        ]
    )
    assert r["rc"] == 0
    assert r["out"].strip() == "OTHER_VAL"


def test_get_password_from_named_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    run_cli(
        ["add", "password", "--value", "named-pw", "--entry", mock_vault["other"], "--config", cfg]
    )
    r = run_cli(["get", "password", "--entry", mock_vault["other"], "--config", cfg])
    assert r["rc"] == 0
    assert r["out"].strip() == "named-pw"


def test_set_attribute_on_named_entry(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        [
            "add",
            "attribute",
            "NEW_ATTR",
            "--value",
            "v",
            "--entry",
            mock_vault["other"],
            "--config",
            cfg,
        ]
    )
    assert r["rc"] == 0
    r2 = run_cli(
        [
            "get",
            "attribute",
            "NEW_ATTR",
            "--entry",
            mock_vault["other"],
            "--config",
            cfg,
        ]
    )
    assert r2["out"].strip() == "v"


def test_get_attachment_to_exact_path(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    exact = str(mock_vault["home"] / "renamed.json")
    r = run_cli(
        [
            "get",
            "attachment",
            mock_vault["att_name"],
            "--output",
            exact,
            "--config",
            cfg,
        ]
    )
    assert r["rc"] == 0
    assert Path(exact).read_bytes() == mock_vault["att_bytes"]


def test_set_attachment_to_specific_entry(isolated_env, mock_vault):
    payload = b"ATTACH-CONTENT"
    f = mock_vault["home"] / "data.txt"
    f.write_bytes(payload)

    other_cfg = str(mock_vault["home"] / "other.json")
    (mock_vault["home"] / "other.json").write_text(
        "{\n"
        f'  "name": "mock",\n'
        f'  "db": "{mock_vault["db"]}",\n'
        f'  "keyfile": "{mock_vault["keyfile"]}",\n'
        f'  "entry": "{mock_vault["other"]}"\n'
        "}"
    )

    r = run_cli(["add", "attachment", str(f), "--config", other_cfg])
    assert r["rc"] == 0
    assert "data.txt" in r["out"]

    outfile = str(mock_vault["home"] / "att.out")
    r2 = run_cli(
        [
            "run",
            "--config",
            other_cfg,
            "--attach",
            "data.txt:KPIN_FILE",
            "--",
            sys.executable,
            "-c",
            f"import os; open({outfile!r},'wb').write(open(os.environ['KPIN_FILE'],'rb').read())",
        ]
    )
    assert r2["rc"] == 0
    assert open(outfile, "rb").read() == payload


def test_run_password_opt_in(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "pw.out")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--password",
            "--",
            sys.executable,
            "-c",
            f"import os; open({outfile!r},'w').write(os.environ.get('KPIN_PASSWORD', 'UNSET'))",
        ]
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "placeholder"


def test_run_password_not_injected_by_default(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "pw.out")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--",
            sys.executable,
            "-c",
            f"import os; open({outfile!r},'w').write(os.environ.get('KPIN_PASSWORD', 'UNSET'))",
        ]
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "UNSET"
