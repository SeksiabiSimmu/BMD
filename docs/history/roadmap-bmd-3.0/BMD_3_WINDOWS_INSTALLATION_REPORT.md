# BMD 3.0 — Windows Installation Report (Prompt 11)

Constraint honoured throughout: **nothing was installed on this machine.** The existing 2.7.2 installation (`%LOCALAPPDATA%\BraveMusicDownloader`) was not modified; no registry keys were created or changed; no VM/Sandbox exists on this host (`WindowsSandbox.exe` absent), so clean-machine GUI/silent installs could not be executed here (RC-01 carried).

## What was executed

- **Temp-root installer suites** (real engine, scratch layouts, FakeRegistry + real-file operations): `test_installer` **97 OK**, `test_setup_flow` + `test_manage` **54 OK** — transactional install/repair/uninstall/rollback, ownership-scoped uninstall (music/settings/history preserved by default, history only on typed confirmation), NM registration contents (manifest JSON, `allowed_origins` exactly the pinned ID, launcher path), ARP registration shape, smart-update component reuse, downgrade refusal. All at version **3.0.0** after this milestone's bump.
- **Release gates:** `build_release.py --gate-only` passes at 3.0.0 (versions/identity/payload content).
- **Full build:** Zig 0.14.1 downloaded to a temp dir and **SHA-256-verified against the CI pin** (`554f5378…`), then `build_release.py --out <temp>` produced `BraveMusicDownloader-Setup.exe` (419,361 B, sha256 `716df37f…`) and `BraveMusicDownloader-extension-3.0.0.zip` (93,708 B, `5e6086aa…`) with matching `SHA256SUMS.txt`; `release.json` records pinned tools, source commit `2dbf1f0`, dirty=true (uncommitted 3.0 tree), unsigned by design.
- **`/SELFTEST` on the built installer:** rc=0 — "all 2 files match their SHA-256" (Setup.ps1 + Application.zip), changes nothing.
- **`/EXTRACT` payload inspection:** Application.zip contains the full 3.0 payload (new `ai_service/intelligence/library_service/media_server` modules ship; research modules correctly excluded — `RESEARCH_ONLY` leak check empty).

## NOT executed (explicit)

GUI/silent install on a clean Windows, real-HKCU registration, shortcuts/ARP creation, SmartScreen interaction, in-place 2.7.2→3.0.0 upgrade on a real profile, power-loss-during-install, uninstall on a real profile. The engine-level evidence above covers the same code paths those would exercise; the remaining risk is environment-specific (permissions, AV interference, domain policy) and is exactly what RC-01's clean-VM package (`docs/release/CLEAN-WINDOWS-EXECUTION-PACKAGE.md`) exists to close before public release.
