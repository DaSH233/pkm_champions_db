"""Offline end-to-end tests for collection, review, and application."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import catalog, update_data
from scripts.collectors import catalogs, update_champions_icons as sprites


class Collectors(unittest.TestCase):
    def test_known_conflict_and_unknown_duplicates(self):
        rows = [dict(id='076*', name_en=name, in_text_export='✘') for name in ('Cacophony', 'Air Lock')]
        self.assertEqual(catalogs.ability_rows(rows), [dict(ability_id='076', name_en='Air Lock', in_text_export='✘')])
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            catalogs.ability_rows([dict(id='001'), dict(id='001')])
        with self.assertRaisesRegex(ValueError, 'Review'):
            catalogs.ability_rows([dict(id='077*')])

    def test_move_fields(self):
        result = catalogs.move_rows([dict(id='1', type='一般', category='物理', pp='20', power='—', accuracy='95%')])
        self.assertEqual(result, [dict(move_id='1', type_id='0', category_id='1', max_pp='20', power='', accuracy='95')])

    def test_cached_icons_never_download_or_accept_bad_paths(self):
        html = '<a href="/wiki/File:Champions_0003_Sprite.png"><img src="//media.52poke.com/a.png"></a>'
        entries = sprites.parse_entries(html, sprites.PAGE_URL)
        with patch.object(sprites, 'fetch_bytes') as fetch:
            sprites.update_icons(entries, Path('.'), 1, 1, offline=True)
            with self.assertRaises(ValueError):
                sprites.update_icons([sprites.IconEntry('normal', '../x.png', entries[0].url)], Path('.'), 1, 1, False)
            fetch.assert_not_called()

    def test_unselected_manual_inputs_are_rejected(self):
        from scripts.update_candidate import manual
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'battle').mkdir()
            (folder / 'battle/forms.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'unselected'):
                manual(tmp, ['icons'])

    def test_cli_rejects_conflicting_sources(self):
        for args in [['--offline', '--wiki'], ['--only', 'bad'], ['--dry-run', '--stage', 'x'],
                     ['--only', 'rules', '--text-export', '.'], ['--apply', 'x']]:
            with patch('sys.stderr'), self.assertRaises(SystemExit):
                update_data.main(args)


class Review(unittest.TestCase):
    def test_offline_rebuild_review_and_replay(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base / 'db'
            original = {k: v for k, v in update_data.snapshot(catalog.ROOT).items()
                        if not k.startswith('meta/') or k == 'meta/season_catalog.json'}
            # Same data, different gzip header from the local compressor.
            for name in ('battleteamtrace', 'pokemonchamp'):
                path = f'sources/{name}.json.gz'
                original[path] = gzip.compress(gzip.decompress(original[path]), mtime=1)
            update_data.copy_files(root, original)

            def cli(*args, status=0):
                result = subprocess.run([sys.executable, '-B', 'scripts/update_data.py', *args],
                                        cwd=root, capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                return result.stdout + result.stderr

            self.assertIn('0 changed file(s)', cli('--all', '--offline', '--check-updates'))
            self.assertIn('Missing ranked data', cli('--only', 'meta', '--check', status=2))
            relative = 'battle/rules/lab.json'
            candidate = json.loads(original[relative])
            candidate['definitions'][0]['power'] += 1
            inputs, stage = base / 'inputs', base / 'review'
            update_data.copy_files(inputs, {relative: json.dumps(candidate).encode()})
            args = ['--only', 'rules', '--offline', '--input', inputs]
            cli(*args, '--check-updates', '--stage', stage, status=1)
            self.assertEqual(original, update_data.snapshot(root))
            report = json.loads((stage / 'review.json').read_bytes())
            self.assertEqual(set(report['files']), {relative, 'battle/rules/manifest.json'})
            self.assertTrue(json.loads((stage / 'changes.json').read_bytes()))
            token = catalog.digest(report)
            apply = ['--apply', stage, '--approve', token]
            cli(*apply[:-1], 'wrong', status=2)
            staged = stage / 'files' / relative
            reviewed = staged.read_bytes()
            staged.write_bytes(reviewed + b'\n')
            cli(*apply, status=2)
            staged.write_bytes(reviewed)
            current = root / relative
            current.write_bytes(original[relative] + b'\n')
            cli(*apply, status=2)
            self.assertEqual(current.read_bytes(), original[relative] + b'\n')
            current.write_bytes(original[relative])
            cli(*apply)
            self.assertEqual(current.read_bytes(), reviewed)
            self.assertIn('0 changed file(s)', cli(*args, '--dry-run'))
            current_state = update_data.snapshot(root)
            (inputs / relative).write_text('{}')
            blocked = base / 'blocked'
            cli(*args, '--stage', blocked, status=2)
            invalid = json.loads((blocked / 'review.json').read_bytes())
            self.assertFalse(invalid['valid'])
            cli('--apply', blocked, '--approve', catalog.digest(invalid), status=2)
            self.assertEqual(current_state, update_data.snapshot(root))
