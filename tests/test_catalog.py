import json
import unittest

from scripts import catalog, check_forms, verify_showdown


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.core = catalog.read_core()
        self.packs = {name: catalog.load(f'battle/rules/{name}.json') for name in ('mc', 'md', 'lab')}
        self.dex = self.core['dex']
        self.mapping = self.core['game_to_battle']
        self.battle = self.core['battle_forms']

    def test_source_and_stable_ids(self):
        verify_showdown.verify()
        counts = catalog.validate(self.core, self.packs)
        raw = {n + ':' + f for n, s in self.dex.items() for f in s['forms']}
        self.assertEqual(set(self.mapping), raw)
        self.assertEqual(counts['forms'], counts['battle_forms'] + counts['cosmetic_aliases'] + counts['unconfirmed'])
        self.assertEqual(counts['selectable'], len(self.core['learnsets']))
        self.assertEqual(counts['battle_only'], len({r['to'] for r in self.core['changes']}))
        self.assertEqual(self.dex['0026']['forms']['001']['labels']['en'], 'Alolan Form')
        self.assertEqual(set(self.dex['0658']['forms']), {'000', '001', '003'})
        self.assertEqual(self.battle['0658:001']['ability_ids'], {'primary': 210})
        self.assertNotIn('000', self.dex['0670']['forms'])
        self.assertEqual(self.battle['0925:000']['weight_hg'], 23)
        self.assertEqual(self.battle['0977:000']['weight_hg'], 2200)
        self.assertEqual(self.battle['0359:001']['stats'][-1], 115)
        self.assertEqual(self.battle['0359:002']['stats'][-1], 151)

    def test_display_strings_and_order_are_not_keys(self):
        before = verify_showdown.signatures(verify_showdown.snapshot(self.core, self.packs))
        self.core['game_to_battle'] = dict(reversed(self.mapping.items()))
        self.core['dex'] = dict(reversed(self.dex.items()))
        for species in self.dex.values():
            species['names'] = {}
            species['forms'] = dict(reversed(species['forms'].items()))
            for form in species['forms'].values():
                form['labels'] = {}
                for appearance in form['appearances'].values():
                    appearance['names'] = {}
                    appearance['label'] = 'same'
        for row in self.core['abilities']:
            row['name_zh'] = row['name_en'] = 'same'
        catalog.validate(self.core, self.packs)
        self.assertEqual(before, verify_showdown.signatures(verify_showdown.snapshot(self.core, self.packs)))

    def test_shared_appearances(self):
        self.assertEqual(set(self.dex['0668']['forms']['000']['appearances']), {'M', 'F'})
        mega = [self.dex['0978']['forms'][f'00{i}'] for i in range(3, 6)]
        self.assertEqual(len({m['appearances']['default']['normal_icon'] for m in mega}), 1)
        self.assertTrue(all('form_id' not in m for m in mega))
        self.assertEqual(self.dex['0778']['forms']['002']['status'], 'unconfirmed')
        self.assertIsNone(self.mapping['0778:002'])
        changes = self.core['changes']
        self.assertEqual({c['from'] for c in changes if c['to'] == '0678:002'}, {'0678:000', '0678:001'})

    def test_floette_flower_colors_and_mega_use_separate_ids(self):
        flowers = self.dex['0670']['forms']
        self.assertEqual(set(flowers), {'001', '002', '003', '004', '005', '006'})
        for fid, color in zip(('001', '002', '003', '004'), ('黄花', '橙花', '蓝花', '白花')):
            self.assertEqual(flowers[fid]['labels']['zh'], color)
            self.assertEqual(self.mapping['0670:' + fid], '0670:000')
        self.assertEqual(self.battle['0670:000'], {'status': 'unavailable'})
        self.assertEqual(self.mapping['0670:005'], '0670:001')
        self.assertEqual(self.mapping['0670:006'], '0670:002')
        self.assertEqual(self.battle['0670:001']['stats'], [74, 65, 67, 125, 128, 92])
        self.assertEqual(self.battle['0670:002']['stats'], [74, 85, 87, 155, 148, 102])
        def keys(group):
            return {k for k in group if k.startswith('0670:')}
        self.assertEqual(keys(self.core['eligibility']['selectable']), {'0670:001'})
        self.assertEqual(keys(self.core['eligibility']['battle_only']), {'0670:002'})
        self.assertEqual(keys(self.core['learnsets']), {'0670:001'})
        self.assertEqual(len(self.core['learnsets']['0670:001']), 41)
        changes = [c for c in self.core['changes'] if c['from'].startswith('0670:')]
        self.assertEqual(changes, [{'from': '0670:001', 'to': '0670:002', 'trigger': 'mega', 'item_id': 2579}])

    def test_floette_battle_ids_expand_to_original_game_ids(self):
        self.assertIn('0670:001', self.packs['md']['allow']['forms'])
        snapshot = verify_showdown.snapshot(self.core, self.packs)
        self.assertIn('0670:005', snapshot['learnsets'])
        self.assertNotIn('0670:001', snapshot['profiles'])
        self.assertIn('0670:005', snapshot['learnsets'])
        self.assertIn({'from': '0670:005', 'to': '0670:006', 'item_id': '2579'}, snapshot['changes'])

    def test_cosmetics_share_one_battle_identity_and_learnset(self):
        for number, count in [('0666', 20), ('0671', 5), ('0676', 10), ('0855', 2),
                              ('0869', 9), ('1013', 2)]:
            with self.subTest(number=number):
                forms = self.dex[number]['forms']
                self.assertEqual(set(forms), {f'{i:03}' for i in range(count)})
                key = number + ':000'
                for fid, row in forms.items():
                    self.assertNotIn('form_id', row)
                    self.assertTrue(row['appearances'])
                    self.assertEqual(self.mapping[number + ':' + fid], key)
                    self.assertNotIn('stats', row)
                for group in (self.battle, self.core['learnsets'], self.core['eligibility']['selectable']):
                    self.assertEqual([k for k in group if k.startswith(number + ':')], [key])
        self.assertEqual([self.mapping[f'0931:{i:03}'] for i in range(4)],
                         ['0931:000', '0931:000', '0931:002', '0931:002'])
        self.assertEqual(self.battle['0931:000']['ability_ids']['hidden'], 62)
        self.assertEqual(self.battle['0931:002']['ability_ids']['hidden'], 125)

    def test_allow_is_exact_and_checked(self):
        self.assertIn('0931:002', self.packs['md']['allow']['forms'])
        self.packs['md']['allow']['forms'].remove('0931:002')
        with self.assertRaisesRegex(ValueError, 'Official allow'):
            catalog.validate(self.core, self.packs)

    def test_mechanics_and_raw_game_form_coverage(self):
        for number in ('0658', '0678', '0711', '0925', '0978'):
            for fid in self.dex[number]['forms']:
                self.assertEqual(self.mapping[number + ':' + fid], number + ':' + fid)
        snapshot = verify_showdown.snapshot(self.core, self.packs)
        reference = catalog.load('sources/showdown.json')
        self.assertEqual(snapshot['profiles'], reference['profiles'])
        self.assertEqual(snapshot['learnsets'], reference['learnsets'])
        self.assertIs(snapshot['learnsets']['0676:009'], snapshot['learnsets']['0676:000'])
        self.assertIs(snapshot['profiles']['0671:001'], snapshot['profiles']['0671:004'])
        self.assertNotIn('0778:002', snapshot['profiles'])
        self.assertCountEqual(snapshot['changes'], reference['changes'])
        self.assertEqual({row['from'] for row in snapshot['changes'] if row['to'] == '0658:003'
                          and row['item_id'] == '2577'}, {'0658:000', '0658:001'})

    def test_allow_and_learnability(self):
        mc, md = (self.packs[k]['allow'] for k in ('mc', 'md'))
        self.assertIn('0658:000', mc['forms'])
        self.assertNotIn('0658:001', mc['forms'])
        self.assertEqual(set(md['items'])-set(mc['items']), {846,640,220,297,273,2567,684,685,1883,2649,272,639})
        self.assertEqual(md['forms'], sorted(self.core['learnsets']))
        self.assertEqual((len(mc['forms']), len(md['moves'])), (263,520))
        known = set().union(*self.core['learnsets'].values())
        self.assertFalse(known & {135, 147, 829})
        self.assertTrue({252, 394, 575, 182} <= set(self.core['learnsets']['0727:000']))

    def test_game_update_report(self):
        labels = catalog.table('tests/reference/form_labels.tsv')
        weights = catalog.table('tests/reference/weights.tsv')
        for rows in (labels, weights):
            self.assertEqual(check_forms.compare(rows, self.core), [])
        rows = {r['dex_id'] + ':' + r['form_id']: r for r in labels}
        rows.pop('0670:006')
        rows['0670:005']['zh'] = 'changed'
        rows['0676:009']['normal_icons'] = '-'
        rows['0778:002']['weight_sch'] = '1.0kg'
        incoming = list(rows.values()) + [dict(dex_id='0670', form_id='000')]
        self.assertEqual(check_forms.compare(incoming, self.core), [
            'ADD 0670:000 (needs mapping)',
            'REVIEW 0670:005 -> 0670:001 (zh)',
            'REMOVE 0670:006 -> 0670:002',
            'REVIEW 0676:009 -> 0676:000 (normal_icons)',
            'REVIEW 0778:002 -> unconfirmed (weight_sch)',
        ])
        self.assertNotIn('0670:000', self.mapping)
        self.assertEqual(self.mapping['0670:006'], '0670:002')

    def test_invalid_game_export(self):
        row = dict(dex_id='0670', form_id='005')
        for rows in ([], [row, row], [dict(dex_id='670', form_id='5')], [dict(form_id='001')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                check_forms.compare(rows, self.core)

    def test_invalid_references_are_rejected(self):
        for mutate in (
            lambda: self.dex['0026']['forms']['001'].update(form_id='1'),
            lambda: self.battle['0026:001']['ability_ids'].update(primary='999'),
            lambda: self.core['changes'][0].update(item_id='999999'),
            lambda: self.dex['0359']['forms']['002']['appearances']['default'].update(normal_icon='missing.png'),
            lambda: self.core['learnsets']['0727:000'].append(99999),
            lambda: self.core['learnsets'].pop('0026:001'),
            lambda: self.packs['md'].update(bring=True),
            lambda: self.dex['0670']['forms']['001'].update(battle_form_id='000'),
            lambda: self.mapping.pop('0778:002'),
            lambda: self.mapping.update({'0670:000': '0670:000'}),
            lambda: self.mapping.update({'0670:001': '0670:001'}),
            lambda: self.mapping.update({'0670:001': '0671:000'}),
            lambda: self.mapping.update({'0670:001': None}),
            lambda: self.mapping.update({'0670:001': '000'}),
            lambda: self.battle['0670:000'].update(stats=[1] * 6),
            lambda: self.packs['md']['allow']['forms'].append('0670:005'),
            lambda: self.core['learnsets'].update({'0670:000': [1]}),
            lambda: self.mapping.update({'0676:009': '0676:001'}),
            lambda: self.dex['0671']['forms']['002'].update(stats=[1] * 6),
            lambda: self.mapping.update({'0931:003': '0931:000'}),
            lambda: self.mapping.update({'0778:002': '0778:000'}),
            lambda: self.core['learnsets'].update({'0676:001': self.core['learnsets']['0676:000']}),
            lambda: self.battle.update({'0676:001': self.battle['0676:000']}),
            lambda: self.packs['mc']['allow']['forms'].append('0676:001'),
            lambda: self.packs['mc']['allow']['forms'].append('0658:002'),
            lambda: self.packs['mc']['allow']['items'].append('Assault Vest'),
            lambda: self.packs['lab']['effects'][0].update(id='missing'),
        ):
            with self.subTest(case=mutate.__code__.co_firstlineno):
                self.setUp()
                mutate()
                with self.assertRaises(ValueError):
                    catalog.validate(self.core, self.packs)
        with self.assertRaises(ValueError):
            json.loads('{"000": {}, "000": {}}', object_pairs_hook=catalog.unique)

    def test_nature_order_and_stat_indexes(self):
        rows = self.core['natures']
        self.assertEqual([r['nature_id'] for r in rows if r['increased_stat'] is None], [0, 6, 12, 18, 24])
        self.assertEqual(rows[3]['names']['en'], 'Adamant')
        self.assertEqual((rows[3]['increased_stat'], rows[3]['decreased_stat']), (1, 3))
        rows[3]['decreased_stat'] = 5
        with self.assertRaisesRegex(ValueError, 'Invalid nature'):
            catalog.validate(self.core, self.packs)

    def test_reject_non_integer_refs(self):
        for bad in (True, '001', 1.0):
            core = catalog.read_core()
            core['battle_forms']['0003:000']['ability_ids']['primary'] = bad
            with self.assertRaisesRegex(ValueError, 'ability slots'):
                catalog.validate(core, catalog.packs())

    def test_descriptions_and_names(self):
        core = self.core
        for group in ('abilities', 'items', 'moves'):
            for row in core[group]:
                self.assertEqual(set(row['names']), {'zh', 'ja', 'en'})
                self.assertNotIn(row['description'], ('--', ''))
        self.assertIsNone(core['moves'][0]['description'])
        self.assertTrue(core['moves'][0]['battle_supported'])
        self.assertNotIn(1, self.packs['md']['allow']['moves'])
