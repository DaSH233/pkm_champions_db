import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import catalog, update_data, update_meta as meta, update_teams, vgcpastes


class Ranked(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conv = vgcpastes.Converter()
        cls.ref = catalog.load(meta.REFERENCE)['seasons']

    def test_ranked_modifier_conflict(self):
        with self.assertRaisesRegex(ValueError, 'Conflicting nature'):
            meta.nature_entry(self.conv, 'Adamant', 50, 'Attack', 'Speed')

    def test_select_intersection(self):
        self.assertEqual(meta.season_key('M-9'), 'm09')
        self.assertEqual(meta.season_key('m10'), 'm10')
        self.assertEqual(meta.regulation_key('M-C'), 'mc')
        self.assertEqual(meta.select(self.ref, [], ['mc'], ['singles']),
                         [('m06','singles'), ('m07','singles'), ('m08','singles')])
        with self.assertRaises(ValueError):
            meta.select(self.ref, ['m07'], ['md'], [])
        for spec in self.ref.values():
            for mode in meta.MODES:
                check = spec['modes'][mode]
                self.assertIn(vgcpastes.token(check['first']), self.conv.ids['forms'])
                self.assertIn(vgcpastes.token(check['move']), self.conv.ids['moves'])

    def fixture(self, root):
        def save(path, obj):
            target = root / path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(meta.encoded(obj))

        save('manifest.json', dict(version='test'))
        save(meta.REFERENCE, dict(seasons={'m09': dict(self.ref['m09'], count=2)}))
        formats = ['Singles', 'Doubles']
        save('index.json', dict(dataVersion='123', generatedAt='time', seasons=[
            dict(season='M9', dates=['01_01_2027','29_12_2026'], formats=formats)]))
        ranks = [dict(position=1, showdownId='rillaboom'), dict(position=2, showdownId='garchomp')]
        save('rankings.json', dict(dataVersion='123', rankings={'M9': {f:ranks for f in formats}},
                                   counts={'M9': {f:2 for f in formats}}))
        for fmt in formats:
            mon = dict(position=1, move=[['Grassy Glide',98,1]], ability=[['Grassy Surge',100,1]],
                       held_item=[['Assault Vest',75,1]], teammate=[['Garchomp',1]],
                       stat_alignment=[['Adamant',98,'Attack','Sp. Atk',1]],
                       stat_points=[[23,32,32,0,0,0,2,1]])
            other = dict(mon, position=2, move=[['Earthquake',95,1]], teammate=[['Rillaboom',1]],
                         ability=[['Rough Skin',90,1]])
            save(f'M9-{fmt}.json', dict(season='M9', date='01_01_2027', format=fmt, generatedAt='time',
                                        pokemon=dict(Rillaboom=mon, Garchomp=other)))

    def test_roundtrip_and_partial(self):
        with TemporaryDirectory() as folder, patch.object(vgcpastes, 'Converter', return_value=self.conv):
            root = Path(folder)
            self.fixture(root)
            with patch.object(catalog, 'ROOT', root):
                args = ['--from-dir',folder]
                self.assertEqual(meta.prepare(args + ['--dry-run']), {})
                self.assertFalse((root/meta.MANIFEST).exists())
                update_teams.write_all(meta.prepare(args))
                self.assertEqual(meta.prepare(['--check']), {})
                saved = catalog.load('meta/md/m09/doubles.json')['0812:000']
                self.assertNotIn('usage_pct', saved)
                self.assertEqual(saved['natures'], [dict(id=3, pct=98)])
                self.assertEqual(saved['items'], [dict(id=640, pct=75)])
                self.assertEqual(saved['abilities'], [dict(id=229, pct=100)])
                self.assertEqual(saved['moves'], [dict(id=803,pct=98)])
                self.assertEqual(saved['teammates'], ['0445:000'])
                before = (root/meta.MANIFEST).read_bytes()
                changes = meta.prepare(args + ['--mode','singles','--season','M-9'])
                self.assertNotIn(root/'meta/md/m09/doubles.json', changes)
                self.assertEqual(changes[root/meta.MANIFEST], before)
                (root/'meta/md/m09/doubles.json').write_bytes(b'{}')
                with self.assertRaises(ValueError):
                    meta.prepare(['--check'])

    def test_known_removal_is_limited_to_reviewed_singles(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.fixture(root)
            rows = json.loads((root/'M9-Singles.json').read_bytes())['pokemon']
            rows['Archaludon'] = rows.pop('Garchomp')
            rows['Rillaboom']['teammate'] = [['Archaludon', 1]]
            rows['Archaludon']['move'] = [['Mirror Coat', 15, 1], ['Grassy Glide', 10, 2]]
            rows['Rillaboom']['move'].append(['Mirror Coat', 1, 2])
            data = meta.convert(self.conv, rows)
        raw = meta.encoded(data)
        for n in range(1, 7):
            season = f'm{n:02}'
            spec = dict(self.ref[season], count=2)
            for mode in meta.MODES:
                with self.subTest(season=season, mode=mode):
                    path = f"meta/{spec['regulation']}/{season}/{mode}.json"
                    source = dict(provider='championsbattledata', version='123', as_of='2026-09-10',
                                  url=f'{meta.BASE}meta/M{n}/10_09_2026/{mode.title()}.json')
                    entry = meta.summary(self.conv, data, source, spec, mode, path, raw)
                    known = n <= 5 and mode == 'singles'
                    difference = dict(form='1018:000', move=243, reason='move_removed', version='1.2.0')
                    self.assertEqual(entry.get('known_differences', []), [difference] if known else [])
                    expected = [('0812:000', 243), ('1018:000', 803)]
                    if not known:
                        expected.append(('1018:000', 243))
                    self.assertCountEqual(entry['warnings'], [
                        dict(form=form, move=move, reason='not_in_current_learnset') for form, move in expected])
                    self.assertEqual(meta.encoded(data), raw)

    def test_bad_snapshot_rejected(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.fixture(root)
            path = root/'M9-Doubles.json'
            original = path.read_bytes()
            for error in ['wrong mode','duplicate rank','incomplete','bad percent','missing item','bad points']:
                data = json.loads(original)
                mon = data['pokemon']['Rillaboom']
                if error == 'wrong mode':
                    data['format'] = 'Singles'
                elif error == 'duplicate rank':
                    mon['position'] = 2
                elif error == 'incomplete':
                    data['pokemon'].pop('Garchomp')
                elif error == 'bad percent':
                    mon['move'][0][1] = 101
                elif error == 'missing item':
                    mon['held_item'][0][0] = 'Invalid item'
                else:
                    mon['stat_points'][0][1] = 33
                path.write_bytes(meta.encoded(data))
                with self.subTest(error=error), self.assertRaises(ValueError):
                    _,_,_,rows = next(meta.ranked([('m09','doubles')],root))
                    meta.validate(self.conv, meta.convert(self.conv, rows), {'count':2})

    def test_unified_staging(self):
        with patch.object(meta, 'prepare', return_value={'stats':b'x'}) as stats, \
             patch.object(update_teams, 'prepare', side_effect=ValueError('bad team')) as teams, \
             patch.object(update_teams, 'write_all') as commit:
            with self.assertRaisesRegex(ValueError, 'bad team'):
                update_data.main(['--reg','M-C'])
            commit.assert_not_called()
            stats.assert_called_once_with(['--reg','M-C'])
            teams.side_effect = None
            teams.return_value = {'teams':b'y'}
            update_data.main([])
            commit.assert_called_once_with({'stats':b'x','teams':b'y'})
