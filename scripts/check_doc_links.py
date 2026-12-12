#!/usr/bin/env python3
"""Check relative Markdown links resolve to files that exist.

    python scripts/check_doc_links.py [root]

Walks every *.md under root (skipping .git, caches and local tooling dirs),
extracts [text](target) links, and reports targets that are relative paths
missing on disk. External URLs, mailto: and pure #anchors are ignored; fragment
suffixes on file links are stripped (anchor validation is out of scope).
Exit 0 = all links resolve, 1 = broken links found (each printed file:line).
"""
import re
import sys
from pathlib import Path

SKIP_DIRS = {'.git', '.agents', '.serena', '__pycache__', 'node_modules', '.zig-cache', '.release-cache'}
_LINK = re.compile(r'\]\(([^)\s]+)\)')


def find_broken_links(root):
    """['relative/file.md:12 -> missing/target.md', ...] for every broken local link."""
    broken = []
    for md in sorted(Path(root).rglob('*.md')):
        if any(part in SKIP_DIRS for part in md.relative_to(root).parts):
            continue
        for number, line in enumerate(md.read_text(encoding='utf-8', errors='ignore').splitlines(), 1):
            for match in _LINK.finditer(line):
                target = match.group(1).split('#')[0]
                if not target or '://' in target or target.startswith(('mailto:', 'tel:', '/')):
                    continue
                if not (md.parent / target).exists():
                    broken.append(f'{md.relative_to(root)}:{number} -> {match.group(1)}')
    return broken


def main(argv=None):
    root = Path(argv[1]) if argv and len(argv) > 1 else Path(__file__).resolve().parents[1]
    broken = find_broken_links(root)
    for line in broken:
        print(line)
    if broken:
        print(f'{len(broken)} broken Markdown link(s) under {root}')
        return 1
    print(f'all relative Markdown links resolve under {root}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
