# Contributing

Thanks for helping with Brave Music Downloader. The short version:

- Work on a branch; keep changes small and focused.
- Read [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for setup, tests, build and conventions,
  and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for how the pieces fit together.
  The full documentation map is in [`docs/README.md`](docs/README.md); please keep
  one authoritative document per subject instead of adding per-phase reports.
- Be respectful and constructive in issues, reviews and discussion — see
  [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
- Add or update tests with behaviour changes. Run the affected suites and report
  exactly what you ran — a skipped suite is not a pass, and never claim a result
  you did not observe.
- Match the surrounding code’s naming, comment density and formatting; prefer
  small, evidence-backed fixes over rewrites.
- Do not change BPM/key detection behaviour as part of unrelated work — see
  [`evaluations/BPM_KEY_AUDIT.md`](evaluations/BPM_KEY_AUDIT.md) for the
  evidence base and its limits.
- For security issues, follow [`SECURITY.md`](SECURITY.md) (private reporting)
  instead of opening a public issue.
