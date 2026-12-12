"""paths.py computes APP_ROOT/INSTALL_ROOT/DATA_DIR/OUTPUT at import time from
BMD_* env overrides, so overrides can only be tested in a fresh interpreter.
Each case runs the canonical interpreter (sys.executable) as a subprocess with
an explicit sys.path to app/helper and a controlled environment; assertions
compare the resolved Paths (hermetic tmp dirs, nothing created on disk besides
the temp roots themselves — paths.ensure_dirs is never called).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import HELPER, ROOT  # noqa: F401  (importing support is the house pattern)

SCRIPT = (
    'import json, sys\n'
    'sys.path.insert(0, %r)\n'
    'import paths\n'
    'print(json.dumps({\n'
    '    "APP_ROOT": str(paths.APP_ROOT),\n'
    '    "INSTALL_ROOT": str(paths.INSTALL_ROOT),\n'
    '    "DATA_DIR": str(paths.DATA_DIR),\n'
    '    "OUTPUT": str(paths.OUTPUT),\n'
    '    "TOOLS_DIR": str(paths.TOOLS_DIR),\n'
    '    "CACHE_DIR": str(paths.CACHE_DIR),\n'
    '    "QUEUE_DB": str(paths.QUEUE_DB),\n'
    '    "LOG_FILE": str(paths.LOG_FILE),\n'
    '}))\n'
) % str(HELPER)

OVERRIDE_KEYS = ('BMD_APP_ROOT', 'BMD_INSTALL_ROOT', 'BMD_DATA_DIR', 'BMD_OUTPUT')


def resolve(overrides):
    """Import paths.py in a fresh interpreter with BMD_* overrides applied.

    The environment is inherited minus the four override keys, then the given
    ones are set — so unset means "no BMD_* anywhere", matching a clean shell.
    """
    env = {k: v for k, v in os.environ.items() if k not in OVERRIDE_KEYS}
    env.update(overrides)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    proc = subprocess.run([sys.executable, '-c', SCRIPT], capture_output=True,
                          text=True, env=env, timeout=60)
    if proc.returncode != 0:
        raise AssertionError('paths import subprocess failed (%d): %s'
                             % (proc.returncode, proc.stderr))
    return {k: Path(v) for k, v in json.loads(proc.stdout).items()}


class PathsOverrideTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='bmd-paths-'))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_all_four_overrides_are_honoured(self):
        roots = {key: self.tmp / key.lower().replace('_', '-') for key in OVERRIDE_KEYS}
        got = resolve({key: str(path) for key, path in roots.items()})
        self.assertEqual(got['APP_ROOT'], roots['BMD_APP_ROOT'])
        self.assertEqual(got['INSTALL_ROOT'], roots['BMD_INSTALL_ROOT'])
        self.assertEqual(got['DATA_DIR'], roots['BMD_DATA_DIR'])
        self.assertEqual(got['OUTPUT'], roots['BMD_OUTPUT'])
        # Derived constants follow the overridden roots.
        self.assertEqual(got['TOOLS_DIR'], roots['BMD_APP_ROOT'] / 'tools')
        self.assertEqual(got['CACHE_DIR'], roots['BMD_INSTALL_ROOT'] / 'cache')
        self.assertEqual(got['QUEUE_DB'], roots['BMD_DATA_DIR'] / 'queue.sqlite3')
        self.assertEqual(got['LOG_FILE'],
                         roots['BMD_INSTALL_ROOT'] / 'logs' / 'helper.log')

    def test_defaults_when_unset(self):
        # APPDATA is pinned to a tmp dir so the DATA_DIR default is hermetic on
        # every platform; APP_ROOT's default is the app/ folder of this repo.
        appdata = self.tmp / 'appdata'
        got = resolve({'APPDATA': str(appdata)})
        # paths.py: APP_ROOT defaults to Path(__file__).parents[1] == app/
        # (HELPER is app/helper, one level below it).
        expected_app_root = HELPER.parent.resolve()
        self.assertEqual(got['APP_ROOT'], expected_app_root)
        self.assertEqual(got['INSTALL_ROOT'], expected_app_root.parent)
        self.assertEqual(got['DATA_DIR'], appdata / 'BraveMusicDownloader')
        self.assertEqual(got['OUTPUT'],
                         Path.home() / 'Music' / 'Brave Music Downloader')

    def test_only_app_root_override_derives_install_root_as_its_parent(self):
        # Pinned current behaviour: INSTALL_ROOT defaults to APP_ROOT.parent,
        # so overriding BMD_APP_ROOT alone moves INSTALL_ROOT with it, while
        # DATA_DIR/OUTPUT keep their defaults.
        app_root = self.tmp / 'custom-app'
        got = resolve({'BMD_APP_ROOT': str(app_root)})
        self.assertEqual(got['APP_ROOT'], app_root)
        self.assertEqual(got['INSTALL_ROOT'], app_root.parent)
        self.assertEqual(got['DATA_DIR'],
                         Path(os.environ.get('APPDATA') or Path.home())
                         / 'BraveMusicDownloader')
        self.assertEqual(got['OUTPUT'],
                         Path.home() / 'Music' / 'Brave Music Downloader')

    def test_only_data_dir_override_moves_queue_db(self):
        data_dir = self.tmp / 'data'
        got = resolve({'BMD_DATA_DIR': str(data_dir)})
        self.assertEqual(got['DATA_DIR'], data_dir)
        self.assertEqual(got['QUEUE_DB'], data_dir / 'queue.sqlite3')
        self.assertEqual(got['APP_ROOT'], HELPER.parent.resolve())

    def test_blank_override_is_treated_as_unset(self):
        # _env() strips whitespace and treats empty as no override.
        got = resolve({'BMD_APP_ROOT': '   ', 'BMD_OUTPUT': ''})
        self.assertEqual(got['APP_ROOT'], HELPER.parent.resolve())
        self.assertEqual(got['OUTPUT'],
                         Path.home() / 'Music' / 'Brave Music Downloader')


if __name__ == '__main__':
    unittest.main()
