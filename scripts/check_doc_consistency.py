#!/usr/bin/env python3
"""Check maintained documentation stays consistent with the implementation.

    python scripts/check_doc_consistency.py [root]

Scoped to the maintained surface (README, user/architecture/development/
troubleshooting guides, installed app README, evaluations index). Historical
records (docs/HISTORY.md, evaluations/BPM_KEY_AUDIT.md) intentionally cite
archived paths and are excluded. Checks:
- every sidebar navigation label in app/extension/dashboard.html appears in
  docs/USER_GUIDE.md (the guide must describe the shipped navigation);
- every backtick-quoted repo path (app/, docs/, evaluations/, scripts/,
  tests/) in the scoped docs exists on disk;
- CHANGELOG's first version heading matches VERSION, and the README links
  that version (or the latest-release URL);
- no scoped doc references RELEASE_NOTES.md (CHANGELOG.md is the single
  version-history source).
Exit 0 = consistent, 1 = problems found (each printed).
"""
import re
import sys
from pathlib import Path

SCOPED = ['README.md', 'app/README.md', 'docs/USER_GUIDE.md', 'docs/TROUBLESHOOTING.md',
          'docs/ARCHITECTURE.md', 'docs/DEVELOPMENT.md', 'docs/README.md', 'evaluations/README.md']
_PATH_TOKEN = re.compile(r'`((?:app|docs|evaluations|scripts|tests)/[^`\s]+)`')
_NAV_LABEL = re.compile(r'class="nav-label">([^<]+)<')


def find_doc_problems(root):
    root = Path(root)
    problems = []

    def text_of(rel):
        path = root / rel
        return path.read_text(encoding='utf-8', errors='ignore') if path.is_file() else None

    dashboard = text_of('app/extension/dashboard.html')
    guide = text_of('docs/USER_GUIDE.md')
    if dashboard is not None and guide is not None:
        for label in _NAV_LABEL.findall(dashboard):
            if label.strip() not in guide:
                problems.append(f'docs/USER_GUIDE.md: missing navigation label {label.strip()!r} from dashboard.html')
    for rel in SCOPED:
        text = text_of(rel)
        if text is None:
            continue
        if 'RELEASE_NOTES.md' in text:
            problems.append(f'{rel}: references RELEASE_NOTES.md (CHANGELOG.md is the single version history)')
        for token in _PATH_TOKEN.findall(text):
            token = token.rstrip('.,;:') if not token.endswith('/') else token
            if '{' in token or '*' in token or '...' in token:
                continue
            if not (root / token).exists():
                problems.append(f'{rel}: documented path does not exist: {token}')
    version = text_of('VERSION')
    changelog = text_of('CHANGELOG.md')
    readme = text_of('README.md')
    if version is not None and changelog is not None:
        match = re.search(r'^## (\d+\.\d+\.\d+)', changelog, re.M)
        found = match.group(1) if match else None
        if found != version.strip():
            problems.append(f'CHANGELOG.md: first version heading is {found!r}, VERSION is {version.strip()!r}')
    if version is not None and readme is not None:
        v = version.strip()
        if f'releases/download/v{v}/' not in readme and 'releases/latest' not in readme:
            problems.append(f'README.md: no download link for VERSION {v} (or releases/latest)')
    return problems


def main(argv=None):
    root = Path(argv[1]) if argv and len(argv) > 1 else Path(__file__).resolve().parents[1]
    problems = find_doc_problems(root)
    for line in problems:
        print(line)
    if problems:
        print(f'{len(problems)} documentation consistency problem(s) under {root}')
        return 1
    print(f'documentation is consistent with the implementation under {root}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
