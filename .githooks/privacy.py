"""Offline privacy checks for Git and release archives. Requires Python 3.9+."""
import argparse
import gzip
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

NOREPLY = re.compile(rb'(?:[a-z0-9+_.\[\]-]+@users\.noreply\.github\.com|noreply@github\.com)', re.I)
HOME = re.compile(rb'(?:/(?:Users|home)/|[a-z]:[\\/]+Users[\\/]+|/private/var/folders/|/var/folders/)[\w.~-]+', re.I)
SECRET = re.compile(
    rb'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|(?:github_pat_|gh[pousr]_|glpat-|'
    rb'xox[baprs]-|\bsk-)[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}|'
    rb'://[^/\s:@]{1,64}:[^\s/@]{2,128}@')
ASSIGNMENT = re.compile(
    rb"""(?i)\b(?:passw(?:or)?d|api[_-]?key|access[_-]?token|client[_-]?secret|secret[_-]?key|token)"""
    rb"""['"]?\s*[:=]\s*(?:['"][^'"\r\n]{8,}['"]|[A-Za-z0-9_+/-]{16,}\s*$)""", re.M)
EMAIL = re.compile(rb'(?<![\w.+%-])[\w.+%-]{1,64}@[\w.-]{1,190}\.[a-zA-Z]{2,}\b')
PRIVATE_FILE = re.compile(r'(^|[/!])(?:\.env(?:\..+)?|id_(?:rsa|ed25519)|.*\.(?:p12|pfx|key|pem|pyc|pdb|bundle))$', re.I)
LIMIT = 128 * 1024 * 1024


class Violation(Exception):
    pass


def identity(line, where):
    match = re.search(rb'<([^<>]*)> -?\d+ [+-]\d{4}$', line)
    if not match or not NOREPLY.fullmatch(match[1]):
        raise Violation(f'{where}: use your GitHub noreply email')


def inspect(name, data):
    if 'teams/' in name or name.startswith('sources/'):
        data = re.sub(rb'"(?:player|owner)"\s*:\s*"(?:[^"\\]|\\.)*"', b'""', data)
    binary = b'\0' in data[:4096]

    def reject(reason, pos):
        line = '' if binary else ':' + str(data.count(b'\n', 0, pos) + 1)
        raise Violation(f'{name}{line}: {reason}')

    lower = data.lower()
    if any(key in lower for key in (b'/users/', b'/home/', b'\\users\\', b'/var/folders/')):
        match = HOME.search(data)
        if match:
            reject('local path', match.start())
    if any(key in data for key in (b'-----BEGIN', b'github_pat_', b'gh', b'glpat-', b'xox', b'sk-', b'AKIA', b'://')):
        match = SECRET.search(data)
        if match:
            reject('possible credential', match.start())
    if any(key in lower for key in (b'passw', b'api', b'token', b'secret')):
        match = ASSIGNMENT.search(data)
        if match:
            reject('credential assignment', match.start())
    if binary:
        if any(p.encode('utf-16le') in data for p in ('/Users/', '/home/', '\\Users\\')):
            reject('local path', 0)
        return
    if b'@' not in data:
        return
    # Keep published third-party attribution intact.
    if Path(name).name in ('LICENSE', 'THIRD_PARTY_NOTICES'):
        return
    for match in EMAIL.finditer(data):
        email = match[0].lower()
        if NOREPLY.fullmatch(email) or email.endswith((b'@example.com', b'@example.org', b'@example.invalid')):
            continue
        reject('email address', match.start())


def scan(name, data, depth=0):
    if PRIVATE_FILE.search(name) and not name.endswith(('.example', '.sample', '.template')):
        raise Violation(f'{name}: private file')
    if depth > 4 or len(data) > LIMIT:
        raise Violation(f'{name}: archive exceeds scan limits')
    inspect('file name', os.fsencode(name))
    if data.startswith(b'PK\x03\x04') or name.endswith(('.whl', '.zip', '.aar', '.jar')):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(e.file_size for e in z.infolist()) > LIMIT:
                raise Violation(f'{name}: archive too large')
            inspect(name, z.comment)
            for e in z.infolist():
                inspect(name, e.comment + e.extra)
                scan(name + '!' + e.filename, z.read(e), depth + 1)
    elif data.startswith(b'\x1f\x8b') or name.endswith('.gz'):
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            scan(name + '!gzip', stream.read(LIMIT + 1), depth + 1)
    else:
        inspect(name, data)


def git(*args, data=None):
    return subprocess.check_output(['git', *args], input=data)


def changes(raw):
    # Use the index/commit object IDs even when the working copy has different data.
    fields = iter(raw.split(b'\0'))
    for header in fields:
        if header:
            _, mode, _, oid, _ = header.split()
            name = os.fsdecode(next(fields))
            if mode not in (b'000000', b'160000'):
                yield name, oid


def check_objects(entries):
    with subprocess.Popen(['git', 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as batch:
        for name, oid in dict.fromkeys(entries):
            batch.stdin.write(oid + b'\n')
            batch.stdin.flush()
            _, kind, size = batch.stdout.readline().split()
            if int(size) > LIMIT:
                raise Violation(f'{name}: object too large')
            data = batch.stdout.read(int(size))
            if batch.stdout.read(1) != b'\n':
                raise Violation('Incomplete Git object')
            if kind in (b'commit', b'tag'):
                header, _, message = data.partition(b'\n\n')
                for line in header.splitlines():
                    if line.startswith((b'author ', b'committer ', b'tagger ')):
                        identity(line, name + ' ' + line.split()[0].decode())
                inspect(name, message)
            else:
                scan(name, data)
        batch.stdin.close()
        if batch.wait():
            raise Violation('Cannot read Git objects')


def history(tip, old=None, *, full=False):
    if git('rev-parse', '--is-shallow-repository').strip() == b'true':
        raise Violation('Full Git history required. Run git fetch --unshallow.')
    tags = []
    while git('cat-file', '-t', tip).strip() == b'tag':
        tags.append(('tag ' + tip[:10], tip.encode()))
        tip = git('cat-file', 'tag', tip).splitlines()[0].split()[1].decode()
    args = [tip + "^{commit}"]
    rules = ['.githooks']
    if old and subprocess.run(["git", "rev-parse", "--quiet", "--verify", old + "^{commit}"],
                               stdout=subprocess.DEVNULL).returncode == 0:
        # A changed policy must also cover files that didn't change in this push.
        if git("diff", "--name-only", old, tip, "--", *rules):
            full = True
        else:
            args.append("^" + old)
    if full:
        args.extend(["--branches", "--remotes", "--tags"])
        for row in git("for-each-ref", "--format=%(objecttype) %(objectname) %(refname)", "refs/tags").splitlines():
            kind, oid, ref = row.split(b" ", 2)
            inspect("tag name", ref)
            if kind == b"tag":
                tags.append(("tag " + oid[:10].decode(), oid))
    commits = git('rev-list', *args)
    raw = git('diff-tree', '--stdin', '--root', '-r', '-m', '--no-commit-id', '--no-renames',
              '--raw', '--no-abbrev', '-z', data=commits)
    check_objects(tags + [('commit ' + h[:10].decode(), h) for h in commits.splitlines()] + list(changes(raw)))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode', choices=['staged', 'message', 'push', 'history', 'files'])
    cli.add_argument('files', nargs='*', type=Path)
    args = cli.parse_args()
    if args.mode == 'staged':
        for key in ('GIT_AUTHOR_IDENT', 'GIT_COMMITTER_IDENT'):
            identity(git('var', key).strip(), key)
        check_objects(changes(git('diff', '--cached', '--raw', '--no-abbrev', '--no-renames', '-z')))
    elif args.mode == 'message':
        inspect('commit message', args.files[0].read_bytes())
    elif args.mode == 'push':
        for line in sys.stdin:
            _, tip, ref, base = line.split()
            if ref == "refs/heads/main":
                raise SystemExit("Direct pushes to main are disabled. Open a PR from dev.")
            if tip.strip('0'):
                inspect('ref name', os.fsencode(ref))
                history(tip, base if base.strip('0') else None)
    elif args.mode == 'history':
        history(git("rev-parse", "--verify", "HEAD").decode().strip(), full=True)
    else:
        if not args.files:
            cli.error('expected at least one release file')
        for path in args.files:
            if path.stat().st_size > LIMIT:
                raise Violation('Release file too large')
            scan(path.name, path.read_bytes())


if __name__ == '__main__':
    try:
        main()
    except Violation as error:
        sys.exit(f'Privacy check failed: {error}')
