"""Refresh Champions ranked statistics by season, regulation and format (Python 3.10+)."""
import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import catalog, vgcpastes
from scripts.catalog import require
from scripts.update_teams import write_all

BASE = 'https://championsbattledata.com/data/'
MODES = ('singles', 'doubles')
MANIFEST = 'meta/manifest.json'
REFERENCE = 'meta/season_catalog.json'
FIELDS = {'moves': 'moves', 'items': 'items', 'abilities': 'abilities', 'natures': None}
# Only reviewed season/format records. M-5's final snapshot was published after the patch.
# https://champions-news.pokemon-home.com/en/page/817.html
KNOWN_REMOVALS = {
    (season, 'singles', '1018:000', 243): '1.2.0'
    for season in ('m01', 'm02', 'm03', 'm04', 'm05')
}


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def season_key(s):
    match = re.fullmatch(r'[mM]-?0*([1-9][0-9]*)', s)
    if not match:
        raise argparse.ArgumentTypeError('Expected a season like M-9')
    return f'm{int(match[1]):02}'


def regulation_key(s):
    if not re.fullmatch(r'[mM]-?[a-zA-Z]', s):
        raise argparse.ArgumentTypeError('Expected a regulation like M-D')
    return s.lower().replace('-', '')


def select(ref, seasons, regs, modes):
    require(set(seasons) <= ref.keys(), 'Unreviewed season. Update ' + REFERENCE)
    require(set(regs) <= {v['regulation'] for v in ref.values()}, 'Unknown regulation')
    pairs = [(s, m) for s, r in ref.items() for m in MODES if (not seasons or s in seasons)
             and (not regs or r['regulation'] in regs) and (not modes or m in modes)]
    require(pairs, 'No matching season and format')
    return pairs


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=catalog.unique)


def network(path):
    """Read public, size-limited JSON snapshots without any browser state."""
    require(re.fullmatch(r'api/rankings\.json|meta/(index\.json|M[0-9]+/[0-9_]+/(Singles|Doubles)\.json)', path),
            'Unexpected snapshot path')
    time.sleep(0.7)
    reply = subprocess.run(['curl', '-q', '-fsS', '--compressed', '--max-time', '90',
                            '--max-filesize', '8388608', '--retry', '2', BASE + path],
                           stdout=subprocess.PIPE, check=True)
    return json.loads(reply.stdout, object_pairs_hook=catalog.unique)


def ranked(pairs, directory, *, full=False):
    def read(path, name):
        return read_json(directory / name) if directory else network(path)

    index = read('meta/index.json', 'index.json')
    ranking = read('api/rankings.json', 'rankings.json')
    require(index['dataVersion'] == ranking['dataVersion'], 'Mixed ranking index versions')
    by_season = catalog.unique((season_key(x['season']), x) for x in index['seasons'])
    if full:
        require(by_season.keys() == {s for s, _ in pairs},
                'Season catalog changed. Verify regulation and counts in ' + REFERENCE)
    for s, mode in pairs:
        require(s in by_season, f'Unavailable season: {s}')
        spec = by_season[s]
        season, fmt = spec['season'], mode.title()
        require(season == f'M{int(s[1:])}', 'Unexpected season identifier')
        require(fmt in spec['formats'], f'Missing format {s}/{mode}')
        day = max(spec['dates'], key=lambda d: datetime.strptime(d, '%d_%m_%Y'))
        as_of = datetime.strptime(day, '%d_%m_%Y').date().isoformat()
        path = f'meta/{season}/{day}/{fmt}.json'
        data = read(path, f'{season}-{fmt}.json')
        require((data['season'], data['date'], data['format']) == (season, day, fmt)
                and data['generatedAt'] == index['generatedAt'], f'Mixed snapshots for {s}/{mode}')
        rows = data['pokemon']
        ranks = catalog.unique((v['position'], v['showdownId']) for v in ranking['rankings'][season][fmt])
        actual = catalog.unique((row['position'], vgcpastes.token(k)) for k, row in rows.items())
        require(len(rows) == ranking['counts'][season][fmt] and actual == ranks,
                f'Incomplete or inconsistent rankings: {s}/{mode}')
        yield s, mode, dict(provider='championsbattledata', url=BASE + path, as_of=as_of,
                            version=index['dataVersion']), rows


def nature_entry(conv, value, pct, up, down):
    require(value in vgcpastes.NATURES, f'Unknown nature: {value}')
    key = vgcpastes.NATURES[value]
    nature = conv.core['natures'][key]
    labels = {None: '', 1: 'Attack', 2: 'Defense', 3: 'Sp. Atk', 4: 'Sp. Def', 5: 'Speed'}
    require((up, down) == (labels[nature['increased_stat']], labels[nature['decreased_stat']]),
            f'Conflicting nature modifiers: {value}')
    return dict(id=key, pct=pct)


def convert(conv, rows):
    """Map to the same battle keys used by the teams package. Arrays retain source rank."""
    def identify(group, name):
        key = vgcpastes.token(name)
        require(key in conv.ids[group], f'Unmapped {group}: {name}')
        return conv.ids[group][key]

    def series(row, key, width):
        values = row[key]
        require(all(len(v) == width for v in values) and
                [v[-1] for v in values] == list(range(1, len(values)+1)), f'Invalid {key} order')
        return values

    result = {}
    for name, row in sorted(rows.items(), key=lambda item: item[1]['position']):
        key = identify('forms', name)
        require(key not in result, f'Duplicate form: {key}')
        mon = dict(rank=row['position'])
        for field, raw in [('moves', 'move'), ('items', 'held_item'), ('abilities', 'ability')]:
            mon[field] = [dict(id=identify(field, value), pct=pct) for value, pct, _ in series(row, raw, 3)]
        mon['natures'] = [nature_entry(conv, value, pct, up, down)
                          for value, pct, up, down, _ in series(row, 'stat_alignment', 5)]
        mon['teammates'] = [identify('forms', value) for value, _ in series(row, 'teammate', 2)]
        mon['spreads'] = [dict(sp=v[1:7], pct=v[0]) for v in series(row, 'stat_points', 8)]
        result[key] = mon
    return result


def percent(x):
    return type(x) in (int, float) and 0 <= x <= 100


def validate(conv, data, spec):
    require(len(data) == spec['count'], f"Expected {spec['count']} Pokémon, got {len(data)}")
    issues = []
    for rank, (form, mon) in enumerate(data.items(), 1):
        require(form in conv.core['learnsets'] and type(mon['rank']) is int and mon['rank'] == rank
                and ('usage_pct' not in mon or percent(mon['usage_pct'])), f'Bad form or rank: {form}')
        for field, group in FIELDS.items():
            values = mon[field]
            ids = [r['id'] for r in values]
            require(0 < len(values) <= 10 and len(set(ids)) == len(ids) and
                    all(percent(v['pct']) for v in values), f'Invalid {field} for {form}')
            valid = vgcpastes.NATURES.values() if group is None else conv.ids[group].values()
            require(all(a['pct'] >= b['pct'] for a, b in zip(values, values[1:])), f'Unsorted {field}: {form}')
            require(all(type(x) is int and x in valid for x in ids), f'Unknown ID in {field} for {form}')
        require(0 < len(mon['teammates']) <= 10 and len(set(mon['teammates'])) == len(mon['teammates'])
                and set(mon['teammates']) <= data.keys(), f'Invalid teammates: {form}')
        require(0 < len(mon['spreads']) <= 10, f'Missing spreads: {form}')
        for row in mon['spreads']:
            sp = row['sp']
            require(len(sp) == 6 and all(type(x) is int and 0 <= x <= conv.stats['sp_per_stat'] for x in sp)
                    and sum(sp) <= conv.stats['sp_total'] and percent(row['pct']), f'Invalid spread: {form}')
        for val in mon['moves']:
            if val['id'] not in conv.core['learnsets'][form]:
                issues.append(dict(form=form, move=val['id'], reason='not_in_current_learnset'))
    return issues


def encode_group(data):
    return ('{\n' + ',\n'.join('  ' + json.dumps(k) + ': ' + json.dumps(v, ensure_ascii=False,
            separators=(',', ':'), allow_nan=False) for k,v in data.items()) + '\n}\n').encode()


def summary(conv, data, source, spec, mode, path, raw):
    issues = validate(conv, data, spec)
    baseline = spec['modes'][mode]
    first = next(iter(data))
    move = data[first]['moves'][0]
    matches = (first == conv.ids['forms'][vgcpastes.token(baseline['first'])] and
               move['id'] == conv.ids['moves'][vgcpastes.token(baseline['move'])] and
               move['pct'] == baseline['pct'])
    stamp = date.fromisoformat(source['as_of'])
    require(stamp >= date.fromisoformat(spec['start']), 'Snapshot predates season')
    key = path.split('/')[2]
    url = BASE + f'meta/M{int(key[1:])}/{stamp:%d_%m_%Y}/{mode.title()}.json'
    require(source['provider'] == 'championsbattledata' and source['url'] == url
            and re.fullmatch(r'[0-9]+', source['version']), 'Inconsistent source metadata')
    warnings, known = [], []
    for issue in issues:
        version = KNOWN_REMOVALS.get((key, mode, issue['form'], issue['move']))
        if version and issue['reason'] == 'not_in_current_learnset':
            known.append(dict(issue, reason='move_removed', version=version))
        else:
            warnings.append(issue)
    entry = dict(file=path, count=len(data), sha256=sha256(raw).hexdigest(), source=source,
                 zone_reference={**baseline, 'as_of': spec['reference_date'], 'leader_and_move_match': matches},
                 warnings=warnings)
    if known:
        entry['known_differences'] = known
    return entry


def verify(conv, ref, index, pending, pairs, *, full):
    require(index['schema'] == 2 and index['core'] == catalog.load('manifest.json')['version'],
            'Core version changed. Refresh all ranked data')
    actual = {(s, m) for s, spec in index['seasons'].items() for m in spec['modes']}
    require(set(pairs) <= actual and actual <= {(s, m) for s in ref for m in MODES},
            'Missing or unknown ranked groups')
    if full:
        require(actual == {(s, m) for s in ref for m in MODES}, 'Incomplete set of ranked seasons')
    for s, mode in sorted(actual):
        season = index['seasons'][s]
        reg = ref[s]['regulation']
        require(season['regulation'] == reg and season['start'] == ref[s]['start'], f'Bad season {s}')
        entry = season['modes'][mode]
        path = f'meta/{reg}/{s}/{mode}.json'
        raw = pending[path] if path in pending else (catalog.ROOT / path).read_bytes()
        data = json.loads(raw, object_pairs_hook=catalog.unique)
        require(entry == summary(conv, data, entry['source'], ref[s], mode, path, raw),
                f'Stale or damaged group: {s}/{mode}')


def prepare(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--season', action='append', type=season_key, default=[], help='e.g. M-9, repeatable')
    parser.add_argument('--reg', action='append', type=regulation_key, default=[], help='e.g. M-D, repeatable')
    parser.add_argument('--mode', action='append', choices=MODES, default=[])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--check', action='store_true', help='Verify the installed local dataset offline')
    choice.add_argument('--from-dir', type=Path, help='Import a local Battle Data snapshot directory')
    parser.add_argument('--dry-run', action='store_true', help='Validate without changing the DB')
    args = parser.parse_args(argv)
    ref = catalog.load(REFERENCE)['seasons']
    pairs = select(ref, args.season, args.reg, args.mode)
    full = not (args.season or args.reg or args.mode)
    conv = vgcpastes.Converter()
    path = catalog.ROOT / MANIFEST
    pending = {}
    existing = read_json(path) if path.exists() else None
    if args.check:
        require(existing, 'Missing ranked data. Run scripts/update_meta.py first')
    if args.check or (existing and not full):
        index = existing
    else:
        index = dict(schema=2, core=catalog.load('manifest.json')['version'], seasons={})
    if not args.check:
        feeds = ranked(pairs, args.from_dir, full=full)
        for s, mode, source, rows in feeds:
            spec = ref[s]
            reg = spec['regulation']
            season = index['seasons'].setdefault(s, dict(regulation=reg, start=spec['start'], modes={}))
            name = f'meta/{reg}/{s}/{mode}.json'
            if existing:
                old = existing['seasons'].get(s, {}).get('modes', {}).get(mode)
                require(not old or old['source']['as_of'] <= source['as_of'], f'Stale snapshot: {s}/{mode}')
            data = convert(conv, rows)
            raw = encode_group(data)
            season['modes'][mode] = summary(conv, data, source, spec, mode, name, raw)
            pending[name] = raw
    verify(conv, ref, index, pending, pairs, full=full)
    total = 0
    for s, mode in pairs:
        season = index['seasons'][s]
        e = season['modes'][mode]
        total += e['count']
        print(s, season['regulation'], mode, e['count'], e['source']['provider'], e['source']['as_of'],
              'warnings', len(e['warnings']), 'known differences', len(e.get('known_differences', [])))
    print(f'{len(pairs)} groups, {total} ranked records')
    if not args.check and not args.dry_run:
        pending[MANIFEST] = encoded(index)
        return {catalog.ROOT / k: raw for k, raw in pending.items()}
    return {}


def main():
    write_all(prepare())


if __name__ == '__main__':
    main()
