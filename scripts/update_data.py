"""Collect, compare and review Champions updates. No publishing or tagging."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import catalog, changes, team_pool, update_meta, update_teams
from scripts.catalog import require

GROUPS = ('pokemon', 'tables', 'showdown', 'text', 'icons', 'rules', 'effects', 'teams', 'meta')
DATA = ('pokemon', 'battle', 'icons', 'sources', 'teams', 'meta', 'tests/reference')
FILES = ('manifest.json', 'sources.lock.json', 'release.json')
CODE = ('download.py', 'tests/test_accuracy.py', 'LICENSE', 'DATA_LICENSE.md', 'THIRD_PARTY_NOTICES')
GAME_GROUPS = ('pokemon', 'tables', 'text', 'icons')
DIRS = ('game_dir', 'text_export', 'wiki_cache', 'tables_dir', 'showdown_dir', 'teams_dir', 'meta_dir', 'input')


def snapshot(root):
    paths = [root / name for name in FILES + CODE]
    for name in (*DATA, 'scripts'):
        directory = root / name
        require(directory.resolve() == directory, f'Unexpected symlink: {directory}')
        for p in directory.rglob('*'):
            require(not p.is_symlink(), f'Unexpected symlink: {p}')
            if not p.is_file() or p.name.startswith('.') or p.suffix in ('.md', '.pyc'):
                continue
            paths.append(p)
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(paths)}


def copy_files(root, files):
    for name, raw in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def hashes(files):
    return {k: sha256(v).hexdigest() for k, v in files.items()}


def review(before, pending, groups, valid):
    require(all(name in FILES or (name.startswith(tuple(s + '/' for s in DATA))
                and Path(name).suffix in {'.json', '.tsv', '.csv', '.png', '.webp', '.txt', '.lua', '.gz'})
                for name in pending), 'Unexpected candidate path')
    return dict(base=catalog.digest(hashes(before)), groups=groups, files=hashes(pending), valid=valid)


def run_worker(root, options):
    (root / 'work').mkdir()
    (root / 'work/candidate').touch()
    result = subprocess.run([sys.executable, '-B', '-m', 'scripts.update_candidate'], cwd=root,
                            input=json.dumps(options), text=True)
    return result.returncode == 0


def approved(directory, digest, before):
    report = catalog.load(directory / 'review.json')
    require(report['valid'] and report['files'] and catalog.digest(report) == digest, 'Approval mismatch')
    folder = directory / 'files'
    pending = {}
    require(folder.is_dir() and not folder.is_symlink(), 'Missing candidate files')
    for p in folder.rglob('*'):
        require(not p.is_symlink(), f'Unexpected symlink: {p}')
        if p.is_file():
            pending[p.relative_to(folder).as_posix()] = p.read_bytes()
    require(review(before, pending, report['groups'], True) == report,
            'Workspace or candidate changed. Regenerate and review again.')
    return pending, report['groups']


def stage(args, before, after, valid):
    require(before.keys() <= after.keys(), 'File removals require manual review')
    pending = {k: v for k, v in after.items() if v != before.get(k)}
    report = review(before, pending, args.groups, valid)
    digest = catalog.digest(report)
    print(f'{len(pending)} changed file(s)', *list(pending)[:25], sep='\n')
    if args.stage or (pending and not args.dry_run and not args.check_updates):
        directory = args.stage or ROOT / 'dist/updates' / digest
        require(not directory.exists(), f'Choose a new --stage directory: {directory}')
        directory.mkdir(parents=True)
        copy_files(directory / 'files', pending)
        (directory / 'review.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print('Review directory:', directory)
        if pending and valid:
            diff = changes.compare(changes.tables(before), changes.tables(after))
            (directory / 'changes.json').write_text(json.dumps(diff, ensure_ascii=False, indent=2) + '\n',
                                                    encoding='utf-8')
            print('Approval SHA-256:', digest)
    require(valid, 'Candidate blocked. Check the errors above. DB unchanged.')
    return int(args.check_updates and bool(pending))


def process(args):
    if args.stage:
        dest = args.stage.resolve()
        require(not dest.exists() and (ROOT not in dest.parents or ROOT / 'dist' in dest.parents),
                'Choose a new review directory under dist/ or outside the repository')
    before = snapshot(ROOT)
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        copy_files(root, before)
        if args.apply:
            pending, groups = approved(args.apply, args.approve, before)
            copy_files(root, pending)
            require(run_worker(root, dict(groups=groups, check=True, all=groups == list(GROUPS))),
                    'Candidate failed validation')
            require(snapshot(ROOT) == before, 'DB changed while validating')
            update_teams.write_all({ROOT / k: v for k, v in pending.items()})
            print(f'Applied {len(pending)} reviewed files locally')
            return 0
        print('Selected:', ', '.join(args.groups), flush=True)
        if not args.check:
            print('Static sources:', ', '.join(k for k in DIRS[:-3] + ('game_package', 'input', 'wiki') if getattr(args, k))
                  or 'locked data only (no external static sources)', flush=True)
            for group in ('teams', 'meta'):
                if group in args.groups:
                    print(group, getattr(args, group + '_dir') or ('local' if args.offline else 'online'), flush=True)
        valid = run_worker(root, vars(args) | {'stage': None})
        if args.check:
            require(valid, 'Local validation failed')
            return 0
        return stage(args, before, snapshot(root), valid)


def dynamic(args):
    flags = [arg for reg in args.reg for arg in ('--reg', reg)]
    if args.dry_run:
        flags.append('--dry-run')
    stats = update_meta.prepare(flags)
    teams = update_teams.prepare(flags)
    require(not stats.keys() & teams.keys(), 'Overlapping update paths')
    if not args.dry_run:
        update_teams.write_all(stats | teams)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--all', action='store_true', help='All datasets, using supplied sources or local locks')
    scope.add_argument('--only', help='Comma-separated selection: ' + ','.join(GROUPS))
    scope.add_argument('--apply', type=Path, help='Apply a previously validated review directory offline')
    parser.add_argument('--approve', help='Full approval SHA-256 from the review step')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Verify local files without fetching')
    mode.add_argument('--check-updates', action='store_true', help='Exit 1 on changes, 2 on validation failure')
    mode.add_argument('--dry-run', action='store_true', help='Compare without writing')
    parser.add_argument('--stage', type=Path, help='New directory for candidate files and review report')
    parser.add_argument('--offline', action='store_true', help='Never fetch remote datasets')
    parser.add_argument('--reg', action='append', default=[], help='Teams/ranked regulation, e.g. M-D (repeatable)')
    parser.add_argument('--source', action='append', choices=team_pool.SOURCES, default=[])
    parser.add_argument('--season', action='append', default=[], help='Ranked season, e.g. M-9')
    parser.add_argument('--mode', action='append', choices=update_meta.MODES, default=[])
    parser.add_argument('--game-package', metavar='APK', help='Local UnityData APK. Defaults to pokemon,tables,text,icons')
    parser.add_argument('--wiki', action='store_true', help='Fetch live 52poke pages for selected collectors')
    for key, description in zip(DIRS, ('Unpacked UnityData', 'Four-language JSON export', 'Cached 52poke HTML',
                                       'Merged Wiki TSVs', 'Trusted pinned Showdown checkout', 'Local team mirror',
                                       'Local ranked mirror', 'Reviewed DB inputs in repository layout')):
        parser.add_argument('--' + key.replace('_', '-'), help=description, metavar='DIR')
    args = parser.parse_args(argv)
    if args.game_package:
        apk = Path(args.game_package).expanduser().resolve()
        if not apk.is_file() or apk.suffix.lower() != '.apk':
            parser.error(f'Expected a local UnityData APK: {apk}')
        args.game_package = str(apk)
    if (args.game_package or args.game_dir) and args.only is None and not args.all:
        args.only = ','.join(GAME_GROUPS)
    external = args.game_package or args.wiki or args.source or args.mode or args.season or any(getattr(args, k) for k in DIRS)
    if args.apply or args.approve is not None:
        if not args.apply or not args.approve or external or args.reg or args.check or args.stage or args.dry_run or args.check_updates:
            parser.error('Use --apply DIR --approve SHA256 alone')
        return process(args)
    if args.check and (args.reg or external or args.stage):
        parser.error('--check verifies only local data')
    if args.dry_run and args.stage:
        parser.error('--dry-run never writes a stage directory')
    if not (args.all or args.only is not None or external or args.stage or args.check_updates or args.offline or args.check):
        return dynamic(args)
    if external and not args.all and args.only is None:
        parser.error('Select --all or --only when supplying sources or filters')
    if args.only is not None:
        args.groups = [s.strip() for s in args.only.split(',')]
        if set(args.groups) - set(GROUPS):
            parser.error('Unknown selection. Choose from ' + ','.join(GROUPS))
    else:
        args.all = True
        args.groups = list(GROUPS)
    if ((args.wiki and (args.offline or args.wiki_cache)) or sum(bool(x) for x in (args.game_package, args.game_dir, args.text_export)) > 1
            or (args.tables_dir and (args.wiki or args.wiki_cache) and not {'icons', 'pokemon'}.intersection(args.groups))):
        parser.error('Conflicting source options')
    game = args.game_package or args.game_dir
    if args.only and not args.check:
        if 'text' in args.groups and not (game or args.text_export):
            parser.error('Updating text requires --game-package, --game-dir or --text-export')
        if 'icons' in args.groups and not (game or args.wiki or args.wiki_cache or args.input):
            parser.error('Updating icons requires game resources or an explicit alternate source')
    if game and (args.wiki or args.wiki_cache) and ('tables' not in args.groups or args.tables_dir):
        parser.error('With game resources, Wiki is only used for table metadata')
    for group, flags in [('teams', args.source), ('meta', args.season or args.mode)]:
        if flags and (group not in args.groups or (args.offline and not getattr(args, group + '_dir'))):
            parser.error(f'{group} filters require a fetch or mirror for that group')
    if args.reg and (not {'teams', 'meta'}.intersection(args.groups) or
                     (args.offline and any(not getattr(args, g + '_dir') for g in ('meta', 'teams') if g in args.groups))):
        parser.error('--reg requires a teams/meta fetch or mirror')
    for flag, groups in {'wiki': {'pokemon', 'tables', 'icons'}, 'wiki_cache': {'pokemon', 'tables', 'icons'},
                         'tables_dir': {'tables'}, 'showdown_dir': {'showdown', 'effects'}, 'teams_dir': {'teams'},
                         'meta_dir': {'meta'}, 'game_dir': set(GAME_GROUPS),
                         'game_package': set(GAME_GROUPS),
                         'text_export': {'pokemon', 'tables', 'text'}}.items():
        if getattr(args, flag) and not groups.intersection(args.groups):
            parser.error(f'--{flag.replace("_", "-")} needs one of {sorted(groups)}')
    for key in DIRS:
        if getattr(args, key):
            p = Path(getattr(args, key)).resolve()
            if not p.is_dir():
                parser.error(f'Missing directory: {p}')
            setattr(args, key, str(p))
    return process(args)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        sys.exit(2)
