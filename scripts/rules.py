"""Build or verify the separate, reproducible rules catalog."""
import argparse
from hashlib import sha256
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.catalog import unique, counts, load, digest
from scripts import mechanics

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT/'battle/rules'
MANIFEST = RULES/'manifest.json'
NAME = re.compile(r'[a-zA-Z0-9_-]{1,64}\.(json|lua)')


def read(path):
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 1048576:
        raise ValueError(f'Invalid rule file {path.name}')
    return path.read_bytes().replace(b'\r\n', b'\n')


def references(value):
    if isinstance(value, list):
        for item in value:
            yield from references(item)
    elif isinstance(value, dict):
        if 'lua' in value:
            if set(value) != {'lua'} or not isinstance(value['lua'], str):
                raise ValueError('Invalid Lua reference')
            yield value['lua'] + '.lua'
        else:
            for item in value.values():
                yield from references(item)


def binding_digest():
    # Order, priority, numeric parameters and flags can change independently.
    # New callbacks and passive mechanisms need explicit review on both sides.
    data = {}
    for group in ('abilities', 'items'):
        data[group] = {
            n: [row['native'], [[h['event'],h['prefix'],h.get('via_start',False)] for h in row['handlers']]]
            for n,row in load(f'battle/effects/{group}.json').items()
        }
    return digest(data)


def protocol():
    return mechanics.Protocol(load(mechanics.PROTOCOL_FILE))


def validator_hash():
    return sha256(read(ROOT/'scripts/mechanics.py')).hexdigest()


def coverage():
    abilities = load('battle/effects/abilities.json')
    items = load('battle/effects/items.json')
    params = load('battle/effects/move_parameters.json')
    moves = load('battle/effects/moves.json')
    changes = load('pokemon/form_changes.json')
    core = {m['move_id']:m for m in load('battle/moves.json') if m['battle_supported']}
    protocol().validate_catalog(load('battle/mechanics.json'), abilities, items, params,
                                load('battle/forms.json'), [r['item_id'] for r in load('battle/held_items.json')],
                                core, changes)
    interactions = mechanics.validate_interactions(load(mechanics.INTERACTIONS), core, items, moves)
    return mechanics.effect_coverage(abilities, items, params, moves, changes, core, interactions)


def build(version):
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Expected rules version X.Y.Z')
    files, scripts = {}, set()
    for p in sorted(RULES.iterdir()):
        if p.name in ('manifest.json', 'README.md'):
            continue
        if not NAME.fullmatch(p.name):
            raise ValueError(f'Unsupported name {p.name}')
        raw = read(p)
        text = raw.decode('utf-8-sig')
        if p.suffix == '.json':
            config = json.loads(text, object_pairs_hook=unique)
            if not isinstance(config, dict) or 'rule_pack' in config or 'format' not in config:
                raise ValueError(f'Invalid standalone pack {p.name}')
            scripts.update(references(config))
        elif not text.strip() or len(text.strip().encode()) > 1024:
            raise ValueError(f'Invalid script size {p.name}')
        files[p.name] = sha256(raw).hexdigest()
    lock = load('sources.lock.json')
    if not {k+'.json' for k in lock['seasons']} <= set(files):
        raise ValueError('Missing required presets')
    if scripts != {k for k in files if k.endswith('.lua')}:
        raise ValueError('Missing or unused Lua file')
    chart = read(ROOT/'battle/typechart.json')
    rows = json.loads(chart, object_pairs_hook=unique)
    if set(rows) != set(map(str, range(19))) or not all(isinstance(v, dict) and set(v) <= set(rows)
                                 and all(type(x) in (int, float) and x in (0, 0.5, 2) for x in v.values())
                                 for v in rows.values()):
        raise ValueError('Unexpected type chart')
    core = json.loads(read(ROOT/'manifest.json'), object_pairs_hook=unique)
    if core['schema'] != 8 or core['counts'] != counts():
        raise ValueError('Core schema or counts mismatch')
    resources = {k: sha256(read(ROOT/k)).hexdigest() for k in mechanics.RESOURCES}
    coverage()
    if binding_digest() != lock['native_bindings_sha256']:
        raise ValueError('Review changed ability or item callbacks against the engine')
    mechanics.validate_moves(load('battle/effects/moves.json'), {
        m['move_id']: m for m in load('battle/moves.json') if m['battle_supported']})
    if resources['battle/effects/moves.json'] != lock['move_effects_sha256']:
        raise ValueError('Review the move export against the pinned Showdown source first')
    return dict(schema=5, version=version, database=core['version'], default=lock['default_season'],
                capability=protocol().capability, validator_sha256=validator_hash(),
                showdown=lock['showdown']['revision'],
                files=files, resources=resources)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', metavar='VERSION', help='Recompute the manifest for an explicit rules version')
    args = parser.parse_args()
    if args.write:
        meta = build(args.write)
        if MANIFEST.is_symlink():
            raise ValueError('Refusing a manifest symlink')
        MANIFEST.write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    meta = json.loads(read(MANIFEST), object_pairs_hook=unique)
    if meta != build(meta['version']):
        raise ValueError('Rules manifest does not match the catalog')
    print('Rules', meta['version'], 'OK')


if __name__ == '__main__':
    main()
