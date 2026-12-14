"""Stage 3 quality gates: Markdown link resolution + Python import-cycle check.

Both scripts are stdlib-only static checks (scripts/check_doc_links.py,
scripts/check_import_cycles.py); these tests pin their behaviour on synthetic
trees so a gate regression fails loudly instead of silently passing."""
import re
import unittest

from support import ROOT, load_script, managed_tmpdir

check_doc_links = load_script('check_doc_links')
check_doc_consistency = load_script('check_doc_consistency')
check_import_cycles = load_script('check_import_cycles')


class DocConsistencyTests(unittest.TestCase):
    def test_repository_docs_are_consistent_with_implementation(self):
        self.assertEqual(check_doc_consistency.find_doc_problems(ROOT), [])

    def test_missing_nav_label_dead_path_and_duplicate_history_are_reported(self):
        with managed_tmpdir() as tmp:
            (tmp / 'app/extension').mkdir(parents=True)
            (tmp / 'app/extension/dashboard.html').write_text(
                '<button class="nav"><span class="nav-label">Overview</span></button>'
                '<button class="nav"><span class="nav-label">Settings</span></button>\n', encoding='utf-8')
            (tmp / 'docs').mkdir()
            (tmp / 'docs/USER_GUIDE.md').write_text(
                '# Guide\n\nOverview only. See `app/nope.py` and RELEASE_NOTES.md.\n', encoding='utf-8')
            (tmp / 'VERSION').write_text('3.0.1\n', encoding='utf-8')
            (tmp / 'CHANGELOG.md').write_text('# Changelog\n\n## 3.0.1\n', encoding='utf-8')
            (tmp / 'README.md').write_text('https://example.invalid/releases/download/v3.0.1/x\n', encoding='utf-8')
            problems = check_doc_consistency.find_doc_problems(tmp)
            self.assertTrue(any('Settings' in p for p in problems), problems)
            self.assertTrue(any('app/nope.py' in p for p in problems), problems)
            self.assertTrue(any('RELEASE_NOTES.md' in p for p in problems), problems)


class DocLinkTests(unittest.TestCase):
    def test_relative_links_must_resolve(self):
        with managed_tmpdir() as tmp:
            (tmp / 'target.md').write_text('# Target\n\n## Section\n')
            (tmp / 'index.md').write_text(
                '# Local\n\n[ok](target.md) [frag](target.md#section) [ext](https://example.invalid/x) '
                '[anchor](#local) [mail](mailto:a@b.c) [broken](missing.md)\n')
            broken = check_doc_links.find_broken_links(tmp)
            self.assertEqual(len(broken), 1, broken)
            self.assertIn('missing.md', broken[0])
            # The repository itself is link-clean (the gate CI runs).
            self.assertEqual(check_doc_links.find_broken_links(ROOT), [])

    def test_code_spans_and_fences_are_not_parsed(self):
        with managed_tmpdir() as tmp:
            (tmp / 'target.md').write_text('# Target\n')
            (tmp / 'index.md').write_text(
                'Inline `[broken](missing.md)` stays text.\n\n'
                '```\n[also broken](missing2.md)\n```\n\n[ok](target.md)\n')
            self.assertEqual(check_doc_links.find_broken_links(tmp), [])

    def test_reference_style_links_must_resolve(self):
        with managed_tmpdir() as tmp:
            (tmp / 'target.md').write_text('# Target\n')
            (tmp / 'index.md').write_text(
                '[ok][t] [broken][gone]\n\n[t]: target.md\n[dead]: missing.md\n')
            broken = check_doc_links.find_broken_links(tmp)
            self.assertEqual(len(broken), 2, broken)
            self.assertTrue(any('missing.md' in line for line in broken), broken)
            self.assertTrue(any('undefined reference' in line for line in broken), broken)

    def test_url_encoding_case_and_directory_targets(self):
        with managed_tmpdir() as tmp:
            (tmp / 'my file.md').write_text('# Spaced\n')
            (tmp / 'sub').mkdir()
            (tmp / 'index.md').write_text(
                '[spaced](my%20file.md) [dir](sub/) [case](MY%20FILE.md) ![img](pic.png)\n')
            broken = check_doc_links.find_broken_links(tmp)
            self.assertEqual(len(broken), 2, broken)
            self.assertTrue(any('MY%20FILE.md' in line for line in broken), broken)
            self.assertTrue(any('pic.png' in line for line in broken), broken)

    def test_heading_anchors_must_exist(self):
        with managed_tmpdir() as tmp:
            (tmp / 'target.md').write_text('# Title\n\n## Real Section\n')
            (tmp / 'index.md').write_text(
                '# Home\n\n[ok](target.md#real-section) [self](#home) '
                '[bad](target.md#nope) [badself](#missing)\n')
            broken = check_doc_links.find_broken_links(tmp)
            self.assertEqual(len(broken), 2, broken)
            self.assertTrue(all('missing anchor' in line for line in broken), broken)

    def test_nested_links_resolve_relative_to_the_file(self):
        with managed_tmpdir() as tmp:
            (tmp / 'sub').mkdir()
            (tmp / 'sub' / 'leaf.md').write_text('# Leaf\n')
            (tmp / 'sub' / 'page.md').write_text('[leaf](leaf.md) [up](../target.md)\n')
            (tmp / 'target.md').write_text('# Target\n')
            self.assertEqual(check_doc_links.find_broken_links(tmp), [])


class ImportCycleTests(unittest.TestCase):
    def test_cycle_is_reported_and_acyclic_graph_is_clean(self):
        with managed_tmpdir() as tmp:
            (tmp / 'a.py').write_text('import b\n')
            (tmp / 'b.py').write_text('import a\n')
            (tmp / 'c.py').write_text('import json\nimport a\n')
            cycles = check_import_cycles.find_cycles([tmp])
            self.assertTrue(any('a' in cycle and 'b' in cycle for cycle in cycles), cycles)
        with managed_tmpdir() as tmp:
            (tmp / 'a.py').write_text('import b\n')
            (tmp / 'b.py').write_text('import json\n')
            self.assertEqual(check_import_cycles.find_cycles([tmp]), [])

    def test_shipped_modules_are_acyclic(self):
        self.assertEqual(
            check_import_cycles.find_cycles([ROOT / 'app' / 'helper', ROOT / 'app' / 'installer']), [])


class NativeMethodParityTests(unittest.TestCase):
    """The service worker's method whitelist must equal the host's METHODS set.

    Regression: 'updatecheck' was implemented by native_host and called by the dashboard but
    missing from background.js, so every real Brave call failed with "Unknown native operation"
    while the JS tests (which mock rpc) and check_extension.py stayed green. The three sets are
    maintained in two languages; only a cross-language equality test catches the drift.
    """

    def test_worker_whitelist_matches_host_methods(self):
        import native_host
        source = (ROOT / 'app' / 'extension' / 'background.js').read_text(encoding='utf-8')
        allowed = set()
        for name in ('READ_ONLY', 'MUTATING'):
            match = re.search(rf'const {name} = new Set\(\[([^\]]*)\]\)', source)
            self.assertIsNotNone(match, f'{name} set not found in background.js')
            allowed |= set(re.findall(r"'([^']+)'", match.group(1)))
        self.assertEqual(allowed, native_host.METHODS)
        # Reconciled 2026-12-13: final count is 49 (host ident. SW). Earlier docs
        # claiming "49->47" in the polish diff were wrong — no method was removed
        # by the polish; the 51->49 removal happened in the integration stage.
        self.assertEqual(len(native_host.METHODS), 49)

    def test_every_js_rpc_literal_is_whitelisted(self):
        # Dynamic call sites (jobAction/bulk/audioJob pass method variables) escape set
        # equality; pin the literals and the jobCard verbs that flow through them.
        import native_host
        called = set()
        ext = ROOT / 'app' / 'extension'
        for name in ('popup.js', 'dashboard.js', 'common.js'):
            source = (ext / name).read_text(encoding='utf-8')
            called |= set(re.findall(r"rpc\('([a-z][a-z.]+)'", source))
        common = (ext / 'common.js').read_text(encoding='utf-8')
        called |= set(re.findall(r"onAction\('([a-z]+)'", common))
        called.discard('reconnect')   # SW-synthetic, handled before native dispatch
        self.assertLessEqual(called, native_host.METHODS, sorted(called - native_host.METHODS))
        self.assertTrue(called, 'expected to find rpc literals')


if __name__ == '__main__':
    unittest.main()
