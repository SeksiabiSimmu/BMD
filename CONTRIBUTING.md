# Contributing

Thanks for helping with Brave Music Downloader. The short version:

- Work on a branch; keep changes small and focused.
- Read [`DEVELOPMENT.md`](DEVELOPMENT.md) for setup, tests, build and conventions,
  and [`ARCHITECTURE.md`](ARCHITECTURE.md) for how the pieces fit together.
- Add or update tests with behaviour changes. Run the affected suites and report
  exactly what you ran — a skipped suite is not a pass, and never claim a result
  you did not observe.
- Match the surrounding code’s naming, comment density and formatting; prefer
  small, evidence-backed fixes over rewrites.
- Do not change BPM/key detection behaviour as part of unrelated work — see
  `BPM_KEY_AUDIT.md` for the evidence base and its limits.
- For security issues, follow [`SECURITY.md`](SECURITY.md) (private reporting)
  instead of opening a public issue.
