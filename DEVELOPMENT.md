# Development

## Prerequisites

- Python 3.12+ (the shipped helper is standard-library only; no pip dependencies)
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
node --test tests/js/poller.test.js tests/js/background.test.js tests/js/popup.test.js \
           tests/js/dashboard.test.js tests/js/content.test.js tests/js/shared.test.js \
           tests/js/audio_core_portable.test.js tests/js/audio_core_worker.test.js \
           tests/js/audio_preprocess.test.js
python scripts/check_extension.py app/extension
pwsh -File tests/ps/Test-Setup.ps1
```

Suites that need a missing tool **skip with their reason** — a skip is never a
pass. Set `BMD_TEST_BROWSER=1` to turn a missing browser into a failure (CI does).
Run the suites you touched, and never report a result you did not run. For
audio/BPM/key changes also run the standalone audit:

```
python tests/audit_bpm_key.py
```

Research harnesses (`tests/beat_experiment.py`, `tests/flux_experiment.py`,
`tests/timbre_experiment.py`) are runnable evidence for `BPM_KEY_AUDIT.md`, not
test suites; they are not picked up by unittest discovery.

## Build

```
python scripts/build_release.py --out dist --require-pinned
```

This writes both setup files, the extension zip, `Application.zip` + `Setup.ps1`,
`SHA256SUMS.txt` and `release.json` into `dist/`. Building first removes the
previous release’s `BraveMusicDownloader-*` files from the output folder, so only
the newest release is ever kept there — do not accumulate per-version copies
elsewhere either. Nothing is signed by the build; signing the finished installers
with `signtool` afterwards is the documented last step, after which the sums must
be regenerated. Two builds from the same sources, Zig version and tool lock
produce byte-identical installers — build twice and compare `SHA256SUMS.txt` to
verify. `scripts/build_launcher.py` builds just the setup program;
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
- Python: standard library only, argv lists (never shell strings) for external
  tools. JavaScript: plain scripts, Node-testable; the YouTube link rules in
  `common.js`, `background.js` and `helper.py` must agree
  (`tests/test_link_rules_agree.py` enforces it).
- Payload files must stay LF-only and PowerShell scripts ASCII-only; the release
  build refuses the tree otherwise (`.gitattributes` keeps the tree LF).
- Deletions only via `bmdfs` boundary helpers; analysis/metadata failures must
  never fail a download. `payload_container.py` and `launcher_core.c` must stay
  byte-compatible.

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

Also update the test literals that pin the version (search for the old version
string under `tests/`).

## Workflow

Work on a branch, keep changes small and coherent, and open a pull request with
the suites you ran and their results. CI (`.github/workflows/ci.yml`, Windows)
runs the Python/JS suites, the extension gate and an online-only gated build on
pushes to `main` and on pull requests.
