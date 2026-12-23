"""Compare against the most recent stable bundle."""
from collections import Counter
from hashlib import sha256
import json
import re
from zipfile import ZipFile

import download


def version(value, core=False):
    suffix = r'(?:-r(0|[1-9][0-9]*))?' if core else ''
    match = re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)' + suffix, value)
    if not match:
        raise ValueError(f'Invalid release version {value}')
    return tuple(map(int, match.groups('0')))


def baseline(run, dest):
    pages = json.loads(run('gh', 'api', '--paginate', '--slurp', 'repos/{owner}/{repo}/releases?per_page=100'))
    tags = [r['tag_name'] for page in pages for r in page
            if not r['draft'] and not r['prerelease'] and re.fullmatch(r'bundle-v\d+\.\d+\.\d+', r['tag_name'])]
    if not tags:
        return None
    tag = max(tags, key=lambda t: version(t[8:]))
    folder = dest / tag
    folder.mkdir(parents=True, exist_ok=True)
    run('gh', 'release', 'download', tag, '--dir', str(folder), '--clobber',
        '--pattern', 'versions.json', '--pattern', 'full.zip')
    return verified(folder / 'full.zip', tag[8:])


def verified(path, expected=None):
    index = json.loads(path.with_name('versions.json').read_bytes())
    download.validate(index)
    full = index['packages']['full']
    if (index['bundle'] != full['version'] or (expected and expected != index['bundle'])
            or path.stat().st_size != full['bytes'] or sha256(path.read_bytes()).hexdigest() != full['sha256']):
        raise ValueError('Wrong baseline bundle or digest')
    return index, path


def check(old, new, before, after):
    removed = old['packages'].keys() - new['packages'].keys()
    if removed:
        raise ValueError(f'Missing modules: {sorted(removed)}')
    levels = {}
    for name, entry in new['packages'].items():
        if name not in old['packages']:
            if entry['version'] != '1.0.0':
                raise ValueError(f'New module {name} must start at 1.0.0')
            levels[name] = 1
            continue
        prior = old['packages'][name]
        a, b = (version(p['version'], name == 'core') for p in (prior, entry))
        if b < a or (b == a and prior != entry):
            raise ValueError(f'{name} version decreased or reused with changed contents')
        levels[name] = next((i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]), 3)
    if after['capability'] < before['capability']:
        raise ValueError('Capability decreased')
    if any(before[k] != after[k] for k in ('schema', 'capability', 'validator_sha256')) and levels['rules'] != 0:
        raise ValueError('Incompatible rules require a major version')
    if 'text' in new['packages'] and 'text' not in old['packages'] and levels['full'] != 0:
        raise ValueError('Moving battle/text.json out of core requires a major bundle version')
    if levels['full'] > min(levels.values()):
        raise ValueError('Bundle bump smaller than module bump')


def generate(root, dest, baseline, index):
    current = index['bundle']
    after = json.loads((root / 'battle/rules/manifest.json').read_bytes())
    if baseline:
        old, path = baseline
        with ZipFile(path) as archive:
            before = json.loads(archive.read('battle/rules/manifest.json'))
        check(old, index, before, after)
        if current == old['bundle']:
            return False
    else:
        if current != '1.0.0' or any(entry['version'] != '1.0.0' for name, entry in index['packages'].items()
                                     if name != 'core'):
            raise ValueError('Missing published bundle, initial modules must be 1.0.0')
        version(index['packages']['core']['version'], core=True)
    notes = (root / 'releases' / f'{current}.md').read_text(encoding='utf8').strip()
    breaking = baseline and version(current)[0] != version(old['bundle'])[0]
    if not notes or (breaking and not re.search(r'^## 迁移\s*\n[^#\s]', notes, re.M)):
        raise ValueError('Missing release summary or migration instructions')
    reports = dest / 'reports'
    report = json.loads((reports / 'changes.json').read_bytes())
    report['previous_bundle'] = old['bundle'] if baseline else None
    (reports / 'changes.json').write_bytes(download.encoded(report))

    def change(prior, value):
        return f'{prior} → {value}' if baseline else str(value)

    title = change(report['previous_bundle'], current)
    lines = [f"## DB {title}", '', notes, '', '## 模块与兼容性', '']
    for name, entry in index['packages'].items():
        prior = old['packages'].get(name) if baseline else None
        label = change(prior['version'] if prior else '新增', entry['version'])
        lines.append(f"- [{name} {label}]({entry['url']})")
    schema = change(before['schema'] if baseline else None, after['schema'])
    capability = change(before['capability'] if baseline else None, after['capability'])
    lines += [f"- Rules schema {schema}，Capability {capability}", '']
    if baseline:
        counts = Counter(row['change'] for row in report['changes'])
        lines.append(f"数据字段差异共 {len(report['changes'])} 条，新增 {counts['ADD']}，删除 {counts['REMOVE']}，修改 {counts['REVIEW']}。")
    else:
        lines.append('首次发布，数据量见 changes.md。')
    lines.append('数据报告见 changes.json 和 changes.md。模块依赖与 SHA-256 见 versions.json，按需下载可用 download.py。')
    (reports / 'release.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    return True
