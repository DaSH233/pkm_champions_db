import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import release_notes as notes


class ReleaseNotes(unittest.TestCase):
    def test_only_changes_reach_release(self):
        self.assertEqual(notes.changes_only('- 修复图标\n\n### 迁移\n操作步骤'), '- 修复图标\n')
        with self.assertRaises(ValueError):
            notes.changes_only('### 迁移\n操作步骤')

    def test_changelog_selects_exactly_one_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'CHANGELOG.md'
            text = '# Releases\n\n## 1.3.1-r10\n\nOther\n\n## 1.3.1-r1\n\n### 迁移\nSteps\n\n## 2.0.0\nOld\n'
            path.write_text(text, encoding='utf8')
            self.assertEqual(notes.summary(root, '1.3.1-r1'), '### 迁移\nSteps')
            for bad in ('', '## 1.3.1-r1\n\n## 2.0.0\nOld', text + '\n## 1.3.1-r1\nDuplicate'):
                path.write_text(bad, encoding='utf8')
                with self.assertRaisesRegex(ValueError, 'CHANGELOG'):
                    notes.summary(root, '1.3.1-r1')

    def test_index_never_overwrites_different_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index = dict(bundle='1.3.1-r1', schema=4)
            with self.assertRaises(ValueError):
                notes.check_index(root, index)
            notes.check_index(root, index, write=True)
            with self.assertRaises(ValueError):
                notes.check_index(root, dict(index, schema=5), write=True)
            notes.check_index(root, index)

    def test_baseline_required(self):
        run = Mock(return_value=json.dumps([[dict(tag_name='bundle-v6.0.0', draft=False, prerelease=True),
                                            dict(tag_name='rules-v5.0.0', draft=False, prerelease=False)]]))
        self.assertIsNone(notes.baseline(run, None))
        run.side_effect = RuntimeError('API unavailable')
        with self.assertRaises(RuntimeError):
            notes.baseline(run, None)

    def test_versions(self):
        for value in ('1.2', '1.2.03', '1.2.3-r1', '1.0.0-rc'):
            with self.assertRaises(ValueError):
                notes.version(value)
        self.assertGreater(notes.version('1.3.1-r11', True), notes.version('1.3.1-r9', True))

    def test_prefer_game_tags_and_numeric_revisions(self):
        tags = ['bundle-v2.0.0', 'bundle-v1.3.1-r9', 'bundle-v1.3.1-r10', 'bundle-v1.3.0-r20']
        releases = [dict(tag_name=tag, draft=False, prerelease=False) for tag in tags]
        run = Mock(return_value=json.dumps([releases]))
        with tempfile.TemporaryDirectory() as tmp, patch.object(notes, 'verified') as verify:
            notes.baseline(run, Path(tmp))
            verify.assert_called_once_with(Path(tmp) / 'bundle-v1.3.1-r10/full.zip', '1.3.1-r10')
            self.assertIn('repos/{owner}/{repo}/contents/versions/1.3.1-r10.json?ref=main', run.call_args_list[1].args)
            self.assertEqual(run.call_args.args[-2:], ('--pattern', 'full.zip'))
            self.assertNotIn('versions.json', run.call_args.args)

    def test_game_revisions_require_a_new_bundle(self):
        meta = dict(schema=5, capability=8, validator_sha256='a')
        for name in ('text', 'core'):
            def index(bundle, rev, digest='a'):
                entry = dict(version=f'1.3.1-r{rev}', sha256=digest, url=bundle)
                return dict(packages={'full': dict(version=bundle), name: entry})
            old = index('1.3.1-r1', 12)
            notes.check(old, old, meta, meta)
            notes.check(old, index('1.3.1-r2', 12), meta, meta)
            notes.check(old, index('1.3.1-r2', 13, 'b'), meta, meta)
            for candidate in (index('1.3.1-r1', 13), index('1.3.1-r2', 11), index('1.3.1-r2', 12, 'b'),
                              index('1.3.1-r3', 13), index('1.3.2-r1', 13)):
                with self.assertRaises(ValueError):
                    notes.check(old, candidate, meta, meta)

    def test_switch_to_game_version_and_reset_on_upgrade(self):
        meta = dict(schema=5, capability=8, validator_sha256='a')
        old = dict(schema=3, packages=dict(full=dict(version='2.0.0'), text=dict(version='1.0.0')))
        def index(bundle):
            return dict(schema=4, packages=dict(full=dict(version=bundle),
                                                text=dict(version=bundle.split('-')[0] + '-r12')))
        current = index('1.3.1-r1')
        notes.check(old, current, meta, meta)
        notes.check(current, index('1.4.0-r1'), meta, meta)
        for prior, value in ((old, '1.3.1-r2'), (current, '1.4.0-r2'), (current, '1.3.0-r1')):
            with self.assertRaisesRegex(ValueError, 'full version'):
                notes.check(prior, index(value), meta, meta)
        del current['packages']['text']
        with self.assertRaisesRegex(ValueError, 'Missing modules'):
            notes.check(old, current, meta, meta)

    def test_rules_major_version_independent_of_full(self):
        def index(bundle, rules, digest='a'):
            return dict(packages=dict(full=dict(version=bundle), rules=dict(version=rules, sha256=digest)))
        old = index('1.3.1-r9', '4.0.0')
        before = dict(schema=5, capability=6, validator_sha256='a')
        after = dict(before, capability=8)
        notes.check(old, index('1.3.1-r10', '5.1.0'), before, after)
        notes.check(old, index('1.3.1-r10', '4.0.1'), before, before)
        for candidate, meta in [(index('1.3.1-r9', '5.0.0'), after), (index('1.3.1-r10', '4.1.0'), after),
                                (index('1.3.1-r10', '4.0.0', 'b'), before), (index('1.3.1-r8', '4.0.0'), before)]:
            with self.assertRaises(ValueError):
                notes.check(old, candidate, before, meta)
