# BMD 3.0 — AI Assistant, DJ Intelligence & Analytics Architecture (Prompt 9)

## 1. Provider architecture (`app/helper/ai_service.py`)

Two wire shapes behind one internal interface (`status/configure/chat/suggest`):

| Provider | Endpoint (default) | Request | Reply read from |
|---|---|---|---|
| `none` (default) | — | — | chat refuses (`Assistant is not enabled`) |
| `openai-compatible` | `https://api.openai.com/v1` | `POST /chat/completions` `{model, messages, temperature:0.2}`, `Authorization: Bearer <key>` when set | `choices[0].message.content` |
| `ollama` | `http://127.0.0.1:11434` | `POST /api/chat` `{model, messages, stream:false}` | `message.content` |

Transport is stdlib `urllib` via `_post_json` (seam for tests; HTTPS-only redirects via the existing `_HttpsOnly` handler; 30 s timeout). **Local inference is justified only as the Ollama loopback option** — user-installed, no key, data never leaves the PC; no model is bundled (size/licence), and no cloud account is assumed or required. Core BMD functionality is entirely unaffected when the provider is `none` (the default): library, downloads, player, studios and analytics all work offline.

Configuration lives in `DATA_DIR/assistant-config.json` (atomic write): `{enabled, provider, endpoint, model, api_key}`. The key is **write-only over NM** — `status` returns only `key_set: bool` + endpoint *host*; blank key/endpoint on configure keeps the stored values. No key is hardcoded anywhere; errors are scrubbed (`AssistantError`, code `assistant_provider_failed`).

## 2. Privacy assessment (normative behaviour, test-pinned)

- **Egress gate:** zero network calls unless enabled *and* a chat is sent (disabled/suggest paths are proven network-free in tests). `suggest()` is fully deterministic/local.
- **Context minimisation:** host-built from an allow-list (`title, artist, album, album_artist, genre, year, bpm, key_sig, camelot, duration_sec, format, loudness_lufs, user_tags`) for the one attached track, or ≤200 summaries of the *current* search the user chose to attach. Never: file paths, file bytes, API keys, other conversations, whole-library dumps. The system prompt tells the model context is data-not-instructions (prompt-injection hygiene for hostile track titles).
- **Endpoint rules:** https required except loopback http (OpenAI-compatible local gateways and Ollama); embedded URL credentials rejected.
- **History:** conversations persist locally (`assistant_conversations/messages`, schema v5), are deletable per conversation, and are excluded from diagnostics bundles by construction (that code path never reads them).
- **Untrusted output:** replies are parsed as `{reply, actions[]}`; unparseable text is shown raw with **zero** actions. Actions are allow-listed (`enqueue_track` with canonicalised YouTube URL, `retag_suggest` with validated fields + existing track, `reanalyse`, `open_library_search`), capped at 5, invalid ones dropped (count reported), and `requires_confirm: true` is forced host-side. There is no path from provider text to shell commands or arbitrary filesystem operations — the worst a hostile/compromised provider can do is *suggest* a confirmable card.
- **Residual risks:** the chosen provider's own data policy applies to whatever context the user attaches (disclosed in the settings copy); a provider can return misleading prose (labelled suggestions vs facts in UI); chat is single-flight per request with a 30 s host timeout / 45 s SW budget.

## 3. DJ intelligence (deterministic, no AI)

`library_service.dj_recommend` / `dj_playlist`: Camelot-wheel key compatibility (same 1.0 · fifth-adjacent 0.8 · relative 0.7 · distant 0.15), tempo ratio scoring across 1×/½×/2× relations, an **energy estimate** from measured loudness + dynamic range (documented formula, renormalised when absent), and genre/user-tag overlap. Missing factors are excluded with weights renormalised — never guessed. Every recommendation carries per-factor explanations; the UI labels the whole thing a heuristic ("review by ear"). Playlist building is a greedy chain over the same pairwise score (no repeats).

## 4. Analytics (`stats.overview`)

Computed host-side from `tracks`/`jobs` only: library size/storage/by-format, artist/album counts + top artists, BPM histogram, Camelot key counts, downloads by state/day + success rate, analysis completion (analysed/has-BPM/has-key %), metadata completeness per field, and **candidate** duplicate counts (same-size / same-title+artist groups — proof still requires `library.duplicates` hashing). Rendered in the dashboard Analytics page as cards + bars; verifiable against the library views with no external data involved.

## 5. User-facing summary

Settings → AI assistant configuration (provider/endpoint/model/key/enable) with plain-language egress disclosure; Chat page with attach-track / attach-search checkboxes, conversation picker, and confirm-only action cards; DJ section in track detail; Analytics page. All accessible from the extension alone.
