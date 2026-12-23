import json
import unittest
from unittest.mock import Mock

from scripts import release_notes as notes


class ReleaseNotes(unittest.TestCase):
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

    def test_moving_text_out_of_core(self):
        before = dict(schema=5, capability=8, validator_sha256='a')
        old = dict(packages=dict(full=dict(version='1.0.1'), rules=dict(version='1.0.0')))
        new = dict(packages=dict(old['packages'], full=dict(version='2.0.0'), text=dict(version='1.0.0')))
        notes.check(old, new, before, before)
        new['packages']['full']['version'] = '1.1.0'
        with self.assertRaisesRegex(ValueError, 'major bundle'):
            notes.check(old, new, before, before)
        with self.assertRaisesRegex(ValueError, 'Missing modules'):
            notes.check(new, old, before, before)

    def test_impact(self):
        def index(bundle, rules, digest='a'):
            return dict(packages=dict(full=dict(version=bundle), rules=dict(version=rules, sha256=digest)))
        old = index('4.0.0', '4.0.0')
        before = dict(schema=5, capability=6, validator_sha256='a')
        after = dict(before, capability=8)
        notes.check(old, index('5.1.0', '5.1.0'), before, after)
        notes.check(old, index('4.0.1', '4.0.1'), before, before)
        for candidate, meta in [(index('4.1.0', '5.0.0'), after), (index('5.0.0', '4.1.0'), after),
                                (index('4.0.1', '4.0.0', 'b'), before), (index('3.1.0', '4.0.0'), before)]:
            with self.assertRaises(ValueError):
                notes.check(old, candidate, before, meta)
