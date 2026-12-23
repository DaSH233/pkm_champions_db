"""Check labels and catalog coverage before converting game exports."""
from collections import Counter

from scripts.catalog import require, table
from scripts.locales import BATTLE, UI
from .export_game_text import TABLES


def check_labels(sch):
    for _, names, descriptions in TABLES:
        for key in (names, descriptions):
            labels = [r['LabelName'] for r in sch[key]]
            require(len(labels) == len(set(labels)), f'Duplicate labels: {key}')
    old = {(r['dataset'], r['label_name']) for r in table('sources/text.csv')}
    new = set()
    for key in (*BATTLE, *UI):
        rows = sch[key]
        for field in ('LabelName', 'Index'):
            counts = Counter(row[field] for row in rows)
            require(len(counts) == len(rows), f'Duplicate {key}/{field}')
        if key in BATTLE:
            new.update((key, row['LabelName']) for row in rows)
    print('Battle labels added:', sorted(new - old), 'removed:', sorted(old - new))


def check_tables(folder, items):
    expected = {int(row['id']) for row in table(folder / 'items.csv')}
    actual = {int(row['item_id']) for row in items if row['in_text_export'] == '✔'}
    require(expected == actual, f'Check game item IDs: {sorted(expected ^ actual)}')
