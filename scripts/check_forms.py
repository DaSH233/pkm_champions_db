"""Report game forms needing review before updating the DB. Never rewrite IDs."""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import catalog


def compare(rows, core, partial=False):
    labels = {lang: catalog.load(f'battle/locales/{code}.json')['names']['forms']
              for lang, code in [('zh', 'sch'), ('en', 'usa'), ('ja', 'jpn')]}
    mapping = core['game_to_battle']
    current = {n + ':' + f: row for n, species in core['dex'].items()
               for f, row in species['forms'].items()}
    catalog.require(current.keys() == mapping.keys(), 'Check DB mapping coverage before comparing versions')
    columns = {'dex_id', 'form_id', 'zh', 'en', 'ja', 'normal_icons', 'weight_sch', 'weight_index',
               'weight_hg', 'stats', 'type_ids', 'ability_ids', 'status', 'learnset', 'showdown_forme'}
    incoming = {}
    profiles = {r['dex_id'] + ':' + r['form_id']: r for r in catalog.table('tests/reference/profiles.tsv')}
    weights = {r['dex_id'] + ':' + r['form_id']: r for r in catalog.table('tests/reference/weights.tsv')}
    for line, row in enumerate(rows, 2):
        key = f"{row.get('dex_id')}:{row.get('form_id')}"
        catalog.require(re.fullmatch(r'[0-9]{4}:[0-9]{3}', key) and not key.startswith('0000:'),
                        f'Invalid dex_id/form_id at line {line}: {key}')
        catalog.require(key not in incoming, f'Duplicate game form at line {line}: {key}')
        catalog.require(row.keys() <= columns and None not in row.values(),
                        f'Unknown or missing column at line {line}: {row.keys() - columns}')
        incoming[key] = row
    catalog.require(incoming, 'Expected a complete, nonempty game form export')
    changes = []
    for key in sorted(mapping.keys() | incoming.keys()):
        if key not in mapping:
            changes.append(f'ADD {key} (needs mapping)')
            continue
        target = mapping[key] or 'unconfirmed'
        if key not in incoming:
            if partial:
                continue
            changes.append(f'REMOVE {key} -> {target}')
            continue
        row = incoming[key]
        form = current[key]
        fields = [lang for lang in ('zh', 'en', 'ja') if lang in row and row[lang] != labels[lang][key]]
        if 'normal_icons' in row:
            icons = {f"{k}:{v['normal_icon']}" for k, v in form['appearances'].items()}
            if set((row['normal_icons'] or '').split(',')) != (icons or {'-'}):
                fields.append('normal_icons')
        if 'weight_sch' in row:
            weight = core['battle_forms'].get(mapping[key], {}).get('weight_hg')
            expected = '-' if weight is None else f'{weight / 10:.1f}kg'
            if row['weight_sch'] != expected:
                fields.append('weight_sch')
        profile = core['battle_forms'].get(mapping[key], {})
        for field, reference in (('weight_index', weights), ('showdown_forme', profiles)):
            if field in row and row[field] != reference.get(key, {}).get(field, '-'):
                fields.append(field)
        for field in ('stats', 'type_ids', 'weight_hg', 'status', 'ability_ids', 'learnset'):
            if field not in row:
                continue
            expected = profile.get(field)
            if field == 'learnset':
                expected = core['learnsets'].get(mapping[key])
            if field == 'status' and not profile:
                expected = form.get('status')
            value = row[field]
            if value == '-':
                value = None
            elif field in ('stats', 'type_ids', 'learnset'):
                value = [int(x) for x in value.split(',')]
                if field == 'learnset':
                    value.sort()
            elif field == 'weight_hg':
                value = int(value)
            elif field == 'ability_ids':
                value = {k: int(v) for k, v in json.loads(value, object_pairs_hook=catalog.unique).items()}
            if value != expected:
                fields.append(field)
        if fields:
            changes.append(f"REVIEW {key} -> {target} ({', '.join(fields)})")
    return changes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=Path, help='Complete TSV or CSV with dex_id and form_id')
    parser.add_argument('--partial', action='store_true', help='Skip removal checks for incomplete exports')
    args = parser.parse_args()
    try:
        rows = catalog.table(args.export.resolve())
        changes = compare(rows, catalog.read_core(), args.partial)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    if changes:
        print(*changes, sep='\n')
        sys.exit(1)
    print(f'Checked {len(rows)} game forms. No differences in supplied form fields.')
