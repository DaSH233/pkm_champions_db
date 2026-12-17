"""Verify DB 3 team migration and convert private ranked snapshots offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import catalog, update_meta as meta, vgcpastes
from scripts.catalog import require


def member(row):
    def number(v):
        require(isinstance(v, str) and v.isascii() and v.isdecimal() and int(v) > 0, 'Invalid legacy ID')
        return int(v)
    return dict(form=row['form'], item_id=None if row['item'] is None else number(row['item']),
                ability_id=number(row['ability']), move_ids=row['moves'],
                nature_id=vgcpastes.NATURES[row['nature']], sp=row['sp'])


def check_teams(old):
    index = catalog.load(old / 'teams/manifest.json')
    require(index['schema'] == 3, 'Expected teams schema 3')
    checked = 0
    new = catalog.load('teams/manifest.json')
    require(index['seasons'].keys() == new['seasons'].keys(), 'Changed seasons')
    for reg, season in index['seasons'].items():
        require(season['modes'].keys() == new['seasons'][reg]['modes'].keys(), 'Changed modes')
        for mode, entry in season['modes'].items():
            path = f'teams/{mode}/{reg}.json'
            require(entry['file'] == path and mode in ('singles','doubles') and reg.isalpha(), 'Bad pool')
            raw = (old / path).read_bytes().replace(b'\r\n', b'\n')
            require(sha256(raw).hexdigest() == entry['sha256'], f'Damaged pool: {path}')
            expected = json.loads(raw, object_pairs_hook=catalog.unique)
            for team in expected.values():
                require(team.pop('paste') == team['sources'][0].get('paste'), 'Conflicting paste')
                team['members'] = [member(r) for r in team['members']]
            actual = catalog.load(path)
            require(list(expected) == list(actual) and catalog.digest(expected) == catalog.digest(actual),
                    f'Changed teams: {path}')
            checked += len(actual)
    return checked


def migrate_rankings():
    index = catalog.load(meta.MANIFEST)
    require(index['schema'] == 1 and index['core'] == '1.3.1-r10', 'Expected DB 3 ranked data')
    ref = catalog.load(meta.REFERENCE)['seasons']
    conv = vgcpastes.Converter()
    index.update(schema=2, core=catalog.load('manifest.json')['version'])
    pending = {}
    for season, group in index['seasons'].items():
        spec = ref[season]
        for mode, entry in group['modes'].items():
            path = f"meta/{spec['regulation']}/{season}/{mode}.json"
            require(mode in meta.MODES and entry['file'] == path, 'Invalid ranked path')
            raw = (catalog.ROOT / path).read_bytes()
            require(sha256(raw).hexdigest() == entry['sha256'], f'Damaged rankings: {path}')
            rows = json.loads(raw, object_pairs_hook=catalog.unique)
            for row in rows.values():
                require(row.pop('usage_pct') is None, 'Unexpected usage percentage')
                for field in ('items', 'abilities'):
                    for value in row[field]:
                        value['id'] = int(value['id'])
                row['natures'] = [meta.nature_entry(conv, n['id'], n['pct'], n['up'], n['down'])
                                  for n in row['natures']]
            pending[path] = meta.encode_group(rows)
            group['modes'][mode] = meta.summary(conv, rows, entry['source'], spec, mode, path, pending[path])
    meta.verify(conv, ref, index, pending, [], full=True)
    pending[meta.MANIFEST] = meta.encoded(index)
    return {catalog.ROOT / p: raw for p, raw in pending.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-teams', type=Path, metavar='OLD_ROOT')
    parser.add_argument('--rankings', action='store_true', help='Convert local schema 1 snapshots in place')
    args = parser.parse_args()
    if not (args.check_teams or args.rankings):
        parser.error('Select --check-teams or --rankings')
    if args.check_teams:
        print(check_teams(args.check_teams.resolve()), 'teams verified')
    if args.rankings:
        meta.write_all(migrate_rankings())
        print('Ranked snapshots migrated')
