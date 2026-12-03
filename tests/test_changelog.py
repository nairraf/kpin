"""Tests for the stdlib changelog generator in scripts/changelog.py.

Every git-backed test builds a synthetic repository under tmp_path with a
hermetic git configuration, so CI's shallow checkout and missing global git
identity cannot affect the result. The real repository's history is never read.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import changelog  # noqa: E402

REPO_URL = "https://github.com/nairraf/kpin"


def _git(repo, *args, check=True):
    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    cmd = [
        "git",
        "-C",
        str(repo),
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "tag.gpgsign=false",
        *args,
    ]
    return subprocess.run(cmd, env=env, check=check, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q")
    _git(path, "symbolic-ref", "HEAD", "refs/heads/main")
    return path


def commit(repo, subject, body=None):
    args = ["commit", "-q", "--allow-empty", "-m", subject]
    if body is not None:
        args += ["-m", body]
    _git(repo, *args)
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def commit_raw(repo, message):
    """Commit an exact message, preserving CRLF and trailing whitespace."""
    message_file = repo / ".git" / "MESSAGE"
    message_file.write_bytes(message.encode("utf-8"))
    _git(
        repo,
        "commit",
        "-q",
        "--allow-empty",
        "-F",
        str(message_file),
        "--cleanup=verbatim",
    )
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def tag(repo, name, annotated=False):
    if annotated:
        _git(repo, "tag", "-a", name, "-m", name)
    else:
        _git(repo, "tag", name)


def render(repo):
    return changelog.build_changelog(repo, REPO_URL)


def headings(text):
    return re.findall(r"^## \[(.+?)\]", text, re.MULTILINE)


def section_body(text, name):
    match = re.search(
        r"^### " + re.escape(name) + r"\n\n(.*?)(?=\n### |\n## |\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    assert match, "missing section {!r} in:\n{}".format(name, text)
    return match.group(1)


def test_parse_conventional_commit_types_and_scopes():
    expected = {
        "feat: x": ("Added", "x"),
        "feat(cli): x": ("Added", "**cli:** x"),
        "fix: y": ("Fixed", "y"),
        "fix(security): z": ("Security", "**security:** z"),
        "security: w": ("Security", "w"),
        "perf: p": ("Changed", "p"),
        "refactor: r": ("Changed", "r"),
        "revert: q": ("Changed", "q"),
    }
    for subject, result in expected.items():
        assert changelog.classify(subject) == result, subject

    for subject in (
        "chore: c",
        "docs: d",
        "ci: i",
        "test: t",
        "style: s",
        "build: b",
    ):
        section, _ = changelog.classify(subject)
        assert section is None, subject


def test_parse_breaking_bang_and_footer_no_duplication(repo):
    # (a) bang only: breaking, no sub-bullet
    assert changelog.classify("feat!: drop old CLI")[0] == "Breaking Changes"
    assert changelog.breaking_note("") is None

    # (b) footer on a normally-mapped type
    body = "BREAKING CHANGE: rejects 0644"
    assert changelog.classify("fix: tightened perms", body)[0] == "Breaking Changes"
    assert changelog.breaking_note(body) == "rejects 0644"

    # (c) omitted type with bang is still breaking
    assert changelog.classify("chore!: drop py38")[0] == "Breaking Changes"

    # (d) hyphenated footer keyword
    body = "BREAKING-CHANGE: hyphen"
    assert changelog.classify("fix: x", body)[0] == "Breaking Changes"
    assert changelog.breaking_note(body) == "hyphen"

    # (e) both bang and footer: exactly one entry, note stops at the blank line
    body = "BREAKING CHANGE: old gone\n\n149 tests pass."
    assert changelog.classify("feat!: verb-noun", body)[0] == "Breaking Changes"
    note = changelog.breaking_note(body)
    assert note == "old gone"
    assert "149 tests pass." not in note

    commit(repo, "feat!: verb-noun", body)
    text = render(repo)
    breaking = section_body(text, "Breaking Changes")
    main_bullets = [line for line in breaking.splitlines() if line.startswith("- ")]
    sub_bullets = [line for line in breaking.splitlines() if line.startswith("  - ")]
    assert len(main_bullets) == 1
    assert sub_bullets == ["  - old gone"]
    assert "149 tests pass." not in text


def test_parse_non_conventional_commits_preserved_in_other():
    for subject in (
        "Add key_dir setting",
        "v0.2.0: typed access",
        "kpin: initial",
        'Revert "feat: foo"',
        "featt: typo",
    ):
        assert changelog.classify(subject) == ("Other", subject), subject


def test_render_unreleased_only_when_no_tags(repo):
    commit(repo, "Add non conventional")
    commit(repo, "fix(security): leak")
    commit(repo, "fix: bug")
    commit(repo, "perf: faster")
    commit(repo, "feat: new thing")
    commit(repo, "docs: noise")
    commit(repo, "ci: noise")
    commit(repo, "chore: noise")
    commit(repo, "feat!: break api")

    text = render(repo)
    assert text.count("## [Unreleased]") == 1
    assert headings(text) == ["Unreleased"]
    assert re.findall(r"^### (.+)$", text, re.MULTILINE) == [
        "Breaking Changes",
        "Added",
        "Changed",
        "Fixed",
        "Security",
        "Other",
    ]
    assert "[Unreleased]: {}/commits/main".format(REPO_URL) in text
    for noise in ("noise",):
        assert noise not in text
    for text_fragment in (
        "break api",
        "new thing",
        "faster",
        "bug",
        "leak",
        "Add non conventional",
    ):
        assert text_fragment in text


def test_render_tag_boundaries_and_semver_ordering(repo):
    commit(repo, "feat: base one")
    tag(repo, "v0.1.0")
    commit(repo, "feat: two")
    tag(repo, "v0.2.0", annotated=True)
    commit(repo, "feat: ten")
    tag(repo, "v0.10.0")
    commit(repo, "feat: after")
    tag(repo, "wip-note")

    text = render(repo)
    assert headings(text) == ["Unreleased", "0.10.0", "0.2.0", "0.1.0"]
    assert "wip-note" not in text
    for fragment in ("base one", "two", "ten", "after"):
        assert text.count(fragment) == 1
    assert "[Unreleased]: {}/compare/v0.10.0...HEAD".format(REPO_URL) in text
    assert "[0.10.0]: {}/compare/v0.2.0...v0.10.0".format(REPO_URL) in text
    assert "[0.2.0]: {}/compare/v0.1.0...v0.2.0".format(REPO_URL) in text
    assert "[0.1.0]: {}/releases/tag/v0.1.0".format(REPO_URL) in text


def test_tag_on_unmerged_branch_ignored(repo):
    commit(repo, "feat: main base")
    _git(repo, "branch", "side")
    _git(repo, "checkout", "-q", "side")
    commit(repo, "feat: side feature")
    tag(repo, "v9.9.9")
    _git(repo, "checkout", "-q", "main")
    commit(repo, "feat: main after")

    text = render(repo)
    assert "9.9.9" not in text
    assert "side feature" not in text


def test_merge_commit_does_not_hide_branch_feats(repo):
    commit(repo, "feat: main base")
    _git(repo, "branch", "feature")
    _git(repo, "checkout", "-q", "feature")
    commit(repo, "feat: hidden feature")
    commit(repo, "fix: hidden fix")
    _git(repo, "checkout", "-q", "main")
    commit(repo, "feat: main work")
    _git(repo, "merge", "-q", "--no-ff", "-m", "Merge branch 'feature'", "feature")

    text = render(repo)
    assert "hidden feature" in section_body(text, "Added")
    assert "hidden fix" in section_body(text, "Fixed")
    assert "Merge branch" not in text


def test_idempotent_two_runs_byte_identical(repo):
    commit(repo, "feat: commit one")
    commit(repo, "fix: commit two")
    commit(repo, "chore: omitted")
    output = repo / "CHANGELOG.md"

    assert changelog.main(["--repo", str(repo)]) == 0
    first = output.read_bytes()
    assert changelog.main(["--repo", str(repo)]) == 0
    second = output.read_bytes()
    assert first == second
    text = first.decode("utf-8")
    assert text.count("commit one") == 1
    assert text.count("commit two") == 1


def test_check_mode_fresh_stale_and_missing(repo, capsys):
    commit(repo, "feat: fresh")
    output = repo / "CHANGELOG.md"

    assert changelog.main(["--repo", str(repo), "--check"]) == 1
    assert "out of date" in capsys.readouterr().err

    assert changelog.main(["--repo", str(repo)]) == 0
    assert changelog.main(["--repo", str(repo), "--check"]) == 0

    output.write_text(
        output.read_text(encoding="utf-8") + "\nstale\n", encoding="utf-8"
    )
    assert changelog.main(["--repo", str(repo), "--check"]) == 1
    assert "out of date" in capsys.readouterr().err

    assert changelog.main(["--repo", str(repo)]) == 0
    commit(repo, "feat: newly added")
    assert changelog.main(["--repo", str(repo), "--check"]) == 1
    assert "out of date" in capsys.readouterr().err


def test_empty_unreleased_when_head_is_tagged(repo):
    commit(repo, "feat: initial")
    tag(repo, "v0.3.0")

    text = render(repo)
    assert headings(text) == ["Unreleased", "0.3.0"]
    between = text.split("## [Unreleased]", 1)[1].split("## [0.3.0]", 1)[0]
    assert "###" not in between
    assert "_No notable" not in between


def test_empty_release_tag_with_only_omitted_commits(repo):
    commit(repo, "feat: initial")
    tag(repo, "v0.3.0")
    commit(repo, "chore: housekeeping")
    tag(repo, "v0.3.1")

    text = render(repo)
    assert headings(text) == ["Unreleased", "0.3.1", "0.3.0"]
    release = text.split("## [0.3.1]", 1)[1].split("## [0.3.0]", 1)[0]
    assert "_No notable user-facing changes._" in release
    assert "[0.3.1]: {}/compare/v0.3.0...v0.3.1".format(REPO_URL) in text


def test_short_hash_fixed_seven_chars_independent_of_core_abbrev(repo):
    full_hash = commit(repo, "feat: abbrev test")
    _git(repo, "config", "core.abbrev", "12")

    text = render(repo)
    shas = re.findall(r"\(`([0-9a-f]+)`\)", text)
    assert shas == [full_hash[:7]]
    assert re.fullmatch(r"[0-9a-f]{7}", shas[0])


def test_multiline_body_with_dashes_and_crlf_not_corrupted(repo):
    message = (
        "feat: real subject\r\n"
        "\r\n"
        "alpha line\r\n"
        "---\r\n"
        "feat: fake injected\r\n"
        "===\r\n"
        "omega line\r\n"
    )
    commit_raw(repo, message)

    text = render(repo)
    assert "\r" not in text
    assert "fake injected" not in text
    assert "### Other" not in text
    assert "real subject" in text
    added = section_body(text, "Added")
    assert len([line for line in added.splitlines() if line.startswith("- ")]) == 1
