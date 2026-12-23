"""Convert external catalogs to DB inputs without inferring battle identities."""
import csv
from pathlib import Path
import shutil

from scripts import catalog, derive, locales
from scripts.catalog import load, require, table
from . import check_game_text, export_game_text, game_icons, game_package, update_champions_icons as sprites
from . import update_champions_tables as wiki, update_pokemon_names as names


def write_rows(path, rows):
    fields = list(table(path)[0])
    require(rows and all(r.keys() == set(fields) for r in rows), f'Check fields: {path}')
    with Path(path).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fields, delimiter=',' if path.endswith('.csv') else '\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def export(game, folder, output):
    if game:
        export_game_text.extract(Path(game), output)
    else:
        output.mkdir()
        for lang in (*export_game_text.LANGUAGES, 'source'):
            shutil.copyfile(Path(folder) / f'{lang}.json', output / f'{lang}.json')
    check_game_text.check_labels(load(output / 'sch.json'))
    export_game_text.export_csv(output)
    return output


def text_source(folder):
    write_rows('sources/text.csv', [r for r in table(folder / 'text_templates.csv') if r['language'] == 'sch'])


def ability_rows(rows):
    result = []
    for row in rows:
        key = row.pop('id')
        # The wiki lists an unused prototype alongside the official Air Lock.
        if key == '076*' and row['name_en'] == 'Cacophony' and row['in_text_export'] == '✘':
            continue
        if key == '076*' and row['name_en'] == 'Air Lock':
            key = '076'
        require(key.isdigit(), f'Review ability ID: {key}')
        result.append(dict(ability_id=key, **row))
    catalog.unique((int(r['ability_id']), r) for r in result)
    return sorted(result, key=lambda row: int(row['ability_id']))


def move_rows(rows):
    types = load('battle/types.json')
    lookup = {group: {r['zh']: k for k, r in values.items()} for group, values in types.items()}
    result = []
    for row in rows:
        key = row.pop('id')
        for field, group in [('type', 'types'), ('category', 'categories')]:
            value = row.pop(field)
            require(value in lookup[group], f'Review move {key} {field}: {value}')
            row[field + '_id'] = lookup[group][value]
        for field in ('power', 'accuracy'):
            row[field] = '' if row[field] == '—' else row[field].removesuffix('%')
        result.append(dict(move_id=key, max_pp=row.pop('pp'), **row))
    return result


def collect_tables(cache, cached, folder, tmp):
    pages = {key: wiki.load_page(key, cache, cached, 30, 3) for key in wiki.PAGES} if cache else {}
    moves = wiki.apply_move_description_variants(table(folder / 'moves.csv'),
                                                table(folder / 'move_description_variants.csv'))
    types = load('battle/types.json')
    previous = []
    for row in table('sources/moves.tsv'):
        previous.append(wiki.MoveRow(id=row.pop('move_id'), pp=row.pop('max_pp'),
                                     type=types['types'][row.pop('type_id')]['zh'],
                                     category=types['categories'][row.pop('category_id')]['zh'],
                                     **row))
    if pages:
        raw_moves = wiki.parse_moves(pages['moves'])
        raw_items = wiki.parse_items(pages['items'])
        raw_abilities = wiki.parse_abilities(pages['abilities'])
        require(raw_moves and raw_items and raw_abilities, 'Empty Wiki table')
    else:
        raw_moves = previous
        raw_items = [wiki.ItemRow(id=r.pop('item_id'), **r) for r in load('sources/held_items.json')]
        raw_abilities = [wiki.AbilityRow(id=r.pop('ability_id'), **r) for r in table('sources/abilities.tsv')]
    wiki.write_tsv(tmp / 'previous.tsv', previous)
    moves = wiki.retain_move_metadata(wiki.merge_move_text(raw_moves, moves), tmp / 'previous.tsv')
    abilities = wiki.merge_ability_text(raw_abilities, table(folder / 'abilities.csv'))
    items = table(folder / 'items.csv') + [dict(r, section='票券') for r in table(folder / 'tickets.csv')]
    items = wiki.merge_item_text(raw_items, items)
    for name, rows in [('champions_moves', moves), ('abilities', abilities), ('champions_items', items)]:
        wiki.write_tsv(tmp / (name + '.tsv'), rows)


def import_tables(path, folder):
    moves = move_rows(table(path / 'champions_moves.tsv'))
    abilities = ability_rows(table(path / 'abilities.tsv'))
    items = [dict(item_id=row.pop('id'), **row) for row in table(path / 'champions_items.tsv')
             if row['section'] != '票券']
    for rows, key in [(items, 'item_id'), (moves, 'move_id')]:
        catalog.unique((int(r[key]), r) for r in rows)
    if folder:
        check_game_text.check_tables(folder, items)
    print(f'Tables: {len(moves)} moves, {len(abilities)} abilities, {len(items)} held items')
    write_rows('sources/moves.tsv', moves)
    write_rows('sources/abilities.tsv', abilities)
    derive.save(Path('sources/held_items.json'), items)


def game_labels(folder, groups):
    if not {'pokemon', 'tables'}.intersection(groups):
        return
    dex = load('pokemon/dex.json')
    natures = load('battle/natures.json')
    for lang, key in [('zh', 'sch'), ('en', 'usa'), ('ja', 'jpn')]:
        data = load(folder / (key + '.json'))
        if 'tables' in groups:
            labels = export_game_text.texts(data['seikaku'])
            for nature in natures:
                nature['names'][lang] = labels.pop(f"SEIKAKU_{nature['nature_id']:03}")
            require(not labels, f'Review new natures: {labels.keys()}')
        if 'pokemon' not in groups:
            continue
        labels = export_game_text.texts(data['zkn_form_syn'])
        for number, mon in dex.items():
            for fid, form in mon['forms'].items():
                form['labels'][lang] = labels.pop(f'ZKN_FORM_{int(number):03}_{fid}')
        # These four Flabébé labels are present in the catalog without a DB form.
        unknown = labels.keys() - {f'ZKN_FORM_669_{i:03}' for i in range(1, 5)}
        require(not unknown, f'Review new form IDs: {sorted(unknown)}')
        if key == 'sch':
            weights = export_game_text.texts(data['zkn_weight'])
            expected = {f"ZKN_WEIGHT_{int(r['weight_index']):03}_{r['form_id']}": r['weight_sch']
                        for r in table('tests/reference/weights.tsv') if r['weight_index'] != '-'}
            delta = [k for k in weights.keys() | expected.keys() if weights.get(k) != expected.get(k)]
            require(not delta, f'Review weight indices and values: {sorted(delta)}')
    for path, rows in [('battle/natures.json', natures), ('pokemon/dex.json', dex)]:
        if rows != load(path):
            derive.save(Path(path), rows)


def pokemon(folder, champions=None, national=None):
    dex = load('pokemon/dex.json')
    game = names.load_export_names(folder) if folder else {}
    lookup = names.build_national_lookup(names.parse_national_names(national)) if national else {}
    if champions is not None:
        entries = names.enrich_entries(names.parse_champions_rows(champions), lookup, game)
        known = {(n, a['normal_icon'], a['shiny_icon']) for n, mon in dex.items()
                 for form in mon['forms'].values() for a in form['appearances'].values()}
        actual = {(r.number, r.normal_icon, r.shiny_icon) for r in entries}
        require(actual == known, f'Review dex appearances and mappings: {sorted(actual ^ known)}')
    for number, mon in dex.items():
        source = game.get(number) or lookup.get(number)
        require(source, f'Missing species name: {number}')
        for lang, old in mon['names'].items():
            value = getattr(source, lang).replace("’", "'")
            require(value, f'Empty name: {number}/{lang}')
            for form in mon['forms'].values():
                for appearance in form['appearances'].values():
                    if appearance['names'][lang] == old:
                        appearance['names'][lang] = value
            mon['names'][lang] = value
    if dex != load('pokemon/dex.json'):
        derive.save(Path('pokemon/dex.json'), dex)


def collect(args, tmp):
    groups = args['groups']
    folder = None
    source = args['game_package'] or args['game_dir']
    game = game_package.prepare(Path(source), tmp, groups) if source else None
    if game:
        try:
            import UnityPy
        except ImportError as exc:
            raise ValueError('Game extraction requires UnityPy. See UPDATING.md') from exc
    if args['text_export']:
        locales.check_catalog(load(Path(args['text_export']) / 'source.json')['catalog_sha256'])
    if game and 'icons' in groups:
        game_icons.collect(game)
    if (game or args['text_export']) and {'tables', 'text', 'pokemon'}.intersection(groups):
        folder = export(game, args['text_export'], tmp / 'export')
        game_labels(folder, groups)
        if 'text' in groups:
            text_source(folder)
    cached = bool(args['wiki_cache'])
    cache = Path(args['wiki_cache']) if cached else tmp
    wiki_enabled = args['wiki'] or cached
    if 'tables' in groups:
        if args['tables_dir']:
            import_tables(Path(args['tables_dir']), folder)
        elif wiki_enabled or folder:
            require(folder, 'Wiki tables need --game-package, --game-dir or --text-export to preserve game IDs')
            collect_tables(cache if wiki_enabled else None, cached, folder, tmp)
            import_tables(tmp, folder)

    def page(name, url):
        return (cache / name).read_text('utf-8') if cached else wiki.fetch_text(url, 30, 3)

    champions = None
    if not game and wiki_enabled and {'pokemon', 'icons'}.intersection(groups):
        champions = page('champions_page.html', names.CHAMPIONS_PAGE_URL)
    if 'pokemon' in groups and (folder or wiki_enabled):
        national = page('national_dex_page.html', names.NATIONAL_PAGE_URL) if champions is not None else None
        pokemon(folder, champions, national)
    if 'icons' in groups and champions is not None:
        dest = Path('icons/pokemon')
        manifest = dest / 'manifest.tsv'
        entries = sprites.apply_icon_mirrors(sprites.parse_entries(champions, sprites.PAGE_URL), manifest)
        sprites.update_icons(entries, dest, 30, 3, offline=args['offline'])
        if not args['offline']:
            image = sprites.fetch_bytes('https://s1.52poke.com/wiki/8/87/MST_SV.webp', 30, 3)
            Path('icons/types/MST_SV.webp').write_bytes(image)
        sprites.write_manifest(manifest, entries)
    return folder
