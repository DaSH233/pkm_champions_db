"""Rolling prerelease metadata. Archive bytes are built by build_db.py."""
from copy import deepcopy
from hashlib import sha256
import json
import re
import subprocess
import sys

import download
from scripts import publish_guard as guard, release_gate as gate


def next_version(previous, current):
    if '-r' in current:
        game, revision = previous.split('-r')
        if game != current.split('-r')[0]:
            return current
        return f'{game}-r{int(revision) + 1}'
    major_minor, patch = previous.rsplit('.', 1)
    return f'{major_minor}.{int(patch) + 1}'


def manifest(index, stable, count, commit, prior=None):
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Invalid snapshot commit')
    result = deepcopy(index)
    base = next_version(stable['bundle'], index['bundle'])
    bundle = gate.snapshot_version(base, count)
    suffix = bundle.removeprefix(base)
    result.update(channel='snapshot', bundle=bundle, base_version=stable['bundle'], commit=commit)
    packages = result['packages']
    earlier = prior['packages'] if prior and prior['base_version'] == stable['bundle'] else {}
    if earlier:
        last_run = int(prior['bundle'].partition('-dev.')[2])
        if int(count) < last_run or (int(count) == last_run and prior['commit'] != commit):
            raise ValueError('Snapshot run number would regress or reuse a published version')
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
        return False
    args = ['--title', 'Champions DB ' + index['bundle'], '--notes-file', str(notes), '--prerelease', '--latest=false']
    assets = [str(dist / name / (name + '.zip')) for name in sorted(download.PACKAGES)]
    path = str(dist / 'manifest.json')
    if prior is None:
        run('gh', 'release', 'create', 'snapshot', '--target', commit, *args, *assets, path)
        return True
    # Re-upload all files on retry, including any interrupted uploads.
    run('gh', 'release', 'upload', 'snapshot', '--clobber', *assets)
    run('gh', 'api', '--method', 'PATCH', 'repos/{owner}/{repo}/git/refs/tags/snapshot',
        '-f', 'sha=' + commit, '-F', 'force=true')
    run('gh', 'release', 'edit', 'snapshot', *args)
    # Consumers only switch locks once all three archives match this index.
    run('gh', 'release', 'upload', 'snapshot', '--clobber', path)
    return True


def generate(root, dist, run, build, *, upload, inputs, force=False):
    tag = run('git', 'describe', '--tags', '--abbrev=0', '--match', 'bundle-v*-r*', 'HEAD^')
    commit = run('git', 'rev-parse', 'HEAD')
    stable = json.loads(run('git', 'show', f'{tag}:versions/{tag[8:]}.json'))
    download.validate(stable)
    if tag != 'bundle-v' + stable['bundle']:
        raise ValueError('Stable index/tag mismatch')
    # An offline preview has no authority to allocate a published number.
    count = None if upload else run('git', 'rev-list', '--count', tag + '..HEAD')
    prior = None
    if upload:
        inputs = gate.digest([inputs, stable, sha256((root / 'scripts/build_db.py').read_bytes()).hexdigest(),
                              sha256((root / 'scripts/db_snapshot.py').read_bytes()).hexdigest()])
        last_inputs, last_content = gate.baseline()
        if not force and inputs == last_inputs:
            print('Snapshot inputs unchanged. Skipping build.')
            return
        entry = gate.api("releases/tags/snapshot")
        count = guard.next_number(entry, "Champions DB")
        if entry:
            if not entry['prerelease'] or entry['draft']:
                raise ValueError('Expected a public snapshot prerelease')
            # A failed --clobber can leave the release without its previous manifest.
            prior = {}
            if any(a['name'] == 'manifest.json' and a['state'] == 'uploaded' for a in entry['assets']):
                prior = json.loads(run('gh', 'release', 'download', 'snapshot',
                                       '--pattern', 'manifest.json', '--output', '-'))
    built = build(dist, initial=True)
    index = manifest(built, stable, count, commit, prior)
    path = dist / 'manifest.json'
    path.write_bytes(download.encoded(index))
    notes = dist / 'snapshot.md'
    lines = [f"Snapshot {index['bundle']}", '', f"Base: {tag}", f"Commit: {commit}", '']
    lines.extend(f"- {name}: {entry['version']}" for name, entry in sorted(index['packages'].items()))
    notes.write_text('\n'.join(lines) + '\n', encoding='utf8')
    assets = [dist / name / (name + '.zip') for name in sorted(download.PACKAGES)]
    subprocess.run([sys.executable, '-B', root / '.githooks/privacy.py', 'files', *assets, path, notes], check=True)
    if upload:
        # Build number and commit change for every push, even for identical data.
        versions = {name: item['version'] for name, item in built['packages'].items()}
        content = gate.digest([gate.payload(assets), versions, stable, built['schema']])
        if content == last_content:
            print('Snapshot payload unchanged. Skipping publication.')
        else:
            guard.check_head(commit, False)
            guard.check_snapshot(entry, commit)
            if not publish(run, dist, index, notes, prior):
                raise ValueError("dev changed during build")
            guard.readback("snapshot", commit, [*assets, path])
            gate.record(inputs, content, expected=commit)
