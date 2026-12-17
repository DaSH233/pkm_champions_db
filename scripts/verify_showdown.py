"""Compare a reviewed upstream export with DB battle fields, ignoring names and object order."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import catalog
from scripts.catalog import digest

REF = catalog.ROOT / 'sources.lock.json'


def source_profile(row):
    return dict(row, ability_ids={k: f'{v:03}' for k, v in row['ability_ids'].items()})


def snapshot(core, packs):
    # Compare the expanded game forms to the original per-form upstream digests.
    # Sharing a profile cannot hide a move, ability or weight difference.
    profiles, learnsets, originals = {}, {}, {}
    expanded = {}
    bans = catalog.source_bans(core, packs)
    for raw, key in core['game_to_battle'].items():
        if key is None or core['battle_forms'][key]['status'] == 'unavailable':
            continue
        originals.setdefault(key, []).append(raw)
        if key not in expanded:
            expanded[key] = source_profile(core['battle_forms'][key])
        profiles[raw] = expanded[key]
        if key in core['learnsets']:
            learnsets[raw] = core['learnsets'][key]
    # Upstream form changes refer to original game IDs, even when the battle IDs overlap.
    changes = []
    for change in core['changes']:
        entry = {'item_id': str(change['item_id'])} if 'item_id' in change else {}
        for endpoint in ('from', 'to'):
            ids = originals[change[endpoint]]
            if len(ids) != 1:
                raise ValueError(f'Ambiguous source for form change: {change}')
            entry[endpoint] = ids[0]
        changes.append(entry)
    return dict(profiles=profiles, learnsets=learnsets, changes=changes, bans=bans)


def signatures(data):
    return dict(profiles=digest(data['profiles']), learnsets=digest(data['learnsets']),
                changes=digest(sorted(data['changes'], key=lambda r: (r['from'], r['to']))),
                bans=digest(data['bans']))


def verify(source=None):
    expected = catalog.load(REF)['showdown']
    actual = snapshot(catalog.read_core(), catalog.packs())
    if source is not None:
        upstream = catalog.load(source)
        if upstream['revision'] != expected['revision']:
            raise ValueError('Review and pin the Showdown revision first')
        for key in ('profiles', 'learnsets', 'bans'):
            a, b = upstream[key], actual[key]
            different = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
            if different:
                raise ValueError(f'{key} differ for {different}')
        if signatures(upstream) != signatures(actual):
            raise ValueError('Form changes differ from upstream')
    for field, sha in signatures(actual).items():
        if sha != expected['sha256'][field]:
            raise ValueError(f'{field} differ from the reviewed Showdown export')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=Path)
    args = parser.parse_args()
    verify(args.export.resolve())
    print('Verified profiles, learnsets, form changes and season bans')
