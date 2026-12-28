"""Build the text package from the raw MessageStudio export, or verify them offline."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import catalog, derive
from scripts.catalog import load, require

DIRECTORY = ROOT / 'battle/locales'
LANGUAGES = {
    'sch': 'zh-Hans', 'tch': 'zh-Hant', 'usa': 'en-US', 'jpn': 'ja',
    'kor': 'ko', 'fra': 'fr', 'deu': 'de', 'ita': 'it', 'esp': 'es-ES', 'latam': 'es-419',
}
BATTLE = {'btl_set': 766, 'btl_std': 116, 'btl_attack_syn': 2}
TITLES = {'another_name': 111, 'another_name_syn': 1}
UI = {'btl_reception': 21, 'btl_preparation': 17, 'btl_pokeselect': 70, 'rank': 25,
      'btl_app': 70, 'btl_pokelist': 17, 'btl_result': 11, 'btl_condition': 6, 'btl_state_syn': 144}
# MessageStudio Name.Status slots use battle labels, including the full
# accuracy/evasiveness names. The btl_app menu labels remain in ui_rows.
STATS = {'kougeki': 'Atk', 'bougyo': 'Def', 'tokukou': 'SpA', 'tokubou': 'SpD',
         'subayasa': 'Spe', 'meichu': 'Acc', 'kaihi': 'Eva'}
ENTITIES = {
    'moves': ('move_id', 'wazaname', 'wazainfo_syn'),
    'abilities': ('ability_id', 'tokusei', 'tokuseiinfo_syn'),
    'held_items': ('item_id', 'itemname', 'iteminfo_syn'),
    'natures': ('nature_id', 'seikaku', None),
}
# Game 1.3.1 skips type 009.
TYPES = {str(i): i if i < 9 else i + 1 for i in range(18)}
CATEGORIES = {'0': 16, '1': 14, '2': 15}


def reference():
    dex = load('pokemon/dex.json')
    result = {
        'species': set(dex),
        'forms': {n + ':' + f for n, p in dex.items() for f in p['forms']},
        'stats': set(STATS),
        **{k: set(rows) for k, rows in load('battle/types.json').items()},
    }
    for group, (key, _, _) in ENTITIES.items():
        result[group] = {str(x[key]) for x in load(f'battle/{group}.json')}
    return result


def texts(data, key):
    rows = data[key]
    result = {r['LabelName']: r['OriginalText'] for r in rows}
    require(len(rows) == len(result), f'Duplicate label in {key}')
    return result


def convert(data, language, ref):
    mons = texts(data, 'monsname_syn')
    forms = texts(data, 'zkn_form_syn')
    types = texts(data, 'typename')
    categories = texts(data, 'narrowdown')
    stats = texts(data, 'btl_tag_status')
    require(set(stats) == {f'btl_tag_status_{tag}' for tag in STATS.values()},
            f'Unexpected battle stat labels: {language}')
    names = {
        'species': {n: mons[f'MONSNAME_{int(n):03}'] for n in sorted(ref['species'])},
        'forms': {k: forms[f'ZKN_FORM_{int(k[:4]):03}_{k[5:]}'] for k in sorted(ref['forms'])},
        'types': {k: types[f'TYPENAME_{i:03}'] for k, i in TYPES.items()},
        'categories': {k: categories[f'narrowdown_s_{i}'] for k, i in CATEGORIES.items()},
    }
    descriptions = {}
    for group, (_, name, info) in ENTITIES.items():
        for table, target in ((name, names), (info, descriptions)):
            if not table:
                continue
            by_id = {}
            for label, value in texts(data, table).items():
                if table == 'wazainfo_syn' and label.count('_') == 3:
                    continue
                prefix, suffix = label.rsplit('_', 1)
                key = str(int(suffix))
                require(prefix == table.upper() and key in ref[group] and key not in by_id, label)
                by_id[key] = value
            target[group] = by_id
    names['stats'] = {key: stats[f'btl_tag_status_{tag}'] for key, tag in STATS.items()}
    variants = {k: v for k, v in texts(data, 'wazainfo_syn').items() if k.count('_') == 3}
    classes = texts(data, 'wazaclassification')
    return dict(language=language, names=names, descriptions=descriptions,
                move_description_variants=variants, move_classes=classes,
                rows=export_rows(data, BATTLE), ui_rows=export_rows(data, UI),
                title_rows=export_rows(data, TITLES))


def export_rows(data, datasets):
    return [dict(dataset=key, index=r['Index'], label_name=r['LabelName'], label_hash=r['LabelHash'],
                 original_text=r['OriginalText'], text_infos=r['TextInfos'])
            for key in datasets for r in data[key]]


def parameters(row):
    tags = [i['TagInfo'] for i in row['text_infos'] if i['Type'] == 1]
    slots = [int(x) for x in re.findall(r'\{(\d+)\}', row['original_text'])]
    require(slots == [tag['Params'][0] for tag in tags], f"Parameter mismatch: {row['label_name']}")
    return tags


def index_rows(rows, datasets):
    index = {}
    for r in rows:
        key = r['dataset'], r['label_name']
        require(key not in index and r['original_text'], f'Duplicate or empty text: {key}')
        index[key] = r
    require(Counter(k[0] for k in index) == datasets, 'Unexpected text counts')
    return index


def compare_parameters(base, rows, datasets):
    actual = index_rows(rows, datasets)
    require(base.keys() == actual.keys(), f'Text labels differ: {base.keys() ^ actual.keys()}')
    changes = {}
    for key, old in base.items():
        new = actual[key]
        require(new['label_hash'] == old['label_hash'], f'Label hash mismatch: {key}')
        before, after = parameters(old), parameters(new)
        if before != after:
            changes['/'.join(key)] = {'sch': before, 'localized': after}
    return changes


def check_titles(rows):
    # The trainer slot can precede or follow the Pokémon slot.
    expected = {('another_name', f'msg_another_name_{i:02}') for i in range(111)}
    expected.add(('another_name_syn', 'another_name_syn_00'))
    index = index_rows(rows, TITLES)
    require(index.keys() == expected, 'Unexpected entrance title labels')
    for key, row in index.items():
        slots = [(tag['TagGroupId'], tag['TagId'], tag['Params'][0]) for tag in parameters(row)]
        wanted = [(1, 2, 0)]
        if key[1] == 'msg_another_name_110':
            wanted.append((1, 0, 1))
        require(sorted(slots) == sorted(wanted), f'Invalid entrance title slots: {key}')
    return index


def check_catalog(digest):
    lock = load('sources.lock.json')
    game = lock['game']
    expected = lock.get('text_catalog_sha256')
    if game == {'version': '1.3.1', 'build': 4119}:
        expected = '31184da39f663f6688545c983c24d99b3d378cd9a8e7d83d3e6bdcb901ff8309'
    require(expected and re.fullmatch('[0-9a-f]{64}', expected) and expected == digest,
            'Review game build, catalog SHA-256 and text mappings')
    return game


def coverage(locales, ref, source):
    original = derive.typed('text', catalog.table('sources/text.csv'))['rows']
    require(locales['sch']['rows'] == original, 'Simplified Chinese battle text changed')
    base = index_rows(original, BATTLE)
    ui = index_rows(locales['sch']['ui_rows'], UI)
    titles = check_titles(locales['sch']['title_rows'])
    game = check_catalog(source['catalog_sha256'])
    require(set(source['bundles_sha256']) == set(LANGUAGES) | {'monsname'}, 'Missing language bundle')
    reports = {}
    for lang, data in locales.items():
        require(data['language'] == lang, f'Wrong language: {lang}')
        require(data['names']['stats'].keys() == STATS.keys(), f'Incomplete battle stat names: {lang}')
        counts, missing = {}, {}
        for section in ('names', 'descriptions'):
            groups = ref.keys() if section == 'names' else {'moves', 'abilities', 'held_items'}
            require(data[section].keys() == groups, f'Unexpected groups: {lang}/{section}')
            for group, values in data[section].items():
                key = section + '/' + group
                expected = ref[group]
                require(values.keys() <= expected, f'Unknown ID: {lang}/{key}')
                require(all(isinstance(v, str) and (v or group == 'forms') for v in values.values()),
                        f'Empty text: {lang}/{key}')
                counts[key] = len(values)
                absent = expected - values.keys()
                require(section != 'names' or not absent, f'Missing {lang}/{key}: {sorted(absent)}')
                if absent:
                    missing[key] = sorted(absent)
                if lang != 'sch':
                    require(values.keys() == locales['sch'][section][group].keys(),
                            f'ID coverage differs: {lang}/{key}')
        for key in ('move_description_variants', 'move_classes'):
            counts[key] = len(data[key])
            require(data[key].keys() == locales['sch'][key].keys() and all(data[key].values()),
                    f'Invalid {lang}/{key}')
        check_titles(data['title_rows'])
        reports[lang] = dict(counts=counts, missing=missing,
                             parameter_differences=compare_parameters(base, data['rows'], BATTLE),
                             ui_parameter_differences=compare_parameters(ui, data['ui_rows'], UI),
                             title_parameter_differences=compare_parameters(titles, data['title_rows'], TITLES))
    return dict(game=game, source=source, languages=LANGUAGES, battle=BATTLE, ui=UI, titles=TITLES, reports=reports)


def verify():
    expected = {f'{k}.json' for k in (*LANGUAGES, 'coverage')}
    actual = {p.name for p in DIRECTORY.iterdir() if p.suffix != '.md'}
    require(actual == expected and not (DIRECTORY.parent / 'text.json').exists(), 'Unexpected text files')
    locales = {k: load(DIRECTORY / f'{k}.json') for k in LANGUAGES}
    report = load(DIRECTORY / 'coverage.json')
    require(coverage(locales, reference(), report['source']) == report, 'Stale locale report')


def generate(folder, write):
    ref = reference()
    files = {k: convert(load(folder / f'{k}.json'), k, ref) for k in LANGUAGES}
    files['coverage'] = coverage(files, ref, load(folder / 'source.json'))
    if write:
        DIRECTORY.mkdir(exist_ok=True)
    for key, value in files.items():
        path = DIRECTORY / f'{key}.json'
        raw = (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
        if write:
            path.write_bytes(raw)
        else:
            require(path.read_bytes() == raw, f'Export differs: {path}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Directory produced by export_game_text.py')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    if args.source:
        generate(args.source.resolve(), args.write)
    elif args.write:
        parser.error('--write needs --source')
    verify()
    print('Verified', len(LANGUAGES), 'languages,', sum(BATTLE.values()), 'battle and', sum(UI.values()), 'UI and', sum(TITLES.values()), 'entrance title labels each')
