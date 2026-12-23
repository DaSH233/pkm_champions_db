"""Read only the requested Unity bundles into the update worker's private directory."""
from collections import defaultdict
from hashlib import sha256
import json
import re
from zipfile import BadZipFile, ZipFile
import zlib

from scripts import catalog, locales
from scripts.catalog import require
from .export_game_text import LANGUAGES

CATALOG = 'assets/AssetAssistant/syn.bin'
ASSET = re.compile(r'assets/AssetAssistant/syn/[0-9a-fA-F]{2}/[0-9a-fA-F]{30}')
MAX_CATALOG = 16 * 1024 * 1024
MAX_BUNDLE = 128 * 1024 * 1024
ICON_BUNDLES = ('uisprites/item/l', 'uisprites/personal/l', 'preload/ui')


def decode_catalog(raw):
    """AssetAssistant stores a little-endian byte count followed by raw DEFLATE."""
    length = int.from_bytes(raw[:4], 'little')
    require(0 < length <= MAX_CATALOG, 'Invalid syn.bin catalog length')
    stream = zlib.decompressobj(-zlib.MAX_WBITS)
    try:
        data = stream.decompress(raw[4:], length + 1)
    except zlib.error as exc:
        raise ValueError('Invalid compressed syn.bin catalog') from exc
    require(stream.eof and not stream.unused_data and len(data) == length, 'Malformed syn.bin catalog')
    return data


def selected(records, groups):
    index = catalog.unique((r['assetBundleName'], r) for r in records)
    names = []
    if 'icons' in groups:
        names.extend(ICON_BUNDLES)
    if {'text', 'pokemon', 'tables'}.intersection(groups):
        names.extend('ms/' + lang for lang in ('monsname', *LANGUAGES))
    for name in names:
        require(name in index, f'Missing game bundle: {name}')
        row = index[name]
        require(row['cryptoAlgorithm'] == 0 and 0 <= row['offsetInBytes'] < row['size'] <= MAX_BUNDLE,
                f'Unsupported game bundle: {name}')
        yield row


def prepare(source, tmp, groups):
    if source.is_dir():
        assets = source / 'assets/AssetAssistant/syn'
        files = [p for p in assets.glob('*/*') if p.is_file()]
        files += [p for p in (source / CATALOG, source / 'catalog.json') if p.is_file()]
        entries = {p.relative_to(source).as_posix(): p.stat().st_size for p in files}
        return extract(entries, lambda name: (source / name).read_bytes(), tmp, groups)
    try:
        with ZipFile(source) as apk:
            entries = catalog.unique((p.filename, p.file_size) for p in apk.infolist()
                                     if p.filename in (CATALOG, 'catalog.json') or ASSET.fullmatch(p.filename))
            return extract(entries, apk.read, tmp, groups)
    except BadZipFile as exc:
        raise ValueError(f'Invalid APK: {source.name}') from exc


def extract(entries, read, tmp, groups):
    name = CATALOG if CATALOG in entries else 'catalog.json'
    require(name in entries, 'Missing AssetAssistant catalog. Select the UnityData APK, not Base or Arm64.')
    require(entries[name] <= MAX_CATALOG, 'Oversized game catalog')
    data = read(name)
    if name == CATALOG:
        data = decode_catalog(data)
    digest = sha256(data).hexdigest()
    print('Game catalog SHA-256:', digest)
    game = locales.check_catalog(digest)
    records = json.loads(data, object_pairs_hook=catalog.unique)['_records']
    sizes = defaultdict(list)
    for path, size in entries.items():
        if ASSET.fullmatch(path):
            sizes[size].append(path)
    # Output paths never come from ZIP names or user-controlled APK filenames.
    version = game['version']
    require(re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', version), 'Invalid game version')
    root = tmp / f'PokemonChampions-{version}-UnityData'
    folder = root / 'assets/AssetAssistant/syn/selected'
    folder.mkdir(parents=True)
    (root / 'catalog.json').write_bytes(data)
    for i, record in enumerate(selected(records, groups)):
        matches = sizes[record['size']]
        key = record['assetBundleName']
        require(len(matches) == 1, f'Expected one resource for {key}, found {len(matches)}')
        raw = read(matches[0])
        require(len(raw) == record['size'] and raw[record['offsetInBytes']:].startswith(b'UnityFS'),
                f'Unexpected Unity resource: {key}')
        (folder / str(i)).write_bytes(raw)
    return root
