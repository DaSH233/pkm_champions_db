"""Build deterministic regulation and battle-format pools from local source snapshots."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
import re

from scripts import catalog, vgcpastes as vgc
from scripts.catalog import require
from scripts.battleteamtrace import BASE as TRACE

WEB = ('battleteamtrace', 'pokemonchamp')
SOURCES = ('vgcpastes', *WEB)
MODES = ('singles', 'doubles')


def archive(source, data):
    """One normalized snapshot per site. No HTML, commentary or login state."""
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    return catalog.ROOT / f'sources/{source}.json.gz', gzip.compress(raw, mtime=0)


def snapshots():
    return {s: json.loads(gzip.decompress((catalog.ROOT / f'sources/{s}.json.gz').read_bytes()),
                          object_pairs_hook=catalog.unique) for s in WEB}


def signature(members):
    return catalog.digest([dict(m, moves=sorted(m['moves']))
                           for m in sorted(members, key=lambda m: m['form'])])


def combine(converter, reg, mode, groups):
    require(mode in MODES, f'Invalid mode: {mode}')
    # Both pools use the same season allow lists when a local pack exists.
    pack = converter.packs.get(reg)
    allow = {k: set(v) for k, v in pack['allow'].items()} if pack else None
    teams, seen, stats = {}, {}, {}
    for source in SOURCES:
        rows = groups.get(source, [])
        if not rows:
            continue
        excluded = Counter()
        rejected = {}
        ids = set()
        for row in sorted(rows, key=lambda x: x['id']):
            tid = row['id']
            require(re.fullmatch('[A-Za-z0-9_-]+', tid) and tid not in ids, f'Bad {source} ID: {tid}')
            ids.add(tid)
            if source == 'vgcpastes':
                require(mode == 'doubles', 'VGCPastes only supports doubles')
                if row.get('sets'):
                    require(re.fullmatch('[0-9a-f]{16}', row['paste']), f'Bad paste: {tid}')
            else:
                require(row.get('mode') == mode, f'Wrong format for {source}: {tid}')
            if source == 'pokemonchamp' and row.get('parse_error'):
                excluded[row['parse_error']] += 1
                rejected[tid] = row['parse_error']
                continue
            try:
                members = converter.team(row.get('sets'), allow)
            except vgc.Excluded as error:
                excluded[str(error)] += 1
                if source == 'pokemonchamp':
                    rejected[tid] = str(error)
                continue
            key = signature(members)
            origin = dict(source=source, id=tid)
            if row.get('paste'):
                origin['paste'] = row['paste']
            if key in seen:
                existing = teams[seen[key]]['sources']
                reason = 'duplicate' if existing[0]['source'] == source else 'cross_source'
                excluded[reason] += 1
                existing.append(origin)
                continue
            uid = tid if source == 'vgcpastes' else source + '-' + tid
            require(uid not in teams, f'Conflicting team key: {uid}')
            seen[key] = uid
            teams[uid] = dict(sources=[origin], paste=row.get('paste'), player=row['player'],
                              date=row['date'], event=row['event'], rank=row['rank'], members=members)
        stats[source] = dict(total=len(rows), added=len(rows)-sum(excluded.values()),
                             excluded=dict(sorted(excluded.items())))
        if rejected:
            stats[source]['rejected'] = rejected
    require(teams, f'No usable teams for {reg} {mode}')
    return teams, stats


def build(packs, web):
    converter = vgc.Converter()
    groups = defaultdict(lambda: defaultdict(list))
    for reg, (meta, blob) in packs.items():
        groups[reg, 'doubles']['vgcpastes'] = vgc.unpack(reg, meta, blob)
    unverified = {}
    club_ids = set()
    for name in WEB:
        require(web[name], f'Empty snapshot: {name}')
        for reg, entries in web[name].items():
            require(re.fullmatch('m[a-z]', reg) and entries, f'Invalid {name} regulation: {reg}')
            for row in entries:
                if name == 'pokemonchamp':
                    tid = row['id']
                    require(tid.isdecimal() and tid not in club_ids, f'Bad PokemonChamp ID: {tid}')
                    club_ids.add(tid)
                    if row['mode'] == 'unverified':
                        unverified.setdefault(reg, []).append(tid)
                        continue
                require(row['mode'] in MODES, f'Unclassified team: {row["id"]}')
                groups[reg, row['mode']][name].append(row)
    files = {}
    index = dict(schema=3, sources={
        'vgcpastes': dict(url=vgc.BASE, sha256={k: sha256(p[1]).hexdigest() for k,p in sorted(packs.items())}),
        'battleteamtrace': dict(url=TRACE+'p/threats', sha256=catalog.digest(web['battleteamtrace'])),
        'pokemonchamp': dict(url='https://www.pokemonchamp.club/teams/', sha256=catalog.digest(web['pokemonchamp']),
                             total=len(club_ids), unverified=unverified)
    }, seasons={})
    for (reg, mode), inputs in sorted(groups.items()):
        teams, stats = combine(converter, reg, mode, inputs)
        path = f'teams/{mode}/{reg}.json'
        lines = [json.dumps(tid) + ':' + json.dumps(team, ensure_ascii=False, separators=(',', ':'))
                 for tid, team in teams.items()]
        raw = ('{\n  ' + ',\n  '.join(lines) + '\n}\n').encode()
        files[path] = raw
        entry = index['seasons'].setdefault(reg, dict(format='M-' + reg[1].upper(), modes={}))
        entry['modes'][mode] = dict(rule=reg if reg in converter.packs else None,
                                    file=path, count=len(teams), sources=stats, sha256=sha256(raw).hexdigest())
    files['teams/manifest.json'] = (json.dumps(index, indent=2) + '\n').encode()
    return files


def verified_files():
    files = build(vgc.snapshot(), snapshots())
    for path, raw in files.items():
        require((catalog.ROOT / path).read_bytes().replace(b'\r\n', b'\n') == raw,
                f'Stale team data: {path}. Run scripts/update_teams.py --offline')
    return files
