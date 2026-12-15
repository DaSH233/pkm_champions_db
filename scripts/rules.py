"""Build or verify the separate, reproducible rules catalog."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT/'battle/rules'
MANIFEST = RULES/'manifest.json'
NAME = re.compile(r'[a-zA-Z0-9_-]{1,64}\.(json|lua)')


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError(f'Duplicate key {k}')
        result[k] = v
    return result


def read(path):
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 262144:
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
    if not {'md.json', 'mc.json', 'lab.json'} <= set(files):
        raise ValueError('Missing required presets')
    if scripts != {k for k in files if k.endswith('.lua')}:
        raise ValueError('Missing or unused Lua file')
    chart = read(ROOT/'battle/typechart.json')
    rows = json.loads(chart, object_pairs_hook=unique)
    if len(rows) != 19 or not all(isinstance(v, dict) and set(v) <= set(rows)
                                 and all(type(x) in (int, float) and x in (0, 0.5, 2) for x in v.values())
                                 for v in rows.values()):
        raise ValueError('Unexpected type chart')
    return dict(schema=1, version=version, database=json.loads(read(ROOT/'manifest.json'))['version'],
                sdk='pkm-battle-engine/0.2.0', files=files, resources={'battle/typechart.json': sha256(chart).hexdigest()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', metavar='VERSION', help='Recompute the manifest for an explicit rules version')
    parser.add_argument('--compile', action='store_true', help='Load all packs using the installed pkm-battle-engine SDK')
    args = parser.parse_args()
    if args.write:
        meta = build(args.write)
        if MANIFEST.is_symlink():
            raise ValueError('Refusing a manifest symlink')
        MANIFEST.write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    meta = json.loads(read(MANIFEST), object_pairs_hook=unique)
    if meta != build(meta['version']):
        raise ValueError('Rules manifest does not match the catalog')
    if args.compile:
        from pkm_battle_engine import BattleRules, __version__
        if meta['sdk'] != 'pkm-battle-engine/' + __version__:
            raise ValueError('SDK version mismatch')
        for name in meta['files']:
            if name.endswith('.json'):
                rules = BattleRules.parse({'rule_pack': name[:-5]}, db_dir=ROOT)
                if BattleRules.parse(rules.snapshot()['config']) != rules:
                    raise ValueError(f'Non-reproducible pack {name}')
                print(name, rules.snapshot()['sha256'])
    print('Rules', meta['version'], 'OK')


if __name__ == '__main__':
    main()
