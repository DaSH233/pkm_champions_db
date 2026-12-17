"""Draw a complete team from a single regulation and battle format, without recombining sets."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
import re


def sample(root, season, seed=None, mode='doubles'):
    reg = season.lower().replace('-', '')
    if not re.fullmatch('m[a-z]', reg):
        raise ValueError(f'Unknown regulation: {season}')
    index = json.loads((root / 'teams/manifest.json').read_bytes())
    if index['schema'] != 4 or reg not in index['seasons']:
        raise ValueError(f'Unknown regulation: {season}')
    season_data = index['seasons'][reg]
    if mode not in ('singles', 'doubles') or mode not in season_data['modes']:
        raise ValueError(f'No teams for {season} {mode}')
    entry = season_data['modes'][mode]
    data = (root / 'teams' / mode / (reg + '.json')).read_bytes().replace(b'\r\n', b'\n')
    if sha256(data).hexdigest() != entry['sha256']:
        raise ValueError(f'Team checksum mismatch: {reg}')
    teams = json.loads(data)
    tid = random.Random(seed).choice(sorted(teams))
    return dict(format=season_data['format'], mode=mode, rule=entry['rule'], id=tid, **teams[tid])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('season', help='M-A, M-B, M-C or M-D')
    parser.add_argument('--mode', choices=('singles', 'doubles'), default='doubles')
    parser.add_argument('--seed', type=int)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    print(json.dumps(sample(args.root, args.season, args.seed, args.mode), ensure_ascii=False, indent=2))
