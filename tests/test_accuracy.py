"""Compare package data with reviewed inputs independent of the release manifest."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / 'tests/reference'
sys.path.insert(0, str(ROOT))
from scripts import catalog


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
        dex = load('pokemon/dex.json')
        mapping = load('pokemon/game_to_battle.json')
        profiles = load('battle/forms.json')
        actual = {(k, f): profiles.get(mapping[k + ':' + f])
                  for k, species in dex.items() for f in species['forms']}
        reference = indexed(rows(REF / 'weights.tsv'), 'dex_id', 'form_id')
        self.assertEqual(actual.keys(), reference.keys())
        self.assertEqual(len(actual), len(mapping))
        missing = set()
        for key, expected in reference.items():
            raw = expected['weight_sch']
            weight = None if raw == '-' else int(raw.removesuffix('kg').replace('.', ''))
            if weight is None:
                missing.add(key)
            self.assertEqual(actual[key].get('weight_hg') if actual[key] else None, weight,
                             f"{key}, game weight index {expected['weight_index']}")
        self.assertEqual(missing, {('0670', f'{n:03}') for n in range(1, 5)} |
                         {('0778', '002'), ('0778', '003')})
        self.assertEqual(load('battle/locales/sch.json')['names']['forms']['0479:003'], '结冰洛托姆')

    def test_ability_ids_and_references(self):
        abilities = indexed(load('battle/abilities.json'), 'ability_id')
        self.assertNotIn((76,), abilities)
        zh = load('battle/locales/sch.json')['names']['abilities']
        for (key,) in abilities:
            self.assertIs(type(key), int)
        actual = {k: zh[str(k[0])] for k in abilities}
        reference = indexed([dict(r, id=int(r['id'])) for r in rows(REF / 'abilities.tsv')], 'id')
        self.assertEqual(actual, {k: r['name_zh'] for k, r in reference.items()})
        for form in load('battle/forms.json').values():
            if form['status'] == 'unavailable':
                self.assertEqual(set(form), {'status'})
                continue
            for ability in form['ability_ids'].values():
                self.assertIn((ability,), actual)

    def test_species_and_form_profiles(self):
        dex = load('pokemon/dex.json')
        names = indexed(rows(REF / 'names.tsv'), 'dex_id')
        labels = indexed(rows(REF / 'form_labels.tsv'), 'dex_id', 'form_id')
        self.assertEqual(set(dex), {k for k, in names})
        expected = indexed(rows(REF / 'profiles.tsv'), 'dex_id', 'form_id')
        mapping = load('pokemon/game_to_battle.json')
        profiles = load('battle/forms.json')
        found = set()
        texts = {lang: load(f'battle/locales/{code}.json')['names']
                 for lang, code in [('zh', 'sch'), ('en', 'usa'), ('ja', 'jpn')]}
        for number, species in dex.items():
            self.assertEqual(species.keys(), {'forms'})
            for lang in ('zh', 'ja', 'en'):
                self.assertEqual(name(texts[lang]['species'][number]), name(names[number,][lang]), number)
            for fid, form in species['forms'].items():
                key = (number, fid)
                self.assertNotIn('form_id', form)
                label = labels.pop(key)
                self.assertEqual({k: t['forms'][number + ':' + fid] for k, t in texts.items()}, {lang: label[lang] for lang in ('zh', 'en', 'ja')})
                battle = mapping[number + ':' + fid]
                if battle is None:
                    self.assertEqual(form['status'], 'unconfirmed')
                    continue
                if profiles[battle]['status'] == 'unavailable':
                    self.assertNotIn(key, expected)
                    continue
                found.add(key)
                for field in ('type_ids', 'stats'):
                    self.assertEqual(profiles[battle][field], list(map(int, expected[key][field].split(','))), key)
        self.assertFalse(labels)
        self.assertEqual(found, expected.keys())

    def test_move_parameters(self):
        moves = indexed(load('battle/moves.json'), 'move_id')
        reference = indexed([dict(r, id=int(r['id'])) for r in rows(REF / 'moves.tsv')], 'id')
        self.assertEqual(reference.keys() - moves.keys(), {(147,)})
        self.assertEqual(moves.keys(), reference.keys() - {(147,)})
        lookup = load('battle/locales/sch.json')['names']
        english = load('battle/locales/usa.json')['names']['moves']
        for key, move in moves.items():
            fields = reference[key]
            self.assertEqual(name(english[str(key[0])]), fields['name_en'])
            self.assertEqual(lookup['types'][str(move['type_id'])], fields['type'])
            self.assertEqual(lookup['categories'][str(move['category_id'])], fields['category'])
            self.assertEqual(move['max_pp'], int(fields['pp']))
            self.assertEqual(move['power'], None if fields['power'] == '—' else int(fields['power']))
            self.assertEqual(move['accuracy'], None if fields['accuracy'] == '—' else int(fields['accuracy'].rstrip('%')))

    def test_item_icon_mapping(self):
        item_names = load('battle/locales/sch.json')['names']['held_items']
        items = indexed(load('battle/held_items.json'), 'item_id')
        reference = indexed([dict(r, id=int(r['id'])) for r in rows(REF / 'items.tsv')], 'id')
        self.assertEqual(items.keys(), reference.keys())
        icons = ROOT / 'icons/items'
        self.assertEqual({p.stem for p in icons.glob('*.png')}, {str(k) for k, in items})
        for (key,), row in reference.items():
            self.assertEqual(item_names[str(key)], row['name_zh'], key)
            self.assertRegex(row['source'], r'^Champions-[0-9]+\.[0-9]+\.[0-9]+$', key)
            data = (icons / f'{key}.png').read_bytes()
            self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'), key)
            self.assertEqual(sha256(data).hexdigest(), row['sha256'], f"Wrong sprite for {row['name_zh']}")

    def test_pokemon_icon_mapping(self):
        icon_dir = ROOT / 'icons/pokemon'
        index = indexed(rows(icon_dir / 'manifest.tsv'), 'kind', 'filename')
        referenced = set()
        labels = indexed(rows(REF / 'form_labels.tsv'), 'dex_id', 'form_id')
        for number, species in load('pokemon/dex.json').items():
            for fid, form in species['forms'].items():
                icons = labels[number, fid]['normal_icons']
                expected = dict(v.split(':', 1) for v in icons.split(',') if v != '-')
                self.assertEqual(expected.keys(), form['appearances'].keys())
                for variant, appearance in form['appearances'].items():
                    normal = appearance['normal_icon']
                    self.assertEqual(normal, expected[variant])
                    self.assertTrue(normal.startswith(f'Champions_{number}'), normal)
                    self.assertEqual(appearance['shiny_icon'], normal.replace('_Sprite', '_s_Sprite'))
                    for kind in ('normal', 'shiny'):
                        referenced.add((kind, appearance[kind + '_icon']))
        self.assertEqual(referenced, index.keys())
        self.assertEqual(referenced, {(p.parent.name, p.name) for p in icon_dir.glob('*/*.png')})

    def test_type_matchups(self):
        types = load('battle/types.json')['types']
        chart = {types[a]: {types[b]: v for b, v in row.items()}
                 for a, row in load('battle/typechart.json').items()}
        expected = rows(REF / 'typechart.tsv')
        self.assertEqual(len(expected), 18)
        self.assertEqual(set(chart), {r['attack'] for r in expected})
        self.assertNotIn('stellar', chart)
        for row in expected:
            attack = row.pop('attack')
            actual = chart[attack]
            self.assertFalse(set(actual) - row.keys())
            for defense, value in row.items():
                self.assertEqual(actual.get(defense, 1), float(value), f'{attack} -> {defense}')

    def test_battle_text_export(self):
        path = ROOT / 'sources/text.csv'
        export = load('battle/locales/sch.json')
        self.assertEqual(export['language'], 'sch')
        text = export['rows']
        self.assertEqual(len(text), len(rows(path)))
        for original, value in zip(rows(path), text):
            self.assertEqual(value['original_text'], original['original_text'])
            self.assertEqual(value['text_infos'], json.loads(original['text_infos_json']))
        for column in ('index', 'label_name', 'label_hash'):
            indexed(text, 'dataset', column)
        # Raw Android export, independent of the package file manifest.
        self.assertEqual(sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
                         load('sources.lock.json')['files']['sources/text.csv'])

    def test_manifest_counts(self):
        self.assertEqual(catalog.counts(), load('manifest.json')['counts'])


if __name__ == '__main__':
    unittest.main()
