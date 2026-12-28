from copy import deepcopy
import unittest

from scripts import locales
from scripts.catalog import load


class Locales(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {k: load(f'battle/locales/{k}.json') for k in locales.LANGUAGES}
        cls.report = load('battle/locales/coverage.json')['reports']

    def test_stable_ids_and_game_labels(self):
        locales.verify()
        for lang, species, category, fire in [
                ('sch', '喷火龙', '变化', '火'), ('tch', '噴火龍', '變化', '火'),
                ('usa', 'Charizard', 'Status', 'Fire'), ('jpn', 'リザードン', '変化', 'ほのお'),
                ('kor', '리자몽', '변화', '불꽃'), ('fra', 'Dracaufeu', 'Statut', 'Feu'),
                ('deu', 'Glurak', 'Status', 'Feuer'), ('ita', 'Charizard', 'Di stato', 'Fuoco'),
                ('esp', 'Charizard', 'De estado', 'Fuego'), ('latam', 'Charizard', 'De estado', 'Fuego')]:
            data = self.data[lang]
            names = data['names']
            self.assertEqual(names['species']['0006'], species)
            self.assertIn(species, names['forms']['0006:001'])
            self.assertEqual(names['forms']['0006:000'], '')
            self.assertEqual(names['categories']['0'], category)
            self.assertEqual(names['types']['9'], fire)
            self.assertFalse(any(key.startswith('names/') for key in self.report[lang]['missing']))
            self.assertEqual((len(names['types']), len(names['moves']), len(names['abilities'])), (18, 834, 230))
            self.assertNotIn('18', names['types'])
            self.assertNotIn('147', names['moves'])
            self.assertNotIn('76', names['abilities'])
            self.assertEqual(len(data['descriptions']['moves']), 494)
            self.assertEqual(set(data['move_description_variants']),
                             {'WAZAINFO_SYN_174_00', 'WAZAINFO_SYN_174_01'})
            self.assertEqual(len(names['forms']), 433)
            self.assertEqual(len(names['species']), 254)
            self.assertEqual(len(data['move_classes']), 12)

    def test_battle_stat_names_and_ui_labels(self):
        ids = ('kougeki', 'bougyo', 'tokukou', 'tokubou', 'subayasa', 'meichu', 'kaihi')
        for lang, values, ui_accuracy in [
                ('sch', ['攻击', '防御', '特攻', '特防', '速度', '命中率', '闪避率'], '命中'),
                ('tch', ['攻擊', '防禦', '特攻', '特防', '速度', '命中率', '閃避率'], '命中'),
                ('usa', ['Attack', 'Defense', 'Sp. Atk', 'Sp. Def', 'Speed', 'accuracy', 'evasiveness'], 'Accuracy'),
                ('jpn', ['攻撃', '防御', '特攻', '特防', '素早さ', '命中率', '回避率'], 'めいちゅう'),
                ('kor', ['공격', '방어', '특수공격', '특수방어', '스피드', '명중률', '회피율'], '명중'),
                ('fra', ['Attaque', 'Défense', 'Attaque Spéciale', 'Défense Spéciale', 'Vitesse',
                         'Précision', 'Esquive'], 'Précision'),
                ('deu', ['Angriff', 'Verteidigung', 'Spezial-Angriff', 'Spezial-Verteidigung', 'Initiative',
                         'Genauigkeit', 'Ausweichwert'], 'Genauigkeit'),
                ('ita', ['Attacco', 'Difesa', 'Attacco Speciale', 'Difesa Speciale', 'Velocità',
                         'precisione', 'elusione'], 'Precisione'),
                ('esp', ['Ataque', 'Defensa', 'Ataque Especial', 'Defensa Especial', 'Velocidad',
                         'Precisión', 'Evasión'], 'Precisión'),
                ('latam', ['Ataque', 'Defensa', 'Ataque Especial', 'Defensa Especial', 'Velocidad',
                           'Precisión', 'Evasión'], 'Precisión')]:
            with self.subTest(language=lang):
                data = self.data[lang]
                self.assertEqual(data['names']['stats'], dict(zip(ids, values)))
                self.assertEqual(self.report[lang]['counts']['names/stats'], 7)
                ui = {r['label_name']: r['original_text'] for r in data['ui_rows'] if r['dataset'] == 'btl_app'}
                self.assertEqual(ui['msg_ui_btl_meichu'], ui_accuracy)

    def test_battle_parameters(self):
        for lang, count in [('sch', 0), ('tch', 4), ('usa', 31), ('jpn', 8), ('kor', 18),
                            ('fra', 260), ('deu', 237), ('ita', 265), ('esp', 272), ('latam', 273)]:
            self.assertNotIn('legacy_name_differences', self.report[lang])
            self.assertEqual(len(self.report[lang]['parameter_differences']), count)
        key = 'btl_set/BTL_STRID_SET_ShireiTou'
        diff = self.report['usa']['parameter_differences'][key]
        self.assertEqual([x['Params'][0] for x in diff['localized']], [0, 1, 1])
        self.assertEqual([x['Params'][0] for x in diff['sch']], [0, 1])

    def test_spanish_regions_keep_their_own_names_and_parameters(self):
        for code, tag, move, slots in [('esp', 'es-ES', 'Danza Espada', [0, 1]),
                                       ('latam', 'es-419', 'Danza de Espadas', [1])]:
            with self.subTest(language=code):
                self.assertEqual(locales.LANGUAGES[code], tag)
                data = self.data[code]
                self.assertEqual(data['names']['moves']['14'], move)
                row = locales.index_rows(data['rows'], locales.BATTLE)['btl_set', 'BTL_STRID_SET_ChouhatuWarn']
                self.assertEqual([p['Params'][0] for p in locales.parameters(row)], slots)

    def test_move_announcements(self):
        expected = {
            'sch': ('{0}使出了\n{1}！', '对手的{0}使出了\n{1}！'),
            'tch': ('{0}使出了\n{1}！', '對手的{0}使出了\n{1}！'),
            'usa': ('{0} used {1}!', 'The opposing {0} used {1}!'),
            'jpn': ('{0}の\n{1}！', '相手の　{0}の\n{1}！'),
            'kor': ('{0}의\n{1}!', '상대 {0}의\n{1}!'),
            'fra': ('{0} utilise {1} !', '{0} ennemi utilise {1} !'),
            'deu': ('{0} setzt {1} ein!', '{0} (Gegner) setzt {1} ein!'),
            'ita': ('{0} usa {1}!', '{0} avversario usa {1}!'),
            'esp': ('¡{0} ha usado {1}!', '¡El {0} rival ha usado {1}!'),
            'latam': ('¡{0} usó {1}!', '¡El {0} rival usó {1}!'),
        }
        self.assertEqual(expected.keys(), self.data.keys())
        for lang, texts in expected.items():
            index = locales.index_rows(self.data[lang]['rows'], locales.BATTLE)
            for pos, side in enumerate(('M', 'E')):
                key = 'btl_attack_syn', f'ATKMSG_{side}_0001_syn'
                with self.subTest(lang=lang, label=key):
                    row = index[key]
                    self.assertEqual(row['original_text'], texts[pos])
                    self.assertEqual(row['index'], pos)
                    self.assertEqual(row['label_hash'], (1672273904, -790379240)[pos])
                    self.assertEqual(locales.parameters(row), [
                        {'TagGroupId': 1, 'TagId': 2, 'Params': [0, 205]},
                        {'TagGroupId': 1, 'TagId': 7, 'Params': [1, 205]},
                    ])

    def test_game_ui_by_dataset_and_label(self):
        for code, title, item in [
                ('sch', 'COMMAND', '{0}的\n{1}'), ('tch', 'COMMAND', '{0}使用了\n{1}！'),
                ('usa', 'MOVE TIME', '{0}’s\n{1}'), ('jpn', 'ＣＯＭＭＡＮＤ', '{0}の\n{1}'),
                ('kor', 'COMMAND', '{0}의\n{1}'), ('fra', 'ACTION', '{1}\n{0}'),
                ('deu', 'Eingabezeit', '{1}\nvon {0}'), ('ita', 'Tempo turno', '{0} usa\n{1}'),
                ('esp', 'Tiempo de turno:', '{1}\nde {0}'), ('latam', 'Tiempo de turno:', '{1}\nde {0}')]:
            rows = self.data[code]['ui_rows']
            index = locales.index_rows(rows, locales.UI)
            self.assertEqual(len(index), 381)
            self.assertEqual(index['btl_app', 'msg_ui_btl_command_00']['original_text'], title)
            self.assertEqual(index['btl_app', 'msg_ui_btl_item']['original_text'], item)
            self.assertEqual(len(locales.parameters(index['rank', 'rank_19'])), 2)
        changed = deepcopy(rows)
        changed[0]['label_hash'] += 1
        with self.assertRaisesRegex(ValueError, 'Label hash mismatch'):
            locales.compare_parameters(index, changed, locales.UI)

    def test_rejects_duplicate_missing_and_invalid_parameters(self):
        rows = self.data['usa']['rows']
        for invalid in (rows[:-1], rows[:-1] + rows[:1]):
            with self.assertRaises(ValueError):
                locales.index_rows(invalid, locales.BATTLE)
        row = deepcopy(rows[0])
        row['original_text'] = '{1} fainted!'
        with self.assertRaisesRegex(ValueError, 'Parameter mismatch'):
            locales.parameters(row)

    def test_entrance_title_labels_and_slots(self):
        for code, data in self.data.items():
            with self.subTest(language=code):
                rows = data['title_rows']
                index = locales.check_titles(rows)
                self.assertEqual(len(index), 112)
                self.assertIn(('another_name_syn', 'another_name_syn_00'), index)
                owner = index['another_name', 'msg_another_name_110']['original_text']
                self.assertEqual(owner.index('{0}') < owner.index('{1}'),
                                 code in {'deu', 'fra', 'ita', 'esp', 'latam'})
        for code, text in [('sch', '狂暴的{0}'), ('usa', '{0} the Rampaging')]:
            index = locales.check_titles(self.data[code]['title_rows'])
            self.assertEqual(index['another_name', 'msg_another_name_85']['original_text'], text)
        bad = deepcopy(rows)
        locales.parameters(bad[0])[0]['TagId'] = 0
        with self.assertRaisesRegex(ValueError, 'Invalid entrance title slots'):
            locales.check_titles(bad)
