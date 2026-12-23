"""Compare against the most recent stable bundle."""
from collections import Counter
from hashlib import sha256
import json
import re
from zipfile import ZipFile

import download
from scripts.versions import bundle_key, version


def check_index(root, index, *, write=False):
    version = download.bundle_version(index['bundle'])
    path = root / 'versions' / (version + '.json')
    if write and not path.exists():
        path.parent.mkdir(exist_ok=True)
        with path.open('xb') as stream:
            stream.write(download.encoded(index))
    if not path.is_file() or json.loads(path.read_bytes()) != index:
        raise ValueError(f'Commit the exact release index at {path}. Use --check-release --write-index.')


def baseline(run, dest):
    pages = json.loads(run('gh', 'api', '--paginate', '--slurp', 'repos/{owner}/{repo}/releases?per_page=100'))
    tags = [r['tag_name'] for page in pages for r in page
            if not r['draft'] and not r['prerelease'] and re.fullmatch(r'bundle-v\d+\.\d+\.\d+(?:-r[1-9]\d*)?', r['tag_name'])]
    if not tags:
        return None
    tag = max(tags, key=lambda t: bundle_key(t[8:]))
    folder = dest / tag
    folder.mkdir(parents=True, exist_ok=True)
    args = ['gh', 'release', 'download', tag, '--dir', str(folder), '--clobber', '--pattern', 'full.zip']
    if '-r' in tag:
        # The versioned index is committed before pushing the release tag.
        raw = run('gh', 'api', '-H', 'Accept: application/vnd.github.raw+json',
                  'repos/{owner}/{repo}/contents/versions/' + tag[8:] + '.json?ref=main')
        (folder / 'versions.json').write_text(raw + '\n', encoding='utf8')
    else:
        args += ['--pattern', 'versions.json']
    run(*args)
    return verified(folder / 'full.zip', tag[8:])


def verified(path, expected=None):
    index = json.loads(path.with_name('versions.json').read_bytes())
    # The last split release is the baseline for the first unified release.
    if index.get('schema') == 3:
        digest = sha256(download.encoded(index)).hexdigest()
        if digest != 'c7572c98bd29394f46743e7a5337b33427ef2cb5158db62ee438453b9bb0bc05':
            raise ValueError('Expected the published bundle-v2.0.0 baseline')
    else:
        download.validate(index)
    if index['packages'].keys() != download.PACKAGES:
        raise ValueError('Incomplete baseline')
    full = index['packages']['full']
    if (index['bundle'] != full['version'] or (expected and expected != index['bundle'])
            or path.stat().st_size != full['bytes'] or sha256(path.read_bytes()).hexdigest() != full['sha256']):
        raise ValueError('Wrong baseline bundle or digest')
    return index, path


def check(old, new, before, after):
    removed = old['packages'].keys() - new['packages'].keys()
    if removed:
        raise ValueError(f'Missing modules: {sorted(removed)}')
    prior_full = old['packages']['full']['version']
    current = download.bundle_version(new['packages']['full']['version'])
    game, rev = current.split('-r')
    if current == prior_full:
        if old != new:
            raise ValueError('Changed packages require a new full revision')
    else:
        previous_game, _, previous_rev = prior_full.partition('-r')
        expected = int(previous_rev) + 1 if previous_game == game and previous_rev else 1
        if bundle_key(current) <= bundle_key(prior_full) or int(rev) != expected:
            raise ValueError(f'Invalid full version after {prior_full}, expected the next revision')

    for name, entry in new['packages'].items():
        if name == 'full':
            continue
        game_data = name in ('core', 'text')
        value = version(entry['version'], game_data)
        if game_data and entry['version'].split('-')[0] != game:
            raise ValueError(f'{name} must follow the same game version as full')
        if name not in old['packages']:
            if not game_data and entry['version'] != '1.0.0':
                raise ValueError(f'New module {name} must start at 1.0.0')
            continue
        prior = old['packages'][name]
        previous = version(prior['version'], game_data and '-r' in prior['version'])
        # Every release relocates unchanged archives under its own bundle tag.
        changed = any(prior.get(key) != entry.get(key) for key in ('sha256', 'bytes', 'requires_core'))
        if value < previous or (value == previous and changed):
            raise ValueError(f'{name} version decreased or reused with changed contents')
    if after['capability'] < before['capability']:
        raise ValueError('Capability decreased')
    if any(before[k] != after[k] for k in ('schema', 'capability', 'validator_sha256')):
        if version(new['packages']['rules']['version'])[0] <= version(old['packages']['rules']['version'])[0]:
            raise ValueError('Incompatible rules require a major version')


def summary(root, current):
    """Only the requested version's section belongs in a release."""
    text = (root / 'CHANGELOG.md').read_text(encoding='utf8')
    sections = re.split(r'^##[ \t]+(.+?)[ \t]*$', text, flags=re.M)
    matches = [body.strip() for title, body in zip(sections[1::2], sections[2::2]) if title == current]
    if len(matches) != 1 or not matches[0]:
        raise ValueError(f'Expected one nonempty CHANGELOG.md entry for {current}')
    return matches[0]


def generate(root, dest, baseline, index):
    current = download.bundle_version(index['bundle'])
    after = json.loads((root / 'battle/rules/manifest.json').read_bytes())
    if baseline:
        old, path = baseline
        with ZipFile(path) as archive:
            before = json.loads(archive.read('battle/rules/manifest.json'))
        check(old, index, before, after)
        if current == old['bundle']:
            return False
    else:
        if not current.endswith('-r1') or any(entry['version'] != '1.0.0' for name, entry in index['packages'].items()
                                     if name not in ('core', 'text', 'full')):
            raise ValueError('Missing published bundle, initial modules must be 1.0.0')
        for name in ('core', 'text'):
            download.version(index['packages'][name]['version'], game=True)
    notes = summary(root, current)
    breaking = baseline and (old['schema'] != index['schema'] or before['schema'] != after['schema'] or
                             any(version(index['packages'][name]['version'])[0] >
                                 version(old['packages'][name]['version'])[0]
                                 for name in ('rules', 'icons', 'teams')))
    if breaking and not re.search(r'^### 迁移\s*\n[^#\s]', notes, re.M):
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
    lines.append(f'[版本清单与 SHA-256]({download.index_url(current)}) · [下载脚本]({download.RAW}/download.py)')
    lines += ['', '## 许可与来源', '',
              '原创代码及技术文档采用 MIT 许可。第三方游戏文本、图像和队伍等资料按各自来源处理。'
              '每个 ZIP 均包含 LICENSE、DATA_LICENSE.md 和 THIRD_PARTY_NOTICES。']
    (reports / 'release.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    return True
