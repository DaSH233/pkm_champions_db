"""Compare package data with reviewed inputs independent of the release manifest."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / 'tests/reference'


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter='\t' if path.suffix == '.tsv' else ','))


def load(name):
    return json.loads((ROOT / name).read_bytes())


def indexed(records, *fields):
    result = {}
    for row in records:
        key = tuple(row[field] for field in fields)
        if key in result:
            raise ValueError(f'Duplicate {fields}: {key}')
        result[key] = row
    return result


def name(text):
    return text.replace('’', "'")


class Accuracy(unittest.TestCase):
    def test_form_keys_and_weights(self):
        actual = indexed(rows(ROOT / 'pokemon/forms.csv'), 'id', 'form_id')
        reference = indexed(rows(REF / 'weights.tsv'), 'dex_id', 'form_id')
        self.assertEqual(actual.keys(), reference.keys())
        self.assertEqual(len(actual), 433)
        missing = set()
        for key, expected in reference.items():
            weight = expected['weight_sch']
            if weight == '-':
                weight = ''
                missing.add(key)
            self.assertEqual(actual[key]['weight_sch'], weight,
                             f"{key}, game weight index {expected['weight_index']}")
        self.assertEqual(missing, {('670', f'{n:03}') for n in range(1, 5)} |
                         {('778', '002'), ('778', '003')})
        self.assertEqual(actual['479', '003']['form_sch'], '结冰洛托姆')

    def test_ability_ids_and_references(self):
        abilities = indexed(rows(ROOT / 'battle/abilities.tsv'), 'id')
        self.assertEqual(abilities['076',]['name_en'], 'Air Lock')
        self.assertEqual(abilities['076',]['name_zh'], '气闸')
        self.assertEqual(abilities['gen3-076',]['name_en'], 'Cacophony')
        self.assertEqual(abilities['gen3-076',]['name_zh'], '杂音')
        self.assertEqual(abilities['gen3-076',]['in_text_export'], '✘')
        for (key,) in abilities:
            if key != 'gen3-076':
                self.assertRegex(key, r'^[0-9]{3}$')
        actual = {k: r['name_zh'] for k, r in abilities.items() if r['in_text_export'] == '✔'}
        reference = indexed(rows(REF / 'abilities.tsv'), 'id')
        self.assertEqual(actual, {k: r['name_zh'] for k, r in reference.items()})
        for species in load('pokemon/dex.json').values():
            for profile in [species['base_profile']] + [f['profile'] for f in species['forms'] if 'profile' in f]:
                self.assertTrue(profile['abilities'])
                self.assertFalse(set(profile['abilities']) - set(actual.values()), species['en'])

    def test_species_and_form_profiles(self):
        dex = load('pokemon/dex.json')
        names = indexed(rows(ROOT / 'pokemon/names.csv'), 'id')
        self.assertEqual(set(dex), {k.zfill(4) for k, in names})
        expected = indexed(rows(REF / 'profiles.tsv'), 'number', 'form')
        found = set()
        for number, species in dex.items():
            self.assertEqual(number, species['number'])
            base = names[f'{int(number):03}',]
            for code, col in [('zh', 'name_sch'), ('ja', 'name_jpn'), ('en', 'name_usa')]:
                self.assertEqual(name(species[code]), name(base[col]), number)
            for form in species['forms']:
                key = (number, form['form'])
                self.assertNotIn(key, found)
                found.add(key)
                profile = form.get('profile', species['base_profile'])
                for field in ('types', 'stats'):
                    self.assertEqual(profile[field], list(map(int, expected[key][field].split(','))), key)
                if form['normal_icon'] == 'Champions_0479F_Sprite.png':
                    self.assertEqual(key, ('0479', '结冰洛托姆'))
        self.assertEqual(found, expected.keys())

    def test_move_parameters(self):
        moves = indexed(rows(ROOT / 'battle/moves.tsv'), 'id')
        reference = indexed(rows(REF / 'moves.tsv'), 'id')
        self.assertEqual(moves.keys(), reference.keys())
        for key, fields in reference.items():
            for field, value in fields.items():
                self.assertEqual(name(moves[key][field]), value, f'{key}: {field}')

    def test_item_icon_mapping(self):
        items = indexed(load('battle/held_items.json'), 'id')
        reference = indexed(rows(REF / 'items.tsv'), 'id')
        self.assertEqual(items.keys(), reference.keys())
        icons = ROOT / 'icons/items'
        self.assertEqual({p.stem for p in icons.glob('*.png')}, {k for k, in items})
        for (key,), row in reference.items():
            self.assertEqual(items[key,]['name_zh'], row['name_zh'], key)
            data = (icons / f'{key}.png').read_bytes()
            self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'), key)
            self.assertEqual(sha256(data).hexdigest(), row['sha256'], f"Wrong sprite for {row['name_zh']}")

    def test_pokemon_icon_mapping(self):
        icon_dir = ROOT / 'icons/pokemon'
        index = indexed(rows(icon_dir / 'manifest.tsv'), 'kind', 'filename')
        referenced = set()
        for number, species in load('pokemon/dex.json').items():
            for form in species['forms']:
                for kind in ('normal', 'shiny'):
                    filename = form[kind + '_icon']
                    self.assertTrue(filename.startswith(f'Champions_{number}'), filename)
                    referenced.add((kind, filename))
        self.assertEqual(referenced, index.keys())
        self.assertEqual(referenced, {(p.parent.name, p.name) for p in icon_dir.glob('*/*.png')})

    def test_type_matchups(self):
        chart = load('battle/typechart.json')
        expected = rows(REF / 'typechart.tsv')
        self.assertEqual(len(expected), 18)
        self.assertEqual(set(chart), {r['attack'] for r in expected} | {'stellar'})
        self.assertEqual(chart['stellar'], {})
        for row in expected:
            attack = row.pop('attack')
            actual = chart[attack]
            self.assertFalse(set(actual) - row.keys())
            for defense, value in row.items():
                self.assertEqual(actual.get(defense, 1), float(value), f'{attack} -> {defense}')

    def test_battle_text_export(self):
        path = ROOT / 'battle/text.csv'
        text = rows(path)
        for column in ('index', 'label_name', 'label_hash'):
            indexed(text, 'dataset', column)
        # Raw Android export, independent of the package file manifest.
        self.assertEqual(sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
                         'c9d897f55885a94e46a5e10253d489dc7921819dbe44e45636f69b37b31e44d6')

    def test_manifest_counts(self):
        dex = load('pokemon/dex.json')
        counts = dict(species=len(dex), forms=sum(len(row['forms']) for row in dex.values()),
                      names=len(rows(ROOT / 'pokemon/names.csv')),
                      form_labels_and_weights=len(rows(ROOT / 'pokemon/forms.csv')),
                      moves=len(rows(ROOT / 'battle/moves.tsv')),
                      abilities=len(rows(ROOT / 'battle/abilities.tsv')),
                      held_items=len(load('battle/held_items.json')),
                      battle_text=len(rows(ROOT / 'battle/text.csv')),
                      pokemon_icons=len(list((ROOT / 'icons/pokemon').glob('*/*.png'))),
                      item_icons=len(list((ROOT / 'icons/items').glob('*.png'))))
        self.assertEqual(counts, load('manifest.json')['counts'])


if __name__ == '__main__':
    unittest.main()
