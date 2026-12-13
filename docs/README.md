# Documentation map

One authoritative document per subject. If you are looking for something and
it is not listed here, check `history/` before adding a new file.

## Start here

| Need | Document |
| --- | --- |
| Overview, download, features, requirements | [`../README.md`](../README.md) |
| Install, upgrade, command line, uninstall | [`../app/README.md`](../app/README.md) (ships with the app) |
| Day-to-day use of the 3.0 surfaces | [`USER_GUIDE.md`](USER_GUIDE.md) |
| Something is broken | [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) |
| Version history | [`../CHANGELOG.md`](../CHANGELOG.md) |
| Current release notes | [`../RELEASE_NOTES.md`](../RELEASE_NOTES.md) |

## Develop and contribute

| Need | Document |
| --- | --- |
| Architecture, components, invariants | [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| Setup, tests, build, debugging, conventions | [`DEVELOPMENT.md`](DEVELOPMENT.md) |
| Contribution short version | [`../CONTRIBUTING.md`](../CONTRIBUTING.md) |
| Security model and reporting | [`../SECURITY.md`](../SECURITY.md) |
| BPM/key evidence base and limits | [`../BPM_KEY_AUDIT.md`](../BPM_KEY_AUDIT.md) |

**Documentation governance:** do not create a new Markdown report for every
implementation phase. Update the existing authoritative document above;
keep temporary working reports outside the repository; durable historical
records go under `history/` (below), summarised rather than copied where
they merely repeat a live document.

## History and evidence (not current guidance)

| Location | Contents |
| --- | --- |
| [`history/DEVELOPMENT-HISTORY.md`](history/DEVELOPMENT-HISTORY.md) | Consolidated record of the pre-3.0 phase/stage reports, with evidence map |
| [`history/release/`](history/release/) and [`history/release-2.7.0-rc/`](history/release-2.7.0-rc/) | Archived 2.7-era release reports and superseded RC documents |
| [`history/release-3.0-phases/`](history/release-3.0-phases/) | Phase 2–7 remediation/validation reports and owner decision briefs behind the 3.0.0 release |
| [`history/roadmap-bmd-3.0/`](history/roadmap-bmd-3.0/) | BMD 3.0 specifications, architecture/audit trail and implementation reports as built (frozen record; shipped behaviour is described by the live documents above) |
| [`history/release-v3.0.0/`](history/release-v3.0.0/) | Final polish, independent audit, verification matrix, owner decision and publication report for 3.0.0 |
| `../evaluations/` | Benchmark/annotation evidence and generated reports, kept in place because test suites and scripts pin those paths |
