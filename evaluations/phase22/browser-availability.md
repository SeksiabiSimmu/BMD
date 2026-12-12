# Browser Availability & Test Environments (Phase 22 WP3)

*Playwright WebKit results are labelled as WebKit-engine results throughout
this project — never as Safari. Actual Safari requires macOS hardware.*

| Environment | Available here? | Version | Decode path result |
|---|---|---|---|
| Chromium (Playwright Chromium) | ✅ tested (Phases 19–21) | 159.0.8154.6 (chrome-1255 binary) | decode+render+Worker+E2E all pass; downstream agreement measured |
| Firefox (Playwright Firefox) | ✅ tested (Phase 21) | 162.0 | decode+render pass; downstream 28/30 (harness subset) |
| WebKit (Playwright WebKit 27.2) | ⚠️ installed but **blocked**: no `OfflineAudioContext` global (probe-verified) | 27.2 build 2405 | cannot run harness — engine limitation of the Playwright build, not a Safari finding |
| Safari (actual, macOS) | ❌ no macOS host available | — | **untested — no claim made** |
| Edge (Chromium-based) | ❌ not installed | — | untested; Chromium-family expectation only, not evidence |

## What counts as Safari validation (future)

Running `browser-test-instructions.md` on a real Mac with Safari:
decodeAudioData + OfflineAudioContext(8000) render of the same 30 tracks,
then the JS full pipeline vs the corrected Python reference. Record Safari
and macOS versions, decoded rate/channels/duration/counts, downstream
BPM/key agreement, and timings. Until then Safari status = **unknown**.

## Honest summary

Browser-native preview is Chromium-proven end-to-end and Firefox-decode
measured; WebKit/Safari compatibility is an open item with a reproducible
harness ready (next file), not a passed test.
