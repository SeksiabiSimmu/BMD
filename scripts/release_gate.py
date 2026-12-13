#!/usr/bin/env python3
"""Release-readiness gate for BMD (Phase 7 Stage I). Local validation only — publishes nothing.

Runs, in order:
  1. build gates (versions, extension identity, lock pinning, payload content)
     via build_release's own checks with --require-pinned semantics;
  2. static gates: check_extension, check_doc_links, check_import_cycles;
  3. git state report (branch/HEAD/dirty count — a dirty tree is NOT ready);
  4. artifact validation of a build output directory: exact allowlist
     (online installer, extension zip, SHA256SUMS.txt, release.json), no
     offline installer anywhere, SHA256SUMS hashes re-verified, release.json
     signing status reported (unsigned is a warning, never hidden);
  5. secret-scan availability (gitleaks when installed);
  6. optionally (--run-tests) the standard Python suites + JS suites.

Exit 0 = READY, 2 = NOT READY (at least one FAIL/BLOCKED). A missing dist
directory or a missing zig toolchain BLOCKS the artifact/build sections
honestly instead of skipping them silently. Run from the repo root:

    python scripts/release_gate.py [--dist DIR] [--run-tests]
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
sys.path.insert(0, str(ROOT / 'app' / 'installer'))

CHECKS = []          # (status, label, detail)  status in PASS/FAIL/BLOCKED/WARN


def report(status, label, detail=''):
    CHECKS.append((status, label, detail))
    print(f'{status:7} {label}' + (f' - {detail}' if detail else ''))


def run_cmd(argv, **kw):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, **kw)


def build_gates():
    import build_release as br
    try:
        version = br.check_versions(ROOT)
        ext_id = br.check_identity(ROOT)
        br.check_extension(ROOT)
        summary = br.check_lock(ROOT, require_pinned=True)
        entries = br.collect(ROOT)
        br.check_content(entries, ROOT)
    except br.ReleaseError as exc:
        report('FAIL', 'build gates', str(exc))
        return None
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as exc:
        # A malformed tree (missing manifest key, wrong JSON types) must report
        # NOT READY, not escape as a traceback the gate never summarizes.
        report('FAIL', 'build gates', f'malformed tree: {exc!r}')
        return None
    report('PASS', 'build gates', f'version {version}, extension {ext_id}, {len(summary)} pinned tools')
    return version


def static_gates():
    for label, argv in (
        ('extension gate', [sys.executable, 'scripts/check_extension.py', 'app/extension']),
        ('doc links', [sys.executable, 'scripts/check_doc_links.py']),
        ('import cycles', [sys.executable, 'scripts/check_import_cycles.py']),
    ):
        run = run_cmd(argv)
        report('PASS' if run.returncode == 0 else 'FAIL', label,
               (run.stdout + run.stderr).strip().splitlines()[-1][:160] if run.returncode else '')


def git_state():
    branch = run_cmd(['git', 'branch', '--show-current']).stdout.strip()
    head = run_cmd(['git', 'log', '--oneline', '-1']).stdout.strip()
    dirty = [line for line in run_cmd(['git', 'status', '--short']).stdout.splitlines() if line.strip()]
    if dirty:
        report('FAIL', 'git state', f'branch {branch}, HEAD {head[:60]}, {len(dirty)} uncommitted paths — '
                                    'release requires a clean, committed tree')
    else:
        report('PASS', 'git state', f'branch {branch}, HEAD {head[:60]}, clean')


def artifact_gate(dist, version):
    dist = Path(dist)
    if not dist.is_dir():
        report('BLOCKED', 'artifacts', f'no build output at {dist} (run scripts/build_release.py --require-pinned first)')
        return
    names = sorted(p.name for p in dist.iterdir() if p.is_file())
    offline = [n for n in names if 'offline' in n.lower()]
    expected = {'BraveMusicDownloader-Setup.exe', 'SHA256SUMS.txt', 'release.json'}
    if version:
        expected.add(f'BraveMusicDownloader-extension-{version}.zip')
    unexpected = [n for n in names if n not in expected]
    missing = sorted(expected - set(names)) if version else []
    if offline:
        report('FAIL', 'artifacts', f'offline installer present in future outputs: {offline}')
    elif unexpected or missing:
        report('FAIL', 'artifacts', f'unexpected={unexpected} missing={missing}')
    else:
        report('PASS', 'artifacts', f'exact allowlist of {len(names)} files')
    sums = dist / 'SHA256SUMS.txt'
    if sums.is_file():
        bad = []
        for line in sums.read_text(encoding='utf-8').splitlines():
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            digest, name = parts[0].lower(), parts[1].strip().lstrip('*')
            target = dist / name
            if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                bad.append(name)
        report('FAIL' if bad else 'PASS', 'SHA256SUMS verification',
               f'mismatches: {bad}' if bad else 'all listed hashes match')
    manifest = dist / 'release.json'
    if manifest.is_file():
        info = json.loads(manifest.read_text(encoding='utf-8'))
        if info.get('signed'):
            report('PASS', 'signing', 'artifacts are signed')
        else:
            report('WARN', 'signing', 'unsigned build (signed=false in release.json): '
                                      'SmartScreen implications must be accepted before publication')


def secret_scan():
    if shutil.which('gitleaks'):
        run = run_cmd(['gitleaks', 'detect', '--no-git', '--source', '.'])
        report('PASS' if run.returncode == 0 else 'FAIL', 'secret scan (gitleaks)',
               '' if run.returncode == 0 else (run.stdout + run.stderr)[-300:])
    else:
        report('BLOCKED', 'secret scan (gitleaks)', 'gitleaks not installed; run it locally before publication')


def python_standard_suites():
    """The CI standard-tier module list, parsed from ci.yml so the gate cannot
    drift behind CI again (post-3.0 review F8: this list had silently fallen
    four suites behind the standard tier). Falls back to the known list."""
    fallback = ['test_app', 'test_installer', 'test_setup_flow', 'test_manage',
                'test_metadata_embed', 'test_media_v2', 'test_intelligence',
                'test_studio_v2', 'test_hardening']
    try:
        text = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    except OSError:
        return fallback
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('run: python -m unittest test_app'):
            modules = [tok for tok in stripped.split() if tok.startswith('test_')]
            return modules or fallback
    return fallback


def test_suites():
    # JavaScript suites are discovered by glob (Phase 2): a hardcoded list silently
    # stops covering new suites, which is how three audio suites fell out earlier.
    # The Python list now comes from ci.yml for the same reason (F8).
    js_suites = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'tests' / 'js').glob('*.test.js'))
    for label, argv in (
        ('python standard suites', [sys.executable, '-m', 'unittest', *python_standard_suites()]),
        (f'javascript suites ({len(js_suites)} discovered)', ['node', '--test', *js_suites]),
    ):
        if label.startswith('javascript') and not shutil.which('node'):
            report('BLOCKED', label, 'node not on PATH')
            continue
        run = run_cmd(argv, env=dict(__import__('os').environ, PYTHONPATH='tests',
                                     PYTHONDONTWRITEBYTECODE='1'))
        tail = (run.stdout + run.stderr).strip().splitlines()
        report('PASS' if run.returncode == 0 else 'FAIL', label, tail[-1][:160] if tail else '')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', default='dist', help='build output directory to validate')
    parser.add_argument('--run-tests', action='store_true', help='also run the standard test suites (slow)')
    args = parser.parse_args(argv)

    version = build_gates()
    static_gates()
    git_state()
    artifact_gate(args.dist, version)
    secret_scan()
    if args.run_tests:
        test_suites()

    failed = [c for c in CHECKS if c[0] in ('FAIL', 'BLOCKED')]
    print(f"RELEASE {'NOT READY' if failed else 'READY'}: {len(CHECKS)} checks, "
          f"{sum(1 for c in CHECKS if c[0] == 'PASS')} pass, {len(failed)} blocking, "
          f"{sum(1 for c in CHECKS if c[0] == 'WARN')} warnings")
    return 2 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
