"""Map Unity icon sheets to the existing DB sprite names and type atlas."""
from hashlib import sha256
from pathlib import Path
import re

from scripts.catalog import load, require, table, unique
from . import export_game_text, update_champions_icons as sprites

# These forms explicitly reuse the base texture in Android 1.3.1.
BASE_TEXTURE = {77801, 85501, 101301}
SHEETS = {'stdn': ('normal', False), 'stds': ('shiny', False),
          'femalen': ('normal', True), 'females': ('shiny', True)}


def sheet_entries(bundle):
    objects = {o.path_id: o for o in bundle.objects}
    for obj in objects.values():
        if obj.type.name != 'MonoBehaviour':
            continue
        sheet = obj.read_typetree()
        for row in sheet['iconSheet']:
            icon = row['icon']
            require(icon['m_FileID'] == 0, 'Unexpected external sprite')
            sprite = objects[icon['m_PathID']].read()
            yield sheet['m_Name'], row['id'], sprite.m_RD.texture.read()


def item_icons(bundle):
    entries = unique((str(key), texture) for name, key, texture in sheet_entries(bundle)
                     if name == 'MDIcon02_item')
    expected = unique((r['id'], r) for r in table('tests/reference/items.tsv'))
    require(entries.keys() == expected.keys(), f'Review item icon IDs: {entries.keys() ^ expected.keys()}')
    for key, texture in entries.items():
        require(key.isdecimal() and re.fullmatch(r'ui_ItemIcon_[0-9]+_0*' + key, texture.m_Name),
                f'Unexpected texture for item {key}: {texture.m_Name}')
        texture.image.save(f'icons/items/{key}.png')
    print('Extracted game item icons:', len(entries))


def pokemon_targets(dex):
    targets = {}
    for number, mon in dex.items():
        for form, data in mon['forms'].items():
            appearances = data['appearances']
            if not appearances:
                continue
            require(int(form) < 100 and set(appearances) in ({'default'}, {'M', 'F'}),
                    f'Review icon variants: {number}:{form}')
            for variant, appearance in appearances.items():
                key = int(number) * 100 + int(form)
                for kind in ('normal', 'shiny'):
                    filename = appearance[kind + '_icon']
                    require(re.fullmatch(r'Champions_[A-Za-z0-9_]+_Sprite\.png', filename),
                            f'Unsafe sprite filename: {filename}')
                    targets[kind, variant == 'F', key] = filename
    return targets


def pokemon_icons(entries, dest, source, dex):
    targets = pokemon_targets(dex)
    images = {}
    origins = {}
    seen = set()
    for sheet, key, texture in entries:
        prefix = 'MDIcon02_personal'
        suffix = sheet.removeprefix(prefix)
        require(sheet.startswith(prefix) and suffix in SHEETS, f'Unknown Pokémon sheet: {sheet}')
        kind, female = SHEETS[suffix]
        row = kind, female, key
        require(row not in seen, f'Duplicate icon: {row}')
        seen.add(row)
        fid = 0 if key in BASE_TEXTURE else key % 100
        name = f'ui_PokeIcon_02_{key // 100:04}_{fid:02}_{int(female)}'
        if kind == 'shiny':
            name += '_S'
        require(texture.m_Name == name, f'Review icon mapping: {row} -> {texture.m_Name}')
        # Busted Mimikyu has no separate DB appearance.
        if key == 77801 and not female and row not in targets:
            continue
        require(row in targets, f'Review new Pokémon appearance: {row}')
        slot = kind, targets.pop(row)
        image = texture.image.convert('RGBA')
        require(image.size == (128, 128) and image.getbbox(), f'Invalid icon: {name}')
        if slot in images:
            require(images[slot].tobytes() == image.tobytes(), f'Conflicting shared sprite: {slot}')
        images[slot] = image
        origins.setdefault(slot, []).append(name)
    require(not targets, f'Missing game icons: {list(targets)[:10]}')
    manifest = []
    for (kind, filename), image in sorted(images.items(), key=lambda pair: pair[0][::-1]):
        image.save(dest / kind / filename)
        names = ','.join(sorted(set(origins[kind, filename])))
        manifest.append(sprites.IconEntry(kind, filename, source + '#' + names))
    sprites.write_manifest(dest / 'manifest.tsv', manifest)
    print('Pokémon icons:', {k: sum(row.kind == k for row in manifest) for k in ('normal', 'shiny')})


def type_icons(textures, dest, source):
    from PIL import Image

    types = load('battle/types.json')['types']
    expected = {f"ui_TypeIcon_01_{i + 1:02}_{types[str(i)]['en']}": i for i in range(18)}
    tiles = unique((t.m_Name, t) for t in textures)
    require(tiles.keys() == expected.keys(), f'Review type icons: {tiles.keys() ^ expected.keys()}')
    path = dest / 'MST_SV.webp'
    with Image.open(path) as current:
        atlas = current.convert('RGBA')
    size = atlas.width
    require(atlas.height == 21 * size, 'Expected a 21-slot type atlas')
    for name, index in expected.items():
        image = tiles[name].image.convert('RGBA')
        require(image.width == image.height and image.getbbox(), f'Invalid type icon: {name}')
        atlas.paste(image.resize((size, size), Image.Resampling.LANCZOS), (0, index * size))
    # Keep the three extra slots used by existing atlas consumers.
    atlas.save(path, lossless=True, exact=True)
    (dest / 'SOURCE.txt').write_text(
        f'Slots 0-17: {source} (ui_TypeIcon_01, ordered by DB type ID).\n'
        'Slots 18-20: retained from https://media.52poke.com/wiki/8/87/MST_SV.webp\n'
        'Pokemon game artwork remains the property of its respective rights holders.\n',
        encoding='utf-8')
    print('Type icons: 18 from game, retained atlas slots 18-20')


def collect(game):
    import UnityPy

    _, index, sizes = export_game_text.bundles(game)
    build = load('sources.lock.json')['game']

    def read(key):
        raw = export_game_text.read_bundle(index[key], sizes)
        source = 'unity://champions/{version}/{build}/'.format(**build) + key
        return UnityPy.load(raw), source + '?sha256=' + sha256(raw).hexdigest()

    items, _ = read('uisprites/item/l')
    item_icons(items)
    pokemon, source = read('uisprites/personal/l')
    pokemon_icons(sheet_entries(pokemon), Path('icons/pokemon'), source, load('pokemon/dex.json'))
    ui, source = read('preload/ui')
    textures = (obj.read() for obj in ui.objects if obj.type.name == 'Texture2D'
                and obj.peek_name().startswith('ui_TypeIcon_01_'))
    type_icons(textures, Path('icons/types'), source)
