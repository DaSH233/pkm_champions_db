"""Check the DB contract before packaging. This module needs no simulator or network."""
import csv
from hashlib import sha256
import json
import re
from pathlib import Path

from scripts import effects

ROOT = Path(__file__).resolve().parents[1]
NATURE_NAMES = ('Hardy Lonely Brave Adamant Naughty Bold Docile Relaxed Impish Lax Timid Hasty Serious '
                'Jolly Naive Modest Mild Quiet Bashful Rash Calm Gentle Sassy Careful Quirky').split()
BATTLE_STATUSES = ('selectable', 'battle_only')
OUTPUTS = dict(abilities='battle/abilities.json', moves='battle/moves.json', items='battle/held_items.json',
               eligibility='battle/eligibility.json', learnsets='battle/learnsets.json',
               changes='pokemon/form_changes.json')


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def season_allow(core, denied):
    # Upstream exports exceptions in original game IDs. Only the offline
    # review step expands them. The resulting allow lists are checked in.
    mapping = core['game_to_battle']
    excluded = {mapping[k] for k in denied['forms']}
    forms = sorted(k for k in core['learnsets'] if k[:4] not in denied['species'] and k not in excluded)
    moves = {n for k in forms for n in core['learnsets'][k]}
    abilities = {a for k in forms for a in core['battle_forms'][k]['ability_ids'].values()}
    items = {r['item_id'] for r in core['items']}
    return dict(forms=forms, moves=sorted(moves-set(denied['moves'])),
                abilities=sorted(abilities-set(map(int, denied['abilities']))), items=sorted(items-set(map(int, denied['items'])), key=int))


def source_allow(allow):
    """Keep the reviewed source hashes independent of the bundle schema."""
    return dict(allow, abilities=[f'{v:03}' for v in allow['abilities']], items=list(map(str, allow['items'])))


def source_bans(core, packs):
    # Preserve upstream audit semantics, including game-specific cosmetic aliases.
    raw = load('sources/showdown.json')['bans']
    require(raw.keys() == {k for k,v in packs.items() if 'extends' not in v}, 'Missing season source')
    for name, denied in raw.items():
        # This is an upper bound for review, never a runtime default. New
        # source entries stay out of existing seasons until explicitly added.
        ceiling = season_allow(core, denied)
        require(all(set(packs[name]['allow'][k]) <= set(ids) for k, ids in ceiling.items()),
                f'Official allow list conflicts with upstream: {name}')
        for key in denied['forms']:
            require(all(game in denied['forms'] for game, battle in core['game_to_battle'].items()
                        if battle == core['game_to_battle'][key]), f'Partial group in source: {key}')
    return raw


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate key {key}')
        result[key] = value
    return result


def load(path):
    return json.loads((ROOT / path).read_bytes(), object_pairs_hook=unique)


def table(path):
    with (ROOT / path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter=',' if str(path).lower().endswith('.csv') else '\t')
        fields = reader.fieldnames
        require(fields and len(fields) == len(set(fields)), f'Empty or duplicate header in {path}')
        rows = list(reader)
        require(all(None not in row and None not in row.values() for row in rows), f'Ragged table {path}')
        return rows


def require(ok, message):
    if not ok:
        raise ValueError(message)


def index(rows, field):
    data = {}
    for row in rows:
        key = row[field]
        require(type(key) is int and key > 0 and key not in data,
                f'Invalid or duplicate {field}: {key}')
        data[key] = row
    return data


def references(values, allowed, label):
    require(isinstance(values, list) and all(type(v) in (int, str) and v in allowed for v in values)
            and len(values) == len(set(values)), f'Invalid {label}: {values}')


def validate(core, packs, lock=None):
    lock = lock or load("sources.lock.json")
    dex = core['dex']
    abilities = index(core['abilities'], 'ability_id')
    items = index(core['items'], 'item_id')
    moves = {}
    for row in core['moves']:
        n = row['move_id']
        require(type(n) is int and n > 0 and n not in moves, f'Bad move ID {n}')
        moves[n] = row
    for row in abilities.values():
        require(row.keys() == {'ability_id'}, 'Unexpected ability field')
    for row in items.values():
        require(row.keys() == {'item_id', 'kind'} and row['kind'] in {'berry', 'mega_stone', 'type_boost', 'battle'},
                'Invalid held item')
    require(len(core['natures']) == 25, 'Expected 25 natures')
    for i, nature in enumerate(core['natures']):
        up, down = divmod(i, 5)
        order = (1, 2, 5, 3, 4)
        expected = (None, None) if up == down else (order[up], order[down])
        require(type(nature['nature_id']) is int and nature['nature_id'] == i
                and nature.keys() == {'nature_id', 'increased_stat', 'decreased_stat'}
                and all(v is None or type(v) is int for v in (nature['increased_stat'], nature['decreased_stat']))
                and (nature['increased_stat'], nature['decreased_stat']) == expected, f'Invalid nature {i}')
    types = set(range(18))
    # Protocol tokens, in DB ID order. Display strings come from the language files.
    type_ids = 'normal fighting flying poison ground rock bug ghost steel fire water grass electric psychic ice dragon dark fairy'
    require(core['types'] == {
        'types': {str(i): token for i, token in enumerate(type_ids.split())},
        'categories': {'0': 'status', '1': 'physical', '2': 'special'}}, 'Invalid type or category index')
    for n, row in moves.items():
        require(row.keys() == {'move_id', 'type_id', 'category_id', 'max_pp', 'power', 'accuracy', 'battle_supported'}
                and effects.integer(row['type_id'], 0, 17) and effects.integer(row['category_id'], 0, 2)
                and (row['power'] is None or effects.integer(row['power'], 1, 65535))
                and (row['accuracy'] is None or effects.integer(row['accuracy'], 1, 100))
                and type(row['battle_supported']) is bool and effects.integer(row['max_pp'], 1, 255), f'Invalid move {n}')
    forms = core['battle_forms']
    icons = set()
    sources = {}
    status = {k: [] for k in BATTLE_STATUSES}
    missing = {'unconfirmed': 0, 'unavailable': 0}
    mapping = core['game_to_battle']
    raw_keys = {n + ':' + f for n, species in dex.items() for f in species['forms']}
    require(isinstance(mapping, dict), 'Expected game-to-battle map')
    require(raw_keys == mapping.keys(),
            f'Missing mappings: {sorted(raw_keys - mapping.keys())}, '
            f'unknown game forms: {sorted(mapping.keys() - raw_keys)}')
    for n, species in sorted(dex.items()):
        require(re.fullmatch(r'[0-9]{4}', n) and int(n) and species.keys() == {'forms'}
                and species['forms'], f'Invalid dex_id {n}')
        for f, row in sorted(species['forms'].items()):
            key = n + ':' + f
            require(re.fullmatch(r'[0-9]{3}', f), f'Invalid form {key}')
            fields = {'appearances'}
            target = mapping[key]
            if target is None:
                require(row.keys() == fields | {'status'} and row['status'] == 'unconfirmed',
                        f'Invalid incomplete form {key}')
                missing[row['status']] += 1
            else:
                require(row.keys() == fields and isinstance(target, str)
                        and re.fullmatch(n + r':[0-9]{3}', target) and target in forms,
                        f'Invalid battle reference {key} -> {target}')
                sources.setdefault(target, []).append(f)
            for appearance in row['appearances'].values():
                require(appearance.keys() == {'normal_icon', 'shiny_icon'}, f'Unexpected appearance field {key}')
                for kind in ('normal', 'shiny'):
                    filename = appearance[kind + '_icon']
                    require(re.fullmatch(r'[A-Za-z0-9_]+[.]png', filename), f'Invalid icon path {key}')
                    icons.add((kind, filename))
    # Game and battle IDs are separate namespaces. A battle ID need not occur in the game table.
    require(sources.keys() == forms.keys(), f'Orphaned battle records: {sorted(forms.keys() - sources.keys())}')
    exceptions = {k: ids for k, ids in sources.items() if ids != [k[-3:]]}
    require(exceptions == load('tests/reference/cosmetic_forms.json'), 'Unreviewed game-to-battle mapping')
    for key, row in sorted(forms.items()):
        if row['status'] == 'unavailable':
            require(set(row) == {'status'}, f'Unexpected battle data on unavailable form {key}')
            missing['unavailable'] += len(sources[key])
            continue
        require(row['status'] in status, f'Invalid battle status {key}')
        status[row['status']].append(key)
        require(len(row['stats']) == 6 and all(type(x) is int and 1 <= x <= 255 for x in row['stats'])
                and type(row['weight_hg']) is int and row['weight_hg'] > 0, f'Invalid stats or weight {key}')
        slots = row['ability_ids']
        require('primary' in slots and slots.keys() <= {'primary', 'secondary', 'hidden'}
                and all(type(a) is int and a in abilities for a in slots.values()),
                f'Invalid ability slots {key}')
        require(1 <= len(row['type_ids']) <= 2, f'Invalid type count {key}')
        references(row['type_ids'], types, key)
    require(icons == {(r['kind'], r['filename']) for r in core['icons']}, 'Unresolved Pokémon icon')
    require(core['eligibility'] == status, 'Eligibility differs from dex')
    require(set(core['learnsets']) == set(status['selectable']), 'Learnsets must cover selectable forms exactly')
    available = {n for n, row in moves.items() if row['battle_supported']}
    for key, ids in core['learnsets'].items():
        require(ids and ids == sorted(ids), f'Unsorted or empty learnset {key}')
        references(ids, available, f'learnset {key}')
    seen, targets = set(), set()
    for change in core['changes']:
        a, b = change['from'], change['to']
        require(a in status['selectable'] and b in status['battle_only'] and a[:4] == b[:4]
                and (a, b) not in seen, f'Invalid form change {a} -> {b}')
        seen.add((a, b))
        targets.add(b)
        if change['trigger'] == 'mega':
            require(type(change['item_id']) is int and change['item_id'] in items and 'ability_id' not in change, f'Invalid Mega item {b}')
        else:
            require(change['trigger'] == 'ability' and 'item_id' not in change
                    and type(change['ability_id']) is int and change['ability_id'] in forms[a]['ability_ids'].values(), f'Invalid trigger {b}')
    require(targets == set(status['battle_only']), 'Missing form change')
    allowed = dict(forms=core['learnsets'], items=items, moves=available, abilities=abilities)
    require(lock['default_season'] in lock['seasons'] and lock['seasons'].keys() ==
            {k for k, v in packs.items() if 'extends' not in v},
            'Missing official season')
    for name, pack in packs.items():
        if name in lock['seasons']:
            require({k: v for k, v in pack.items() if k != 'allow'} == lock['seasons'][name],
                    f'Official season parameters changed: {name}')
        require('format' in pack and isinstance(pack['format'], str) and re.fullmatch('[A-Z]+-[A-Z]+', pack['format']), f'Invalid format {name}')
        preset = pack.get('extends')
        if preset is not None:
            require(preset in packs and 'extends' not in packs[preset]
                    and packs[preset]['format'] == pack['format'], f'Invalid parent {name}')
            parent = packs[preset]
            pack = {**parent, **pack}
            require(all(pack[k] == parent[k] for k in ('team_size', 'level', 'species_clause', 'item_clause', 'allow')),
                    f'Unsupported derived registration or allow override: {name}')
        effects.validate(pack, dict(move=moves, ability=abilities, item=items), name)
        require(all(type(pack[x]) is int for x in ('team_size', 'level', 'max_turns'))
                and pack['format'].lower().replace('-', '') == (preset or name)
                and 2 <= pack['team_size'] <= 6 and 1 <= pack['level'] <= 100
                and 1 <= pack['max_turns'] <= 1000 and all(type(pack[x]) is bool for x in
                ('mega', 'open_team_sheet', 'species_clause', 'item_clause')), f'Invalid rules {name}')
        require(pack['allow'].keys() == allowed.keys(), f'Missing allow group {name}')
        for field, ids in pack['allow'].items():
            references(ids, allowed[field], f'{name} allow.{field}')
        if name in lock['seasons']:
            require(digest(source_allow(pack['allow'])) == lock['allow_sha256'][name],
                    f'Official allow list differs from reviewed source: {name}')
        permit = pack['allow']
        require(len(permit['forms']) >= pack['team_size'], f'Insufficient forms: {name}')
        for key in permit['forms']:
            require(set(core['learnsets'][key]).intersection(permit['moves']) and
                    set(forms[key]['ability_ids'].values()).intersection(permit['abilities']),
                    f'No permitted set: {name} {key}')
    require(digest(source_bans(core, packs)) == lock['showdown']['sha256']['bans'],
            'Official bans differ from reviewed source')
    return dict(species=len(dex), forms=len(mapping), battle_forms=len(forms),
                cosmetic_aliases=sum(len(ids) - 1 for ids in sources.values()),
                **{k: len(v) for k, v in status.items()}, **missing,
                form_changes=len(seen), learnable_pairs=sum(map(len, core['learnsets'].values())),
                moves=len(moves), abilities=len(abilities), held_items=len(items))


def read_core(generated=None):
    if generated is None:
        generated = {k: load(path) for k, path in OUTPUTS.items()}
    return dict(icons=table('icons/pokemon/manifest.tsv'),
                natures=load('battle/natures.json'), dex=load('pokemon/dex.json'), battle_forms=load('battle/forms.json'),
                game_to_battle=load('pokemon/game_to_battle.json'), types=load('battle/types.json'), **generated)


def packs():
    return {p.stem: load(p) for p in (ROOT / 'battle/rules').glob('*.json') if p.name != 'manifest.json'}


def counts():
    result = validate(read_core(), packs())
    return dict(**result, natures=25, battle_text=len(load('battle/locales/sch.json')['rows']),
                pokemon_icons=len(list((ROOT / 'icons/pokemon').glob('*/*.png'))),
                item_icons=len(list((ROOT / 'icons/items').glob('*.png'))))
