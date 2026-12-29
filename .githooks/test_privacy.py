"""Exercise real commits and pushes against disposable local repositories."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

HOOKS = Path(__file__).resolve().parent
PUBLIC = '123+dev@users.noreply.github.com'
PRIVATE = 'dev' + '@office.invalid'
LOCAL = '/Users/' + 'developer/project'


class Hooks(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Developer')
        self.git('config', 'user.email', PUBLIC)
        shutil.copytree(HOOKS, self.root / '.githooks')
        self.git('config', 'core.hooksPath', '.githooks')

    def git(self, *args, fail=None, **env):
        result = subprocess.run(['git', *args], cwd=self.root, env={**self.env, **env},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(fail, result.stdout)
            self.assertNotIn(PRIVATE, result.stdout)
            self.assertNotIn(LOCAL, result.stdout)
        else:
            self.assertEqual(result.returncode, 0, result.stdout)

    def stage(self, value, name='sample'):
        file = self.root / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(value)
        self.git('add', '--', name)

    def test_identity_and_message(self):
        self.stage('ok')
        for role in ('AUTHOR', 'COMMITTER'):
            self.git('commit', '-m', 'check', fail='noreply', **{'GIT_' + role + '_EMAIL': PRIVATE})
        self.git('commit', '-m', 'accidental ' + PRIVATE, fail='email address')

    def test_only_index_and_player_exemption(self):
        self.stage(LOCAL)
        (self.root / 'sample').write_text('ok')
        self.git('commit', '-m', 'unsafe index', fail='local path')
        self.stage('ok')
        self.stage('{"player":"' + PRIVATE + '","rank":2}', 'teams/singles/ma.json')
        (self.root / 'sample').write_text(LOCAL)
        self.git('commit', '-m', 'safe index')

    def test_credential_and_archive(self):
        self.stage('github_' + 'pat_' + 'x' * 40)
        self.git('commit', '-m', 'unsafe token', fail='credential')
        self.stage('ok')
        nested = io.BytesIO()
        with zipfile.ZipFile(nested, 'w') as z:
            z.writestr('native.so', b'\0' + LOCAL.encode())
        with zipfile.ZipFile(self.root / 'app.aar', 'w') as z:
            z.writestr('classes.jar', nested.getvalue())
        self.git('add', 'app.aar')
        self.git('commit', '-m', 'unsafe path', fail='local path')

    def test_push_checks_middle_commit_even_if_tip_is_clean(self):
        self.git('init', '-q', '--bare', 'remote.git')
        self.git('commit', '--allow-empty', '-m', 'base')
        self.git('push', 'remote.git', 'main', fail="Direct pushes to main")
        self.git('push', 'remote.git', 'main:refs/heads/dev')
        self.stage(LOCAL)
        self.git('commit', '--no-verify', '-m', 'leak')
        self.stage('clean')
        self.git('commit', '-m', 'fixed')
        self.git('push', 'remote.git', 'main:refs/heads/dev', fail='local path')
        self.git('push', 'remote.git', 'main:refs/heads/another', fail='local path')

    def test_push_checks_email_in_earlier_commit(self):
        self.git('init', '-q', '--bare', 'remote.git')
        self.git('commit', '--no-verify', '--allow-empty', '-m', 'first', GIT_AUTHOR_EMAIL=PRIVATE)
        self.git('commit', '--allow-empty', '-m', 'second')
        self.git('push', 'remote.git', 'main:refs/heads/dev', fail='noreply')

    def test_private_files_and_paths(self):
        self.stage('C:' + r'\Users' + r'\developer\work')
        self.git('commit', '-m', 'windows path', fail='local path')
        self.stage(PRIVATE)
        self.git('commit', '-m', 'work email', fail='email address')
        self.stage('ok')
        self.stage('credential', '.env')
        self.git('commit', '-m', 'private file', fail='private file')

    def test_full_audit_includes_unpushed_annotated_tags(self):
        self.git('commit', '--allow-empty', '-m', 'base')
        self.git('tag', '-a', 'bad', '-m', PRIVATE)
        result = subprocess.run([os.sys.executable, '-B', '.githooks/privacy.py', 'history'],
                                cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('email address', result.stderr)
        self.assertNotIn(PRIVATE, result.stderr)

    def test_bad_tagger(self):
        self.git('init', '-q', '--bare', 'remote.git')
        self.git('commit', '--allow-empty', '-m', 'base')
        self.git('tag', '-a', 'v1', '-m', 'version', GIT_COMMITTER_EMAIL=PRIVATE)
        self.git('push', 'remote.git', 'refs/tags/v1', fail='noreply')


if __name__ == '__main__':
    unittest.main()
