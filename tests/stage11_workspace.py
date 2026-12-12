"""Stage 11 persistent annotation workspace: stage audio, verify hashes, report integrity.

Problem (Stage 10 finding): calibration WAVs and the Stage 7 corpus lived only
in %TEMP%. This script stages the campaign audio into durable locations and
proves byte-identity with SHA-256 at every step:

  - calibration: 12 Tier-S WAVs -> evaluations/annotation_campaign/calibration/
    (small, inside the repo workspace; source %TEMP% copy is left untouched)
  - main batch: the 200 selected MP3s -> <repo-parent>/annotation_campaign/audio/
    (sibling of the repo, deliberately NOT in git: ~280 MB of audio must not
    bloat the repository; the integrity report's hashes make any future copy
    verifiable anywhere)
  - manifests: snapshots of stage8-sampling-manifest.json and
    stage7-corpus-manifest.json -> evaluations/annotation_campaign/manifests/

Rules: sources are never modified or deleted; an existing destination with a
different hash is a CONFLICT and is never overwritten; a destination whose hash
differs from the manifest is reported, not repaired silently. Every file gets
a per-file status in reports/integrity-report.json.
CLI: python tests/stage11_workspace.py [--corpus-dir DIR] [--calibration-source DIR]
         [--workspace evaluations/annotation_campaign] [--audio-dir DIR]
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMP = pathlib.Path(tempfile.gettempdir())


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _stage_one(src, dst, expected_sha=None):
    """Copy src->dst if dst missing; never overwrite a differing dst.
    Returns (status, src_sha, dst_sha)."""
    if not src.exists():
        return 'missing_source', None, (sha256_file(dst) if dst.exists() else None)
    src_sha = sha256_file(src)
    if expected_sha and src_sha != expected_sha:
        return 'corrupt_source', src_sha, (sha256_file(dst) if dst.exists() else None)
    if dst.exists():
        dst_sha = sha256_file(dst)
        if dst_sha == src_sha:
            return 'verified', src_sha, dst_sha
        return 'conflict', src_sha, dst_sha
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return 'staged', src_sha, sha256_file(dst)


def stage_calibration(source_dir, dest_dir, calibration_entries):
    results = []
    for entry in calibration_entries:
        name = entry['file']
        status, s_sha, d_sha = _stage_one(pathlib.Path(source_dir) / name, pathlib.Path(dest_dir) / name)
        results.append({'track_id': entry['track_id'], 'file': name, 'status': status,
                        'source_sha256': s_sha, 'dest_sha256': d_sha})
    return results


def stage_main(corpus_dir, audio_dir, sampling_entries):
    results = []
    for entry in sampling_entries:
        tid = entry['track_id']
        name = f'{tid}.mp3'
        status, s_sha, d_sha = _stage_one(pathlib.Path(corpus_dir) / name,
                                          pathlib.Path(audio_dir) / name,
                                          expected_sha=entry['audio_sha256'])
        if status in ('staged', 'verified') and d_sha != entry['audio_sha256']:
            status = 'hash_mismatch'
        results.append({'track_id': tid, 'file': name, 'status': status,
                        'expected_sha256': entry['audio_sha256'],
                        'source_sha256': s_sha, 'dest_sha256': d_sha})
    return results


def snapshot_manifests(workspace, manifest_names=('stage8-sampling-manifest.json',
                                                  'stage7-corpus-manifest.json',
                                                  'stage7-partition-manifest.json')):
    dest_dir = pathlib.Path(workspace) / 'manifests'
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for name in manifest_names:
        src = ROOT / 'evaluations' / name
        dst = dest_dir / name
        status, s_sha, d_sha = _stage_one(src, dst)
        out.append({'file': name, 'status': status, 'source_sha256': s_sha, 'dest_sha256': d_sha})
    return out


def build_report(calib_results, main_results, manifest_results, corpus_dir, calibration_source, audio_dir):
    def counts(results):
        c = {}
        for r in results:
            c[r['status']] = c.get(r['status'], 0) + 1
        return c
    return {
        'corpus_source_dir': str(corpus_dir),
        'calibration_source_dir': str(calibration_source),
        'audio_dest_dir': str(audio_dir),
        'calibration': {'n': len(calib_results), 'status_counts': counts(calib_results), 'files': calib_results},
        'main_batch': {'n': len(main_results), 'status_counts': counts(main_results), 'files': main_results},
        'manifests': manifest_results,
        'sources_preserved': 'Original %TEMP% corpus/calibration files were read and hashed only; nothing was moved, renamed, or deleted.',
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--corpus-dir', default=str(TEMP / 'bmd-stage7-corpus'))
    ap.add_argument('--calibration-source', default=str(TEMP / 'bmd-stage6-corpus'))
    ap.add_argument('--workspace', default=str(ROOT / 'evaluations/annotation_campaign'))
    ap.add_argument('--audio-dir', default=str(ROOT.parent / 'annotation_campaign' / 'audio'))
    args = ap.parse_args(argv)
    workspace = pathlib.Path(args.workspace)
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    calib_results = stage_calibration(args.calibration_source, workspace / 'calibration',
                                      sampling.get('calibration', []))
    main_results = stage_main(args.corpus_dir, args.audio_dir, sampling['entries'])
    manifest_results = snapshot_manifests(workspace)
    report = build_report(calib_results, main_results, manifest_results,
                          args.corpus_dir, args.calibration_source, args.audio_dir)
    reports_dir = workspace / 'reports'
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / 'integrity-report.json').write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    for section in ('calibration', 'main_batch'):
        print(f"{section}: {report[section]['n']} files {report[section]['status_counts']}")
    print(f"manifests: {[m['status'] for m in manifest_results]}")
    print(f"report: {reports_dir / 'integrity-report.json'}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
