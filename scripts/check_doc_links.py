#!/usr/bin/env python3
"""Check relative Markdown links resolve to files that exist.

    python scripts/check_doc_links.py [root]

Walks every *.md under root (skipping .git, caches and local tooling dirs),
extracts inline links/images ([text](target), ![alt](target)) and
reference-style definitions/usages, and reports targets that are relative
paths missing on disk. Fenced code blocks and inline code spans are not
parsed. URL-encoded paths are decoded; filename case must match exactly
(a wrong-case link passes on case-insensitive filesystems but breaks on
GitHub). Heading fragments (#anchor) on Markdown targets — including
same-file anchors — are validated against GitHub-style heading slugs.
External URLs, mailto:/tel:/data: targets and processing absolutes are
ignored. Exit 0 = all links resolve, 1 = broken links (each file:line).
This is deliberately not a full Markdown renderer.
"""
import re
import sys
from pathlib import Path
from urllib.parse import unquote

SKIP_DIRS = {'.git', '.agents', '.serena', '__pycache__', 'node_modules', '.zig-cache', '.release-cache'}
_INLINE = re.compile(r'\]\(([^)\s]+)\)')
_INLINE_ANGLE = re.compile(r'\]\(<([^>]+)>\)')
_FENCE = re.compile(r'^\s*(```+|~~~+)')
_INLINE_CODE = re.compile(r'`[^`]*`')
_REF_DEF = re.compile(r'^\s{0,3}\[([^\]]+)\]:\s*(<[^>]+>|\S+)')
_REF_USE = re.compile(r'\]\[([^\]]*)\]')
_HEADING = re.compile(r'^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$')
_MD_LINK_TEXT = re.compile(r'!?\[([^\]]*)\]\([^)]*\)|!?\[([^\]]*)\]\[[^\]]*\]|[*_`~]')


def _slug(text, seen):
    text = _MD_LINK_TEXT.sub(lambda m: m.group(1) or m.group(2) or '', text)
    slug = ''.join(c for c in text.lower() if c.isalnum() or c in ' -_').replace(' ', '-')
    count = seen.get(slug, 0)
    seen[slug] = count + 1
    return slug if count == 0 else f'{slug}-{count}'


def _heading_slugs(path, cache):
    key = str(path)
    if key not in cache:
        seen, slugs, in_fence = {}, set(), False
        try:
            lines = path.read_text(encoding='utf-8', errors='ignore').splitlines()
        except OSError:
            lines = []
        for line in lines:
            if _FENCE.match(line):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            match = _HEADING.match(line)
            if match:
                slugs.add(_slug(match.group(1), seen))
        cache[key] = slugs
    return cache[key]


def _exists_exact(path):
    """Existence with exact-case component matching (listdir, not stat)."""
    parts = [part for part in path.parts[1:] if part not in ('', '.')]
    if not parts:
        return path.exists()
    current = Path(path.anchor) if path.anchor else Path('.')
    for part in parts:
        if part == '..':
            current = current.parent
            continue
        try:
            names = {entry.name for entry in current.iterdir()}
        except OSError:
            return False
        if part not in names:
            return False
        current = current / part
    return current.exists()


def _check_target(md, target, cache):
    """None when the target resolves, else a short reason string."""
    raw = target.split('#', 1)[0]
    fragment = target.split('#', 1)[1] if '#' in target else ''
    if '://' in target or target.startswith(('mailto:', 'tel:', 'data:', '//', '/')):
        return None
    if not raw:
        if fragment:
            return None if unquote(fragment).lower() in _heading_slugs(md, cache) else 'missing anchor'
        return None
    resolved = (md.parent / unquote(raw))
    if not _exists_exact(resolved):
        return 'missing file'
    if fragment and resolved.is_file() and resolved.suffix.lower() == '.md':
        if unquote(fragment).lower() not in _heading_slugs(resolved, cache):
            return 'missing anchor'
    return None


def find_broken_links(root):
    """['relative/file.md:12 -> missing/target.md (missing file)', ...]."""
    root = Path(root)
    broken = []
    cache = {}
    for md in sorted(root.rglob('*.md')):
        if any(part in SKIP_DIRS for part in md.relative_to(root).parts):
            continue
        lines = md.read_text(encoding='utf-8', errors='ignore').splitlines()
        definitions = {}
        in_fence = False
        parsed = []
        for number, line in enumerate(lines, 1):
            if _FENCE.match(line):
                in_fence = not in_fence
                parsed.append('')
                continue
            parsed.append('' if in_fence else _INLINE_CODE.sub('', line))
        for number, line in enumerate(parsed, 1):
            match = _REF_DEF.match(line)
            if match:
                target = match.group(2).strip('<>')
                definitions[' '.join(match.group(1).split()).lower()] = target
                reason = _check_target(md, target, cache)
                if reason:
                    broken.append(f'{md.relative_to(root)}:{number} -> {target} ({reason})')
        for number, line in enumerate(parsed, 1):
            targets = [m.group(1) for m in _INLINE_ANGLE.finditer(line)]
            targets += [m.group(1) for m in _INLINE.finditer(line)]
            for target in targets:
                reason = _check_target(md, target, cache)
                if reason:
                    broken.append(f'{md.relative_to(root)}:{number} -> {target} ({reason})')
            for match in _REF_USE.finditer(line):
                label = match.group(1) or _ref_text_before(line, match.start())
                key = ' '.join(label.split()).lower()
                if key and key not in definitions:
                    broken.append(f'{md.relative_to(root)}:{number} -> [{label}] (undefined reference)')
    return broken


def _ref_text_before(line, end):
    start = line.rfind('[', 0, end)
    return line[start + 1:end - 1] if start >= 0 and line[end - 1:end] == ']' else ''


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
