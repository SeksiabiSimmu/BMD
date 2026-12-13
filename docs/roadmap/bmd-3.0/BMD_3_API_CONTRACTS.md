# BMD 3.0 — API Contracts

Normative wire contracts. Existing = verified 2.7.2 behaviour (MASTER §2.4); new contracts are additive under `protocol: 2`. Companion: DB spec (storage behind these contracts), UI spec (consumers).

## 1. Native Messaging framing (unchanged)

4-byte little-endian length + UTF-8 JSON, 1 MiB cap enforced from header; stdout carries frames only. Request `{id:int, method:str, params:obj}` → success `{id, ok:true, data}` / failure `{id, ok:false, error:str≤400, scrubbed}`. `BadMessage` (complete frame, invalid JSON incl. deep nesting) → `{id:null, ok:false, error:"Malformed JSON"}`, stream survives. `ProtocolError` (oversized/empty/truncated) → host exits session. Oversized reply → per-request error, host survives. Error taxonomy (client-generic vs logged-traceback) unchanged.

## 2. Existing methods (preserved verbatim)

`health, diagnostics, jobs, status, preview, enqueue, cancel, retry, clear, updatecheck` — exact current params/shapes (Audit §7). Changes in 3.0 only: `health` gains `protocol:2`, `features[]` additions (`library, player_media, metadata_studio, audio_studio, assistant, analytics`), and `status` is finally called by surfaces (TD-03). `jobs` payloads gain optional `kind` (`"download"` default — old payloads without it are downloads). Request timeouts (SW): 20s default, `preview` 140s, `diagnostics`/`updatecheck` 45s — new long methods below get explicit budgets; keep-alive ticks continue.

## 3. New NM methods (`protocol: 2`)

All params strictly typed host-side (existing discipline: bools are bool, ids match `^[0-9a-f]{32}$` — new `track_id` uses the same regex; unknown params ignored, wrong types → `ValueError` → scrubbed error). **No method accepts a filesystem path from the extension** — every file operation is addressed by `track_id`/`job_id` resolved host-side inside OUTPUT via `bmdfs`. Limits: page ≤200, ≤existing message cap.

| Method | Params | Returns (`data`) | Budget / notes |
|---|---|---|---|
| `library.search` | `{q?, filters?:{artist?,album?,format?,key?,camelot?,bpm_min?,bpm_max?,rating_min?,played?:bool}, sort?:'added'|'title'|'artist'|'bpm'|'duration', limit 1–200=50, cursor?}` | `{tracks:[TrackSummary], next_cursor, total_estimate}` | ≤10s seek timeout; FTS5 match or literal-token fallback (never error on syntax); keyset cursor = base64 `[sortkey,id]` validated like jobs cursor |
| `library.get` | `{id:track_id, thumb?:0\|64\|160}` | `{track:TrackFull}` (all tag/quality/play fields; `thumb` = data-URI ≤32KiB jpeg when present) | 404-shape error `Unknown track` |
| `library.list` | `{limit, cursor?, album_key?/\artist?}` | `{tracks, next_cursor}` (album/artist views) | same paging discipline |
| `library.facets` | `{}` | `{artists:[{name,count}], albums:[{key,title,artist,count,year?}], formats:{}, keys:{}, camelots:{}}` (capped 500/facet, `truncated` flag) | debounce-cached 30s host-side |
| `library.played` | `{id, played_seconds}` | `{play_count, last_played_at}` | fire-and-forget eligible; host records only if ≥30s or `ended:true` param (UI decides, host trusts but clamps 0–86400) |
| `library.remove` | `{id}` | `{removed:true}` | DB row only; **file untouched**; active jobs for the track → error `ValueError` |
| `tracks.update_metadata` | `{id, fields:{title?,artist?,album?,album_artist?,genre?,year?,track_no?,disc_no?,composer?,publisher?,isrc?}, artwork?:{action:'keep'\|'remove'\|'url', url?}}` | `{job}` (kind=retag, async) | validates lengths (≤240/tag field), year 1000–2999; artwork URL HTTPS-only + existing cover hygiene; apply via temp+validate+atomic-replace (§5) |
| `tracks.refresh_artwork` | `{id, source:'musicbrainz'\|'youtube'}` | `{job}` (kind=retag) | reuses existing match/fetch paths; unusable cover → job done w/ `metadata_error`, previous art kept |
| `audio.reanalyse` | `{id}` | `{job}` (kind=reanalyse) | decode→analyse on library file; result patches `tracks` BPM/key/quality; original tags preserved if analysis refuses (existing gate) |
| `audio.process` | `{id, op:'trim'\|'normalise'\|'convert', format?}` | `{job}` (kind=process) | trim = existing leading-silence filter stage; normalise = measured 2-pass loudnorm; convert = new track row; all temp+validate+replace-or-new-file |
| `quality.report` | `{id}` | `{track_id, source:{codec,bit_rate_kbps?,sample_rate,channels}, duration_sec, loudness_lufs?, true_peak_dbtp?, clipping:'none'\|'suspected'\|'present', decode_coverage?, analysed_at}` | read-only view over `tracks` quality columns (DB §5); fields absent rather than guessed |
| `stats.overview` | `{days:7\|30\|90\|365\|0=all}` | `{downloads_by_day:[{date,done,error,canceled}], format_mix:{}, library_total, library_by_day:[{date,count}], plays_by_day:[{date,count}], top_tracks:[{track_id,title,play_count}], bpm_hist:[{bin,count}], key_hist:[{camelot,count}]}` | computed host-side, ≤300ms budget; dates local-time ISO |
| `media.session` | `{}` | `{base_url:"http://127.0.0.1:<port>", token:"<64 hex>", expires_at}` | mints/returns current boot session (§6); called lazily by PlayerService |
| `assistant.status` | `{}` | `{enabled, provider:'none'\|'openai-compatible'\|'ollama', model?, key_set:bool, endpoint_host?}` | **key never returned** |
| `assistant.configure` | `{enabled:bool, provider, endpoint?, model?, api_key?}` | `{status…}` (as above) | write-only key; endpoint: https required except loopback allowlist (127.0.0.1/localhost) for ollama; validated host-side |
| `assistant.chat` | `{messages:[{role,content≤4000}], context?:{track_id?\|search_summary?}}` | `{reply:str≤8000, actions:[ActionCard]}` | §8 rules; 30s timeout; disabled → error `Assistant is not enabled` |
| `assistant.suggest` | `{track_id}` | `{suggestions:[ActionCard]}` | cheap/templated where possible; same provider rules |

`ActionCard` (shared shape): `{type:'enqueue'|'retag'|'reanalyse', label:str, params:{…}, requires_confirm:true}` — always `requires_confirm:true`; the extension renders it inert; clicking re-issues the *existing* typed method through normal gates. There is no code path where provider output reaches a mutating method unexamined (contract-tested).

`TrackSummary` fields: `id, video_id, title, artist, album, format, duration_sec, bpm, key_sig, camelot, rating, play_count, file_present:bool, state?, added_at`. `TrackFull` adds all DB-spec §3 columns incl. quality + source_url + artwork_source. `file_present` computed host-side (stat ≤ cheap; missing → UI badge). Unknown fields are additive-only evolutions.

## 4. Extension-internal contracts

- **SW RPC:** surfaces→SW `BMD_RPC {method,params}` (existing sender gates; panel origin added) → SW→host per §1–3. SW→surface replies preserve `{ok,data}` / `{ok:false,error,ambiguous,sent,answered,retryAfterMs,timedOut}` (existing). Mutating replay/ambiguous rules unchanged; new mutating methods (`tracks.*`, `audio.*`, `library.remove`, `assistant.configure`) inherit mutating policy; `library.played` is read-only-class (safe replay, no user-visible error propagation).
- **SW synthetic:** `reconnect` (existing, SW-only, never sent to host).
- **Player broadcast:** surfaces→SW→surfaces `{type:'BMD_PLAYER', action:'play'|'pause'|'seek'|'stop'|'state', payload}` — ephemeral relay, never stored with position>5s granularity.
- **Audio worker (preview):** existing v3 contract `{type:'analyse',jobId,contractVersion:3,…}` → `result|error` — unchanged; library-file preview reuses it behind MOD-05's caps (UI spec).

## 5. Job kinds & file-commit contract

`kind=download` = existing 10-stage pipeline. `retag`: decode-less — ffmpeg `-c copy` re-tag (FLAC/MP3) or WAV ID3 re-injection (existing `embed_wav_metadata`) onto a temp in OUTPUT → ffprobe validate → hardlink-backup original → atomic replace (`bmdfs` extended with `replace_with_backup`, same boundary rules) → patch `tracks` → journal `metadata_history`. `reanalyse`: decode segments (existing, injectable command) → detectors → patch quality/tag columns only on non-refused results. `process`: existing trim/loudnorm/encode stages onto temp → validate → replace (in-place ops) or new file+row (convert, dedup by existing `find_existing` semantics). Failure at any stage: original untouched, temp unlinked via `bmdfs`, job `error` w/ scrubbed `last_error`. Cancellation = existing three-layer (DB/Event/taskkill) for all kinds.

## 6. Event synchronisation

Poll-only in 3.0: SW `jobs` coalescing (2.5s/8-shape cache) serves all surfaces; visibility-gated pollers (2s panel/popup, 2.2s dashboard — existing values); `storage.onChanged` for settings/player mirror; alarm watch (1min) for notifications/badge unchanged. Push-based host frames are deferred (would break the response-correlation invariant; revisit post-3.0 with `protocol:3`).

## 7. Media HTTP contract (`media_server`, new)

`GET /media/<track_id>?t=<token>` (+ `Range: bytes=`). Rules: bind `127.0.0.1` only, ephemeral port; token = 256-bit per host boot (rotates on `media.session` re-mint or boot); track resolved via `tracks` row → path strictly inside OUTPUT (`bmdfs.is_within`, symlinks refused); `Content-Type` audio/* by extension table, `Accept-Ranges: bytes`, 206 partial support mandatory (seek); CORS `Access-Control-Allow-Origin: chrome-extension://<pinned-id>` only, `Vary: Origin`; wrong/absent token → 404 (no oracle); no listing endpoint exists. Extension fetches stream URL only from `media.session` responses in the current SW/host boot — a stale URL after host restart → PlayerService re-sessions once (§UI-7). Other local processes/web pages get nothing usable without the token; token never leaves extension storage (`storage.session`).

## 8. AI provider contract (host-internal + NM surface)

Internal interface `chat(messages, context) -> {reply, actions}` / `suggest(track) -> [ActionCard]`, providers: `none`; `openai-compatible` (`POST {endpoint}/chat/completions`-shaped, `Authorization: Bearer <key>`, model from config; structured action output requested via JSON-mode where supported, else parsed+validated client-side-of-provider — invalid → no actions, reply still shown); `ollama` (`POST {endpoint}/api/chat`, loopback endpoints, no key required). Hard rules: disabled-by-default; per-provider first-enable egress disclosure (endpoint host + categories: attached track metadata, current search summary ≤200 track titles max, never file bytes/paths/keys); context built host-side from DB only; request timeout 30s, response caps (reply ≤8000 chars, ≤20 msgs history sent, system prompt fixed host-side, user content treated as data); errors → labelled provider-error state, never fabricated replies; `assistant.configure` is mutating-class; logs scrub keys/endpoints query (§SECURITY). Conversation persistence: `assistant_conversations/messages` (DB §6), user-deletable in one action.

## 9. Versioning & compatibility

`health.protocol` gates features; extension at protocol 1 shows download-only degrade banner (existing version-gate pattern). Additive fields only within protocol 2. Breaking change ⇒ protocol 3 + dual-accept window (precedent: audio worker v1/v2/v3). Installer upgrades extension+host atomically (same package), so mixed-version windows are manual-install artefacts only.

## 10. Performance budgets for contracts

Search/stats per MASTER §9.2; `library.get?thumb` ≤100ms amortised (cache); `media.session` ≤50ms; assistant governed by provider latency (UI pending state, cancel → SW timeout 35s, host aborts provider request).
