# Terminal demo

`docs/demo.gif` is rendered from `demo/demo.cast`, which records `demo/demo.sh`
driving a real `kpin` session inside a throwaway `HOME` under `mktemp`. The only
secret in the recording is the obviously fake value `MOCK_API_KEY_9f8e7d`; the
script prints it into `--stdin` but `kpin` never echoes it back.

## Prerequisites

- `kpin` on `PATH` (`kpin --version` → `kpin 0.3.0`).
- `asciinema` **2.4.0** (`asciinema --version`).
- `agg` **v1.9.0**, fetched below and kept outside the repository. The binary is
  never committed.

## 1. Fetch and verify `agg` v1.9.0

Linux (`x86_64`):

```bash
AGG_BIN="${TMPDIR:-/tmp}/agg-v1.9.0"
curl -fsSL -o "$AGG_BIN" \
  https://github.com/asciinema/agg/releases/download/v1.9.0/agg-x86_64-unknown-linux-gnu
echo "f111e315cd71056b116302342553dd765b7297579ed511f111d0cedb442aeda6  $AGG_BIN" \
  | sha256sum -c -
chmod +x "$AGG_BIN"
```

macOS (Apple Silicon, `arm64`):

```bash
AGG_BIN="${TMPDIR:-/tmp}/agg-v1.9.0"
curl -fsSL -o "$AGG_BIN" \
  https://github.com/asciinema/agg/releases/download/v1.9.0/agg-aarch64-apple-darwin
echo "742b2b6230529b72f310acb835e9479496000f2eabc97b0993cabe1d7fe70171  $AGG_BIN" \
  | shasum -a 256 -c -
chmod +x "$AGG_BIN"
```

## 2. Record `demo/demo.cast`

Run from the repository root:

```bash
asciinema rec \
  --overwrite \
  --cols 86 \
  --rows 24 \
  --env TERM \
  --idle-time-limit 2.5 \
  --title "kpin — inject KeePass secrets without printing them" \
  --command "bash demo/demo.sh" \
  demo/demo.cast
```

`demo/demo.sh` resolves `kpin` before overriding `HOME`, creates a temporary
`HOME` and project directory, writes `XDG_CONFIG_HOME` there, unsets
`KPIN_CONFIG`, and removes the whole tree on `EXIT`. Everything in the cast is
`/tmp/...`; no real home directory, keyfile, or vault is touched.

`TYPE_DELAY` (default `0.025`) and `STEP_PAUSE` (default `0.7`) control the
typing pace. The recording should finish with its last event timestamp between
`15` and `25` seconds.

## 3. Render `docs/demo.gif`

```bash
mkdir -p docs
"$AGG_BIN" \
  --theme monokai \
  --font-size 16 \
  --fps-cap 15 \
  --speed 1 \
  demo/demo.cast docs/demo.gif
```

If the GIF ever exceeds the size budget, lower `--fps-cap` to `10` or
`--font-size` to `14` and update this file.

## 4. Post-render checks

Duration (last asciicast event timestamp must be in `[15, 25]` seconds):

```bash
python3 - <<'PY'
import json
lines = open("demo/demo.cast", encoding="utf-8").read().splitlines()
print(json.loads(lines[1:][-1])[0])
PY
```

No real home paths and only the fake value:

```bash
grep -E '/home/|/Users/' demo/demo.cast && exit 1 || true
grep -q 'MOCK_API_KEY_9f8e7d' demo/demo.cast
grep -q 'child: got 19-char secret' demo/demo.cast
```

GIF type and size (`< 1,572,864` bytes, i.e. under 1.5 MiB):

```bash
file docs/demo.gif
wc -c < docs/demo.gif
```

No `agg` binary is tracked:

```bash
git ls-files | grep -E '(^|/)agg($|-)' && exit 1 || true
```
