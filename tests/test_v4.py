import unittest
from scripts import catalog, migrate_v4, update_meta, vgcpastes


class Migration(unittest.TestCase):
    def test_registration_preserves_zero_nature_and_order(self):
        row = dict(form='0003:000', item=None, ability='065', moves=[182, 14, 34, 38],
                   nature='Hardy', sp=[0, 1, 2, 3, 4, 5])
        self.assertEqual(migrate_v4.member(row), dict(form='0003:000', item_id=None,
                         ability_id=65, nature_id=0, move_ids=row['moves'], sp=row['sp']))
        self.assertEqual(migrate_v4.member(dict(row, item='149'))['item_id'], 149)
        with self.assertRaises(ValueError):
            migrate_v4.member(dict(row, ability='0'))

    def test_nature_order_and_stat_indexes(self):
        core = catalog.read_core()
        rows = core['natures']
        self.assertEqual([r['nature_id'] for r in rows if r['increased_stat'] is None], [0, 6, 12, 18, 24])
        self.assertEqual(rows[3]['names']['en'], 'Adamant')
        self.assertEqual((rows[3]['increased_stat'], rows[3]['decreased_stat']), (1, 3))
        rows[3]['decreased_stat'] = 5
        with self.assertRaisesRegex(ValueError, 'Invalid nature'):
            catalog.validate(core, catalog.packs())

    def test_ranked_modifier_conflict(self):
        with self.assertRaisesRegex(ValueError, 'Conflicting nature'):
            update_meta.nature_entry(vgcpastes.Converter(), 'Adamant', 50, 'Attack', 'Speed')

    def test_reject_non_integer_refs(self):
        for bad in (True, '001', 1.0):
            core = catalog.read_core()
            core['battle_forms']['0003:000']['ability_ids']['primary'] = bad
            with self.assertRaisesRegex(ValueError, 'ability slots'):
                catalog.validate(core, catalog.packs())

    def test_descriptions_and_names(self):
        core = catalog.read_core()
        for group in ('abilities','items','moves'):
            for row in core[group]:
                self.assertEqual(set(row['names']), {'zh','ja','en'})
                self.assertNotIn(row['description'], ('--',''))
        self.assertIsNone(core['moves'][0]['description'])
        self.assertTrue(core['moves'][0]['battle_supported'])
        self.assertNotIn(1, catalog.packs()['md']['allow']['moves'])
