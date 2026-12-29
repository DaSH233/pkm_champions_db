from copy import deepcopy
import json
from pathlib import Path
import unittest

from scripts import snapshot


class SnapshotTests(unittest.TestCase):
    def test_rolling_versions(self):
        root = Path(__file__).resolve().parents[1]
        stable = json.loads((root / 'versions/1.3.1-r4.json').read_bytes())
        index = deepcopy(stable)
        index['packages']['text']['sha256'] = '0' * 64
        first = snapshot.manifest(index, stable, 1, 'a' * 40)
        index['packages']['core']['sha256'] = '1' * 64
        second = snapshot.manifest(index, stable, 2, 'b' * 40, first)
        self.assertEqual(second['bundle'], '1.3.1-r5-dev.2')
        self.assertEqual(second['packages']['text']['version'], '1.3.1-r17-dev.1')
        self.assertEqual(second['packages']['text']['requires_core'], '1.3.1-r15-dev.2')
        self.assertEqual(second['packages']['icons']['version'], stable['packages']['icons']['version'])
        self.assertEqual(second['packages']['full']['version'], second['bundle'])
        self.assertIn('/download/snapshot/text.zip', second['packages']['text']['url'])

    def test_refresh_publishes_manifest_last_and_skips_old_run(self):
        commands = []
        def run(*args):
            commands.append(args)
            return 'head'
        index = dict(commit='head', bundle='1.3.1-r5-dev.2')
        snapshot.publish(run, Path('dist'), index, 'notes', {})
        self.assertIn('repos/{owner}/{repo}/commits/dev', commands[0])
        self.assertEqual(commands[-1][-1], 'dist/manifest.json')
        self.assertIn(('gh', 'release', 'edit', 'snapshot'), [c[:4] for c in commands])
        commands.clear()
        snapshot.publish(run, Path('dist'), index, 'notes', None)
        self.assertEqual(commands[-1][:4], ('gh', 'release', 'create', 'snapshot'))
        commands.clear()
        snapshot.publish(run, Path('dist'), dict(index, commit='older'), 'notes', {})
        self.assertEqual(len(commands), 1)
