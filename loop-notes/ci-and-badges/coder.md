# Coder Report: GitHub Actions CI and README Badges

- **Worktree / branch:** `/home/tars/Projects/kpin-ci` on `ci-and-badges`
- **Base:** `f80a0dd` (`origin/main`), brief commit `6b12e63`
- **Implementation commit:** `4534d31` — `ci: add GitHub Actions workflow, commit uv.lock, add README badges`
- **Files changed by this work:** `.github/workflows/ci.yml` (new), `.gitignore`, `uv.lock` (new), `README.md`
- **Not pushed, not tagged, no PR** — as instructed.
- Environment: `uv 0.13.9`, host CPython 3.14.9, uv-managed CPython 3.9.25/3.14.9, Linux x86_64.

The workflow file is a byte-for-byte transcription of the brief's "Complete workflow specification" block: three jobs, `permissions: contents: read`, `concurrency` with `cancel-in-progress`, `timeout-minutes` 15/15/5, `persist-credentials: false` on every checkout, the two pinned SHAs with tag comments, `uv sync --locked`, the wheel/sdist assertions, and the fresh-venv smoke test. No decision was "improved".

---

## Acceptance criteria — evidence

### AC 1 — Workflow exists and parses as YAML

```
$ uv run --with pyyaml --no-project python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))'
YAML_OK
```

Exit `0`, no output from the parser. (PyYAML 1.1 maps the bare `on:` key to boolean `True`, which is why GitHub keeps using it; `safe_load` accepts it without error, which is all this criterion asks.)

### AC 2 — Exactly three jobs, Linux + macOS only, no Windows

```
$ grep -nE '^  [a-z-]+:$|runs-on:|timeout-minutes:|fail-fast|python-version|permissions:|contents: read|cancel-in-progress|persist-credentials' .github/workflows/ci.yml
9:permissions:
10:  contents: read
14:  cancel-in-progress: true
17:  test:
18:    name: Test (Linux, Python ${{ matrix.python-version }})
19:    runs-on: ubuntu-latest
20:    timeout-minutes: 15
22:      fail-fast: false
24:        python-version: ["3.9", "3.14"]
29:          persist-credentials: false
34:          python-version: ${{ matrix.python-version }}
44:  test-macos:
46:    runs-on: macos-latest
47:    timeout-minutes: 15
52:          persist-credentials: false
57:          python-version: "3.14"
67:  package:
69:    runs-on: ubuntu-latest
70:    timeout-minutes: 5
75:          persist-credentials: false
80:          python-version: "3.14"
```

```
$ grep -ci 'windows' .github/workflows/ci.yml
0
```

Three job keys (`test`, `test-macos`, `package`); runners `ubuntu-latest`, `macos-latest`, `ubuntu-latest`; matrix is `["3.9", "3.14"]` with `fail-fast: false`.

### AC 3 — Both `uses:` pinned to verified full SHAs with tag comments

```
$ grep -o 'uses: [^ ]*' .github/workflows/ci.yml | sort -u
uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
uses: astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e

$ grep -n 'uses:' .github/workflows/ci.yml
27:        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
32:        uses: astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e # v10.4.1
50:        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
55:        uses: astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e # v10.4.1
73:        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
78:        uses: astral-sh/setup-uv@2a39bcff78b189a5800d31cfcf0205c7a3e8381e # v10.4.1
```

Six `uses:` entries, two distinct SHAs (I re-checked the API myself rather than relying on the handed-down verification):

```
$ curl -sS https://api.github.com/repos/actions/checkout/git/ref/tags/v7.0.1 | python3 -c '...'
commit 3d3c42e5aac5ba805825da76410c181273ba90b1
$ curl -sS https://api.github.com/repos/astral-sh/setup-uv/git/ref/tags/v10.4.1 | python3 -c '...'
commit 2a39bcff78b189a5800d31cfcf0205c7a3e8381e
```

Both tags are commit refs (no annotated-tag deref needed) and match the pins exactly.

### AC 4 — Least privilege and blast-radius controls

- `permissions: { contents: read }` at workflow level (`ci.yml:9-10`).
- `concurrency.group: ${{ github.workflow }}-${{ github.ref }}`, `cancel-in-progress: true` (`ci.yml:12-14`).
- `timeout-minutes`: `15` (`test`), `15` (`test-macos`), `5` (`package`).
- `persist-credentials: false` on all three `actions/checkout` steps (lines 27-29, 50-52, 73-75).

```
$ grep -c 'pull_request_target' .github/workflows/ci.yml
0
$ grep -c 'secrets' .github/workflows/ci.yml
0
$ grep -c 'actions/cache' .github/workflows/ci.yml
0
```

### AC 5 — Committed lockfile works from a clean clone (both Pythons)

`uv.lock` is no longer ignored and is tracked:

```
$ uv lock
Resolved 34 packages in 9ms
$ git check-ignore -v uv.lock; echo "check-ignore exit=$?"
check-ignore exit=1          # not ignored
$ git ls-files --error-unmatch uv.lock
uv.lock
```

Clean-tree export (`git archive HEAD | tar -x -C "$TMP"`), then the brief's two syncs:

```
$ cd /tmp/opencode/kpin-ac5-SRMt && uv sync --locked --python 3.9
Prepared 1 package in 777ms
Installed 20 packages in 1.18s
 + argon2-cffi==25.1.0
 ...
 + pytest==8.4.2
 + tomli==2.5.0
 + typing-extensions==4.16.0
 + zipp==3.23.1
EXIT=0
$ sha256sum uv.lock
d0a253a50ff4a51df2a3cee83f762144da7c9ff3c97bf7ae91fa464045774b6d  uv.lock
$ .venv/bin/python --version
Python 3.9.25
$ .venv/bin/pytest -q --collect-only
156 tests collected in 0.14s
```

```
$ cd /tmp/opencode/kpin-ac5b-41eW && uv sync --locked --python 3.14
Built kpin @ file:///tmp/opencode/kpin-ac5b-41eW
Prepared 1 package in 470ms
Installed 18 packages in 1.14s
 + argon2-cffi==25.1.0
 ...
 + pytest==9.2.0
 + zipp==4.1.2
EXIT=0
$ sha256sum uv.lock
d0a253a50ff4a51df2a3cee83f762144da7c9ff3c97bf7ae91fa464045774b6d  uv.lock
$ .venv/bin/python --version
Python 3.14.9
```

`uv.lock` is byte-identical before and after both syncs (no rewrite). 20 packages on 3.9, 18 on 3.14 — the backports (`tomli`, `exceptiongroup`, `typing-extensions`) appear only on 3.9, and `pytest` resolves 8.4.2 vs 9.2.0, exactly as the brief predicted.

I also simulated what CI actually does — `astral-sh/setup-uv` sets `UV_PYTHON`, and the job runs bare `uv sync --locked` (no `--python` flag):

```
$ cd /tmp/opencode/kpin-ci-sim-CY7e && env UV_PYTHON=3.9 uv sync --locked
Installed 20 packages in ...
EXIT=0
$ .venv/bin/python --version
Python 3.9.25
$ uv run --no-sync python -c 'import sys; print(sys.version.split()[0])'
3.9.25
$ uv run --no-sync pytest -q --collect-only
156 tests collected in 0.14s
```

Note: the local syncs print `warning: Failed to hardlink files; falling back to full copy` because `/tmp` and the uv cache are on different filesystems here. That is a local artifact of the temp dir, not a CI condition, and is harmless.

### AC 6 — Wheel content assertion and isolated smoke test

Run from a clean export of `HEAD` (`/tmp/opencode/kpin-pkg-wRA1`, no `.venv`, no `dist/`), executing the `run:` bodies parsed straight out of `.github/workflows/ci.yml` with GitHub's Linux default shell invocation (`bash --noprofile --norc -eo pipefail`), each step in a fresh shell with cwd at the workspace root — same semantics as the job. Overall exit `0`. Transcripts verbatim below.

### AC 7 — Two badges, honest platform wording, word budget

```
$ wc -w README.md          # before: 1164
1169 README.md
```

```
$ sed -n '1,5p' README.md
# kpin

[![CI status](https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nairraf/kpin/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/nairraf/kpin)](LICENSE)

$ grep -c '!\[' README.md
2
$ grep -n 'Linux and macOS' README.md
25:Requires Python 3.9+ and `uv` (pykeepass is installed automatically; Linux and macOS tested in CI, Windows untested). No GUI is needed: the vault is a standard KDBX 4 file, so any KeePass-compatible client opens it (KeePassXC, KeePass 2.x, MacPass, KeePassDX, Strongbox).
```

1,169 words, 81 under the 1,250 ceiling. Exactly two badge lines, no release/PyPI badge, and the Windows disclaimer survives verbatim in Ian's framing.

### AC 8 — Badge URL resolution and status parity

```
$ curl -sS https://img.shields.io/github/license/nairraf/kpin | grep -o 'aria-label="[^"]*"' | head -1
aria-label="license: MIT"
$ curl -sS -o /dev/null -w '%{http_code}\n' 'https://github.com/nairraf/kpin/actions/workflows/ci.yml/badge.svg?branch=main'
404
```

License badge is live and correct; `LICENSE` exists at repo root. The native CI badge is 404 today — expected and documented in the brief (risk 5): the workflow does not exist on `main` yet. This half of AC 8 can only be verified by the requester after pushing/merging and letting the first `main` run finish.

### AC 9 — Strict file scope

My commit touches only the four files:

```
$ git show --stat --oneline HEAD
4534d31 ci: add GitHub Actions workflow, commit uv.lock, add README badges
 .github/workflows/ci.yml | 197 ++++++++++
 .gitignore               |   1 -
 README.md                |   5 +-
 uv.lock                  | 979 +++++++++++++++++++++++++++++++++++++++++++++++
 4 files changed, 1180 insertions(+), 2 deletions(-)
```

```
$ git diff --name-only f80a0dd..HEAD
.github/workflows/ci.yml
.gitignore
README.md
loop-notes/ci-and-badges/architect.md
loop-notes/ci-and-badges/prompts/architect.md
loop-notes/ci-and-badges/prompts/coder.md
uv.lock
```

The three `loop-notes/...` entries are the orchestrator's own earlier commits (`6b12e63`, `553501f`), not this work; AC 9 excludes them. No changes to `kpin/`, `tests/`, or `pyproject.toml`, and no `CHANGELOG.md`, `SECURITY.md`, `CONTRIBUTING.md`, release workflow, Codecov config, or extra cache action exist:

```
$ ls CHANGELOG.md SECURITY.md CONTRIBUTING.md .github/workflows
ls: cannot access 'CHANGELOG.md': No such file or directory
ls: cannot access 'SECURITY.md': No such file or directory
ls: cannot access 'CONTRIBUTING.md': No such file or directory
.github/workflows:
ci.yml
```

### Test suite (once, full run)

```
$ time uv run pytest -q
........................................................................ [ 46%]
........................................................................ [ 92%]
............                                                             [100%]
156 passed in 245.98s (0:04:05)

real	4m6.206s
user	7m1.632s
sys	0m26.370s
```

156 passed, 0 failed, 0 skipped. Nothing in `kpin/` or `tests/` was touched.

---

## `package` step transcripts (verbatim)

Executed from a clean `git archive HEAD` export, steps read out of `ci.yml`.

### Step: Build sdist and wheel — `uv build` — exit 0

```
Building source distribution...
running egg_info
creating kpin.egg-info
writing kpin.egg-info/PKG-INFO
writing dependency_links to kpin.egg-info/dependency_links.txt
writing entry points to kpin.egg-info/entry_points.txt
writing requirements to kpin.egg-info/requires.txt
writing top-level names to kpin.egg-info/top_level.txt
writing manifest file 'kpin.egg-info/SOURCES.txt'
reading manifest file 'kpin.egg-info/SOURCES.txt'
adding license file 'LICENSE'
writing manifest file 'kpin.egg-info/SOURCES.txt'
running sdist
running egg_info
writing kpin.egg-info/PKG-INFO
writing dependency_links to kpin.egg-info/dependency_links.txt
writing entry points to kpin.egg-info/entry_points.txt
writing requirements to kpin.egg-info/requires.txt
writing top-level names to kpin.egg-info/top_level.txt
reading manifest file 'kpin.egg-info/SOURCES.txt'
adding license file 'LICENSE'
writing manifest file 'kpin.egg-info/SOURCES.txt'
running check
creating kpin-0.3.0
creating kpin-0.3.0/kpin
creating kpin-0.3.0/kpin.egg-info
creating kpin-0.3.0/tests
copying files to kpin-0.3.0...
copying LICENSE -> kpin-0.3.0
copying README.md -> kpin-0.3.0
copying pyproject.toml -> kpin-0.3.0
copying kpin/__init__.py -> kpin-0.3.0/kpin
copying kpin/__main__.py -> kpin-0.3.0/kpin
copying kpin/cli.py -> kpin-0.3.0/kpin
copying kpin.egg-info/PKG-INFO -> kpin-0.3.0/kpin.egg-info
copying kpin.egg-info/SOURCES.txt -> kpin-0.3.0/kpin.egg-info
copying kpin.egg-info/dependency_links.txt -> kpin-0.3.0/kpin.egg-info
copying kpin.egg-info/entry_points.txt -> kpin-0.3.0/kpin.egg-info
copying kpin.egg-info/requires.txt -> kpin-0.3.0/kpin.egg-info
copying kpin.egg-info/top_level.txt -> kpin-0.3.0/kpin.egg-info
copying tests/test_commands.py -> kpin-0.3.0/tests
copying tests/test_config.py -> kpin-0.3.0/tests
copying tests/test_crud.py -> kpin-0.3.0/tests
copying tests/test_init.py -> kpin-0.3.0/tests
copying tests/test_resolve.py -> kpin-0.3.0/tests
copying tests/test_run.py -> kpin-0.3.0/tests
copying tests/test_scan.py -> kpin-0.3.0/tests
Writing kpin-0.3.0/setup.cfg
Creating tar archive
removing 'kpin-0.3.0' (and everything under it)
Building wheel from source distribution...
running egg_info
writing kpin.egg-info/PKG-INFO
writing dependency_links to kpin.egg-info/dependency_links.txt
writing entry points to kpin.egg-info/entry_points.txt
writing requirements to kpin.egg-info/requires.txt
writing top-level names to kpin.egg-info/top_level.txt
reading manifest file 'kpin.egg-info/SOURCES.txt'
adding license file 'LICENSE'
writing manifest file 'kpin.egg-info/SOURCES.txt'
running bdist_wheel
running build
running build_py
creating build/lib/kpin
copying kpin/__init__.py -> build/lib/kpin
copying kpin/__main__.py -> build/lib/kpin
copying kpin/cli.py -> build/lib/kpin
running egg_info
writing kpin.egg-info/PKG-INFO
writing dependency_links to kpin.egg-info/dependency_links.txt
writing entry points to kpin.egg-info/entry_points.txt
writing requirements to kpin.egg-info/requires.txt
writing top-level names to kpin.egg-info/top_level.txt
reading manifest file 'kpin.egg-info/SOURCES.txt'
adding license file 'LICENSE'
writing manifest file 'kpin.egg-info/SOURCES.txt'
installing to build/bdist.linux-x86_64/wheel
running install
running install_lib
creating build/bdist.linux-x86_64/wheel
creating build/bdist.linux-x86_64/wheel/kpin
copying build/lib/kpin/__init__.py -> build/bdist.linux-x86_64/wheel/./kpin
copying build/lib/kpin/__main__.py -> build/bdist.linux-x86_64/wheel/./kpin
copying build/lib/kpin/cli.py -> build/bdist.linux-x86_64/wheel/./kpin
running install_egg_info
Copying kpin.egg-info to build/bdist.linux-x86_64/wheel/./kpin-0.3.0-py3.14.egg-info
running install_scripts
creating build/bdist.linux-x86_64/wheel/kpin-0.3.0.dist-info/WHEEL
creating '/tmp/opencode/kpin-pkg-wRA1/dist/.tmp-biiwf539/kpin-0.3.0-py3-none-any.whl' and adding 'build/bdist.linux-x86_64/wheel' to it
adding 'kpin/__init__.py'
adding 'kpin/__main__.py'
adding 'kpin/cli.py'
adding 'kpin-0.3.0.dist-info/licenses/LICENSE'
adding 'kpin-0.3.0.dist-info/METADATA'
adding 'kpin-0.3.0.dist-info/WHEEL'
adding 'kpin-0.3.0.dist-info/entry_points.txt'
adding 'kpin-0.3.0.dist-info/top_level.txt'
adding 'kpin-0.3.0.dist-info/RECORD'
removing build/bdist.linux-x86_64/wheel
Successfully built dist/kpin-0.3.0.tar.gz
Successfully built dist/kpin-0.3.0-py3-none-any.whl
```

### Step: Verify wheel and sdist contents — exit 0

```
Verified wheel (9 files) and sdist cleanly for kpin 0.3.0
```

(The assertion script itself is the brief's, unmodified; only its output is reproduced here.)

### Step: Smoke-test installed wheel in fresh venv and temp HOME — exit 0

```
Using CPython 3.14.9
Creating virtual environment at: /tmp/tmp.oYlrvkGZi6/venv
Activate with: source /tmp/tmp.oYlrvkGZi6/venv/bin/activate
Using Python 3.14.9 environment at: /tmp/tmp.oYlrvkGZi6/venv
Resolved 13 packages in 4ms
Prepared 1 package in 1ms
warning: Failed to hardlink files; falling back to full copy. This may lead to degraded performance.
         If the cache and target directories are on different filesystems, hardlinking may not be supported.
         If this is intentional, set `export UV_LINK_MODE=copy` or use `--link-mode=copy` to suppress this warning.
Installed 13 packages in 875ms
 + argon2-cffi==25.1.0
 + argon2-cffi-bindings==26.2.0
 + cffi==2.1.1
 + construct==2.10.70
 + importlib-metadata==10.2.0
 + kpin==0.3.0 (from file:///tmp/opencode/kpin-pkg-wRA1/dist/kpin-0.3.0-py3-none-any.whl)
 + lazy-importer==0.1.0
 + lxml==6.2.1
 + pycparser==3.12
 + pycryptodomex==3.24.2
 + pykeepass==4.2.0
 + pyotp==2.12.4
 + zipp==4.1.2
Created /tmp/tmp.oYlrvkGZi6/proj/.kpin
Created vault: /tmp/tmp.oYlrvkGZi6/home/.kpin/smoke.kdbx
Keyfile: /tmp/tmp.oYlrvkGZi6/home/.keys/smoke.key (keep secret, never sync)
Entry: 'default'
```

Every assertion in the smoke test passed silently: `kpin --version` and `python -m kpin --version` both equalled `kpin 0.3.0`; `.kpin`, `smoke.kdbx`, and `smoke.key` existed; the keyfile was `0600`; `add attribute SMOKE_KEY --stdin` printed `Added SMOKE_KEY` and did **not** echo `smoke-secret-value`; `kpin run -- python -c …` printed exactly `INJECT_OK`. No assertion was weakened and none failed.

---

## Where the brief did not survive contact with reality

Nothing blocked implementation; the workflow is exactly the brief's block. Five honest notes:

1. **The brief's AC 5 recipe only works after `uv.lock` is committed.** `git archive HEAD | tar -x` cannot include an untracked file. I therefore committed the four files first (`4534d31`) and verified against `HEAD`; an implementer who tries the export before staging/committing will silently test a tree without a lockfile. Worth restating in future briefs as "commit, then export".
2. **The sdist is not minimal, and the brief implies it is.** The assertion only forbids agent/secret/note paths, so it passes, but `uv build`'s sdist includes `tests/test_*.py` (7 files) and `kpin.egg-info/*` alongside `LICENSE`, `README.md`, `pyproject.toml`, `kpin/`. The brief's "Facts verified" says the *wheel* contains "`kpin/` and `LICENSE` only", which is true of the wheel; the sdist is broader. If shipping a lean sdist matters, that is a `pyproject.toml`/`MANIFEST` change and explicitly out of scope here. No assertion was altered.
3. **`package` resolves against live PyPI, not `uv.lock`**, so the smoke test installed 13 packages including `pyotp`/`lxml`/`lazy-importer` pulled in by `pykeepass`, not the locked versions tested by the `test` jobs. This is exactly the brief's risk 4 and is intended; the local run confirms the divergence is real and currently benign (`pykeepass==4.2.0` either way).
4. **A hardlink warning appears in local runs** (`/tmp` vs uv cache on different filesystems). Harmless, not reproducible on GitHub runners, no change made.
5. **Two `uses:` SHAs, six `uses:` lines.** AC 3's wording ("Every `uses:` entry … uses a 40-char SHA") and verification step 6 ("two distinct SHAs") are consistent only if read as dedupe; the file has six entries, three per action.

Also as expected, not a defect: the native CI badge returns HTTP 404 until the workflow exists on `main` (brief risk 5), so AC 8's status-parity half is untestable from here.

No real code bug surfaced. The suite, both locked syncs, the build, the assertions, and the smoke test all passed on the first attempt.

---

## Scope confirmation

```
$ git status --porcelain
?? loop-notes/ci-and-badges/prompts/reviewer.md

$ git diff --stat
(empty — all four files are committed in 4534d31)

$ git show --stat --oneline HEAD
4534d31 ci: add GitHub Actions workflow, commit uv.lock, add README badges
 .github/workflows/ci.yml | 197 ++++++++++
 .gitignore               |   1 -
 README.md                |   5 +-
 uv.lock                  | 979 +++++++++++++++++++++++++++++++++++++++++++++++
 4 files changed, 1180 insertions(+), 2 deletions(-)
```

The only untracked path is `loop-notes/ci-and-badges/prompts/reviewer.md`, which was already present in this worktree before I started (the orchestrator's reviewer prompt) and which I did not create or modify. All build/test artefacts (`dist/`, `.venv`, `kpin.egg-info`) were produced in `/tmp/opencode/...` exports, never in the repo — `dist/` and `*.egg-info/` are gitignored in any case.

One thing I did not do and cannot explain: a `.ruff_cache/` directory appeared in the worktree at 00:46 local time, mid-session. No command I ran invokes ruff, and `pyproject.toml` has no ruff configuration. It carries ruff's own nested `.gitignore` containing `*`, so git ignores it and it cannot be committed; `git status --porcelain` stays clean. I left it in place rather than deleting a file I did not create. If it matters, it is safe to `rm -rf`.

Nothing under `~/ai`, `~/.config/kpin`, `~/.kpin`, or `~/.keys` was written. The only kpin command executed anywhere was inside the `package` smoke test, which runs with `HOME` and `XDG_CONFIG_HOME` pointed at its own `mktemp -d` directory.
