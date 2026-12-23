"""Synthetic fixtures only. Never check in a game archive or raw bundles."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from zipfile import ZipFile
import zlib

from scripts import update_data
from scripts.collectors import game_icons, game_package as packages

try:
    from PIL import Image, features
except ImportError:
    Image = None


def packed(data):
    encoder = zlib.compressobj(wbits=-15)
    return len(data).to_bytes(4, 'little') + encoder.compress(data) + encoder.flush()


class Package(TestCase):
    def test_selection_and_precedence(self):
        with TemporaryDirectory() as tmp, patch.object(update_data, 'process') as worker:
            path = Path(tmp) / 'renamed.apk'
            path.touch()
            args = ['--game-package', str(path)]
            update_data.main(args)
            options = worker.call_args.args[0]
            self.assertEqual(options.groups, ['pokemon', 'tables', 'text', 'icons'])
            self.assertFalse(options.wiki)
            self.assertEqual(options.game_package, str(path.resolve()))
            update_data.main(['--game-dir', tmp])
            self.assertEqual(worker.call_args.args[0].groups, options.groups)
            update_data.main(args + ['--only', 'text'])
            self.assertEqual(worker.call_args.args[0].groups, ['text'])
            with patch('sys.stderr'):
                for extra in [['--game-dir', tmp], ['--text-export', tmp], ['--only', 'rules'],
                              ['--only', 'icons', '--wiki'], ['--check']]:
                    with self.assertRaises(SystemExit):
                        update_data.main(args + extra)
                for key in ('text', 'icons'):
                    with self.assertRaises(SystemExit):
                        update_data.main(['--only', key, '--dry-run'])
                with self.assertRaises(SystemExit):
                    update_data.main(['--game-package', str(path) + '.apk'])

    def test_bad_catalog(self):
        data = packed(b'hello')
        self.assertEqual(packages.decode_catalog(data), b'hello')
        for raw in [b'', data[:-1], data + b'x', b'\xff' * 4 + data[4:], b'\x04' + data[1:]]:
            with self.assertRaises(ValueError):
                packages.decode_catalog(raw)

    def test_split_without_game_data(self):
        with TemporaryDirectory() as tmp:
            apk = Path(tmp) / 'Base.apk'
            with ZipFile(apk, 'w') as archive:
                archive.writestr('AndroidManifest.xml', b'')
            with self.assertRaisesRegex(ValueError, 'UnityData'):
                packages.prepare(apk, Path(tmp), ['icons'])

    def test_extract_only_requested_resources(self):
        with TemporaryDirectory() as tmp:
            apk = Path(tmp) / 'test.apk'
            files = {'assets/AssetAssistant/syn/AA/' + f'{i:030X}': b'_UnityFS' + bytes(i)
                     for i in range(3)}
            rows = [dict(assetBundleName=key, cryptoAlgorithm=0, offsetInBytes=1, size=len(raw))
                    for key, raw in zip(packages.ICON_BUNDLES, files.values())]
            data = json.dumps(dict(_records=rows)).encode()
            with ZipFile(apk, 'w') as archive:
                archive.writestr(packages.CATALOG, packed(data))
                archive.writestr('../outside', 'must not be extracted')
                archive.writestr('classes.dex', 'ignored')
                for path, raw in files.items():
                    archive.writestr(path, raw)
            work = Path(tmp) / 'work'
            with self.assertRaisesRegex(ValueError, 'catalog'):
                packages.prepare(apk, work, ['icons'])
            with patch.object(packages.locales, 'check_catalog', return_value={'version': '1.3.1'}):
                game = packages.prepare(apk, work, ['icons'])
                self.assertEqual((game / 'catalog.json').read_bytes(), data)
                self.assertEqual({p.read_bytes() for p in game.glob('assets/AssetAssistant/syn/*/*')},
                                 set(files.values()))
                self.assertFalse((Path(tmp) / 'outside').exists())
                self.assertFalse((game / 'classes.dex').exists())
                with ZipFile(apk, 'a') as archive:
                    archive.writestr('assets/AssetAssistant/syn/BB/' + 'F' * 30, b'_UnityFS')
                with self.assertRaisesRegex(ValueError, 'found 2'):
                    packages.prepare(apk, Path(tmp) / 'retry', ['icons'])

    def test_item_extraction_uses_game_texture_for_every_id(self):
        textures = [SimpleNamespace(m_Name=f'ui_ItemIcon_01_{key:04}', image=Mock()) for key in (149, 2401)]
        sheet = [('MDIcon02_item', key, texture) for key, texture in zip((149, 2401), textures)]
        with patch.object(game_icons, 'table', return_value=[{'id': '149'}, {'id': '2401'}]), \
                patch.object(game_icons, 'sheet_entries', return_value=sheet):
            game_icons.item_icons(None)
            textures[0].image.save.assert_called_once_with('icons/items/149.png')
            textures[1].image.save.assert_called_once_with('icons/items/2401.png')
            textures[0].m_Name = 'ui_ItemIcon_01_2401'
            with self.assertRaisesRegex(ValueError, 'Unexpected texture for item 149'):
                game_icons.item_icons(None)

    def test_wrong_color_and_unmapped_form(self):
        texture = SimpleNamespace(m_Name='ui_PokeIcon_02_0003_00_0')
        for suffix, error in [('stds', 'mapping'), ('stdn', 'appearance')]:
            with self.assertRaisesRegex(ValueError, error):
                game_icons.pokemon_icons([('MDIcon02_personal' + suffix, 300, texture)], None, '', {})

    @skipUnless(Image, 'Pillow required for pixel checks')
    def test_gender_color_and_shared_icons(self):
        def appearance(key):
            return {'normal_icon': f'Champions_{key}_Sprite.png', 'shiny_icon': f'Champions_{key}_s_Sprite.png'}

        dex = {'0668': {'forms': {'000': {'appearances': {'M': appearance('0668'), 'F': appearance('0668F')}}}}}
        entries = []
        for i, (sheet, (kind, female)) in enumerate(game_icons.SHEETS.items()):
            name = f'ui_PokeIcon_02_0668_00_{int(female)}' + ('_S' if kind == 'shiny' else '')
            tile = Image.new('RGBA', (128, 128), (i, 2, 3, 255))
            entries.append(('MDIcon02_personal' + sheet, 66800, SimpleNamespace(m_Name=name, image=tile)))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('normal', 'shiny'):
                (root / name).mkdir()
            game_icons.pokemon_icons(entries, root, 'unity://test', dex)
            for i, (kind, female) in enumerate(game_icons.SHEETS.values()):
                filename = appearance('0668F' if female else '0668')[kind + '_icon']
                with Image.open(root / kind / filename) as result:
                    self.assertEqual(result.getpixel((0, 0))[0], i)
            dex['0668']['forms']['001'] = {'appearances': {'default': appearance('0668')}}
            other = SimpleNamespace(m_Name='ui_PokeIcon_02_0668_01_0', image=tile)
            with self.assertRaisesRegex(ValueError, 'Conflicting'):
                game_icons.pokemon_icons(entries + [('MDIcon02_personalstdn', 66801, other)], root, '', dex)

    @skipUnless(Image and features.check('webp'), 'Pillow WebP required for atlas checks')
    def test_type_slots_are_ordered_by_id_and_tail_is_preserved(self):
        types = 'normal fighting flying poison ground rock bug ghost steel fire water grass electric psychic ice dragon dark fairy'
        textures = [SimpleNamespace(m_Name=f'ui_TypeIcon_01_{i+1:02}_{key}',
                                    image=Image.new('RGBA', (8, 8), (i, 10, 20, 255)))
                    for i, key in enumerate(types.split())]
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            path = dest / 'MST_SV.webp'
            Image.new('RGBA', (4, 84), (88, 1, 0, 255)).save(path, lossless=True)
            with self.assertRaisesRegex(ValueError, 'Review type'):
                game_icons.type_icons(textures[:-1], dest, '')
            game_icons.type_icons(reversed(textures), dest, 'unity://test')
            with Image.open(path) as result:
                self.assertEqual(result.size, (4, 84))
                self.assertEqual([result.getpixel((1, 4*i))[0] for i in range(21)], list(range(18)) + [88]*3)
