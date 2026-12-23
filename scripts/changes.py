"""Compare DB bundles by stable keys or audit a new per-game-form Showdown export."""
import argparse
import csv
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import catalog, derive, verify_showdown


def index_table(rows, field):
    if field is None and isinstance(rows, dict):
        rows = [dict(row, language=rows['language']) for row in rows['rows']]
    if field == 'ability_id':
        return catalog.unique((f'{int(row[field]):03}', row) for row in rows)
    if field is None:
        return catalog.unique((f"{r['language']}:{r['dataset']}:{r['label_name']}", r) for r in rows)
    return catalog.unique((str(row[field]), row) for row in rows)


def tables(files):
    def read(path):
        return json.loads(files[path], object_pairs_hook=catalog.unique)
    schema = read('manifest.json')['schema']
    catalog.require(schema in (6, 7, 8), 'Expected a supported complete bundle')
    data = {'mapping': read('pokemon/game_to_battle.json'), 'species': {}, 'appearances': {},
            'forms': read('battle/forms.json'), 'learnsets': read('battle/learnsets.json'),
            'types': read('battle/types.json'), 'typechart': read('battle/typechart.json'),
            'rules': {}, 'scripts': {}}
    data['natures'] = index_table(read('battle/natures.json'), 'nature_id') if schema >= 8 else {}
    for number, row in read('pokemon/dex.json').items():
        data['species'][number] = row['names']
        for fid, value in row['forms'].items():
            data['appearances'][number + ':' + fid] = value
    for key, stem, field in [('moves', 'moves', 'move_id'), ('abilities', 'abilities', 'ability_id'),
                             ('items', 'held_items', 'item_id'), ('text', 'text', None)]:
        if schema == 6:
            if key == 'items':
                rows = read('battle/held_items.json')
            else:
                suffix = '.csv' if key == 'text' else '.tsv'
                stream = io.StringIO(files['battle/' + stem + suffix].decode('utf-8-sig'), newline='')
                rows = csv.DictReader(stream, delimiter=',' if key == 'text' else '\t')
            rows = derive.typed(key, rows)
        else:
            rows = read('battle/' + stem + '.json')
        data[key] = index_table(rows, field)
    data['changes'] = edges(read('pokemon/form_changes.json'))
    for key, path in [('interactions','battle/interactions.json'), ('parameter_protocol','battle/parameter_protocol.json'),
                      ('mechanics','battle/mechanics.json'), ('move_effects','battle/effects/moves.json'),
                      ('ability_effects','battle/effects/abilities.json'), ('item_effects','battle/effects/items.json'),
                      ('move_parameters','battle/effects/move_parameters.json'), ('teams','teams/templates.json')]:
        value = read(path) if path in files else {}
        data[key] = index_table(value, 'move_id') if key == 'move_effects' else value
    for path, raw in files.items():
        if path.startswith('teams/') and path.endswith('.json') and path != 'teams/templates.json':
            season = Path(path).relative_to('teams').with_suffix('').as_posix()
            if season == 'manifest':
                data['teams']['manifest'] = read(path)
            else:
                # Schema 2 stored only VGCPastes doubles at teams/<reg>.json.
                if '/' not in season:
                    season = 'doubles/' + season
                data['teams'].update({f'{season}/{tid}': team for tid, team in read(path).items()})
        if path.startswith('battle/rules/'):
            if path.endswith('.lua'):
                data['scripts'][path] = raw.decode()
            elif path.endswith('.json') and path != 'battle/rules/manifest.json':
                data['rules'][Path(path).stem] = read(path)
    digests = read('manifest.json')['files']
    for key, prefix in [('icons', 'icons/'), ('locales', 'battle/locales/')]:
        data[key] = {k: v for k, v in digests.items() if k.startswith(prefix)}
    return data


def edges(rows):
    return catalog.unique((r['from'] + ' -> ' + r['to'], r) for r in rows)


def compare(old, new):
    changes = []

    def walk(path, a, b):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(a.keys() | b.keys()):
                if k not in a:
                    changes.append(dict(change='ADD', path=path+[k], after=b[k]))
                elif k not in b:
                    changes.append(dict(change='REMOVE', path=path+[k], before=a[k]))
                else:
                    walk(path+[k], a[k], b[k])
        elif a != b or type(a) != type(b):
            if path[0] == 'learnsets' and isinstance(a, list) and isinstance(b, list):
                changes.append(dict(change='REVIEW', path=path, added=sorted(set(b)-set(a)),
                                    removed=sorted(set(a)-set(b))))
            else:
                changes.append(dict(change='REVIEW', path=path, before=a, after=b))
    walk([], old, new)
    return changes


def upstream(source, core, packs):
    before = verify_showdown.snapshot(core, packs)
    after = {k: source[k] for k in before}
    for data in (before, after):
        data['changes'] = edges(data['changes'])
    rows = compare(before, after)
    groups = {}
    for raw, key in core['game_to_battle'].items():
        if key is not None:
            groups.setdefault(key, []).append(raw)
    endpoints = {row[k] for row in source['changes'] for k in ('from', 'to')}
    for key, ids in sorted(groups.items()):
        if len(ids) < 2:
            continue
        if endpoints.intersection(ids):
            rows.append(dict(change='SPLIT_REVIEW', path=['changes', key], members=sorted(ids)))
        for field in ('profiles', 'learnsets'):
            if any(source[field].get(raw) != source[field].get(ids[0]) for raw in ids[1:]):
                rows.append(dict(change='SPLIT_REVIEW', path=[field, key], members=sorted(ids)))
        for season, bans in source['bans'].items():
            if 0 < len(set(ids).intersection(bans['forms'])) < len(ids):
                rows.append(dict(change='SPLIT_REVIEW', path=['bans', season, key], members=sorted(ids)))
    return rows


def candidate_directory(directory):
    """Compare any supplied raw tables without installing or locking them."""
    before, after, rows = {}, {}, []
    paths = {'moves.tsv': ('moves', 'move_id'), 'abilities.tsv': ('abilities', 'ability_id'),
             'held_items.json': ('items', 'item_id'), 'text.csv': ('text', None)}
    for filename, (group, field) in paths.items():
        path = directory / filename
        if not path.is_file():
            continue
        raw = catalog.table(path) if path.suffix != '.json' else catalog.load(path)
        for data, records in [(before, catalog.load(catalog.OUTPUTS[group])), (after, derive.typed(group, raw))]:
            data[group] = index_table(records, field)
    for path in [*directory.glob('battle/rules/*'), *directory.glob('battle/effects/*'),
                 *directory.glob('battle/mechanics.json'), *directory.glob('battle/interactions.json'),
                 *directory.glob('battle/parameter_protocol.json'), *directory.glob('teams/**/*.json')]:
        if path.suffix == '.json' and path.name != 'manifest.json':
            key = path.relative_to(directory).as_posix()
            if (catalog.ROOT / key).exists():
                before[key] = catalog.load(key)
            after[key] = catalog.load(path)
    export = directory / 'showdown.json'
    if export.is_file():
        rows.extend(upstream(catalog.load(export), catalog.read_core(), catalog.packs()))
    catalog.require(after or export.is_file(), 'No recognized input tables')
    return rows + compare(before, after)


def read_zip(path):
    with ZipFile(path) as z:
        catalog.require(sum(info.file_size for info in z.infolist()) <= 128 * 1024 * 1024, 'Bundle too large')
        return catalog.unique((name, z.read(name)) for name in z.namelist() if not name.startswith('icons/'))


def report(dest, current, version, previous=None, *, initial=False):
    reports = dest / 'reports'
    reports.mkdir(exist_ok=True)
    prior = reports / 'previous.zip'
    last = dest / 'full/full.zip'
    if initial:
        data = None
    elif previous:
        data = Path(previous).read_bytes()
    elif last.exists() and (not (reports / 'changes.json').exists()
                            or json.loads((reports / 'changes.json').read_bytes())['bundle'] != version):
        data = last.read_bytes()
    elif prior.exists():
        data = prior.read_bytes()
    else:
        data = None
    new = tables(current)
    old = read_zip(io.BytesIO(data)) if data else None
    prev = json.loads(old['manifest.json']) if old else {}
    meta = json.loads(current['manifest.json'])
    diff = compare(tables(old), new) if old else []
    result = dict(previous_core=prev.get('version'), core=meta['version'], bundle=version,
                  previous_schema=prev.get('schema'), schema=meta['schema'], counts=meta['counts'], changes=diff)
    if data and (not prior.exists() or prior.read_bytes() != data):
        prior.write_bytes(data)
    derive.save(reports / 'changes.json', result)
    lines = [f'# DB {version} 数据变更', '']
    if old:
        lines.extend([f"core {prev['version']} → {meta['version']}，schema {prev['schema']} → {meta['schema']}。",
                      f'按编号及字段比较，共 {len(diff)} 条数据差异。', ''])
        if prev['schema'] == 6 and meta['schema'] == 7:
            lines.extend(['招式、特性和战斗文本已迁移为 JSON，数值与标记按新类型统一后比较。', ''])
        for row in diff:
            detail = {k: v for k, v in row.items() if k not in ('change', 'path')}
            if row['path'][0] == 'parameter_protocol' and len(json.dumps(detail)) > 300:
                lines.append('- ' + row['change'] + ' ' + ' / '.join(row['path']) +
                             '，详见[参数表](parameters.md)和[完整差异](changes.json)。')
                continue
            lines.append('- ' + row['change'] + ' ' + ' / '.join(row['path']) + ' ' +
                         json.dumps(detail, ensure_ascii=False))
    else:
        lines.append('未提供历史完整包，仅列出本版数据量，未进行跨版本比较。')
        lines.extend(f'- {k} {v}' for k, v in meta['counts'].items())
    (reports / 'changes.md').write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path, help='New full.zip, raw input directory or Showdown export')
    args = parser.parse_args()
    if args.candidate.is_dir():
        rows = candidate_directory(args.candidate.resolve())
    elif args.candidate.suffix == '.zip':
        from scripts import release
        current = release.sources()[1]['full']
        rows = compare(tables(current), tables(read_zip(args.candidate)))
    else:
        rows = upstream(catalog.load(args.candidate.resolve()), catalog.read_core(), catalog.packs())
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    sys.exit(int(bool(rows)))
