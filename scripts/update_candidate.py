"""Internal worker. Only run inside the private copy created by update_data."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from scripts import catalog, derive, locales, build_db as release, rules, update_meta, update_teams
from scripts.catalog import ROOT, load, require
from scripts.collectors import catalogs, update_champions_icons


INPUTS = {
    'pokemon': r'pokemon/(dex|game_to_battle)\.json|battle/forms\.json|sources/ability_changes\.json',
    'tables': r'sources/(moves\.tsv|abilities\.tsv|held_items\.json)|battle/(types|typechart|natures)\.json',
    'icons': r'icons/(items/[1-9]\d*\.png|types/(MST_SV\.webp|SOURCE\.txt)|pokemon/(manifest\.tsv|(normal|shiny)/Champions_[^/\\]+_Sprite\.png))',
    'rules': r'battle/rules/(?!manifest\.json)[a-zA-Z0-9_-]+\.(json|lua)',
    'effects': r'battle/(effects/(abilities|items|moves|move_parameters)|interactions|mechanics|parameter_protocol)\.json',
    'showdown': r'sources/showdown\.json',
    'meta': r'meta/season_catalog\.json',
}


def manual(folder, groups):
    settings = {}
    if not folder:
        return settings
    directory = Path(folder)
    paths = list(directory.rglob('*'))
    require(any(p.is_file() for p in paths), f'Empty input: {directory}')
    for p in paths:
        require(not p.is_symlink(), f'Unexpected symlink: {p}')
        if p.is_dir():
            continue
        name = p.relative_to(directory).as_posix()
        if name == 'update.json':
            settings = load(p)
            allowed = {'game', 'text_catalog_sha256', 'revision', 'learnset_format', 'default_season',
                       'core', 'text', 'bundle', 'icons', 'teams', 'rules', 'reason'}
            require(isinstance(settings, dict) and settings.keys() <= allowed, 'Unknown update.json field')
            continue
        target = ROOT / name
        reference = name.startswith('tests/reference/') and target.is_file()
        require(reference or any(re.fullmatch(INPUTS.get(g, r'(?!)'), name) for g in groups),
                f'Unsupported or unselected input: {name}')
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(p.read_bytes())
        print('Manual review:', name)
    return settings


def settings_for(lock, options, groups):
    for key, group in [('game', 'text'), ('text_catalog_sha256', 'text'), ('default_season', 'rules'),
                       ('revision', 'showdown'), ('learnset_format', 'showdown'), ('reason', 'pokemon')]:
        if key in options:
            require(group in groups, f'{key} requires --only {group}')
    if 'game' in options and options['game'] != lock['game']:
        require('text_catalog_sha256' in options, 'Changing game requires a reviewed text_catalog_sha256')
    for key in ('game', 'text_catalog_sha256', 'default_season'):
        if key in options:
            lock[key] = options[key]
    for key in ('revision', 'learnset_format'):
        if key in options:
            lock['showdown'][key] = options[key]
    config = load('release.json')
    for key in config.keys() & options.keys():
        config[key] = options[key]
    derive.save(ROOT / 'release.json', config)
    if 'reason' in options:
        subprocess.run([sys.executable, '-B', 'scripts/derive.py', '--record-ids', config['bundle'],
                        '--reason', options['reason']], check=True)
    if 'rules' in groups:
        packs = {k: v for k, v in catalog.packs().items() if 'extends' not in v}
        lock['seasons'] = {k: {a: b for a, b in v.items() if a != 'allow'} for k, v in sorted(packs.items())}
        lock['allow_sha256'] = {k: catalog.digest(catalog.source_allow(packs[k]['allow'])) for k in sorted(packs)}
    derive.save(derive.LOCK, lock)


def profiles():
    mapping = load('pokemon/game_to_battle.json')
    forms = load('battle/forms.json')
    revised = {}
    for raw, row in load('sources/showdown.json')['profiles'].items():
        key = mapping.get(raw)
        require(key, f'Review unmapped game form: {raw}')
        profile = dict(row, ability_ids={k: int(v) for k, v in row['ability_ids'].items()})
        require(revised.setdefault(key, profile) == profile, f'SPLIT_REVIEW: {raw} -> {key}')
    if any(forms.get(k) != v for k, v in revised.items()):
        forms.update(revised)
        derive.save(ROOT / 'battle/forms.json', forms)


def upstream(directory, script, path):
    raw = subprocess.check_output(['bun', f'scripts/{script}.ts', directory])
    if json.loads(raw, object_pairs_hook=catalog.unique) != load(path):
        Path(path).write_bytes(raw)


def rebuild(args, tmp):
    groups = args['groups']
    lock, _ = derive.inputs()
    opts = manual(args['input'], groups)
    if {'game', 'text_catalog_sha256'}.intersection(opts):
        require(args['game_package'] or args['game_dir'] or args['text_export'], 'Changing game requires a new text export')
    settings_for(lock, opts, groups)
    folder = catalogs.collect(args, tmp)
    checkout = args['showdown_dir']
    if 'showdown' in groups:
        if checkout:
            upstream(checkout, 'showdown', 'sources/showdown.json')
        profiles()
    derive.generate(write=True, refresh=True)
    if 'effects' in groups:
        if checkout:
            upstream(checkout, 'move_effects', 'battle/effects/moves.json')
        lock = load(derive.LOCK)
        lock['move_effects_sha256'] = sha256(release.read('battle/effects/moves.json')).hexdigest()
        derive.save(derive.LOCK, lock)
    if folder and 'text' in groups:
        locales.generate(folder, write=True)
    release.refresh_core(opts.get('core', load('manifest.json')['version']))
    version = opts.get('rules', load(rules.MANIFEST)['version'])
    rules.MANIFEST.write_text(json.dumps(rules.build(version), indent=2) + '\n', encoding='utf-8')


def refresh_pools(args):
    for group, module in [('teams', update_teams), ('meta', update_meta)]:
        if group not in args['groups']:
            continue
        mirror = args[group + '_dir']
        flags = [v for reg in args['reg'] for v in ('--reg', reg)]
        for option in (['source'] if group == 'teams' else ['season', 'mode']):
            flags.extend(v for item in args[option] for v in ('--' + option, item))
        if mirror:
            flags.extend(['--from-dir', mirror])
        elif args['offline']:
            if group == 'meta':
                if not Path(update_meta.MANIFEST).exists():
                    require(args['all'], 'Missing ranked data. Provide --meta-dir or fetch --only meta')
                    print('meta: skipped (no local snapshots)')
                continue
            flags = ['--offline']
        update_teams.write_all(module.prepare(flags))


def verify(groups, all_groups):
    release.sources()
    for path in Path('icons').rglob('*.png'):
        require(update_champions_icons.is_valid_png(path.read_bytes()), f'Invalid PNG: {path}')
    image = Path('icons/types/MST_SV.webp').read_bytes()
    require(image.startswith(b'RIFF') and image[8:12] == b'WEBP', 'Invalid type sprite')
    subprocess.run([sys.executable, '-B', 'tests/test_accuracy.py'], check=True)
    if 'meta' in groups:
        if not Path(update_meta.MANIFEST).exists() and all_groups:
            print('No local ranked data to verify')
        else:
            update_meta.prepare(['--check'])


def main():
    args = json.load(sys.stdin)
    tmp = ROOT / 'work'
    require(tmp.is_dir() and (tmp / 'candidate').is_file(), 'Use scripts/update_data.py')
    groups = args['groups']
    if not args['check']:
        if set(groups) - {'teams', 'meta'} or args['input']:
            rebuild(args, tmp)
        refresh_pools(args)
    verify(groups, args['all'])


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(f'Update failed: {exc}')
