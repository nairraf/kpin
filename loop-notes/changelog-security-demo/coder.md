# Coder Report: Changelog, Security Policy, and Terminal Demo

- **Worktree:** `~/Projects/kpin-docs`
- **Branch:** `changelog-security-demo` (base `cced977` on `origin/main`)
- **Final commit:** `chore: add changelog generator, security policy, and terminal demo`
- **Scope:** only the ten files named in the brief, plus this report. No changes
  to `kpin/`, `pyproject.toml`, `uv.lock`, or existing tests. Nothing pushed,
  tagged, or opened as a PR. The requester's concurrent
  `chore: reviewer prompt for the docs loop` commit carries the `architect.md`
  count correction and `prompts/reviewer.md`; this report does not change them.
- **Route:** cross-model loop (architect brief → implementer → cold review).

## 1. TDD evidence for the generator

All tests were written before `scripts/changelog.py` existed. The first test was
run against a missing script; later tests were run red against progressively
implemented versions. The merge/tag tests were also re-run against temporary
mutant copies so their red failure shows the actual missing flag, not a fixture
problem.

### Test 1 — `test_parse_conventional_commit_types_and_scopes`

First run, missing script (import error, allowed for the first test only):

```text
$ uv run pytest tests/test_changelog.py::test_parse_conventional_commit_types_and_scopes -q
E   ModuleNotFoundError: No module named 'changelog'
ERROR tests/test_changelog.py
1 error in 0.04s
```

Then against the feat/fix-only skeleton:

```text
E   AssertionError: fix(security): z
E   assert ('Fixed', '**security:** z') == ('Security', '**security:** z')
E     At index 0 diff: 'Fixed' != 'Security'
```

Green after mapping `security`/`fix(security)`/`perf`/`refactor`/`revert` and
omitting `chore`/`docs`/`ci`/`test`/`style`/`build`:

```text
$ uv run pytest tests/test_changelog.py::test_parse_conventional_commit_types_and_scopes -q
1 passed in 0.01s
```

### Test 2 — `test_parse_breaking_bang_and_footer_no_duplication`

No breaking detection yet:

```text
>   assert changelog.classify("feat!: drop old CLI")[0] == "Breaking Changes"
E   AssertionError: assert 'Added' == 'Breaking Changes'
```

Bang handled, footer still ignored:

```text
>   assert changelog.classify("fix: tightened perms", body)[0] == "Breaking Changes"
E   AssertionError: assert 'Fixed' == 'Breaking Changes'
```

Unit assertions green, renderer not yet written:

```text
>   text = render(repo)
E   AttributeError: module 'changelog' has no attribute 'build_changelog'
```

Green (footer extraction stops at the blank line, one bullet, no `149 tests
pass.`): included in the final `13 passed`.

### Test 3 — `test_parse_non_conventional_commits_preserved_in_other`

```text
E   AssertionError: kpin: initial
E   assert ('Other', 'initial') == ('Other', 'kpin: initial')
E     At index 1 diff: 'initial' != 'kpin: initial'
```

Green after unknown conventional types return the whole subject verbatim.

### Test 4 — `test_render_unreleased_only_when_no_tags`

```text
E   AssertionError: assert ['Added', 'Br...', 'Security'] == ['Breaking Ch...ity', 'Other']
E     At index 0 diff: 'Added' != 'Breaking Changes'
```

Green after putting `SECTIONS` in the canonical order.

### Test 5 — `test_render_tag_boundaries_and_semver_ordering`

Lexicographic tag sort produced `0.10.0`, then `0.1.0`, then `0.2.0`:

```text
E   AssertionError: assert ['Unreleased'...0.0', '0.1.0'] == ['Unreleased'...2.0', '0.1.0']
E     At index 2 diff: '0.1.0' != '0.2.0'
```

Green after numeric semver sort with prerelease handling and exact
`--not` ranges.

### Test 6 — `test_tag_on_unmerged_branch_ignored`

Reason-specific red against a mutant with `--merged HEAD` removed from
`for-each-ref`:

```text
E   AssertionError: assert '9.9.9' not in '# Changelog...tag/v9.9.9\n'
E   '9.9.9' is contained here:
E     ## [9.9.9] - 2026-12-03
```

Green with `--merged HEAD` restored.

### Test 7 — `test_merge_commit_does_not_hide_branch_feats`

Reason-specific red against a mutant with `--no-merges` removed:

```text
E   AssertionError: assert 'Merge branch' not in '# Changelog...mmits/main\n'
E   'Merge branch' is contained here:
E     - Merge branch 'feature' (`911740d`)
```

Green with `--no-merges` restored; hidden branch `feat`/`fix` commits appear in
`Added`/`Fixed`.

### Test 8 — `test_idempotent_two_runs_byte_identical`

The first implementation appended to an existing file:

```text
>   assert first == second
E   AssertionError: assert b'# Changelog...ommits/main\n' == b'# Changelog...ommits/main\n'
```

Green after regenerating from scratch and opening the output with
`newline="\n"`.

### Test 9 — `test_check_mode_fresh_stale_and_missing`

`--check` was still a no-op:

```text
>   assert changelog.main(["--repo", str(repo), "--check"]) == 1
E   AssertionError: assert 0 == 1
```

Green after implementing byte comparison, missing-file handling, and the stderr
rebuild hint.

### Test 10 — `test_empty_unreleased_when_head_is_tagged`

```text
E   AssertionError: assert ['0.3.0'] == ['Unreleased', '0.3.0']
E     At index 0 diff: '0.3.0' != 'Unreleased'
```

Green after always emitting `## [Unreleased]` with no empty subsections.

### Test 11 — `test_empty_release_tag_with_only_omitted_commits`

```text
E   AssertionError: assert ['0.3.0'] == ['Unreleased', '0.3.1', '0.3.0']
E     Right contains 2 more items, first extra item: 'Unreleased'
```

Green after keeping tags whose commits are all omitted and emitting
`_No notable user-facing changes._`.

### Test 12 — `test_short_hash_fixed_seven_chars_independent_of_core_abbrev`

`git config core.abbrev 12` with `%h`:

```text
E   AssertionError: assert ['609c19430ab1'] == ['609c194']
E     At index 0 diff: '609c19430ab1' != '609c194'
```

Green after switching to `%H` and slicing `full_hash[:7]` in Python.

### Test 13 — `test_multiline_body_with_dashes_and_crlf_not_corrupted`

Naive record splitting on `---`:

```text
E   AssertionError: assert 'fake injected' not in '# Changelog...mmits/main\n'
E   'fake injected' is contained here:
E     = (`feat: fake injected`)
```

Green after switching to `\x1e`/`\x1f` delimiters and normalising CRLF.

### Final green runs

```text
$ uv run pytest tests/test_changelog.py -q
.............                                                            [100%]
13 passed in 0.32s

$ uv run --python 3.9 pytest tests/test_changelog.py -q
13 passed in 0.85s

$ uv run pytest -q
169 passed in 285.39s (0:04:45)
```

## 2. Acceptance criteria → commands and output

### D1 — stdlib generator, no new dependency

```text
$ wc -l scripts/changelog.py
241 scripts/changelog.py

$ grep -E '^(import|from)' scripts/changelog.py
from __future__ import annotations
import argparse
import re
import subprocess
import sys
from pathlib import Path

$ git diff --stat -- pyproject.toml uv.lock
(empty)
```

`13 passed` above; full suite `169 passed` above.

### D2 — repeatable generation and full history semantics

```text
$ python3 scripts/changelog.py && sha256sum CHANGELOG.md
20aea36e782a2f8d27462b9db75a9e63710323aeebf6e00cdaabe8e95238c44a  CHANGELOG.md
$ python3 scripts/changelog.py && sha256sum CHANGELOG.md
20aea36e782a2f8d27462b9db75a9e63710323aeebf6e00cdaabe8e95238c44a  CHANGELOG.md
```

Byte-identical. A clean clone of the committed repo produces the same bytes:

```text
$ git clone -q . /tmp/opencode/clean-clone
$ python3 scripts/changelog.py --repo /tmp/opencode/clean-clone --output - \
    | diff -u CHANGELOG.md -
(no output, exit 0)
```

Real history checks:

```text
$ grep -c 55979a9 CHANGELOG.md
1
$ grep -n -A1 '55979a9' CHANGELOG.md
14:- verb-noun CLI (add/get/list/rm/mv) with recycle-bin deletion (`55979a9`)
15:  - `kpin set ...` and `kpin entry add ...` are removed; selos and finance must move to `kpin add ...`.
$ grep -c '149 tests pass.' CHANGELOG.md
0
```

The five early non-conventional commits are under `### Other`:

```text
- v0.2.0: typed secret access, entry selection, run materialization (`8412a36`)
- Warn and confirm on kpin init when project name already registered (`c12112e`)
- Add key_dir setting; keep keyfiles separate from vaults (`bb7f03c`)
- Add kpin config command, XDG settings, pytest suite; rename pointer to .kpin (`5638606`)
- kpin: KeePassXC-backed secret injector for dev projects (`8cedd3c`)
```

No `chore:`/`docs:`/`ci:`/`test:`/`style:`/`build:` entries:

```text
$ grep -cE '^(chore|docs|ci|test|style|build):' CHANGELOG.md
0
```

### D3 — `--check` exists but is not in CI

```text
$ python3 scripts/changelog.py --check
exit=0

$ cp CHANGELOG.md /tmp/opencode/stale.md && printf x >> /tmp/opencode/stale.md
$ python3 scripts/changelog.py --check --output /tmp/opencode/stale.md
CHANGELOG.md is out of date. Run: python3 scripts/changelog.py
exit=1

$ grep -ic changelog .github/workflows/ci.yml
0
```

### D4 — truthful `SECURITY.md`

```text
$ grep -c 'https://github.com/nairraf/kpin/security/advisories/new' SECURITY.md
1
$ grep -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' SECURITY.md
(no match, exit 1)
```

It states latest `0.x` only, single maintainer, best-effort, no bounty, and every
in-scope/out-of-scope item from the brief.

**Handoff for Ian (one-time GitHub toggle):** open
`https://github.com/nairraf/kpin/settings/security_analysis` (**Settings → Code
security / Security & analysis**) and enable **Private vulnerability
reporting**. Confirm definitively with
`gh api repos/nairraf/kpin/private-vulnerability-reporting` — it must return
HTTP 200 with `{"enabled": true}`. A reviewer without admin can sign in and open
`https://github.com/nairraf/kpin/security/advisories`; the **Report a
vulnerability** button should be visible. Until the toggle is on, the
`/security/advisories/new` link 404s for signed-in users.

### D5 — real, regenerable, clean demo

```text
$ file docs/demo.gif
docs/demo.gif: GIF image data, version 89a, 848 x 560
$ wc -c < docs/demo.gif
165610

$ grep -E '/home/|/Users/' demo/demo.cast
(no match, exit 1)

$ python3 - <<'PY'
import json
lines = open('demo/demo.cast', encoding='utf-8').read().splitlines()
header = json.loads(lines[0])
events = [json.loads(line) for line in lines[1:] if line.strip()]
text = ''.join(event[2] for event in events)
print('version', header['version'])
print('last timestamp', events[-1][0])
print('MOCK_API_KEY present', 'MOCK_API_KEY' in text)
print('child line present', 'child: got 19-char secret' in text)
PY
version 2
last timestamp 19.439363
MOCK_API_KEY present True
child line present True

$ git ls-files | grep -E '(^|/)agg($|-)'
(no match, exit 1)
```

`demo/README.md` documents the rebuild commands, both `agg` binary URLs/SHAs
(`f111e315…aeda6` for Linux, `742b2b62…0171` for macOS arm64), and the
duration/size/PII checks.

### D6 — minimal README hooks, inside budget

```text
$ wc -w README.md
1199 README.md

$ git diff cced977 -- README.md | grep -E '^[+-]' | grep -E 'Install|Requires Python|Linux and macOS'
(no match, exit 1)

$ grep -n 'docs/demo.gif\|SECURITY.md\|CHANGELOG.md' README.md
14:![kpin terminal demo: init vault, add secret via stdin, inject into a child command without printing it](docs/demo.gif)
160:To report a security vulnerability, see [SECURITY.md](SECURITY.md).
173:Release history lives in [CHANGELOG.md](CHANGELOG.md).
```

### D7 — strict scope and intact `package` job

```text
$ git diff --stat cced977 -- kpin/ pyproject.toml uv.lock \
    tests/test_commands.py tests/test_config.py tests/test_crud.py \
    tests/test_init.py tests/test_resolve.py tests/test_run.py \
    tests/test_scan.py tests/conftest.py tests/helpers.py
(empty)

$ git tag -l
(empty)
$ ls CONTRIBUTING.md .github/ISSUE_TEMPLATE
ls: cannot access 'CONTRIBUTING.md': No such file or directory
ls: cannot access '.github/ISSUE_TEMPLATE': No such file or directory
```

`package` job replay from a clean `git archive HEAD` export:

```text
$ uv build
...
Successfully built dist/kpin-0.3.0.tar.gz
Successfully built dist/kpin-0.3.0-py3-none-any.whl

$ bash pkg-verify.sh
Verified wheel (9 files) and sdist cleanly for kpin 0.3.0
verify exit: 0

$ bash pkg-smoke.sh
...
Created /tmp/tmp.XXXXXX/proj/.kpin
Created vault: /tmp/tmp.XXXXXX/home/.kpin/smoke.kdbx
Keyfile: /tmp/tmp.XXXXXX/home/.keys/smoke.key (keep secret, never sync)
Entry: 'default'
smoke exit: 0
```

The sdist members prove the excludes:

```text
kpin-0.3.0/LICENSE
kpin-0.3.0/PKG-INFO
kpin-0.3.0/README.md
kpin-0.3.0/kpin/{__init__,__main__,cli}.py
kpin-0.3.0/kpin.egg-info/*
kpin-0.3.0/pyproject.toml
kpin-0.3.0/setup.cfg
kpin-0.3.0/tests/test_*.py
```

No `demo/`, `docs/`, `scripts/`, `.gif`, or `.cast` member. The guards also fire
on deliberately mutated sdists:

```text
AssertionError: Forbidden path in sdist: kpin-0.3.0/docs
negative verify exit: 1

AssertionError: Forbidden demo/media asset in sdist: kpin-0.3.0/media/demo.cast
negative suffix verify exit: 1
```

## 3. Demo transcript

```text
$ asciinema cat demo/demo.cast
# 1. Create a per-project vault + 0600 keyfile
$ kpin init --project demo-app
Created /tmp/tmp.wmenGJTCN7/demo-app/.kpin
Created vault: /tmp/tmp.wmenGJTCN7/user/.kpin/demo-app.kdbx
Keyfile: /tmp/tmp.wmenGJTCN7/user/.keys/demo-app.key (keep secret, never sync)
Entry: 'default'
# 2. Store a secret (value never echoed back)
$ printf %s 'MOCK_API_KEY_9f8e7d' | kpin add attribute MOCK_API_KEY --stdin
Added MOCK_API_KEY on 'default'
# 3. Agent-safe inspection: names and presence only
$ kpin list attributes
MOCK_API_KEY
$ kpin validate MOCK_API_KEY
MOCK_API_KEY: present
# 4. Inject into one child process — shell stays clean
$ echo "shell: ${MOCK_API_KEY:-<unset>}"
shell: <unset>
$ kpin run -- sh -c 'echo "child: got ${#MOCK_API_KEY}-char secret"'
child: got 19-char secret
```

Cast header: asciicast v2, `86x24`, `env`: `{"TERM": "xterm-256color"}`, title
`kpin — inject KeePass secrets without printing them`; last event timestamp
`19.439363` seconds.

## 4. Package job replay transcript

Executed from `/tmp/opencode/package-replay`, produced with
`git archive HEAD | tar -x`. The verification and smoke scripts were extracted
verbatim from `.github/workflows/ci.yml` (dedented), not retyped:

```text
$ uv build
Building source distribution...
...
copying tests/test_changelog.py -> kpin-0.3.0/tests
...
Successfully built dist/kpin-0.3.0.tar.gz
Successfully built dist/kpin-0.3.0-py3-none-any.whl

$ bash pkg-verify.sh
Verified wheel (9 files) and sdist cleanly for kpin 0.3.0
verify exit: 0

$ bash pkg-smoke.sh
Using CPython 3.14.9
...
 + kpin==0.3.0 (from file:///tmp/opencode/package-replay/dist/kpin-0.3.0-py3-none-any.whl)
...
Created /tmp/tmp.NV3r6RnS0S/proj/.kpin
Created vault: /tmp/tmp.NV3r6RnS0S/home/.kpin/smoke.kdbx
Keyfile: /tmp/tmp.NV3r6RnS0S/home/.keys/smoke.key (keep secret, never sync)
Entry: 'default'
smoke exit: 0
```

## 5. Things that did not survive contact with reality

1. **Generator size.** The brief estimated `~120–160` lines; the finished
   `scripts/changelog.py` is **241 lines (208 non-blank)**. The extra lines are
   the unambiguous `\x1e`/`\x1f` parser, numeric-prerelease semver key,
   empty-release handling, and `--check`. Behaviour matches the brief; only the
   line-count estimate was low. It remains stdlib-only and Python 3.9-clean.

2. **Demo temp `HOME` name.** The brief's illustrative output used
   `/tmp/tmp.XXXXXX/home/...`. That literal path contains the substring
   `/home/`, which fails the mandatory "zero `/home/` strings in the cast"
   check. `demo/demo.sh` therefore names the throwaway home
   `"$DEMO_ROOT/user"`, so the cast shows `/tmp/tmp.XXXXXX/user/...`. Isolation
   and cleanup are unchanged; only the displayed temp path differs.

3. **Commit counts in the brief were stale.** `cced977` contains **42**
   commits, not 33/34; `HEAD` is 45 after the two loop-prompt commits and this
   `chore:` commit. The commit set in the worked example still matches exactly
   (the two loop prompts are `chore:` and omitted, as is this commit), so the
   generated file is unchanged.

4. **Sdist includes `tests/test_changelog.py` but not `scripts/`.** Setuptools'
   default sdist includes `tests/test_*.py`, and the brief deliberately forbids
   `scripts/` from the sdist. Running `pytest` from an unpacked sdist alone
   would therefore fail to import the generator test. This does not affect
   building or running the published package, and no wheel/sdist assertion was
   weakened; it is recorded because it follows directly from the chosen
   `forbidden_parts` set.
