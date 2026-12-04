import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from tests.helpers import run_cli


def _probe(config_path, outfile):
    return run_cli(
        [
            "run",
            "--config",
            config_path,
            "--",
            sys.executable,
            "-c",
            f"import os; open({outfile!r},'w').write("
            "os.environ.get('MOCK_SECRET','__NONE__') + '|' + "
            "os.environ.get('MOCK_TOKEN','__NONE__') + '|' + "
            "('1' if os.environ.get('MOCK_EMPTY') == '' else '0'))",
        ]
    )


def test_run_injects_env_and_prints_nothing_about_secrets(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "probe.out")
    r = _probe(cfg, outfile)
    assert r["rc"] == 0
    assert open(outfile).read() == "MOCK_VAL|tok-12345|1"
    assert "MOCK_VAL" not in r["err"]
    assert "MOCK_TOKEN" not in r["err"]


def test_run_strips_double_dash(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "probe2.out")
    r = _probe(cfg, outfile)
    assert r["rc"] == 0


def test_run_with_attachment_temp_cleans_up(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "mat.out")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:KPIN_FILE",
            "--",
            sys.executable,
            "-c",
            f"import os; p=os.environ['KPIN_FILE']; "
            f"open({outfile!r},'wb').write(open(p,'rb').read()); "
            f"open({outfile!r}+'.ex', 'w').write('1' if os.path.exists(p) else '0')",
        ]
    )
    assert r["rc"] == 0
    assert open(outfile, "rb").read() == mock_vault["att_bytes"]
    assert open(outfile + ".ex").read() == "1"
    assert not list(Path(tempfile.gettempdir()).glob("kpin-*"))


def test_run_attach_dest_dir_keeps_file(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    out_dir = mock_vault["home"] / "out"
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:@{out_dir}",
            "--keep",
            "--",
            sys.executable,
            "-c",
            "pass",
        ]
    )
    assert r["rc"] == 0
    written = out_dir / mock_vault["att_name"]
    assert written.read_bytes() == mock_vault["att_bytes"]
    assert not written.is_symlink()
    if os.name != "nt":
        assert (written.stat().st_mode & 0o777) == 0o600


def test_run_propagates_child_exit_code(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        ["run", "--config", cfg, "--", sys.executable, "-c", "import sys; sys.exit(7)"]
    )
    assert r["rc"] == 7


def _probe_env(cfg, outfile, checks, clean=False):
    expr = ", ".join(checks)
    args = ["run", "--config", cfg]
    if clean:
        args.append("--clean-env")
    args += [
        "--",
        sys.executable,
        "-c",
        f"import os; open({outfile!r},'w').write('|'.join([{expr}]))",
    ]
    return run_cli(args)


def _env_check(name, expected):
    return f"'1' if os.environ.get({name!r}) == {expected!r} else '0'"


def _env_absent(name):
    return f"'1' if os.environ.get({name!r}) is None else '0'"


def _env_present(name):
    return f"'1' if os.environ.get({name!r}) else '0'"


def test_run_clean_env_drops_parent_vars(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("PARENT_LEAK", "leaky")
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "clean1.out")
    r = _probe_env(
        cfg,
        outfile,
        [
            _env_absent("PARENT_LEAK"),
            _env_check("MOCK_SECRET", "MOCK_VAL"),
            _env_present("PATH"),
            _env_present("HOME"),
        ],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1|1|1"


def test_run_clean_env_injects_secrets(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "clean2.out")
    r = _probe_env(
        cfg,
        outfile,
        [
            _env_check("MOCK_SECRET", "MOCK_VAL"),
            _env_check("MOCK_TOKEN", "tok-12345"),
            _env_check("MOCK_EMPTY", ""),
        ],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1|1"


def test_run_clean_env_keeps_path_and_home(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "clean3.out")
    r = _probe_env(
        cfg,
        outfile,
        [_env_present("PATH"), _env_present("HOME")],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1"


def test_run_default_inherits_parent_vars(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("PARENT_LEAK", "leaky")
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "inherit.out")
    r = _probe_env(
        cfg,
        outfile,
        [_env_check("PARENT_LEAK", "leaky")],
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1"


def test_run_clean_env_composes_with_password_and_attach(
    isolated_env, mock_vault, monkeypatch
):
    monkeypatch.setenv("PARENT_LEAK", "leaky")
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "compose.out")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--clean-env",
            "--password",
            "--attach",
            f"{mock_vault['att_name']}:KPIN_FILE",
            "--",
            sys.executable,
            "-c",
            f"import os; open({outfile!r},'w').write('|'.join(["
            + _env_absent("PARENT_LEAK")
            + ","
            + _env_check("KPIN_PASSWORD", "placeholder")
            + ","
            + _env_present("KPIN_FILE")
            + ","
            + _env_check("MOCK_SECRET", "MOCK_VAL")
            + "]))",
        ]
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1|1|1"


def test_run_clean_env_keeps_toolchain_vars(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("ANDROID_HOME", "/opt/android-sdk")
    monkeypatch.setenv("JAVA_HOME", "/usr/lib/jvm/java-17")
    monkeypatch.setenv("GRADLE_USER_HOME", "/tmp/gradle-home")
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "toolchain.out")
    r = _probe_env(
        cfg,
        outfile,
        [
            _env_check("ANDROID_HOME", "/opt/android-sdk"),
            _env_check("JAVA_HOME", "/usr/lib/jvm/java-17"),
            _env_check("GRADLE_USER_HOME", "/tmp/gradle-home"),
        ],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1|1"


def test_run_clean_env_global_extra(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("MY_GLOBAL_VAR", "gval")
    run_cli(["config", "clean_env_extra", "MY_GLOBAL_VAR"])
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "gextra.out")
    r = _probe_env(
        cfg,
        outfile,
        [_env_check("MY_GLOBAL_VAR", "gval")],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1"


def test_run_clean_env_project_extra(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("MY_PROJECT_VAR", "pval")
    cfg = str(mock_vault["home"] / "cfg.json")
    data = json.loads(open(cfg).read())
    data["clean_env_extra"] = ["MY_PROJECT_VAR"]
    open(cfg, "w").write(json.dumps(data))
    outfile = str(mock_vault["home"] / "pextra.out")
    r = _probe_env(
        cfg,
        outfile,
        [_env_check("MY_PROJECT_VAR", "pval")],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1"


def test_run_clean_env_global_and_project_extra_union(
    isolated_env, mock_vault, monkeypatch
):
    monkeypatch.setenv("GLOBAL_ONLY", "g")
    monkeypatch.setenv("PROJECT_ONLY", "p")
    monkeypatch.setenv("BOTH", "b")
    run_cli(["config", "clean_env_extra", "GLOBAL_ONLY,BOTH"])
    cfg = str(mock_vault["home"] / "cfg.json")
    data = json.loads(open(cfg).read())
    data["clean_env_extra"] = ["PROJECT_ONLY", "BOTH"]
    open(cfg, "w").write(json.dumps(data))
    outfile = str(mock_vault["home"] / "union.out")
    r = _probe_env(
        cfg,
        outfile,
        [
            _env_check("GLOBAL_ONLY", "g"),
            _env_check("PROJECT_ONLY", "p"),
            _env_check("BOTH", "b"),
        ],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1|1"


def test_run_clean_env_env_override(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("MY_ENV_VAR", "eval")
    monkeypatch.setenv("KPIN_CLEAN_ENV_EXTRA", "MY_ENV_VAR")
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "envoverride.out")
    r = _probe_env(
        cfg,
        outfile,
        [_env_check("MY_ENV_VAR", "eval")],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1"


def test_run_clean_env_all_sources_union(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("GLOBAL_VAR", "g")
    monkeypatch.setenv("PROJECT_VAR", "p")
    monkeypatch.setenv("ENV_VAR", "e")
    monkeypatch.setenv("KPIN_CLEAN_ENV_EXTRA", "ENV_VAR")
    run_cli(["config", "clean_env_extra", "GLOBAL_VAR"])
    cfg = str(mock_vault["home"] / "cfg.json")
    data = json.loads(open(cfg).read())
    data["clean_env_extra"] = ["PROJECT_VAR"]
    open(cfg, "w").write(json.dumps(data))
    outfile = str(mock_vault["home"] / "allsources.out")
    r = _probe_env(
        cfg,
        outfile,
        [
            _env_check("GLOBAL_VAR", "g"),
            _env_check("PROJECT_VAR", "p"),
            _env_check("ENV_VAR", "e"),
        ],
        clean=True,
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1|1"


def test_run_attach_multi_materializes_and_cleans_up(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "attach.out")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:KPIN_JSON",
            "--attach",
            f"{mock_vault['att_name2']}:KPIN_PEM",
            "--",
            sys.executable,
            "-c",
            f"import os; "
            f"open({outfile!r}+'.j','wb').write(open(os.environ['KPIN_JSON'],'rb').read()); "
            f"open({outfile!r}+'.p','wb').write(open(os.environ['KPIN_PEM'],'rb').read()); "
            f"open({outfile!r}+'.ex','w').write('1' if os.path.exists(os.environ['KPIN_JSON']) else '0')",
        ]
    )
    assert r["rc"] == 0
    assert open(outfile + ".j", "rb").read() == mock_vault["att_bytes"]
    assert open(outfile + ".p", "rb").read() == mock_vault["att_bytes2"]
    assert open(outfile + ".ex").read() == "1"
    assert not list(Path(tempfile.gettempdir()).glob("kpin-*"))


def test_run_removed_name_and_output_flags_rejected(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r_name = run_cli(
        ["run", "--config", cfg, "--name", mock_vault["att_name"], "--", "echo", "hi"]
    )
    assert r_name["rc"] == 2
    assert "--name" in r_name["err"]

    r_out = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--output",
            str(mock_vault["home"] / "out"),
            "--",
            "echo",
            "hi",
        ]
    )
    assert r_out["rc"] == 2
    assert "--output" in r_out["err"]


def test_run_attach_keep_persists_temp_files(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "attach_keep.out")
    dest = mock_vault["home"] / "kept_dir" / "custom.pem"
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:KPIN_JSON",
            "--attach",
            f"{mock_vault['att_name2']}:@{dest}",
            "--keep",
            "--",
            sys.executable,
            "-c",
            f"import os; open({outfile!r},'w').write(os.environ['KPIN_JSON'])",
        ]
    )
    assert r["rc"] == 0
    kept = open(outfile).read().strip()
    try:
        assert Path(kept).name.startswith("kpin-")
        assert Path(kept).exists()
        assert Path(kept).read_bytes() == mock_vault["att_bytes"]
        assert dest.exists()
        assert not dest.is_symlink()
        assert dest.read_bytes() == mock_vault["att_bytes2"]
        if os.name != "nt":
            assert (Path(kept).stat().st_mode & 0o777) == 0o600
            assert (dest.stat().st_mode & 0o777) == 0o600
    finally:
        if os.path.exists(kept):
            os.unlink(kept)


def test_run_attach_invalid_specs(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    bad_specs = [
        "no-colon",
        "a:b:c",
        ":VAR",
        "name:",
        "name:1BAD",
        "name:FOO\n",
        "name:@",
        "name:@   ",
        ":@/tmp/x",
        "name:@bad\x00path",
    ]
    for spec in bad_specs:
        r = run_cli(["run", "--config", cfg, "--attach", spec, "--", "echo", "hi"])
        assert r["rc"] == 1, spec
        assert "--attach" in r["err"], spec


def test_run_attach_duplicate_var_rejected(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:KPIN_X",
            "--attach",
            f"{mock_vault['att_name2']}:KPIN_X",
            "--",
            "echo",
            "hi",
        ]
    )
    assert r["rc"] == 1
    assert "Duplicate env var" in r["err"]


def test_run_attach_dest_exact_path_0600_regular_file_and_cleans_up(
    isolated_env, mock_vault
):
    cfg = str(mock_vault["home"] / "cfg.json")
    dest = mock_vault["home"] / "nested" / "sub" / "service-account.json"
    probe = mock_vault["home"] / "dest_exact.out"
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:@{dest}",
            "--",
            sys.executable,
            "-c",
            "import os, pathlib; "
            f"p = pathlib.Path({str(dest)!r}); "
            f"mode = (p.stat().st_mode & 0o777) if os.name != 'nt' else 0o600; "
            f"open({str(probe)!r}, 'wb').write(p.read_bytes() + b'|' + (b'0' if p.is_symlink() else b'1') + b'|' + oct(mode).encode())",
        ]
    )
    assert r["rc"] == 0
    assert probe.read_bytes() == mock_vault["att_bytes"] + b"|1|" + oct(0o600).encode()
    assert not dest.exists()
    assert not dest.is_symlink()


def test_run_attach_dest_dir_trailing_slash_dotted_and_existing_dir(
    isolated_env, mock_vault
):
    cfg = str(mock_vault["home"] / "cfg.json")
    dotted_dir = mock_vault["home"] / "dir.v1"
    existing_dir = mock_vault["home"] / "existing_dir"
    existing_dir.mkdir()
    target1 = dotted_dir / mock_vault["att_name"]
    target2 = existing_dir / mock_vault["att_name2"]
    probe = mock_vault["home"] / "dest_dirs.out"

    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:@{dotted_dir}/",
            "--attach",
            f"{mock_vault['att_name2']}:@{existing_dir}",
            "--",
            sys.executable,
            "-c",
            "import pathlib; "
            f"b1 = pathlib.Path({str(target1)!r}).read_bytes(); "
            f"b2 = pathlib.Path({str(target2)!r}).read_bytes(); "
            f"open({str(probe)!r}, 'wb').write(b1 + b'||' + b2)",
        ]
    )
    assert r["rc"] == 0
    assert probe.read_bytes() == mock_vault["att_bytes"] + b"||" + mock_vault["att_bytes2"]
    assert not target1.exists()
    assert not target2.exists()


def test_run_attach_var_and_dest_together_cleans_up(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    dest = mock_vault["home"] / "combined" / "cert.pem"
    probe = mock_vault["home"] / "combined.out"
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:KPIN_JSON",
            "--attach",
            f"{mock_vault['att_name2']}:@{dest}",
            "--",
            sys.executable,
            "-c",
            "import os, pathlib; "
            f"j = pathlib.Path(os.environ['KPIN_JSON']).read_bytes(); "
            f"p = pathlib.Path({str(dest)!r}).read_bytes(); "
            f"open({str(probe)!r}, 'wb').write(j + b'||' + p)",
        ]
    )
    assert r["rc"] == 0
    assert probe.read_bytes() == mock_vault["att_bytes"] + b"||" + mock_vault["att_bytes2"]
    assert not dest.exists()
    assert not list(Path(tempfile.gettempdir()).glob("kpin-*"))


def test_run_attach_dest_refuses_existing_regular_file(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    existing = mock_vault["home"] / "do-not-touch.json"
    existing.write_bytes(b"KEEP_ME")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:@{existing}",
            "--",
            sys.executable,
            "-c",
            "pass",
        ]
    )
    assert r["rc"] == 1
    assert "Refusing to overwrite" in r["err"]
    assert existing.exists()
    assert existing.read_bytes() == b"KEEP_ME"

    r_ancestor = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:@{existing}/child.json",
            "--",
            sys.executable,
            "-c",
            "pass",
        ]
    )
    assert r_ancestor["rc"] == 1
    assert "Could not write attachment" in r_ancestor["err"]
    assert existing.read_bytes() == b"KEEP_ME"


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlinks")
def test_run_attach_dest_refuses_symlinks(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    real_target = mock_vault["home"] / "real.txt"
    real_target.write_bytes(b"ORIGINAL")
    valid_link = mock_vault["home"] / "valid-link.json"
    valid_link.symlink_to(real_target)
    dangling_link = mock_vault["home"] / "dangling-link.json"
    dangling_link.symlink_to(mock_vault["home"] / "nonexistent-target.json")

    for link in (valid_link, dangling_link):
        r = run_cli(
            [
                "run",
                "--config",
                cfg,
                "--attach",
                f"{mock_vault['att_name']}:@{link}",
                "--",
                sys.executable,
                "-c",
                "pass",
            ]
        )
        assert r["rc"] == 1
        assert "Refusing to overwrite" in r["err"]
        assert link.is_symlink()
    assert real_target.read_bytes() == b"ORIGINAL"


def test_run_attach_prevalidation_prevents_partial_temp_leak(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    existing = mock_vault["home"] / "conflict.pem"
    existing.write_bytes(b"PREEXISTING")
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:KPIN_JSON",
            "--attach",
            f"{mock_vault['att_name2']}:@{existing}",
            "--",
            sys.executable,
            "-c",
            "pass",
        ]
    )
    assert r["rc"] == 1
    assert "Refusing to overwrite" in r["err"]
    assert existing.read_bytes() == b"PREEXISTING"
    assert not list(Path(tempfile.gettempdir()).glob("kpin-*"))


def test_run_attach_duplicate_dest_rejected(isolated_env, mock_vault):
    cfg = str(mock_vault["home"] / "cfg.json")
    out_dir = mock_vault["home"] / "dupdir"

    r1 = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:@dupdir/out.json",
            "--attach",
            f"{mock_vault['att_name2']}:@./dupdir/out.json",
            "--",
            "echo",
            "hi",
        ]
    )
    assert r1["rc"] == 1
    assert "Duplicate destination" in r1["err"]

    r2 = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--attach",
            f"{mock_vault['att_name']}:@{out_dir}/",
            "--attach",
            f"{mock_vault['att_name2']}:@{out_dir / mock_vault['att_name']}",
            "--",
            "echo",
            "hi",
        ]
    )
    assert r2["rc"] == 1
    assert "Duplicate destination" in r2["err"]


def test_run_attach_composes_with_clean_env(isolated_env, mock_vault, monkeypatch):
    monkeypatch.setenv("PARENT_LEAK", "leaky")
    cfg = str(mock_vault["home"] / "cfg.json")
    outfile = str(mock_vault["home"] / "attach_clean.out")
    dest = mock_vault["home"] / "clean_dest" / "cert.pem"
    r = run_cli(
        [
            "run",
            "--config",
            cfg,
            "--clean-env",
            "--attach",
            f"{mock_vault['att_name']}:KPIN_JSON",
            "--attach",
            f"{mock_vault['att_name2']}:@{dest}",
            "--",
            sys.executable,
            "-c",
            f"import os, pathlib; open({outfile!r},'w').write('|'.join(["
            f"'1' if os.environ.get('PARENT_LEAK') is None else '0',"
            f"'1' if os.environ.get('KPIN_JSON') else '0',"
            f"'1' if pathlib.Path({str(dest)!r}).read_bytes() == {mock_vault['att_bytes2']!r} else '0',"
            f"'1' if os.environ.get('MOCK_SECRET') == 'MOCK_VAL' else '0']))",
        ]
    )
    assert r["rc"] == 0
    assert open(outfile).read() == "1|1|1|1"
    assert not dest.exists()


def _wait_for_marker(marker: Path, timeout: float = 5.0) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if marker.exists():
            return marker.read_text(encoding="utf-8").strip()
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for child ready marker: {marker}")


def _run_signal_test(mock_vault, sig: int, keep: bool = False):
    cfg = str(mock_vault["home"] / "cfg.json")
    dest_file = mock_vault["home"] / "sig_dest" / "cert.pem"
    marker = mock_vault["home"] / "ready.marker"
    marker_tmp = mock_vault["home"] / "ready.marker.tmp"
    child_code = (
        "import os, pathlib, time; "
        f"pathlib.Path({str(marker_tmp)!r}).write_text(os.environ['KPIN_JSON'], encoding='utf-8'); "
        f"os.replace({str(marker_tmp)!r}, {str(marker)!r}); "
        "time.sleep(30)"
    )
    cmd = [
        sys.executable,
        "-m",
        "kpin",
        "run",
        "--config",
        cfg,
        "--attach",
        f"{mock_vault['att_name']}:KPIN_JSON",
        "--attach",
        f"{mock_vault['att_name2']}:@{dest_file}",
    ]
    if keep:
        cmd.append("--keep")
    cmd += ["--", sys.executable, "-c", child_code]

    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        preexec_fn=(lambda: signal.signal(sig, signal.SIG_DFL)) if os.name != "nt" else None,
    )
    temp_path = None
    try:
        temp_path = Path(_wait_for_marker(marker))
        assert temp_path.exists()
        assert dest_file.exists()
        proc.send_signal(sig)
        rc = proc.wait(timeout=5)
        assert rc == 128 + sig
        if keep:
            assert temp_path.exists()
            assert dest_file.exists()
        else:
            assert not temp_path.exists()
            assert not dest_file.exists()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        if keep and temp_path is not None and temp_path.exists():
            temp_path.unlink()


@pytest.mark.skipif(os.name == "nt", reason="POSIX SIGTERM handling")
def test_run_sigterm_cleans_up_temp_and_dest(isolated_env, mock_vault):
    _run_signal_test(mock_vault, signal.SIGTERM, keep=False)


@pytest.mark.skipif(not hasattr(signal, "SIGHUP"), reason="POSIX SIGHUP required")
def test_run_sighup_cleans_up_temp_and_dest(isolated_env, mock_vault):
    _run_signal_test(mock_vault, signal.SIGHUP, keep=False)


@pytest.mark.skipif(os.name == "nt", reason="POSIX SIGTERM handling")
def test_run_sigterm_with_keep_preserves_files(isolated_env, mock_vault):
    _run_signal_test(mock_vault, signal.SIGTERM, keep=True)
