"""Read the public BattleTeamTrace regulation index and event JSON."""
from collections import defaultdict
import json
import re

from scripts.catalog import require, unique

BASE = 'https://battleteamtrace.goriwaku.com/'
STATS = ('hp', 'atk', 'def', 'spa', 'spd', 'spe')
ALIASES = {
    'basculegion-male': 'Basculegion', 'basculegion-female': 'Basculegion-F',
    'indeedee-male': 'Indeedee', 'indeedee-female': 'Indeedee-F',
    'meowstic-male': 'Meowstic', 'meowstic-female': 'Meowstic-F',
    'pyroar-male': 'Pyroar', 'pyroar-female': 'Pyroar',
    'mimikyu-disguised': 'Mimikyu', 'aegislash-shield': 'Aegislash',
    'maushold-family-of-four': 'Maushold-Four', 'maushold-family-of-three': 'Maushold',
    'palafin-zero': 'Palafin', 'toxtricity-amped': 'Toxtricity', 'morpeko-full-belly': 'Morpeko',
    **{'tauros-paldea-' + breed + '-breed': 'tauros-paldea-' + breed
       for breed in ('aqua', 'blaze', 'combat')},
}


def member(mon):
    name = ALIASES.get(mon['name'], mon['name'])
    evs = mon.get('evs') or {}
    return [name, mon.get('item') or '', mon.get('ability') or '', mon.get('teraType') or '',
            (mon.get('nature') or '').title(), mon['candidateMoves'], [evs.get(k) for k in STATS], None]


def fetch(read, selected):
    landing = read('p/threats').decode()
    regs = set(re.findall(r'href="/p/threats/regulation-m-([a-z])"', landing))
    require(regs, 'BattleTeamTrace regulation index not found')
    result = {}
    for letter in sorted(regs):
        reg = 'm' + letter
        if selected and reg not in selected:
            continue
        slug = 'regulation-m-' + letter
        base = 'official-threats/' + slug + '/'
        index = json.loads(read(base + 'index.json'), object_pairs_hook=unique)
        require(index['regulationName'] == slug and index['lineups'], f'Bad index: {slug}')
        events = defaultdict(dict)
        for row in index['lineups']:
            if row['detail'] == 'full':
                events[row['category'], row['event']][row['lineupId']] = row['battleFormat']
        rows = []
        for (category, key), expected in sorted(events.items()):
            require(all(re.fullmatch('[a-z0-9_-]+', part) for part in (category, key)), 'Invalid event key')
            data = json.loads(read(f'{base}{category}/{key}.json'), object_pairs_hook=unique)
            event = data['event']
            require(data['regulationName'] == slug and (event['category'], event['key']) == (category, key),
                    f'Wrong event for {slug}/{key}')
            full = unique((r['lineupId'], r) for r in data['lineups'] if r['detail'] == 'full')
            require(full.keys() == expected.keys(), f'Stale index or partial event: {slug}/{key}')
            for tid, team in full.items():
                mode = team['battleFormat']
                require(team['regulationName'] == slug and mode in ('single', 'double')
                        and mode == expected[tid], f'Bad team classification: {tid}')
                source = team['source']
                slots = team['slots']
                # Alternative sets for the same slot do not define a unique team.
                sets = [member(slot[0]) for slot in slots] if all(len(slot) == 1 for slot in slots) else []
                rows.append(dict(id=tid, mode=mode + 's', player=source['player'],
                                 date=event['heldAt'], event=event['label'], rank=str(source['rank']),
                                 sets=sets))
        require(rows, f'No full teams: {slug}')
        result[reg] = sorted(rows, key=lambda row: row['id'])
    return result
