"""Convert VGCPastes entries to complete six-member teams keyed by DB battle IDs."""
import gzip
from hashlib import sha256
import io
import json
import re

from scripts import catalog
from scripts.catalog import require

BASE = 'https://raw.githubusercontent.com/PizzaTimeJoshua/munchstats/teams-data/app/'
SOURCE = catalog.ROOT / 'sources/vgcpastes'
MAX_PACK = 16 * 1024 * 1024
NATURES = {name: i for i, name in enumerate(catalog.NATURE_NAMES)}


def token(name):
    return re.sub('[^a-z0-9]', '', name.lower())


def lookup(core):
    labels = catalog.load('battle/locales/usa.json')['names']
    names = {}
    for row in catalog.table('tests/reference/profiles.tsv'):
        number = row['dex_id']
        species = labels['species'][number]
        key = core['game_to_battle'][number + ':' + row['form_id']]
        for suffix in row['showdown_forme'].split(','):
            label = token(species + suffix)
            require(names.setdefault(label, key) == key, f'Ambiguous Showdown form: {label}')
    result = {'forms': names}
    abilities = {a for key in core['learnsets'] for a in core['battle_forms'][key]['ability_ids'].values()}
    for group, field in [('moves', 'move_id'), ('items', 'item_id'), ('abilities', 'ability_id')]:
        table = labels['held_items' if group == 'items' else group]
        result[group] = catalog.unique((token(table[str(r[field])]), r[field]) for r in core[group]
                                       if (group != 'moves' or r['battle_supported'])
                                       and (group != 'abilities' or r[field] in abilities))
    return result


class Excluded(ValueError):
    """A single unusable team. Structural feed failures must abort the entire update."""


def check(condition, reason):
    if not condition:
        raise Excluded(reason)


class Converter:
    def __init__(self):
        self.core = catalog.read_core()
        self.ids = lookup(self.core)
        self.stats = catalog.load('battle/mechanics.json')['stats']
        self.mega = {(e['to'], e['item_id'], e['from']) for e in self.core['changes']
                     if e['trigger'] == 'mega'}
        self.packs = {k: v for k, v in catalog.packs().items() if 'extends' not in v}

    def member(self, raw, allow):
        species, held, ability, tera, nature, moves, sp, iv = raw
        check(not tera and (iv is None or iv == [self.stats['fixed_iv']] * 6), 'non_champions')
        check(nature in NATURES, 'nature')
        check(isinstance(sp, list) and len(sp) == 6 and
              all(type(s) is int and 0 <= s <= self.stats['sp_per_stat'] for s in sp)
              and 0 < sum(sp) <= self.stats['sp_total'], 'sp')
        check(isinstance(moves, list) and len(moves) == self.stats['max_moves'] and all(moves), 'missing_moves')
        item = self.ids['items'].get(token(held)) if held else None
        check(not held or item, 'item')
        aid = self.ids['abilities'].get(token(ability))
        name = token(species)
        if name == 'greninja' and token(ability) == 'battlebond':
            name = 'greninjabond'
        key = self.ids['forms'].get(name)
        check(key, 'form')
        if key not in self.core['learnsets']:
            # The two Meowstic genders have the same Mega target. Do not infer a
            # base ability from the transformed Pokemon's ability.
            parents = [src for dst, stone, src in self.mega if (dst, stone) == (key, item)]
            if len(parents) > 1:
                base = 'meowstic' if name == 'meowsticmmega' else name.removesuffix('mega')
                parents = [src for src in parents if self.ids['forms'].get(base) == src]
            check(len(parents) == 1, 'battle_form')
            key = parents[0]
        check(aid in self.core['battle_forms'][key]['ability_ids'].values(), 'ability')
        ids = [self.ids['moves'].get(token(m)) for m in moves]
        check(len(set(ids)) == len(ids) and set(ids) <= set(self.core['learnsets'][key]), 'learnset')
        if allow is not None:
            check(key in allow['forms'] and aid in allow['abilities'] and
                  (item is None or item in allow['items']) and set(ids) <= allow['moves'], 'rule')
        return dict(form=key, item_id=item, ability_id=aid, move_ids=ids, nature_id=NATURES[nature], sp=sp)

    def team(self, sets, allow):
        check(sets, 'missing_sets')
        check(len(sets) == 6, 'size')
        members = [self.member(s, allow) for s in sets]
        check(len({m['form'][:4] for m in members}) == 6, 'species_clause')
        items = [m['item_id'] for m in members if m['item_id'] is not None]
        check(len(items) == len(set(items)), 'item_clause')
        return members


def unpack(reg, meta, blob):
    require(re.fullmatch('m[a-z]', reg) and meta['id'] == 'champions-' + reg
            and meta['reg'] == reg and re.fullmatch('gen9championsvgc[0-9]{4}reg' + reg, meta['format'])
            and meta['file'] == 'champions-' + reg + '.json.gz', f'Unexpected feed: {reg}')
    require(len(blob) == meta['bytes'] <= MAX_PACK and sha256(blob).hexdigest()[:16] == meta['revision'],
            f'Bad pack size or revision: {reg}')
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
        raw = stream.read(64 * 1024 * 1024 + 1)
    require(len(raw) <= 64 * 1024 * 1024, 'Pack too large')
    data = json.loads(raw, object_pairs_hook=catalog.unique)
    require(data['api_version'] == 1 and data['kind'] == 'vgcpastes' and data['repo'] == meta['id']
            and data['reg'] == reg and data['format'] == meta['format']
            and len(data['teams']) == meta['teams'] > 0
            and sum(bool(row.get('sets')) for row in data['teams']) == meta['with_sets'],
            f'Unexpected pack: {reg}')
    return data['teams']


def snapshot(directory=SOURCE):
    meta = catalog.load(directory / 'index.json')
    require(meta['api_version'] == 1 and meta['kind'] == 'teams', 'Unknown VGCPastes index')
    packs = {}
    for entry in meta['repos']:
        reg = entry['reg']
        require(re.fullmatch('m[a-z]', reg) and reg not in packs, f'Invalid season: {reg}')
        packs[reg] = (entry, (directory / f'champions-{reg}.json.gz').read_bytes())
    require({'ma', 'mb', 'mc', 'md'} <= packs.keys(), 'Incomplete VGCPastes snapshot')
    return packs
