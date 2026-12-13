## Summary

<!-- What does this change, and why? Link the issue it addresses, if any. -->

## Verification

<!-- List exactly what you ran — a skipped suite is not a pass, and never claim a result you did not observe. -->

- [ ] Relevant test suites run (name them + result)
- [ ] `ruff check app scripts tests` clean, if Python changed
- [ ] `python scripts/check_doc_links.py` clean, if docs moved/renamed
- [ ] No version literals broken (`python scripts/build_release.py --gate-only --require-pinned`)

## Notes

<!-- Anything reviewers should look at first. Keep changes small and focused; do not change BPM/key detection behaviour as part of unrelated work (see evaluations/BPM_KEY_AUDIT.md). -->
