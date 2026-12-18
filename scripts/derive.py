"""Generate typed tables from reviewed offline inputs. Never guess an ID from a name."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import catalog, verify_showdown
from scripts.catalog import OUTPUTS, ROOT, load, require

LOCK = ROOT / 'sources.lock.json'
HISTORY = ROOT / 'sources/identities.json'


def save(path, data):
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()
    if path.name == 'learnsets.json':
        lines = [f'  "{key}": ' + json.dumps(ids, separators=(',', ':')) for key, ids in data.items()]
        raw = ('{\n' + ',\n'.join(lines) + '\n}\n').encode()
    if path.name in ('moves.json', 'abilities.json'):
        lines = [json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in data]
        raw = ('[\n  ' + ',\n  '.join(lines) + '\n]\n').encode()
    if path.name == 'text.json':
        lines = [json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in data['rows']]
        raw = ('{"language":"sch","rows":[\n  ' + ',\n  '.join(lines) + '\n]}\n').encode()
    if not path.exists() or path.read_bytes() != raw:
        path.write_bytes(raw)


def hashes():
    paths = [ROOT / 'icons/pokemon/manifest.tsv']
    for directory in ('sources', 'tests/reference'):
        paths.extend(p for p in (ROOT / directory).iterdir() if p.suffix in ('.json', '.csv', '.tsv'))
    return {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
            for p in sorted(paths)}


def inputs(refresh=False):
    lock = load(LOCK)
    game, pin = lock['game'], lock['showdown']
    require(lock['schema'] == 1 and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', game['version'])
            and type(game['build']) is int and game['build'] > 0, 'Invalid game source lock')
    source = load('sources/showdown.json')
    require(re.fullmatch('[a-f0-9]{40}', pin['revision']) and source['revision'] == pin['revision'],
            'Unexpected Showdown revision')
    ids = load(HISTORY)
    require(verify_showdown.digest([ids['version'], ids['mapping']]) == lock['identity_baseline'],
            'Original battle ID baseline changed. Append a migration instead.')
    actual = hashes()
    if refresh:
        lock['files'] = actual
        pin['sha256'] = verify_showdown.signatures(source)
    changed = sorted(k for k in actual.keys() | lock['files'].keys() if lock['files'].get(k) != actual.get(k))
    require(not changed, f'Unreviewed inputs: {changed}')
    require(verify_showdown.signatures(source) == pin['sha256'], 'Unexpected Showdown signatures')
    return lock, source


def initial_bundle(records):
    # The immutable ID snapshot predates the public version reset.
    return '1.0.0' if records['version'] == '2.3.0' else records['version']


def history(data):
    """Replay reviewed deltas, keeping retired IDs permanently reserved."""
    mapping, retired = data['mapping'].copy(), set()
    version = initial_bundle(data)
    for step in data['migrations']:
        require(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', step['version']) and
                tuple(map(int, step['version'].split('.'))) > tuple(map(int, version.split('.')))
                and step['reason'].strip() and step['changes'], 'Invalid ID migration')
        version = step['version']
        before = set(mapping.values()) - {None}
        for raw, (old, new) in step['changes'].items():
            require(re.fullmatch(r'[0-9]{4}:[0-9]{3}', raw) and old == mapping.get(raw, '-') and old != new,
                    f'Invalid previous ID: {raw}')
            if new == '-':
                del mapping[raw]
            else:
                require(new is None or (isinstance(new, str) and re.fullmatch(raw[:5] + r'[0-9]{3}', new)),
                        f'Invalid new ID: {raw}')
                mapping[raw] = new
        after = set(mapping.values()) - {None}
        require(not after & retired, f'Reused retired battle IDs: {sorted(after & retired)}')
        retired.update(before - after)
    return mapping, retired


def delta(old, new):
    return {k: [old.get(k, '-'), new.get(k, '-')] for k in sorted(old.keys() | new.keys())
            if old.get(k, '-') != new.get(k, '-')}


def typed(name, rows):
    numbers = {'moves': ('move_id', 'type_id', 'category_id', 'max_pp', 'power', 'accuracy'),
               'abilities': ('common_count', 'hidden_count'), 'text': ('index', 'label_hash'), 'items': ()}
    result = []
    for record in rows:
        row = dict(record)
        for field in numbers[name]:
            v = row[field]
            row[field] = None if v == '' and field in ('power', 'accuracy') else int(v)
        for field in ('available', 'in_text_export'):
            if field in row:
                require(row[field] in ('✔', '✘'), f'Bad flag {field}: {row[field]}')
                row[field] = row[field] == '✔'
        if name == 'text':
            row['text_infos'] = json.loads(row.pop('text_infos_json'), object_pairs_hook=catalog.unique)
            require(isinstance(row['text_infos'], list), 'Invalid battle text')
            require(row.pop('language') == 'sch', 'Unexpected text language')
        else:
            row['names'] = {lang: row.pop('name_' + lang) for lang in ('zh', 'en', 'ja')}
            if row['description'] in ('', '--'):
                row['description'] = None
            if name == 'moves':
                row['battle_supported'] = row.pop('available')
            elif name == 'abilities':
                row['ability_id'] = int(row['ability_id'])
                del row['common_count'], row['hidden_count']
            else:
                row['item_id'] = int(row['item_id'])
        result.append(row)
    return dict(language='sch', rows=result) if name == 'text' else result


def derive(forms, mapping, source, triggers):
    eligible = {s: sorted(k for k, v in forms.items() if v['status'] == s) for s in catalog.BATTLE_STATUSES}
    require(set(mapping.values()) - {None} == forms.keys(), 'Battle keys differ from ID mapping')
    active = {raw: key for raw, key in mapping.items() if key is not None and forms[key]['status'] != 'unavailable'}
    require(active.keys() == source['profiles'].keys(),
            f'Game profile coverage mismatch: {sorted(active.keys() ^ source["profiles"].keys())}')
    learned, changes, used = {}, [], set()
    for raw, key in sorted(active.items()):
        require(verify_showdown.source_profile(forms[key]) == source['profiles'][raw], f'Profile differs: {raw} -> {key}, review grouping')
        if forms[key]['status'] != 'selectable':
            continue
        ids = source['learnsets'].get(raw)
        require(ids and ids == sorted(set(ids)), f'Invalid source learnset {raw}')
        require(learned.setdefault(key, ids) == ids, f'Conflicting learnsets: {raw} -> {key}, split group')
    require(source['learnsets'].keys() == {r for r, k in active.items() if k in learned},
            'Extra source learnset')
    for edge in source['changes']:
        a, b = edge['from'], edge['to']
        require(a in active and b in active, f'Unknown form change {edge}')
        change = {'from': active[a], 'to': active[b]}
        if 'item_id' in edge:
            change.update(item_id=int(edge['item_id']), trigger='mega')
        else:
            require(b in triggers, f'Unreviewed ability trigger {b}')
            used.add(b)
            change.update(trigger='ability', ability_id=int(triggers[b]))
        changes.append(change)
    require(used == triggers.keys(), 'Obsolete ability trigger')
    return dict(eligibility=eligible, learnsets=dict(sorted(learned.items())),
                changes=sorted(changes, key=lambda c: (c['from'], c['to'])))


def generate(write=False, refresh=False):
    require(not refresh or write, 'Review requires writing validated outputs')
    lock, src = inputs(refresh)
    mapping = load('pokemon/game_to_battle.json')
    records = load(HISTORY)
    expected, _ = history(records)
    if expected != mapping:
        raise ValueError(f'Unreviewed ID changes: {delta(expected, mapping)}')
    version = records['migrations'][-1]['version'] if records['migrations'] else initial_bundle(records)
    require(tuple(map(int, version.split('.'))) <= tuple(map(int, load('release.json')['bundle'].split('.'))),
            'ID history newer than bundle')
    forms = load('battle/forms.json')
    generated = derive(forms, mapping, src, load('sources/ability_changes.json'))
    for name, filename in [('moves', 'moves.tsv'), ('abilities', 'abilities.tsv'), ('text', 'text.csv')]:
        generated[name] = typed(name, catalog.table('sources/' + filename))
    generated['items'] = typed('items', load('sources/held_items.json'))
    core = catalog.read_core(generated)
    packs = catalog.packs()
    catalog.validate(core, packs, lock)
    actual = verify_showdown.snapshot(core, packs)
    require(verify_showdown.signatures(actual) == lock['showdown']['sha256'], 'Source and generated data differ')
    for name, path in OUTPUTS.items():
        if write:
            save(ROOT / path, generated[name])
        else:
            require(verify_showdown.digest(generated[name]) == verify_showdown.digest(load(path)),
                    f'Stale {path}, regenerate derived tables')
    if refresh:
        save(LOCK, lock)
    return lock


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--write', action='store_true', help='Regenerate derived tables from locked inputs')
    mode.add_argument('--review-sources', action='store_true', help='After manual review, accept new file digests')
    mode.add_argument('--record-ids', metavar='VERSION', help='Record the reviewed mapping delta for this bundle')
    parser.add_argument('--reason')
    args = parser.parse_args()
    if args.record_ids:
        data = load(HISTORY)
        changes = delta(history(data)[0], load('pokemon/game_to_battle.json'))
        require(args.record_ids == load('release.json')['bundle'] and args.reason and changes,
                'Provide the new bundle version, changed mapping and --reason')
        data['migrations'].append(dict(version=args.record_ids, reason=args.reason, changes=changes))
        history(data)
        save(HISTORY, data)
    else:
        generate(args.write or args.review_sources, args.review_sources)
    print('Source and ID checks complete')
