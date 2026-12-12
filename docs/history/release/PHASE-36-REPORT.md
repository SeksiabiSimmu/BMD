# BMD Phase 36 — Windows Sandbox / VM Provisioning & Real-World E2E

Date: 2026-12-12 · Target 2.7.1 · Verdict: **D. BLOCKED — ENVIRONMENT OR AUTHORIZATION REQUIRED**

The capability audit (§3) proves this machine **can** run Windows Sandbox —
Windows 11 Pro, firmware virtualization already ON, SLAT present, ample
disk — but the Sandbox/Hyper-V optional features are **not enabled**, and
enabling them requires an elevated (administrator) PowerShell plus a
**reboot**. Both are explicit stop conditions (§2/§14: no silent feature
enablement, admin changes and reboots need owner approval). Per instructions
I stopped at the approval boundary, verified and recorded all artifact
hashes, and prepared a ready-to-run Sandbox workflow (`.wsb` + in-sandbox
driver script, evidence dir) so execution can start immediately after the
owner enables the feature. No system changes were made; nothing was
installed on the everyday environment.

## 1. Environment capability audit — PASS (executed; evidence: `../../../evaluations/release/phase36-evidence/capability-audit.txt`)

| Item | Result |
|---|---|
| Windows edition | **Windows 11 Pro** (`EditionID=Professional`, Client), DisplayVersion 26H2 |
| Build | 10.0.26300.9974 (Insider/Canary-class build) |
| Activation | RETAIL channel (summary query; edition activated) |
| CPU | Intel i7-12650H, 10 cores / 16 logical (Katana 17 B12VGK, MSI) |
| Firmware virtualization | **Enabled=true**; VM monitor extensions=yes; SLAT=yes → **no BIOS/UEFI change needed** |
| Hypervisor present | False (not currently running) |
| Windows Sandbox feature | **Not enabled**: `WindowsSandbox.exe`/`WindowsSandboxCmd.exe` absent; `Get-WindowsOptionalFeature` states not queryable from the current non-elevated shell ("requires elevation"), binaries/services/cmdlets absent |
| Hyper-V | Not enabled (no `Get-VM` cmdlet, no `vmwp`/`vmcompute` services; `hvhost` present but Stopped/Manual) |
| WSL | Not installed (`wsl --status`: not installed) |
| Docker / VMware / VirtualBox | None installed |
| RAM | 15.71 GB total, **4.42 GB free at audit time** (owner apps running) |
| Disk C: | **222.7 GB free** (of ~929 GB) |
| Current shell | Not elevated (`ElevatedAdmin=False`) |

## 2. Selected virtualization method — Windows Sandbox (Option A), pending owner enablement

Sandbox is the preferred path and this machine meets every prerequisite
except the feature toggle:

- Edition Pro ✓ (Sandbox requires Pro/Enterprise ≥ Win10 18362; docs via
  Context7 `/microsoft/windows-sandbox`)
- Firmware VT-x + SLAT ✓ already on (no BIOS change — the usual blocker is absent)
- Disk ✓ (222 GB free; Sandbox itself needs little host disk)
- RAM ⚠️ tight while host apps run: configure `<MemoryInMB>4096</MemoryInMB>`
  (prepared `.wsb` does) and close heavy host apps during runs; 15.7 GB host
  can host a 4 GB Sandbox comfortably once Brave/dev tools are closed
- Licensing ✓ Sandbox runs under the host's retail Pro license — no
  separate Windows license or activation needed (unlike a Hyper-V VM)
- Insider build note: 26300 is a preview build; Sandbox is supported on Pro
  Insider builds per Microsoft docs, but a preview-build quirk on first
  launch is a residual risk to watch (fallback = Option B)

**Exact owner steps (Option A — recommended):**

1. Open **PowerShell as Administrator**, run:
   `Enable-WindowsOptionalFeature -Online -FeatureName "Containers-DisposableClientVM" -All`
2. **Reboot** when prompted (feature install requires it — Microsoft's own
   `VerifySandbox` helper returns `RestartNeeded` on this path).
3. In a new task, say "Sandbox enabled" — Phase 37 then launches
   `../../../evaluations/release/phase36-evidence/bmd-sandbox.wsb` (prepared, §3)
   and executes §6–§11 of the Phase-36 plan inside it.

**Option B (Hyper-V VM), if Sandbox misbehaves on this Insider build:**
same elevation+reboot for feature `Microsoft-Hyper-V-All`, then a Gen-2 VM
(4 GB RAM given host constraints — not 8 GB until host apps are closed —
64 GB disk, official Windows 11 ISO; note a VM needs its own license or a
90-day evaluation ISO), checkpoint before testing. More setup than Sandbox
for no benefit here.

**Option C (VirtualBox/VMware):** neither installed; installing one needs
owner authorization (§2) and conflicts with Hyper-V/hypervisor settings —
not recommended.

## 3. Provisioning details — PREPARED, NOT EXECUTED (blocked at §14 boundary)

Host-side workflow prepared in `../../../evaluations/release/phase36-evidence/`:

- `bmd-sandbox.wsb` — maps `../../../evaluations/release/dist-rc/` read-only to `C:\BMD`, maps the
  evidence dir writable to `C:\Evidence`, `MemoryInMB=4096`, networking
  Default (online variant; offline variant = `<Networking>Disable</Networking>`),
  LogonCommand runs the driver script.
- `sandbox-share/run-e2e.ps1` — **draft, never executed**: environment
  snapshot, pre-state registry check, artifact hash verification (table
  machine-verified against the manifest this phase), both `//SELFTEST`s,
  online install via the real binary's documented `/VERYSILENT` switch
  (→ `Setup.ps1 -Mode Silent` → `installer_core --registry winreg`, i.e.
  **real registry**, unlike the suite's fake registry), post-install
  filesystem/registry assertions (install root, `tools/licenses/FFmpeg-*`,
  HKCU Brave + Chrome `NativeMessagingHosts` exports), screenshot capture
  to the mapped evidence folder. Brave/extension/upgrade/uninstall steps
  are stubbed as Phase-37 TODOs in the script.
- `sandbox-share/logs/` — Sandbox-side log landing zone (appears in the
  host evidence dir during runs).

Why `/VERYSILENT` fidelity matters: the launcher maps it to
`LC_ACTION_INSTALL` + `LC_UI_SILENT` (launcher_core.c:443-513), and
`installer_core` supports `--registry winreg`, `--json-report`,
`--result-file`, `--log-file` — so the Sandbox run will exercise the same
code as a user install, minus GUI clicking. The GUI "installation manager"
flow (§6 item 2) should additionally be clicked through once by a human in
the Sandbox window during Phase 37.

## 4. Windows version (test environment target)

Host: Windows 11 Pro 26H2, build 26300.9974. Sandbox instances run the
host's OS image (same build). No separate Windows media needed for Option A.

## 5. Artifact integrity — PASS (verified pre-transfer, this phase)

SHA-256 of all five `../../../evaluations/release/dist-rc/` artifacts recomputed and matched against
`../../../evaluations/release/artifact-manifest.json` exactly (evidence: `hashes-pretransfer.txt`):
online `2967562e…b1db3`, offline `922496f8…359b`, extension `325a47f8…de5`,
Application.zip `ba06a454…e385`, Setup.ps1 `bf74236b…149f` (full values in
evidence file). Transfer into Sandbox + re-verification is scripted in
`run-e2e.ps1` but **not yet executed** (no Sandbox). No mismatching artifact
will be tested — the script aborts its install steps on hash mismatch by
design (assertions printed; Phase-37 run must check them).

## 6. Online installer results — BLOCKED

Status: **BLOCKED** (feature enablement + reboot awaiting owner approval, §2).
Actual binary execution inside disposable Windows: not performed. Prior
substitutes (Phase 35, inherited): `//SELFTEST` PASS; suite temp-root
installs with fake registry PASS. Real-network download, real HKCU
registration, shortcuts, GUI flow: **NOT TESTED** until Phase 37.

## 7. Offline installer results — BLOCKED

Status: **BLOCKED** (same boundary). `//SELFTEST` PASS (Phase 35). No-network
end-to-end in Sandbox (`<Networking>Disable</Networking>` variant prepared):
**NOT TESTED** until Phase 37.

## 8. Brave extension results — BLOCKED

Status: **BLOCKED** for the production-ID chain. Phase 35 verified the
extension side in real Brave with a deliberately mismatched ID (owner-host
safety); the production-key load + ID-vs-`allowed_origins` match + popup/HUD
chain must run in Sandbox where registration is disposable: **NOT TESTED**
until Phase 37. The prepared driver asserts expected ID
`lliokngbogdlnnjffdfgdjabpmjpobab` against the installed host manifest.

## 9. Native Messaging results — BLOCKED

Status: **BLOCKED** (needs Sandbox-registered host). Code-level verification
(Phase 35): HKCU Brave+Chrome keys, single-origin allowlist, suite
`native_roundtrip`/`hostcheck` PASS. Live extension→host→helper chain,
restart/reconnect recovery: **NOT TESTED** until Phase 37.

## 10. Upgrade results — BLOCKED (path verified available)

Status: **BLOCKED** (needs Sandbox). Preparation confirmed: the official
**v2.7.0 GitHub release is published with assets** (GitHub MCP
`get_latest_release`: `BraveMusicDownloader-Setup.exe`, offline exe,
extension zip, `SHA256SUMS.txt` — provenance checkable against the release's
own sums inside the VM). Suite-level upgrade preservation PASS (Phase 35).
Real 2.7.0→2.7.1 seeded-data upgrade: **NOT TESTED** until Phase 37.

## 11. Uninstall/reinstall results — BLOCKED

Status: **BLOCKED** (needs Sandbox). Suite-level evidence (Phase 35, PASS):
default uninstall preserves music/settings/history and removes cache;
interrupted uninstall re-runnable; boundaries code-verified. Real-binary
uninstall matrix (repeated/interrupted/after-upgrade/missing-file):
**NOT TESTED** until Phase 37.

## 12. Network recovery results — BLOCKED

Status: **BLOCKED** for live-network scenarios. Suite-level (PASS, Phase 35):
Range-resume, checksum-mismatch discard, power-loss recovery at any point,
crash-after-commit roll-forward. Controlled network interruption against
real endpoints: **NOT TESTED** until Phase 37 (Sandbox networking can be
toggled per run via `.wsb`).

## 13. Security observations

- No security features were disabled; no firmware settings touched; the
  everyday BMD install, Brave profile, and native-host registration were
  not modified (audit was read-only; only evidence/draft files written
  under `../../../evaluations/release/phase36-evidence/` and `%TEMP%`).
- Artifact provenance for the future upgrade test is anchored to the
  published v2.7.0 `SHA256SUMS.txt` (verify inside VM before installing).
- Prepared `.wsb` maps the release artifacts **read-only**; the writable
  mapped folder is the evidence dir only (test logs/screenshots out; no
  credentials involved — Sandbox runs its own disposable user).

## 14. Performance measurements

No VM performance measurements taken (environment not provisioned).
Host-side context for sizing: 15.7 GB RAM with 4.4 GB free during audit
(owner apps open) → Sandbox capped at 4 GB in the prepared config; disk
222.7 GB free → no constraint. Installer timings will be captured by the
driver script (`Stopwatch` around `/VERYSILENT`) in Phase 37.

## 15. Screenshots and evidence references

- `../../../evaluations/release/phase36-evidence/capability-audit.txt` — full audit output (§1).
- `../../../evaluations/release/phase36-evidence/hashes-pretransfer.txt` — §5 hashes this phase.
- `../../../evaluations/release/phase36-evidence/bmd-sandbox.wsb` — prepared Sandbox config (draft).
- `../../../evaluations/release/phase36-evidence/sandbox-share/run-e2e.ps1` — prepared in-Sandbox driver
  (draft, unexecuted; hash table machine-verified vs manifest).
- `../../../evaluations/release/phase36-evidence/sandbox-share/logs/` — empty; Sandbox-run landing zone.
- Inherited: `../../../evaluations/release/phase35-evidence/python-suite.log`, `popup-brave-isolated.png`.

## 16. Failed or skipped tests

- FAIL: none (no real defect found; nothing executed against real binaries).
- BLOCKED: §6 online E2E, §7 offline E2E, §8 production-ID Brave chain,
  §9 live native messaging, §10 real upgrade, §11 real uninstall matrix,
  §12 live network interruption — all pending owner feature-enablement.
- NOT TESTED: GUI installation-manager click-through (plan: human in
  Sandbox window during Phase 37); Playwright-in-Sandbox variant.

## 17. Remaining blockers — owner action required (exact)

1. **Approve + perform:** elevated PowerShell →
   `Enable-WindowsOptionalFeature -Online -FeatureName "Containers-DisposableClientVM" -All`
   → **reboot**. (No BIOS change needed — firmware VT is already on.)
2. Close heavy host applications before Sandbox runs (RAM headroom).
3. Start a new task ("Sandbox enabled") → Phase 37 executes the prepared
   workflow: online install (§6) → snapshot-equivalent fresh Sandbox runs
   for offline (§7, networking disabled) → Brave + production-ID extension
   + native chain (§8/§9) → 2.7.0→2.7.1 upgrade (§10) → uninstall matrix
   (§11) → network interruption (§12). Each Sandbox launch is disposable;
   evidence lands in `../../../evaluations/release/phase36-evidence/sandbox-share/logs/`.
4. Only after those pass: tag/push/release authorization (separate owner
   decision; remote `main` is still `9416491…`, CI has not seen `e9f4580`).

**Final verdict: D. BLOCKED — ENVIRONMENT OR AUTHORIZATION REQUIRED**
(environment is capable; authorization + reboot outstanding). Nothing was
published, committed, or installed on the everyday system.
