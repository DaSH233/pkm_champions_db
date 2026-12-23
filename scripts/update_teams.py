"""Refresh singles and doubles pools, or rebuild them offline from the pinned packs."""
import argparse
from http.client import IncompleteRead, RemoteDisconnected
import json
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import download
from scripts import battleteamtrace, catalog, pokemonchamp, team_pool, vgcpastes as vgc
from scripts.catalog import require


def fetch(read, selected, previous):
    index = json.loads(read('index.json'), object_pairs_hook=catalog.unique)
    require(index['api_version'] == 1 and index['kind'] == 'teams', 'Unexpected upstream index')
    entries = catalog.unique((r['reg'], r) for r in index['repos']
                             if r['id'].startswith('champions-') and re.fullmatch('m[a-z]', r['reg']))
    wanted = selected or entries.keys()
    if not selected:
        require(previous.keys() <= entries.keys(), 'An existing regulation disappeared upstream')
    require(set(wanted) <= entries.keys(), f'Unknown regulations: {set(wanted) - entries.keys()}')
    packs = previous.copy()
    for reg in sorted(wanted):
        packs[reg] = entries[reg], read(f'champions-{reg}.json.gz')
    require({'ma', 'mb', 'mc', 'md'} <= packs.keys(), 'Run a full update first')
    return packs


def write_all(files):
    """Validate all packs before staging writes. Roll back on a failed replacement."""
    changed = {}
    for path, data in files.items():
        before = path.read_bytes() if path.exists() else None
        if before != data:
            changed[path] = (before, data)
    if not changed:
        return
    with tempfile.TemporaryDirectory(dir=catalog.ROOT) as tmp:
        pending = {}
        for i, (path, (_, data)) in enumerate(changed.items()):
            path.parent.mkdir(parents=True, exist_ok=True)
            pending[path] = Path(tmp) / str(i)
            pending[path].write_bytes(data)
        written = []
        try:
            for path, staged in pending.items():
                staged.replace(path)
                written.append(path)
        except BaseException:
            for path in reversed(written):
                old = changed[path][0]
                if old is None:
                    path.unlink()
                else:
                    path.write_bytes(old)
            raise


def reader(name, base, directory):
    def read(path):
        if directory:
            local = directory / name
            if name == 'vgcpastes' and not local.is_dir():
                local = directory  # original single-source mirror
            file = local / path
            if path.endswith('/'):
                file = file / 'index.html'
            return file.read_bytes()
        if name != 'vgcpastes':
            time.sleep(0.4)
        if name == 'pokemonchamp':
            req = Request(base + path, headers=pokemonchamp.HEADERS)
            for attempt in range(3):
                try:
                    return download.read_url(req, vgc.MAX_PACK)
                except (URLError, TimeoutError, IncompleteRead, RemoteDisconnected) as exc:
                    if attempt == 2 or isinstance(exc, HTTPError) and exc.code not in (502, 503, 504):
                        raise
                    time.sleep(2 ** (attempt + 1))
        return download.read_url(base + path, vgc.MAX_PACK)
    return read


def refresh(packs, web, selected, sources, directory):
    if 'vgcpastes' in sources:
        packs = fetch(reader('vgcpastes', vgc.BASE, directory), selected, packs)
    for name, site in [('battleteamtrace', battleteamtrace), ('pokemonchamp', pokemonchamp)]:
        if name not in sources:
            continue
        read = reader(name, site.BASE, directory)
        if name == 'pokemonchamp':
            try:
                updates = site.fetch(read, selected, web[name])
            except (URLError, TimeoutError, IncompleteRead, RemoteDisconnected) as exc:
                if directory or len(sources) == 1 or not web[name]:
                    raise
                print(f'WARNING: pokemonchamp unavailable ({exc}), kept previous snapshot', file=sys.stderr)
                continue
        else:
            updates = site.fetch(read, selected)
            require((web[name].keys() & (selected or web[name].keys())) <= updates.keys(),
                    'An existing BattleTeamTrace regulation disappeared')
        if not updates:
            print(f'{name}: no published teams for {sorted(selected)}', file=sys.stderr)
            require(len(sources) > 1, 'No matching source regulation')
        for reg, rows in updates.items():
            old_modes = {r['mode'] for r in web[name].get(reg, [])} & set(team_pool.MODES)
            require(old_modes <= {r['mode'] for r in rows}, f'Missing battle format: {name}/{reg}')
        web[name] = web[name] | updates
    return packs, web


def prepare(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--from-dir', type=Path, help='Read a local mirror (see RELEASING.md)')
    mode.add_argument('--offline', action='store_true', help='Regenerate from the committed snapshots')
    mode.add_argument('--check', action='store_true', help='Verify installed teams offline without writing')
    parser.add_argument('--source', choices=team_pool.SOURCES, action='append', help='Repeat to select sources')
    parser.add_argument('--reg', action='append', default=[], help='Update one regulation, e.g. M-D (repeatable)')
    parser.add_argument('--dry-run', action='store_true', help='Validate and print counts without writing')
    args = parser.parse_args(argv)
    if (args.reg or args.source) and (args.check or args.offline):
        parser.error('--reg and --source are for fetching new data only')
    selected = {s.lower().replace('-', '') for s in args.reg}
    if any(not re.fullmatch('m[a-z]', key) for key in selected):
        parser.error('Expected a regulation like M-D')
    output = {}
    if args.check:
        files = team_pool.verified_files()
    else:
        packs, web = vgc.snapshot(), team_pool.snapshots()
        if not args.offline:
            sources = args.source or team_pool.SOURCES
            if not args.source and args.from_dir and (args.from_dir / 'index.json').exists():
                sources = ['vgcpastes']
            packs, web = refresh(packs, web, selected, set(sources), args.from_dir)
        files = team_pool.build(packs, web)
        if not args.dry_run:
            # Offline rebuilds consume the original snapshots. Recompressing them
            # can change gzip headers and deflate bytes across platforms.
            if not args.offline:
                entries = [packs[k][0] for k in sorted(packs)]
                output = {vgc.SOURCE / m['file']: blob for m, blob in packs.values()}
                output[vgc.SOURCE / 'index.json'] = download.encoded(dict(api_version=1, kind='teams', repos=entries))
                output.update(team_pool.archive(name, data) for name, data in web.items())
            output.update({catalog.ROOT / path: data for path, data in files.items()})
    index = json.loads(files['teams/manifest.json'])
    club = index['sources']['pokemonchamp']
    print('pokemonchamp snapshot:', club['total'], 'unverified:', sum(map(len, club['unverified'].values())))
    for entry in index['seasons'].values():
        for mode_name, stats in entry['modes'].items():
            print(entry['format'], mode_name, stats['count'],
                  {name: v['added'] for name, v in stats['sources'].items()})
    return output


def main():
    write_all(prepare())


if __name__ == '__main__':
    main()
