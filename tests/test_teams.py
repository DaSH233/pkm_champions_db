from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import catalog, sample_team, team_pool, update_teams, vgcpastes as vgc


class Teams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packs = vgc.snapshot()
        cls.converter = vgc.Converter()
        rows = vgc.unpack('md', *cls.packs['md'])
        usable = catalog.load('teams/doubles/md.json')
        cls.row = next(r for r in rows if r['id'] in usable)

    def test_snapshot_and_season_sampling(self):
        index = catalog.load('teams/manifest.json')
        self.assertEqual(index['schema'], 4)
        self.assertTrue({'ma', 'mb', 'mc', 'md'} <= index['seasons'].keys())
        for reg, season in index['seasons'].items():
            for mode, entry in season['modes'].items():
                teams = catalog.load(entry['file'])
                self.assertEqual(entry['file'], f'teams/{mode}/{reg}.json')
                self.assertEqual(entry['rule'], reg if reg in self.converter.packs else None)
                self.assertEqual(len(teams), entry['count'])
                self.assertEqual(len(teams), sum(s['added'] for s in entry['sources'].values()))
                for stats in entry['sources'].values():
                    self.assertEqual(stats['total'], stats['added'] + sum(stats['excluded'].values()))
                draw = sample_team.sample(catalog.ROOT, reg, 7, mode)
                self.assertEqual(draw, sample_team.sample(catalog.ROOT, season['format'], 7, mode))
                self.assertEqual(teams[draw['id']]['members'], draw['members'])
                self.assertEqual(draw['mode'], mode)
                signatures = set()
                for team in teams.values():
                    members = team['members']
                    self.assertTrue(team['sources'])
                    self.assertNotIn('paste', team)
                    self.assertEqual(len(members), 6)
                    self.assertEqual(len({m['form'][:4] for m in members}), 6)
                    signatures.add(team_pool.signature(members))
                    for m in members:
                        self.assertIn(m['nature_id'], range(25))
                        if entry['rule']:
                            allow = self.converter.packs[entry['rule']]['allow']
                            self.assertIn(m['form'], allow['forms'])
                            self.assertIn(m['ability_id'], allow['abilities'])
                            if m['item_id']:
                                self.assertIn(m['item_id'], allow['items'])
                            self.assertTrue(set(m['move_ids']).issubset(allow['moves']))
                        self.assertIn(m['form'], self.converter.core['learnsets'])
                        self.assertEqual(len(set(m['move_ids'])), 4)
                        self.assertTrue(all(type(n) is int for n in m['move_ids']))
                        self.assertEqual(len(m['sp']), 6)
                        self.assertTrue(0 < sum(m['sp']) <= 66)
                self.assertEqual(len(signatures), len(teams))
        with self.assertRaises(ValueError):
            sample_team.sample(catalog.ROOT, 'M-9')

    def test_invalid_sets_and_duplicate_order(self):
        for pos, value in [(0, 'unknown'), (1, 'invalid'), (2, 'unknown'), (4, ''),
                           (5, ['Protect'] * 4), (5, []), (6, None), (6, [32]*6),
                           (6, [0]*6), (6, [True]*6), (6, [33,0,0,0,0,0])]:
            row = deepcopy(self.row)
            row['sets'][0][pos] = value
            with self.subTest(pos=pos, value=value), self.assertRaisesRegex(ValueError, 'No usable'):
                team_pool.combine(self.converter, 'md', 'doubles', {'vgcpastes': [row]})
        other = deepcopy(self.row)
        other['id'] += 'z'
        other['mode'] = 'doubles'
        other['sets'].reverse()
        other['sets'][0][5].reverse()
        teams, stats = team_pool.combine(self.converter, 'md', 'doubles',
                                         {'vgcpastes': [other, self.row], 'pokemonchamp': [other]})
        self.assertEqual(len(teams), 1)
        self.assertEqual(stats['vgcpastes']['excluded'], {'duplicate': 1})
        self.assertEqual(stats['pokemonchamp']['excluded'], {'cross_source': 1})
        self.assertEqual(len(teams[self.row['id']]['sources']), 3)
        other['sets'][0][4] = 'Bold' if other['sets'][0][4] != 'Bold' else 'Timid'
        teams, _ = team_pool.combine(self.converter, 'md', 'doubles',
                                     {'vgcpastes': [self.row], 'pokemonchamp': [other]})
        self.assertEqual(len(teams), 2)
        with self.assertRaises(ValueError):
            team_pool.combine(self.converter, 'md', 'singles', {'vgcpastes': [self.row]})

    def test_mega_and_registration_identity(self):
        raw = ['Floette-Mega', 'Floettite', 'Flower Veil', '', 'Timid',
               ['Moonblast', 'Psychic', 'Protect', 'Dazzling Gleam'], [2,0,0,32,0,32], None]
        member = self.converter.member(raw, None)
        self.assertEqual(member['form'], '0670:001')
        self.assertEqual(member['item_id'], 2579)
        raw[2] = 'Fairy Aura'
        with self.assertRaisesRegex(vgc.Excluded, 'ability'):
            self.converter.member(raw, None)
        raw = ['Greninja', 'Focus Sash', 'Battle Bond', '', 'Timid',
               ['Water Shuriken', 'Dark Pulse', 'Ice Beam', 'Protect'], [2,0,0,32,0,32], None]
        self.assertEqual(self.converter.member(raw, None)['form'], '0658:001')
        allow = {k:set(v) for k,v in self.converter.packs['mc']['allow'].items()}
        with self.assertRaisesRegex(vgc.Excluded, 'rule'):
            self.converter.member(raw, allow)

    def test_partial_update_and_mismatched_pack(self):
        calls = []
        def read(name):
            calls.append(name)
            return (vgc.SOURCE / name).read_bytes()
        updated = update_teams.fetch(read, {'md'}, self.packs)
        self.assertEqual(calls, ['index.json', 'champions-md.json.gz'])
        self.assertEqual(updated, self.packs)
        with self.assertRaisesRegex(ValueError, 'Unknown regulations'):
            update_teams.fetch(read, {'wrong'}, self.packs)
        meta, blob = self.packs['md']
        with self.assertRaisesRegex(ValueError, 'Bad pack'):
            vgc.unpack('md', meta, blob[:-1])
        with self.assertRaisesRegex(ValueError, 'Unexpected feed'):
            vgc.unpack('mc', meta, blob)

    def test_replacement_rollback(self):
        with TemporaryDirectory() as d:
            a, b = Path(d)/'a', Path(d)/'b'
            a.write_bytes(b'original')
            replace = Path.replace
            def fail(path, target):
                if target == b:
                    raise OSError('failed')
                replace(path, target)
            with patch.object(Path, 'replace', fail), patch.object(catalog, 'ROOT', Path(d)):
                with self.assertRaises(OSError):
                    update_teams.write_all({a:b'new', b:b'new'})
            self.assertEqual(a.read_bytes(), b'original')
            self.assertFalse(b.exists())
