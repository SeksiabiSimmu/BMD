# Development

## Prerequisites

- Python 3.12+ (the shipped helper is standard-library based; NumPy ships as a
  pinned tool and is used when present, with a stdlib Goertzel/KK fallback —
  see [`ARCHITECTURE.md`](ARCHITECTURE.md))
- Zig 0.14.1 (builds the C setup program; CI downloads it from ziglang.org)
- Node 20+ (JavaScript test suites only)
- FFmpeg/ffprobe (the audio-pipeline tests drive the real encoder)
- PowerShell 7 (`pwsh`) for the setup-script tests (`Setup.ps1` itself targets
  Windows PowerShell 5.1 compatibility)
- Playwright Chromium only for the browser suite

After cloning, restore the binary icons once (they are stored as embedded data in
`scripts/restore_binaries.py` so the tree stays text-clean):

```
python scripts/restore_binaries.py
```

## Tests

```
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -t tests
node --test "tests/js/*.test.js"
python scripts/check_extension.py app/extension
python scripts/check_doc_links.py
python scripts/check_import_cycles.py
python -m unittest test_setup_ps   # PowerShell harness via its Python wrapper (sets up payload/server)
```

Suites that need a missing tool **skip with their reason** — a skip is never a
pass. Set `BMD_TEST_BROWSER=1` to turn a missing browser into a failure (CI does);
`BMD_TEST_STRICT=1` likewise turns missing pwsh/node/mutagen into failures (CI sets both).
Run the suites you touched, and never report a result you did not run. For
audio/BPM/key changes also run the standalone audit:

```
python tests/audit_bpm_key.py
```

Research harnesses (`tests/beat_experiment.py`, `tests/flux_experiment.py`,
`tests/timbre_experiment.py`) are runnable evidence for
`evaluations/BPM_KEY_AUDIT.md`, not
test suites; they are not picked up by unittest discovery.

CI-enforced gates (Phase 2): `ruff check app scripts tests` blocks in the fast job
(Ruff pinned in `requirements-dev.txt`, config `ruff.toml`; frozen evidence harnesses
carry reasoned per-file ignores there), and gitleaks blocks in the `security` job
(hash-pinned binary, config `.gitleaks.toml`); pip-audit over the dev dependencies is
advisory in the same job. Run `ruff check app scripts tests` and `gitleaks detect`
locally before pushing too.

## Build

```
python scripts/build_release.py --out dist --require-pinned
```

This writes the online setup file, the extension zip, `SHA256SUMS.txt` and
`release.json` into `dist/` (`Setup.ps1` and `Application.zip` are embedded in the
installer, not standalone folder outputs). Building first removes the
previous release’s `BraveMusicDownloader-*` files from the output folder, so only
the newest release is ever kept there — do not accumulate per-version copies
elsewhere either. Nothing is signed by the build. If a code-signing certificate
is available, signing is the documented last step on the finished installer
(the payload container is located through the PE certificate table, so it
stays valid): `signtool sign /fd SHA256 /tr <timestamp-url> /td SHA256
BraveMusicDownloader-Setup.exe`, then verify with `signtool verify /pa`, then
regenerate `SHA256SUMS.txt` (signing changes the bytes, so the build-time sums
no longer match), and update `release.json`'s `signed`/`signature_note`
fields to match what was actually done. Without a certificate the artifact
stays unsigned (`signed: false`) — disclosed in the release notes; never
describe it as signed. Two builds from the same sources, the pinned Zig
0.14.1 and tool lock produce byte-identical installers — build twice and
compare all four outputs to verify (`tests/test_release.py` does this in CI).
CI runs the same command with `--out dist-check` as a gate on pushes to
`main`; the build itself downloads nothing (tools are fetched and verified
at install time). `python scripts/build_release.py --gate-only
--require-pinned` runs just the gates (no compiler needed) and is part of
the standard CI tier, so pull requests are gated too.
`python scripts/release_gate.py` is the local release-readiness gate
(gates + git state + artifact allowlist/hash verification); it publishes
nothing. `scripts/build_launcher.py` builds just the setup program;
`scripts/refresh_tool_lock.py` is the only way to move tool pins.

Publishing (uploading artifacts, tagging, creating a GitHub release) is a separate,
explicit maintainer step — do not do it casually from a development tree.

## Debugging

- Helper log: `%LOCALAPPDATA%\BraveMusicDownloader\logs\helper.log` (also in the
  dashboard’s Diagnostics). Install log:
  `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`.
- `BraveMusicDownloader-Setup.exe /DIAGNOSE` writes a diagnosis report and installs
  nothing; `/SELFTEST` verifies a downloaded installer without installing.
- Native-host check from PowerShell:

  ```
  & "$env:LOCALAPPDATA\BraveMusicDownloader\app\python\python.exe" "$env:LOCALAPPDATA\BraveMusicDownloader\app\installer\installer_core.py" hostcheck --root "$env:LOCALAPPDATA\BraveMusicDownloader"
  ```

- “Files are in use” during setup: close Brave completely (check the tray), then
  run setup again; setup stops the helper right before swapping folders.

## Conventions

- Match the surrounding code’s naming and comment density: dense “why” comments at
  non-obvious branches, no filler. Small, targeted changes; do not rewrite working
  subsystems for style, and do not introduce dependencies or frameworks without
  justification.
- Python: standard library (plus the pinned optional NumPy), argv lists (never
  shell strings) for external tools. JavaScript: plain scripts, Node-testable;
  the YouTube link rules in
  `common.js`, `background.js` and `helper.py` must agree
  (`tests/test_link_rules_agree.py` enforces it).
- Payload files must stay LF-only and PowerShell scripts ASCII-only; the release
  build refuses the tree otherwise (`.gitattributes` keeps the tree LF).
- Deletions only via `bmdfs` boundary helpers; analysis/metadata failures must
  never fail a download. `payload_container.py` and `launcher_core.c` must stay
  byte-compatible.
- Documentation governance (see [`README.md`](README.md) for the map):
  1. One authoritative document per subject — update it, do not fork it.
  2. No Markdown report for every development phase.
  3. Temporary agent outputs stay outside the tracked repository.
  4. Do not commit entire agent conversation logs.
  5. Update existing guides when behaviour changes.
  6. `CHANGELOG.md` entries are for meaningful user-facing changes (it is
     the single version-history/release-notes source).
  7. Technical investigation reports belong in `evaluations/` only when
     they have lasting research value.
  8. Historical project evidence belongs in git history (see
     [`HISTORY.md`](HISTORY.md)), summarised there rather than copied.
  9. Do not duplicate content between the README, the shipped
     `app/README.md` and the guides — link to the authority.
  10. Every internal Markdown link must resolve
      (`python scripts/check_doc_links.py` enforces this in CI).

## Version bump checklist

`scripts/build_release.py` (`check_versions`) refuses a tree whose version
literals disagree. Update all of these together, then run the Python and
PowerShell suites (several tests pin the literal):

- `VERSION`
- `app/extension/manifest.json` (`version`)
- `app/helper/helper.py` (`VERSION`)
- `app/installer/installer_core.py` (`VERSION`)
- `Setup.ps1` (`$script:Version`)
- `app/installer/launcher/setup_version.h` (`SETUP_VERSION_TEXT` plus the
  `SETUP_VER_MAJOR`/`MINOR`/`PATCH` defines the PE version resources compile from)
- `app/installer/launcher/setup.manifest` (`assemblyIdentity version`)
- `CHANGELOG.md` (new top `## x.y.z` section — the first version heading wins)
- `app/README.md` (title version) and `README.md` (“This tree is version …”)
- `app/helper/music_metadata.py` (user-agent version)
- `app/Uninstall.ps1` (header version). There is no separate release-notes
  file: the new top `CHANGELOG.md` section above is the release record.

Also update the test literals that pin the version (search for the old version
string under `tests/`).

## Workflow

Work on a branch, keep changes small and coherent, and open a pull request with
the suites you ran and their results. CI (`.github/workflows/ci.yml`, Windows)
has three tiers: `fast` and `standard` run on every push and pull request
(standard includes the release gates via `--gate-only` and the extension
gate); `full` — browser E2E, the PowerShell harness, launcher tests and the
real gated release build — runs on pushes to `main` and manual dispatch only,
never on pull requests. No tier can publish: there are no secrets, no upload
step and no release permissions anywhere in the workflow.
