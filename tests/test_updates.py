from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import catalog, changes, check_forms, derive, release


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = catalog.read_core()

    def test_official_settings_and_flexible_lab(self):
        for name in ('mc', 'md'):
            for override in [dict(level=99), dict(open_team_sheet=True),
                             dict(max_turns=121), dict(mega=False), dict(team_size=5)]:
                with self.subTest(name=name, override=override):
                    packs = catalog.packs()
                    packs[name].update(override)
                    with self.assertRaisesRegex(ValueError, 'Official season'):
                        catalog.validate(self.core, packs)
        packs = catalog.packs()
        packs['lab'].update(open_team_sheet=True, mega=False)
        catalog.validate(self.core, packs)

    def test_registration_rules_and_allow_are_inherited(self):
        for field, v in [('bring', 4), ('modes', {}), ('level', 99), ('team_size', 4), ('allow', {}), ('ban', {})]:
            packs = catalog.packs()
            packs['lab'][field] = v
            with self.assertRaises(ValueError):
                catalog.validate(self.core, packs)

    def test_new_content_is_not_automatically_registered(self):
        core = deepcopy(self.core)
        # A newly learned move does not imply season approval.
        core['learnsets']['0003:000'] = sorted([1, *core['learnsets']['0003:000']])
        packs = catalog.packs()
        catalog.validate(core, packs)
        self.assertNotIn(1, packs['md']['allow']['moves'])
        packs['md']['allow']['moves'].append(1)
        with self.assertRaisesRegex(ValueError, 'Official allow'):
            catalog.validate(core, packs)

    def test_invalid_programs(self):
        cases = [
            ('effects', 0, dict(chance=120)), ('effects', 0, dict(chance=True)),
            ('effects', 0, dict(trigger='unknown')), ('effects', 1, dict(trigger='after_hit')),
            ('effects', 1, dict(target='opponent_active')), ('effects', 1, dict(mode='typo')),
            ('effects', 0, dict(actions=[dict(type='unknown')])), ('effects', 0, dict(actions=[])),
            ('effects', 0, dict(actions=[dict(type='apply_status', status='typo')])),
            ('effects', 1, dict(actions=[dict(type='multiply_damage', percent=401)])),
            ('effects', 2, dict(actions=[dict(type='heal', percent=-2)])),
            ('effects', 2, dict(actions=[dict(type='change_stat', stat='speed', value=0)])),
            ('definitions', 0, dict(category_id=False)), ('definitions', 0, dict(base_pp=11)),
            ('definitions', 0, dict(accuracy=101)), ('definitions', 0, dict(priority=-8)),
            ('definitions', 0, dict(validate_as_id=True)), ('definitions', 1, dict(name='Solar Pulse')),
        ]
        for field, i, override in cases:
            with self.subTest(override=override):
                packs = catalog.packs()
                packs['lab'][field][i].update(override)
                with self.assertRaises(ValueError):
                    catalog.validate(self.core, packs)
        packs = catalog.packs()
        packs['lab']['effects'] *= 2
        with self.assertRaises(ValueError):
            catalog.validate(self.core, packs)


class Updates(unittest.TestCase):
    def setUp(self):
        self.core = catalog.read_core()
        self.source = catalog.load('sources/showdown.json')

    def test_all_stats_and_form_fields(self):
        rows = catalog.table('tests/reference/profiles.tsv')
        self.assertFalse(check_forms.compare(rows, self.core, partial=True))
        for row in rows:
            row['stats'] = '1,1,1,1,1,1'
        self.assertEqual(len(check_forms.compare(rows, self.core, partial=True)), len(rows))
        row = dict(dex_id='0670', form_id='005', status='battle_only', weight_hg='10', type_ids='1',
                   ability_ids='{"primary":"000"}', learnset='1,2')
        self.assertEqual(check_forms.compare([row], self.core, partial=True),
                         ['REVIEW 0670:005 -> 0670:001 (type_ids, weight_hg, status, ability_ids, learnset)'])
        with self.assertRaises(ValueError):
            check_forms.compare([dict(row, statz='1')], self.core, partial=True)

    def test_source_fingerprint_and_revision(self):
        with patch.object(derive, 'hashes', return_value={}):
            with self.assertRaisesRegex(ValueError, 'Unreviewed inputs'):
                derive.inputs()
        broken = catalog.load('sources.lock.json')
        broken['showdown']['revision'] = '0' * 40
        with patch.object(derive, 'load', side_effect=[broken, self.source]):
            with self.assertRaisesRegex(ValueError, 'revision'):
                derive.inputs(refresh=True)

    def test_conflicting_cosmetics_are_never_unioned(self):
        self.source['learnsets']['0676:009'].pop()
        self.source['bans']['md']['forms'].append('0671:003')
        rows = changes.upstream(self.source, self.core, catalog.packs())
        self.assertIn(['learnsets', '0676:000'], [r['path'] for r in rows if r['change'] == 'SPLIT_REVIEW'])
        self.assertIn(['bans', 'md', '0671:000'], [r['path'] for r in rows if r['change'] == 'SPLIT_REVIEW'])
        with self.assertRaisesRegex(ValueError, 'Conflicting learnsets'):
            derive.derive(self.core['battle_forms'], self.core['game_to_battle'], self.source,
                          catalog.load('sources/ability_changes.json'))

    def test_generated_fields_match_locked_export(self):
        values = derive.derive(self.core['battle_forms'], self.core['game_to_battle'], self.source,
                               catalog.load('sources/ability_changes.json'))
        for name, data in values.items():
            self.assertEqual(data, self.core[name])
        self.source['profiles']['0671:002']['stats'][0] += 1
        with self.assertRaisesRegex(ValueError, 'Profile differs'):
            derive.derive(self.core['battle_forms'], self.core['game_to_battle'], self.source, {})

    def test_id_migrations_and_retirement(self):
        self.assertEqual(derive.initial_bundle({'version': '2.3.0'}), '1.0.0')
        data = dict(version='2.3.0', mapping={'0670:005': '0670:001'}, migrations=[])
        old = data['mapping']
        new = {'0670:007': '0670:001', '0670:008': None}
        data['migrations'].append(dict(version='2.4.0', reason='renumber', changes=derive.delta(old, new)))
        self.assertEqual(derive.history(data), (new, set()))
        data['migrations'].append(dict(version='1.3.1-r9', reason='remove', changes=derive.delta(new, {})))
        self.assertEqual(derive.history(data), ({}, {'0670:001'}))
        data['migrations'].append(dict(version='1.3.1-r10', reason='reuse', changes=derive.delta({}, old)))
        with self.assertRaisesRegex(ValueError, 'Reused retired'):
            derive.history(data)
        data['migrations'][-1]['changes']['0670:005'] = ['0670:009', '0670:010']
        with self.assertRaisesRegex(ValueError, 'previous ID'):
            derive.history(data)

    def test_unrecorded_remap_blocked(self):
        history = catalog.load(derive.HISTORY)
        history['mapping']['0670:005'] = '0670:002'
        with patch.object(derive, 'inputs', return_value=({}, self.source)), \
                patch.object(derive, 'load', side_effect=[self.core['game_to_battle'], history]):
            with self.assertRaisesRegex(ValueError, 'Unreviewed ID'):
                derive.generate()

    def test_candidate_raw_tables(self):
        self.assertEqual(changes.candidate_directory(catalog.ROOT / 'sources'), [])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = catalog.load('sources/held_items.json')
            removed = data.pop()
            data[0]['description'] = 'changed'
            derive.save(root / 'held_items.json', data)
            diff = changes.candidate_directory(root)
            self.assertIn(['items', removed['item_id']], [r['path'] for r in diff])
            self.assertIn(['items', data[0]['item_id'], 'description'], [r['path'] for r in diff])

    def test_typed_outputs(self):
        for row in self.core['moves']:
            self.assertIs(type(row['move_id']), int)
            self.assertIs(type(row['battle_supported']), bool)
            self.assertIn(type(row['power']), (int, type(None)))
        for row in self.core['abilities']:
            self.assertIs(type(row['ability_id']), int)
            self.assertNotIn('common_count', row)
            self.assertNotIn('hidden_count', row)
        for name in ('items', 'moves', 'abilities'):
            self.assertTrue(all(type(row['in_text_export']) is bool for row in self.core[name]))

    def test_report_compares_fields_and_persists_previous(self):
        files = release.sources()[1]['full']
        old = changes.tables(files)
        new = deepcopy(old)
        for group, field in [('items', 'description'), ('moves', 'power'), ('abilities', 'description'),
                             ('rules', 'max_turns')]:
            next(iter(new[group].values()))[field] = 'changed'
        new['learnsets']['0670:001'].pop()
        diff = changes.compare(old, new)
        self.assertEqual({r['path'][0] for r in diff}, {'items', 'moves', 'abilities', 'rules', 'learnsets'})
        self.assertTrue(next(r for r in diff if r['path'][0] == 'learnsets')['removed'])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            changes.report(dest, files, '1')
            output = dest / 'reports/changes.json'
            self.assertIsNone(json.loads(output.read_bytes())['previous_core'])
            (dest / 'full').mkdir()
            with ZipFile(dest / 'full/full.zip', 'w') as z:
                for key, raw in files.items():
                    if not key.startswith('icons/'):
                        z.writestr(key, raw)
            updated = dict(files)
            updated['battle/learnsets.json'] = json.dumps(new['learnsets']).encode()
            changes.report(dest, updated, '2')
            saved = output.read_bytes()
            self.assertEqual(len(json.loads(saved)['changes']), 1)
            changes.report(dest, updated, '2')
            self.assertEqual(output.read_bytes(), saved)
