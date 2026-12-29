from copy import deepcopy
import json
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory

from scripts import build_db as release, db_snapshot as snapshot


class SnapshotTests(unittest.TestCase):
    def test_local_delivery_has_verified_consumer_locks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            release.build_local(root)
            index = json.loads((root / "full/versions.json").read_bytes())
            for target, names in (("engine", {"core", "text", "teams", "rules"}), ("logs", {"core", "text", "icons"})):
                lock = json.loads((root / f"{target}.lock.json").read_bytes())
                self.assertEqual(lock["packages"], {name: index["packages"][name] for name in names})
            with self.assertRaises(ValueError):
                release.build_local(root)

    def test_inputs_track_actual_module_members(self):
        parts = {"text": {"licenses/text/DATA_LICENSE.md": b"original"}}
        before = release.fingerprint(({"text": "1"}, parts))
        parts["text"]["licenses/text/DATA_LICENSE.md"] = b"updated"
        self.assertNotEqual(before, release.fingerprint(({"text": "1"}, parts)))

    def test_snapshot_skips_build_and_unchanged_payload(self):
        root = Path(__file__).resolve().parents[1]
        stable = (root / "versions/1.3.1-r4.json").read_text()
        build = Mock(return_value=json.loads(stable))
        def run(*args):
            return {"describe": "bundle-v1.3.1-r4", "rev-parse": "a" * 40, "show": stable,
                    "rev-list": "4", "api": "[]"}[args[1]]
        with TemporaryDirectory() as tmp, patch.object(snapshot.gate, "baseline", return_value=(None, None)) as prior, \
                patch.object(snapshot.gate, "payload", return_value="d" * 64), \
                patch.object(snapshot.subprocess, "run"), patch.object(snapshot, "publish") as publish, \
                patch.object(snapshot.guard, "check_head"), patch.object(snapshot.guard, "readback"), \
                patch.object(snapshot.gate, "api", return_value=None), patch.object(snapshot.gate, "record") as record:
            def attempt(force=False):
                snapshot.generate(root, Path(tmp), run, build, upload=True, inputs="b" * 64, force=force)
            attempt()
            self.assertEqual(publish.call_args.args[2]["bundle"], "1.3.1-r5-dev.1")
            prior.return_value = record.call_args.args
            attempt()
            self.assertEqual(build.call_count, 1)
            attempt(force=True)
            self.assertEqual(build.call_count, 2)
            publish.assert_called_once()
            record.assert_called_once()

    def test_snapshot_number_retries_and_regressions(self):
        root = Path(__file__).resolve().parents[1]
        stable = json.loads((root / "versions/1.3.1-r4.json").read_bytes())
        first = snapshot.manifest(stable, stable, "34", "a" * 40)
        self.assertEqual(snapshot.manifest(stable, stable, "34", "a" * 40, first), first)
        for number in ("", "0", "034", "ab12", "33", "34"):
            with self.subTest(number=number), self.assertRaises(ValueError):
                snapshot.manifest(stable, stable, number, "b" * 40, first)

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
        self.assertEqual(commands[-1][commands[-1].index('--title') + 1], 'Champions DB 1.3.1-r5-dev.2')
        commands.clear()
        snapshot.publish(run, Path('dist'), dict(index, commit='older'), 'notes', {})
        self.assertEqual(len(commands), 1)
