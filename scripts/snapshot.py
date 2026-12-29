"""Rolling prerelease metadata. Archive bytes are built by release.py."""
from copy import deepcopy
import json
import re
import subprocess
import sys

import download


def next_version(previous, current):
    if '-r' in current:
        game, revision = previous.split('-r')
        if game != current.split('-r')[0]:
            return current
        return f'{game}-r{int(revision) + 1}'
    major_minor, patch = previous.rsplit('.', 1)
    return f'{major_minor}.{int(patch) + 1}'


def manifest(index, stable, count, commit, prior=None):
    if count < 1 or not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Expected a commit after the stable tag')
    result = deepcopy(index)
    suffix = f'-dev.{count}'
    bundle = next_version(stable['bundle'], index['bundle']) + suffix
    result.update(channel='snapshot', bundle=bundle, base_version=stable['bundle'], commit=commit)
    packages = result['packages']
    earlier = prior['packages'] if prior and prior['base_version'] == stable['bundle'] else {}
    for name, entry in packages.items():
        previous = stable['packages'][name]
        if name == 'full':
            entry['version'] = bundle
        elif entry['sha256'] == previous['sha256']:
            entry['version'] = previous['version']
        elif name in earlier and earlier[name]['sha256'] == entry['sha256']:
            entry['version'] = earlier[name]['version']
        else:
            entry['version'] = next_version(previous['version'], entry['version']) + suffix
        entry['url'] = f'{download.BASE}/download/snapshot/{name}.zip'
    for entry in packages.values():
        if 'requires_core' in entry:
            entry['requires_core'] = packages['core']['version']
    return result


def publish(run, dist, index, notes, prior):
    commit = index['commit']
    if run('gh', 'api', 'repos/{owner}/{repo}/commits/dev', '--jq', '.sha') != commit:
        print('Skipping superseded snapshot')
        return
    args = ['--title', index['bundle'], '--notes-file', str(notes), '--prerelease', '--latest=false']
    assets = [str(dist / name / (name + '.zip')) for name in sorted(download.PACKAGES)]
    path = str(dist / 'manifest.json')
    if prior is None:
        run('gh', 'release', 'create', 'snapshot', '--target', commit, *args, *assets, path)
        return
    # Re-upload all files on retry, including any interrupted uploads.
    run('gh', 'release', 'upload', 'snapshot', '--clobber', *assets)
    run('gh', 'api', '--method', 'PATCH', 'repos/{owner}/{repo}/git/refs/tags/snapshot',
        '-f', 'sha=' + commit, '-F', 'force=true')
    run('gh', 'release', 'edit', 'snapshot', *args)
    # Consumers only switch locks once all three archives match this index.
    run('gh', 'release', 'upload', 'snapshot', '--clobber', path)


def generate(root, dist, run, build, *, upload):
    tag = run('git', 'describe', '--tags', '--abbrev=0', '--match', 'bundle-v*-r*', 'HEAD^')
    commit = run('git', 'rev-parse', 'HEAD')
    stable = json.loads(run('git', 'show', f'{tag}:versions/{tag[8:]}.json'))
    download.validate(stable)
    if tag != 'bundle-v' + stable['bundle']:
        raise ValueError('Stable index/tag mismatch')
    count = int(run('git', 'rev-list', '--count', tag + '..HEAD'))
    prior = None
    if upload:
        releases = json.loads(run('gh', 'api', '--paginate', '--slurp',
                                  'repos/{owner}/{repo}/releases?per_page=100'))
        entry = next((r for page in releases for r in page if r['tag_name'] == 'snapshot'), None)
        if entry:
            if not entry['prerelease'] or entry['draft']:
                raise ValueError('Expected a public snapshot prerelease')
            # A failed --clobber can leave the release without its previous manifest.
            prior = {}
            if any(a['name'] == 'manifest.json' and a['state'] == 'uploaded' for a in entry['assets']):
                prior = json.loads(run('gh', 'release', 'download', 'snapshot',
                                       '--pattern', 'manifest.json', '--output', '-'))
    index = manifest(build(dist, initial=True), stable, count, commit, prior)
    path = dist / 'manifest.json'
    path.write_bytes(download.encoded(index))
    notes = dist / 'snapshot.md'
    lines = [f"Snapshot {index['bundle']}", '', f"Base: {tag}", f"Commit: {commit}", '']
    lines.extend(f"- {name}: {entry['version']}" for name, entry in sorted(index['packages'].items()))
    notes.write_text('\n'.join(lines) + '\n', encoding='utf8')
    assets = [dist / name / (name + '.zip') for name in sorted(download.PACKAGES)]
    subprocess.run([sys.executable, '-B', root / '.githooks/privacy.py', 'files', *assets, path, notes], check=True)
    if upload:
        publish(run, dist, index, notes, prior)
