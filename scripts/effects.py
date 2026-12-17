"""Static checks for the local effects understood by the battle engine."""
import re


def check(ok, where):
    if not ok:
        raise ValueError(f'Invalid rule: {where}')


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def validate(pack, pools, name):
    common = {'format', 'team_size', 'max_turns', 'level', 'mega', 'open_team_sheet',
              'species_clause', 'item_clause', 'allow'}
    check(common <= pack.keys() <= common | {'extends', 'definitions', 'effects', 'damage_formula'}, name)
    if 'damage_formula' in pack:
        code = pack['damage_formula']
        check(isinstance(code, dict) and code.keys() == {'lua'} and isinstance(code['lua'], str)
              and re.fullmatch('[a-zA-Z0-9_-]+', code['lua']), name + '.damage_formula')
    definitions = {}
    names = set()
    specs, effects = pack.get('definitions', []), pack.get('effects', [])
    check(isinstance(specs, list) and len(specs) <= 32 and isinstance(effects, list) and len(effects) <= 128, name)
    for spec in specs:
        base = {'kind', 'id', 'name', 'validate_as_id'}
        check(isinstance(spec, dict) and base <= spec.keys(), name + '.definition')
        key, kind, label = spec['id'], spec['kind'], spec['name']
        check(isinstance(key, str) and re.fullmatch(r'[a-z]+[.][a-z_]+', key)
              and key not in definitions and kind in ('move', 'ability', 'item'), key)
        check(isinstance(label, str) and re.fullmatch('[A-Za-z0-9 -]{1,32}', label), key)
        slug = re.sub('[ -]', '', label).lower()
        check(slug and slug not in names, key)
        names.add(slug)
        definitions[key] = kind
        ref = spec['validate_as_id']
        check(type(ref) is (int if kind == 'move' else str) and ref in pools[kind], key)
        if kind != 'move':
            check(spec.keys() == base, key)
            continue
        required = base | {'power', 'accuracy', 'base_pp', 'category_id', 'type_id'}
        check(required <= spec.keys() <= required | {'priority', 'contact', 'spread'}
              and integer(spec['power'], 1, 255) and integer(spec['accuracy'], 1, 100)
              and integer(spec['base_pp'], 5, 20) and spec['base_pp'] % 5 == 0
              and integer(spec['type_id'], 0, 17) and integer(spec['category_id'], 1, 2)
              and integer(spec.get('priority', 0), -7, 5)
              and all(type(spec.get(flag, False)) is bool for flag in ('contact', 'spread')), key)
    seen = set()
    for effect in effects:
        base = {'id', 'kind', 'trigger', 'actions'}
        check(isinstance(effect, dict) and base <= effect.keys() <= base | {'chance', 'when', 'mode', 'target'},
              name + '.effect')
        key, trigger = effect['id'], effect['trigger']
        move = effect['kind'] == 'move'
        damage = trigger in ('before_damage', 'on_attack')
        triggers = ('after_hit',) if move else ('on_switch_in', 'turn_end', 'before_damage', 'on_attack')
        check(isinstance(key, str) and key in definitions and effect['kind'] == definitions[key]
              and trigger in triggers and (key, trigger) not in seen, f'{key}.{trigger}')
        seen.add((key, trigger))
        target = effect.get('target', 'target' if move else 'self')
        check(target in ('self', 'target' if move else 'opponent_active') and (not damage or target == 'self')
              and effect.get('mode', 'append') in ('append', 'replace')
              and integer(effect.get('chance', 100), 0, 100), key)
        if 'when' in effect:
            code = effect['when']
            check(isinstance(code, str) and code.strip() and len(code.encode()) <= 1024, key)
        actions = effect['actions']
        check(isinstance(actions, list) and 1 <= len(actions) <= (1 if damage else 8), key)
        for action in actions:
            check(isinstance(action, dict), key)
            kind = action.get('type')
            if damage:
                ok = (kind == 'multiply_damage' and action.keys() == {'type', 'percent'}
                      and integer(action['percent'], 1, 400))
            elif kind == 'change_stat':
                ok = (action.keys() == {'type', 'stat', 'value'} and integer(action['value'], -6, 6)
                      and action['value'] != 0 and action['stat'] in
                      ('attack', 'defense', 'special_attack', 'special_defense', 'speed', 'accuracy', 'evasion'))
            elif kind == 'apply_status':
                ok = (action.keys() == {'type', 'status'} and action['status'] in
                      ('burn', 'paralysis', 'poison', 'toxic', 'sleep', 'freeze'))
            else:
                ok = kind == 'heal' and action.keys() == {'type', 'percent'} and integer(action['percent'], 1, 100)
            check(ok, f'{key}.{kind}')
