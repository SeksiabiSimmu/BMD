# BMD 3.0 — UI Specification

Normative companion to MASTER §§4–5. Applies to all three surfaces (popup, Side Panel, dashboard). "Existing" = verified in 2.7.2 (`popup.*`, `dashboard.*`, `common.js`, `poller.js`, `content.*`); everything else is 3.0-new.

## 1. Design principles

Dark-first (the app's native mode), calm density, evidence-honest labels (scores are scores, experiments say experimental — existing popup preview labelling carried everywhere), keyboard-complete, no feature trapped in one surface.

## 2. One app, three surfaces (surface matrix)

| Capability | Popup | Side Panel | Dashboard |
|---|---|---|---|
| Queue current track / playlist import | ✅ (existing) | ✅ (current-track card) | ✅ |
| Connection state + fix path | ✅ (existing) | ✅ compact | ✅ full diagnostics link |
| Queue list w/ cancel/retry | summary (existing) | ✅ full list | ✅ full + filters/paging (existing) |
| Library search/browse | recent 5 + search→dashboard | ✅ compact results list | ✅ full (facets, albums, table/grid) |
| Player controls | mini (if playing) | ✅ primary | ✅ primary (playback bar) |
| Track detail | → dashboard/panel | ✅ sheet | ✅ routed view |
| Metadata/Audio Studio | — | view + apply via detail | ✅ full |
| Assistant | — (link) | ✅ sheet (compact) | ✅ full page |
| Analytics | — | summary card | ✅ full page |
| Settings | lite (existing toggles) | lite | ✅ full (+diagnostics/export) |

Rule: popup/panel may *link* to dashboard for depth, but every job (queue, play, search, edit-apply) is completable in panel; only analytics charts and bulk-select editing are dashboard-primary.

## 3. Information architecture & navigation

Dashboard sidebar (single `NAV_ITEMS`, rendered compact in panel): **Overview · Downloads · Library · Assistant · Analytics · Settings** (+ Diagnostics under Settings). Track detail, album view, and studio editors are *destinations within Library* (routes `#library/track/<id>`, `#library/album/<key>`), never top-level nav. Audio Intelligence and the Studios live inside track detail as sections (intelligence summary card, quality report, metadata form, audio actions) — one track page, no modal maze. Downloads keeps its existing state filter + keyset paging (`PAGE_SIZE 50`). Breadcrumbs: Library / Album / Track title. Deep links (§4 of MASTER) must restore scroll + selection where supported.

## 4. Design system (dark-first tokens)

CSS custom properties on `:root`; light theme = same tokens under `prefers-color-scheme: light` **and** a manual override in settings (dark default regardless — "dark-first" means dark is the designed baseline, light is token-mapped, never an afterthought inversion).

- **Colour:** base `#101216` (bg), surface `#171a20`, raised `#1e232c`, border `#262c36`; text primary `#e8ebf0`, secondary `#9aa3b2`, disabled `#5c6575`; accent `#5b8cff` (Brave-adjacent blue), success `#3fb96f`, warning `#e0a63f`, danger `#e05c5c`, focus ring accent at 2px offset. Status colours always paired with text/icons (never colour-only).
- **Type:** system stack (`Segoe UI`, system-ui…) — no webfont downloads (offline/local product). Scale: 12/13/14/16/20/28 px; UI base 14px/1.45; mono (`ui-monospace, Consolas`) for hashes, BPM/key values, paths.
- **Spacing:** 4px grid (4/8/12/16/24/32). Radius: 6px controls, 10px cards, 999px pills/chips. Elevation: border-first dark UI; shadow only on menus/dialogs/playback bar.
- **Motion:** 120–180ms ease-out state transitions; `prefers-reduced-motion` disables animation and polling-pulse indicators. No autoplay animations.

## 5. Responsive behaviour

- **Dashboard:** ≥1100px sidebar+content (max content 1200px); 720–1100 icon-rail sidebar; <720 single column (nav becomes top bar + horizontal scroll chips), tables collapse to cards.
- **Side Panel:** fluid 280–420px (browser-controlled); compact track rows, playback bar condensed (no waveform), settings-lite stacked.
- **Popup:** fixed ~360px (existing); wraps, never scrolls horizontally.
No surface requires horizontal scrolling at its minimum width; touch targets ≥36px (panel/dashboard), ≥32px popup.

## 6. Component inventory (shared, from MASTER §5 services)

| Component | Key states | Notes |
|---|---|---|
| AppShell (nav + outlet + playback-bar slot) | loading / disconnected | one per surface, same model |
| ConnectionBanner | ok / backoff(retryAfterMs) / never-started / wrong-version | existing popup/dashboard semantics, incl. "loading… vs unavailable" distinction |
| TrackRow / TrackCard | queued/running/done/error, playing, missing-file, selected | artwork thumb (host-served data-URI? No — see §8 artwork rule), title/artist/album, format·duration·BPM·key chips |
| AlbumCard/Grid | — | derived grouping (DB spec §4), year + track count |
| QueueTable | filter chips, progress, actions | existing paging preserved |
| ProgressBar + StageLabel | determinate %, indeterminate, retrying | ≥1s tick coalescing already host-side |
| SearchField | idle/typing/results-empty/no-library | §9 |
| FacetChips / FilterBar | applied filters removable | library + downloads |
| Toggle, Select, TextField, NumberField | save-revert on error (existing) | settings forms |
| Dialog (confirm) | destructive (clear, remove-track, studio apply) | two-step pattern for clear (existing), typed-confirm only for history deletion (existing) |
| Toast/Notification | success/error/ambiguous ("check the queue") | mirrors SW notification fan-out |
| Badge (status) | queued/running/done/error/canceled + kind | text+icon |
| PlaybackBar | stopped/buffering/playing/paused/error | §7 |
| Chart (bars/sparkline/histogram) | empty range | own SVG, no lib |
| ChatThread + ActionCard | streaming? **No** — request/response only | assistant cards inert until clicked |
| SkeletonRow, EmptyState, ErrorState | — | §10 patterns |

Artwork rule: extension pages never fetch arbitrary URLs for artwork; thumbnails come host-side as bounded data (existing embed path proves cover bytes; library reconcile stores `artwork_source`, and track payloads carry a small thumbnail only via `library.get` when requested — `?thumb=64` semantics, ≤32 KiB JPEG, cached 30 days host-side like MB cache). Broken/missing artwork → generated initial-letter tile (deterministic hue from track_id).

## 7. Playback bar & player UX

Fixed bottom bar in dashboard + panel (popup: mini-bar only when playing elsewhere, tap → panel). Contents: artwork thumb, title/artist, prev/play-pause/next, seek slider with time labels, volume, queue-context label ("Album: X · 3/12"), repeat/shuffle toggles, open-track-detail button. Ownership (MASTER §7.6): the surface that started playback owns the `<audio>`; others render mirrored state + controls broadcast as `BMD_PLAYER` messages via SW relay; owner close ⇒ playback stops and bars clear (labelled limitation). Errors: stream 401/404 → one automatic `media.session` refresh + retry → toast with track-detail link. Keyboard space toggles only when focus is on the bar/body (never hijack inputs). Media Session API metadata set for OS-level controls best-effort.

## 8. Track & album presentation

Track row: artwork 40px, title (semibold, ellipsis), artist — album (secondary), right-aligned mono chips: `FLAC · 3:42 · 128 BPM · Dm (8A)`, status badge, row actions (play on artwork hover/focus, context menu §9). Track detail: header (artwork 160px, title/artist/album/year, format/duration/size, source link), **Intelligence card** (BPM primary+alt/contested wording, key or "not confident", confidence as score-bar labelled "score", ambiguity label, quality report table), **Metadata Studio** form (editable fields, artwork actions, MB re-match, diff-on-apply confirm), **Audio Studio** actions (re-analyse, trim, normalise, convert-format select) each with pre-flight summary + confirm, **History** (metadata revert, past jobs for this track). Album view: header + ordered tracklist (disc/track numbers), play-all, studio-apply-to-album (per-track jobs, summarised). Confidence rendering rule (existing honesty): never "% probability"; rescued/sub-gate readings labelled, never presented as tags.

## 9. Search experience

One `SearchField` component: dashboard global (header, `Alt+Shift+F` focus), library-page field with facets, panel compact field. Behaviour: debounce 200ms, FTS5 backend (`library.search`), keyboard ↑/↓+Enter, recent searches (local storage, max 8), results grouped Tracks/Albums when query matches both on dashboard. Empty states distinguish *library empty* ("queue your first track") from *no results* (clear-filters action). Invalid FTS syntax degrades to literal-token search host-side (never an error surface). Downloads search = state filter only (existing) — no free-text over jobs in 3.0.

## 10. Context menus (extension + page)

- **In-app track rows:** Play · Queue next · Open track detail · Re-analyse · Edit metadata · Convert to… · Remove from library (file kept — see below) · Copy source URL.
- **YouTube page (existing):** "Queue with BMD" page/link menus w/ format from stored settings (existing behaviour preserved verbatim).
- **Remove-from-library** removes the DB row only; the audio file is **never** deleted by library actions (host `bmdfs` boundary untouched; a separate OS-level delete is out of scope). Studio applies are the only library write paths to files, always via temp+atomic-replace jobs.
All destructive menu items require the §6 Dialog.

## 11. Notifications

Three channels, one policy: (1) OS notifications via SW for done/error transitions (existing, pref-gated, dedup IDs); (2) in-app toasts for action results incl. `ambiguous` enqueue outcomes ("sent but unconfirmed — check Downloads"); (3) badge counts (existing). Player errors toast, never OS-notify. Assistant completions never OS-notify.

## 12. Download progress

Row-level bar + stage label (existing payload stages; new kinds add "Re-tagging", "Re-analysing", "Converting"); panel queue shows the same; progress-only DOM updates preserve focus (existing `syncList` keyed-reuse pattern — mandatory for new lists). Long ops (>120s) show indeterminate-with-elapsed when percent unavailable. Cancel/retry buttons disabled with reasons (tooltips) per existing state rules.

## 13. Keyboard shortcuts

Existing: `Alt+Shift+M` queue-current (manifest command — unchanged). New (manifest commands where a gesture is required, page-level otherwise):

| Shortcut | Action | Scope |
|---|---|---|
| `Alt+Shift+M` | Queue current track | command (existing) |
| `Alt+Shift+P` | Toggle Side Panel | command |
| `Alt+Shift+F` | Focus search (open dashboard/panel as needed) | command → surface |
| `Alt+Shift+D` | Open dashboard Downloads | command → dashboard |
| `Space` (bar focused) / `MediaPlayPause` | Play/pause | playback bar / Media Session |
| `Ctrl+←/→` (bar focused) | Prev/next | playback bar |
| `Esc` | Close dialog/sheet/menu | all surfaces |
| `?` | Shortcuts dialog | dashboard/panel |

Browser-reserved combos are never claimed; every shortcut is listed in the `?` dialog and remappable only via Brave's own shortcuts page (no in-app remapper in 3.0).

## 14. Accessibility (normative)

WCAG 2.2 AA target. Existing tablist/roving-tabindex/focus-preservation patterns are the baseline and extend to panel/dashboard nav. Requirements: all interactive elements keyboard-reachable with visible focus; dialogs trap focus + return it; live regions for queue-state changes and playback changes (`aria-live="polite"`, throttled); status never colour-only; contrast ≥4.5:1 body text on tokens above; sliders are native `input[type=range]` with `aria-valuetext` ("2 minutes 10 seconds"); reduced-motion respected; zoom to 200% without loss (responsive rules §5). Screen-reader names for every icon button (existing `aria-label` pattern).

## 15. Loading / error / empty patterns (all surfaces)

Skeleton rows while first `jobs`/`library.search` resolves; **loading vs unavailable must never conflate** (existing rule: until first successful read, show loading; failure → ConnectionBanner + retry). Empty states always pair explanation + next action. Errors: inline field errors (settings), row error expansion (jobs), banner (connection), toast (actions) — matched to MASTER module states. Offline ≠ error for library/player (local), = labelled state for MusicBrainz/assistant/update-check.
