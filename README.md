# kpin

Inject secrets from a KeePassXC vault into dev commands — without printing them to stdout.

`kpin` gives you a KeePassXC-backed vault per project, and injects secrets into a child process environment (or materializes a binary attachment to a file) so values never land in shell history, logs, or an agent's context.

## The problem

Every project ends up reinventing secret management. Keys end up in `.env` files that get committed by accident, in shell history, in notes apps, or pasted into chat. When a teammate joins or a machine is rebuilt, there's no single source of truth — just a scramble to reconstruct what's set where.

The tools that exist take two shapes, and both miss the mark for day-to-day dev work:

- **Env-var-only injectors** (kprun, `op run`) inject variables but can't handle *files* — Android keystores, certificates, Firebase configs. You still have to keep those somewhere.
- **Git/file-centric tools** (SOPS, age) encrypt files in the repo but don't inject anything at runtime. Values land in plaintext the moment a process reads them.

`kpin` is built around the cases that actually come up in dev:

- secrets **and** binary files, from one place
- injected into a single child process, never printed
- per-project isolation that is structural, not a convention

## The mental model

Three ideas make kpin easy to use without thinking.

**One vault per project, the keyfile is the key.** Each project gets its own KDBX database *and* its own keyfile. Project A literally cannot open project B's vault — there is no "isolation by convention" to trust or misconfigure. The keyfile never leaves your machine and is never synced.

**The default entry + attributes is the everyday case.** You store secrets as attributes on the vault's **default** entry. The attribute *name* becomes the environment variable name, so `API_KEY` stored as an attribute shows up as `$API_KEY` in your process. No entry names, no flags — you just set and run.

**Named entries are for environments and configs.** When the same project needs different secret sets — production vs. staging vs. test, or separate credentials for separate services — create one entry per environment and pick it at runtime with `--entry NAME`. Same code, same commands, different secrets. Attachments (files) work the same way per entry.

## Install

```bash
git clone https://github.com/nairraf/kpin.git ~/development/kpin
cd ~/development/kpin
uv tool install --editable .   # puts `kpin` on PATH
kpin --version
```

Requires a KeePassXC-compatible KDBX vault. KeePassXC is optional (needed for `kpin init` and GUI editing):
- Linux: `sudo apt install keepassxc` / `dnf install keepassxc`
- macOS: `brew install --cask keepassxc`
- Windows: download from https://keepassxc.org

## Quick start — the easy way

Attributes are stored on the vault's **default entry**, so you usually don't need to think about entries at all:

```bash
cd my-project
kpin init                        # creates vault + keyfile + local .kpin pointer
kpin add attribute API_KEY       # prompts twice, no echo (avoids shell history)
kpin run -- node app.js          # injects API_KEY into the child env only
```

That's it. No entry flags needed. If stdin is not a terminal (a script, a pipe), pass the value
explicitly or use `--stdin` — it reads to **EOF**, so from a terminal you press **Ctrl-D**
(Ctrl-Z, Enter on Windows) after pasting, not Enter.

To check what you have or reveal a value:

```bash
kpin env                         # list all attributes as KEY=value
kpin validate API_KEY DB_URL     # exit 1 if any are missing
kpin get attribute API_KEY       # reveal one value (human/pipe only)
kpin list attributes             # list attribute names (no values)
```

## Environments with named entries

When the same project needs different secret sets, create one entry per environment and switch at runtime. The example below uses prod/qa, but the pattern covers any split — staging, test configs, separate service credentials.

```bash
kpin add entry prod
kpin add entry qa

# write the same attribute on each environment
kpin add attribute API_KEY --entry prod
kpin add attribute API_KEY --entry qa
kpin add attribute DB_URL --entry prod
kpin add attribute DB_URL --entry qa

# pick the environment at runtime — same code, different secrets
kpin run --entry prod -- ./deploy.sh
kpin run --entry qa   -- ./deploy.sh
```

Omit `--entry` and commands target the **default** entry. Everything works per entry — attributes, passwords, and attachments:

```bash
kpin add entry "AI Providers"
kpin add attribute openai_token --entry "AI Providers"
kpin get attribute openai_token --entry "AI Providers"

kpin add entry "API Keys"
kpin add password --entry "API Keys"   # prompts for the password field
kpin get password --entry "API Keys"
kpin get password                            # no --entry = default entry
```

## Files & attachments (certificates, keystores, configs)

Some secrets aren't strings — they're files that have to exist on disk. Attachments are referenced by their exact stored filename:

```bash
kpin add attachment server.pem --entry "AI Providers"
kpin list attachments --entry "AI Providers"          # list attachment names
kpin get attachment server.pem --output ./certs       # extract, keeps the name
kpin run --name server.pem --entry "AI Providers" -- ./start.sh   # temp file as $KPIN_FILE, auto-cleanup
```

`kpin run --name FILE` materializes the attachment to a temp file, sets `$KPIN_FILE` in the child env, and deletes the file when the child exits (unless `--keep`). Extracted files are written owner-only (`0600`).

**Several files at once** — Android/Flutter builds typically need a keystore plus a couple of config files. Use repeatable `--attach NAME:VAR` to expose each file's path under an explicit variable:

```bash
kpin run \
  --attach keystore.jks:KPIN_KEYSTORE \
  --attach google-services.json:KPIN_GS \
  -- ./gradlew assembleDebug
```

Each attachment is materialized to its own temp file (`0600`) and its path is set as the named var; all are deleted when the child exits (unless `--keep`). `--output` is not compatible with `--attach` (one path can't address multiple files); `--name FILE` still works alongside for the single `$KPIN_FILE` case.

## Commands

Every secret access is explicit about **type**, **entry**, and (for attachments) **which file + where it lands**. `--entry NAME` selects an entry by title; omitted → the default entry.

Every secret command is `<verb> <noun>` — `add`, `get`, `list`, `rm`, `mv` over `entry`, `attribute`, `attachment`, `password`:

```text
kpin add attribute API_KEY          # write or replace (prompts, no echo)
kpin add entry npm-nairraf          # create an entry
kpin get attribute API_KEY          # reveal one value (human only)
kpin list attributes                # names only, never values
kpin rm attribute API_KEY           # remove one exact thing
kpin mv entry OLD NEW               # rename
```

`add` on an attribute, password or attachment **replaces** what is there and says which it did: `Added`, `Replaced`, or `Unchanged`. There is no overwrite confirmation — rotation is the normal path, and a prompt on the normal path only teaches people to hit `y`. Removing an entry sends it to the **KeePassXC Recycle Bin** (`rm entry TITLE --purge` deletes for good).

A value comes from `--value`, from `--stdin`, or — when stdin is a terminal and neither is given — from an echo-free prompt asked twice, which saves nothing if the two entries disagree. `--value` and `--stdin` together is an error, and values are never positional (so a stray argument is a usage error, not a silently stored secret). Use `--stdin` in scripts and pipes (`printf %s "$S" | kpin add attribute TOKEN --stdin`); it reads to EOF and says so when stdin is a terminal. Empty input on the `--stdin` or prompt path is refused, so a stray Enter cannot blank a working secret. Aliases: `ls`, `remove`/`del`, `rename`, `attr`, `attach`, `pw`.

| Command | Description |
|---|---|
| `kpin init [--project NAME]` | Create a project vault (keyfile-only) + local `.kpin` |
| `kpin config [KEY [VALUE]]` / `--unset` / `show` / `--local` | Manage settings: global (`vault_dir`, `key_dir`, `clean_env_extra`) or per-project (`--local clean_env_extra`) |
| `kpin status` | Show the active vault |
| `kpin add entry TITLE` | Create a new entry (refuses duplicates) |
| `kpin add attribute KEY [--value V\|--stdin] [--entry NAME]` | Write or replace an attribute (custom property) |
| `kpin add password [--value V\|--stdin] [--entry NAME]` | Write or replace the entry's password field |
| `kpin add attachment [PATH] [--as NAME] [--entry NAME]` | Attach a file; `--as` sets the stored name |
| `kpin list [entries\|attributes\|attachments] [--entry NAME]` | List names only (bare `list` = entries) |
| `kpin get password [--entry NAME]` | Reveal an entry's password |
| `kpin get attribute KEY [--entry NAME]` | Reveal an attribute value |
| `kpin get attachment NAME [--output DIR\|PATH] [--entry NAME]` | Extract an attachment |
| `kpin rm entry TITLE [--purge] [--force]` | Send an entry to the Recycle Bin; `--purge` deletes for good |
| `kpin rm attribute KEY [--entry NAME]` | Remove an attribute |
| `kpin rm attachment NAME [--entry NAME]` | Remove an attachment |
| `kpin mv entry\|attribute\|attachment OLD NEW [--force] [--entry NAME]` | Rename (`--force` only for the configured entry) |
| `kpin env [--entry NAME]` | Print all attributes as `KEY=value` |
| `kpin run [--clean-env] [--entry NAME] [--name FILE] [--attach NAME:VAR] [--output DIR\|PATH] [--keep] [--password] [--] CMD...` | Inject attributes into CMD's env; `--name` also materializes that attachment as `$KPIN_FILE` (auto-deleted unless `--keep`); `--attach NAME:VAR` (repeatable) materializes each attachment and exposes its path as `$VAR`; `--password` also injects the entry password as `$KPIN_PASSWORD`; `--clean-env` starts the child from a minimal env instead of inheriting |
| `kpin validate [KEY...] [--entry NAME]` | Check required attributes are present |
| `kpin scan audit [--silent]` | Audit vault/keyfile/.kpin/git hygiene for secret sprawl |
| `kpin scan history [--shell bash\|zsh\|fish]` | Check shell history for leaked secret values (redacted) |

## Config resolution

`kpin` finds your vault in this order:

1. `--config <path>` flag
2. `$KPIN_CONFIG` env var
3. `--project NAME` flag → `~/.config/kpin/projects.json`
4. `.kpin` file found by walking up from the current directory

Explicit flags outrank implicit discovery: `--project` wins over a `.kpin` in the current tree, so a destructive `rm` can never hit a vault you did not name.

The `.kpin` file is a machine-local pointer (paths only, no secrets) and should be gitignored:

```json
{
  "name": "my-project",
  "db": "~/.kpin/my-project.kdbx",
  "keyfile": "~/.keys/my-project.key",
  "entry": "default"
}
```

Use `--project NAME` from anywhere; it takes precedence over a nearby `.kpin`.

## Settings

`kpin config` manages settings (git-config style). Most settings are **global** in `~/.config/kpin/config.json`; `clean_env_extra` can also be **per-project** in the local `.kpin`.

```bash
kpin config vault_dir ~/.kpin   # where vaults (.kdbx) live (global)
kpin config key_dir ~/.keys     # where keyfiles (.key) live — keep separate from vaults (global)
kpin config show                # show all global settings
kpin config --unset key_dir     # remove a setting (falls back to default)
```

Vaults and keyfiles are kept in separate directories by default so a synced vault directory never carries the keyfiles that unlock it.

## Clean environments (`run --clean-env`)

By default `kpin run` inherits your shell's environment and layers the vault secrets on top. If the parent environment is dirty — a stale `kpin env` export, a leaked secret, a leftover variable — the child sees it, which silently defeats kpin's isolation promise.

`kpin run --clean-env` starts the child from a **minimal, predictable environment** instead:

- **Always kept:** `PATH`, `HOME`, locale (`LANG`/`LC_ALL`/`LC_CTYPE`), `TMPDIR`, `TERM`.
- **Toolchain vars kept if set:** `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `ANDROID_USER_HOME`, `ANDROID_NDK_HOME`, `NDK_HOME`, `JAVA_HOME`, `JAVA_TOOL_OPTIONS`, `GRADLE_HOME`, `GRADLE_USER_HOME`, `PUB_CACHE`, `CHROME_EXECUTABLE` — so Android/Flutter/Java builds work out of the box.
- **Vault secrets** (and `$KPIN_PASSWORD`/`$KPIN_FILE` when requested) are always injected.
- **Everything else from the parent is dropped.**

### Extending the allowlist

If a build needs a variable that isn't in the list, add it at the scope that fits:

```bash
# global — applies to every project (good if you mostly do one kind of dev)
kpin config clean_env_extra "MY_TOOL_VAR,OTHER_VAR"

# per-project — applies only to this project's .kpin (good for multi-language work)
kpin config --local clean_env_extra "MY_TOOL_VAR,OTHER_VAR"

# per-invocation — one-off, no file changes
KPIN_CLEAN_ENV_EXTRA=MY_TOOL_VAR kpin run --clean-env -- ./build.sh
```

The effective allowlist is the union of the built-in list, the global setting, the project's `.kpin`, and the `KPIN_CLEAN_ENV_EXTRA` env var. `--local` targets the `.kpin` walked up from your current directory (run `kpin init` there first); `kpin config --config PATH clean_env_extra ...` targets a specific `.kpin` when you're not in the directory. `vault_dir` and `key_dir` are global-only — they're machine settings, not project settings.

## Auditing for secret sprawl (`kpin scan`)

`kpin scan` finds the mistakes that accumulate despite kpin's guardrails — deterministically, with no content heuristics and no false positives.

**`kpin scan audit`** resolves the vault and checks the setup:

- vault database and keyfile exist
- keyfile permissions are `600` (POSIX)
- `.kpin` is gitignored, not committed
- no `*.kdbx` / `*.key` / `*.keyx` files are tracked in git
- no `.env`-style files (`.env`, `.env.*`) are tracked in git

Each check prints `OK`/`WARN`/`FAIL`. Git checks are skipped in non-git directories (`SKIP: not a git repo`, hidden with `--silent`). Exit code is `1` if anything `FAIL`s — handy for CI or a pre-commit hook.

**`kpin scan history`** checks your shell history for `kpin add` (and legacy `kpin set`) commands that put the secret value on the command line (the thing the prompt and `--stdin` exist to avoid), and reports them **redacted** — it never echoes the value:

```bash
$ kpin scan history
WARN /home/ian/.bash_history: kpin add attribute API_KEY ***
WARN /home/ian/.zsh_history: kpin set password ***        # pre-v9 line, still caught
```

Bash, zsh (extended format), and fish histories are checked; `--shell bash|zsh|fish` restricts to one. History is immutable, so both `add` and the old `set` spelling are matched. The prompting form (`kpin add attribute API_KEY`), `--stdin`, `add entry`, `add attachment`, and all `kpin run` invocations are safe by construction and not flagged — flags such as `--entry` are never mistaken for values. Agent session context is deliberately out of scope — kpin prevents leaks there at the source.

## Security notes

- Keyfile-only vaults: the keyfile **is** the secret. Never sync `~/.keys/*.key` to the cloud.
- `kpin get`/`kpin env` print values to stdout — intended for humans or explicit piping, not agents.
- `kpin run` prints nothing about the secrets; the child inherits them in env only.
- `kpin run --name FILE` cleans up the temp file after the child exits (unless `--keep`).
- Extracted attachments (`--output`) are written with `0600` permissions (owner-only).
- `kpin get attachment` without `--output` refuses to write binary to an interactive terminal — pipe it or use `--output`.
- `kpin run --password` injects the entry password as `$KPIN_PASSWORD` — opt-in only; it exposes the password to the child process, so use it knowingly.
- `kpin run --clean-env` drops the parent environment (except the documented allowlist) so a dirty shell can't leak secrets into the child. Every variable you add to `clean_env_extra` is a potential leak surface — keep the list tight.

## License

MIT
