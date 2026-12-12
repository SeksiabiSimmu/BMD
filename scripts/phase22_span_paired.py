"""Phase 22 WP4: paired old-span/corrected-span dataset for future accuracy scoring.

Joins the Phase 21 span-migration rows with corpus audio hashes into one
immutable per-track record: historical (tail-span) result, corrected
(opening-span) result, audio hash, span definitions. Human columns are
explicitly null until adjudicated labels exist — this file is the scoring
input skeleton, not a result. Historical rows are never overwritten:
regeneration reads the pinned Phase 21 migration JSON + corpus manifest.
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def build(migration_rows, corpus_by_id):
    rows = []
    for r in migration_rows:
        if 'error' in r:
            rows.append({'track_id': r['track_id'], 'error': r['error']})
            continue
        rows.append({
            'track_id': r['track_id'],
            'genre': r.get('genre'),
            'audio_sha256': corpus_by_id[r['track_id']]['sha256'],
            'span_definitions': {
                'historical': 'pre-fix tail truncation: last 400000 samples of decode_mono segment',
                'corrected': 'post-fix documented opening decode (full segment, windowed)',
            },
            'historical': {'bpm': r['old_bpm'], 'key': r['old_key'], 'confidence': r['old_confidence'],
                           'e1_applied': r['old_e1'], 'ambiguity': r['old_ambiguity']},
            'corrected': {'bpm': r['new_bpm'], 'key': r['new_key'], 'confidence': r['new_confidence'],
                          'e1_applied': r['new_e1'], 'ambiguity': r['new_ambiguity']},
            'browser_preview': None,  # filled by Phase 20 bench join when scored
            'human': {'perceived_bpm': None, 'store_bpm': None, 'key': None,
                      'source': 'pending_human_annotations'},
        })
    return {
        'generated_by': 'scripts/phase22_span_paired.py',
        'note': 'Paired span dataset for FUTURE accuracy scoring. Human fields null = pending, '
                'never inferred from store metadata or detector output.',
        'n_tracks': len(rows),
        'rows': rows,
    }


def main():
    migration = json.loads((ROOT / 'evaluations/phase21/decode-span-migration.json').read_text(encoding='utf-8'))
    corpus = json.loads((ROOT / 'evaluations/stage7-corpus-manifest.json').read_text(encoding='utf-8'))
    by_id = {e['track_id']: e for e in corpus['entries']}
    doc = build(migration['rows'], by_id)
    out = ROOT / 'evaluations/phase22/span-paired-results.json'
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"paired rows={doc['n_tracks']} -> {out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
