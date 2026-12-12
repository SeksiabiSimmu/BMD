"""Stage 10 annotation ingest/backup: copy exports into a permanent inbox, never overwrite.

Annotators work in browser localStorage; their JSON exports are the fragile link.
The coordinator runs this script on every returned export file:
  - bytes are hashed (SHA-256) and copied to evaluations/annotations-inbox/
    as '<sha256[:12]>-<original name>' — an existing destination is NEVER
    overwritten (same content = duplicate, skipped and reported);
  - an append-only ingest-manifest.json in the inbox records each file once
    (keyed by full SHA-256): source name, records found, valid/invalid counts
    (validation via stage8_annotation_quality + sampling-manifest membership,
    confirmation tracks rejected), and import timestamp;
  - invalid records are counted and reported, never silently dropped or edited;
  - re-running on the same file changes nothing (idempotent backup).
This script does not delete or rewrite any pre-existing inbox file.
CLI: python tests/stage10_ingest.py --files a.json [b.json ...] [--inbox evaluations/annotations-inbox]
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import stage8_annotation_quality as q  # noqa: E402
import stage8_benchmark as bench  # noqa: E402


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _load_manifest(inbox):
    path = inbox / 'ingest-manifest.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    return {'entries': []}


def ingest_file(path, inbox, by_id, sampling_by_id, calib_ids):
    """Back up one export file. Returns (entry_dict, outcome) where outcome is
    'imported' or 'duplicate_backup'."""
    data = pathlib.Path(path).read_bytes()
    digest = _sha256(data)
    inbox.mkdir(parents=True, exist_ok=True)
    dest = inbox / f"{digest[:12]}-{pathlib.Path(path).name}"
    manifest = _load_manifest(inbox)
    known = {e['sha256'] for e in manifest['entries']}
    if digest in known and dest.exists():
        return next(e for e in manifest['entries'] if e['sha256'] == digest), 'duplicate_backup'
    if not dest.exists():
        shutil.copyfile(path, dest)
    doc = json.loads(data.decode('utf-8'))
    records = doc if isinstance(doc, list) else doc.get('annotations', doc.get('adjudications', []))
    valid = invalid = 0
    problems_sample = []
    for rec in records:
        if rec.get('track_id') in calib_ids:
            valid += 1
            continue
        if 'adjudicator_id' in rec:  # adjudication-shaped: full check needs originals (closeout does it)
            problems = [] if rec.get('track_id') in sampling_by_id and rec.get('reasoning') \
                else ['adjudication missing track-in-sampling or reasoning (full validation at closeout)']
        else:
            problems = q.validate_record(rec, by_id)
            if rec.get('track_id') not in sampling_by_id:
                problems.append('track not in the Stage 8 sampling manifest (confirmation locked)')
        if problems:
            invalid += 1
            problems_sample.extend(problems[:1])
        else:
            valid += 1
    entry = {
        'sha256': digest, 'source_name': pathlib.Path(path).name,
        'backup_file': dest.name, 'records': len(records),
        'valid_records': valid, 'invalid_records': invalid,
        'invalid_problems_sample': problems_sample[:5],
        'imported_at': datetime.now(timezone.utc).isoformat(),
    }
    manifest['entries'].append(entry)
    (inbox / 'ingest-manifest.json').write_text(
        json.dumps(manifest, indent=1, ensure_ascii=False), encoding='utf-8')
    return entry, 'imported'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--files', nargs='+', required=True)
    ap.add_argument('--inbox', default=str(ROOT / 'evaluations/annotations-inbox'))
    args = ap.parse_args(argv)
    _, by_id = bench.load_corpus_verified(ROOT)
    sampling = bench.load_sampling(ROOT)
    sampling_by_id = {e['track_id']: e for e in sampling['entries']}
    calib_ids = {c['track_id'] for c in sampling.get('calibration', [])}
    inbox = pathlib.Path(args.inbox)
    for path in args.files:
        entry, outcome = ingest_file(path, inbox, by_id, sampling_by_id, calib_ids)
        print(f"{outcome}: {path} -> {entry['backup_file']} "
              f"records={entry['records']} valid={entry['valid_records']} invalid={entry['invalid_records']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
