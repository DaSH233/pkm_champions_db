"""Refresh local ranked statistics and team pools in one validated update."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import update_meta, update_teams


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reg', action='append', default=[], help='e.g. M-D (repeatable)')
    parser.add_argument('--check', action='store_true', help='Verify both datasets offline')
    parser.add_argument('--dry-run', action='store_true', help='Fetch and validate without writing')
    args = parser.parse_args(argv)
    if args.check and args.reg:
        parser.error('--check verifies the full DB. Use --reg for online updates')
    flags = [arg for reg in args.reg for arg in ('--reg', reg)]
    if args.check:
        flags.append('--check')
    if args.dry_run:
        flags.append('--dry-run')
    stats = update_meta.prepare(flags)
    teams = update_teams.prepare(flags)
    if stats.keys() & teams.keys():
        raise ValueError('Overlapping update paths')
    if not args.dry_run and not args.check:
        update_teams.write_all(stats | teams)


if __name__ == '__main__':
    main()
