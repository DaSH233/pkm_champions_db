"""Battle rules validator. Source of truth in the DB repository, scripts/mechanics.py."""
import re

INTERACTIONS = 'battle/interactions.json'
PROTOCOL_FILE = 'battle/parameter_protocol.json'
RESOURCES = ('battle/typechart.json', 'battle/mechanics.json', 'battle/effects/moves.json',
             'battle/effects/abilities.json', 'battle/effects/items.json', 'battle/effects/move_parameters.json',
             PROTOCOL_FILE, INTERACTIONS)
KINDS = ('abilities', 'items', 'moves')


def require(ok, field):
    if not ok:
        raise ValueError(f'Invalid battle parameter: {field}')


def integer(v, lo=1, hi=255):
    return type(v) is int and lo <= v <= hi


def check_value(spec, value, path):
    size = spec.get('length')
    if size is None:
        values = [value]
    else:
        lo, hi = size if isinstance(size, list) else (size, size)
        require(isinstance(value, list) and lo <= len(value) <= hi, path)
        values = value
    for v in values:
        if 'enum' in spec:
            require(v in spec['enum'], path)
        else:
            require(integer(v, spec['min'], spec['max']) and (not spec.get('nonzero') or v != 0), path)
    if 'first' in spec:
        require(values[0] == spec['first'], path)
    rule = spec.get('rule')
    if rule == 'fraction':
        require(0 < values[1] and values[0] <= values[1], path)
    elif rule == 'distinct':
        require(len(set(values)) == len(values), path)
    elif rule == 'increasing':
        require(sorted(set(values)) == values, path)
    elif rule == 'nondecreasing':
        require(sorted(values) == values, path)


class Protocol:
    """Data only. Expand groups once, then use the same definitions for validation and code generation."""
    def __init__(self, spec):
        require(isinstance(spec, dict) and set(spec) == {'capability', 'types', 'mechanics', 'constraints', *KINDS}
                and integer(spec['capability']), 'protocol')
        self.capability = spec['capability']
        self.types = spec['types']
        self.layouts = {'mechanics': spec['mechanics']}
        self.constraints = spec['constraints']
        for group in KINDS:
            layout = self.layouts[group] = {}
            for row in spec[group]:
                require(row.keys() == {'ids','fields'} and row['ids'] and row['fields'], group)
                for n in row['ids']:
                    require(re.fullmatch('[0-9]+', n) and n not in layout, (group, n))
                    layout[n] = row['fields']
        self.fields = {}
        for group, layout in self.layouts.items():
            for n, fields in layout.items():
                for field, name in fields.items():
                    path = self.path(group, n, field)
                    require(name in self.types and re.fullmatch('[a-z][a-z0-9_]*', field), path)
                    self.fields[path] = self.types[name]
        require(len({k for row in spec['mechanics'].values() for k in row}) ==
                sum(map(len, spec['mechanics'].values())), 'duplicate common field')
        for name, t in self.types.items():
            require(t['rust'] in ('u8', 'u32', 'i8', 'i32', 'usize', 'Type', 'StatusId')
                    and t.get('rule') in (None, 'one_based','fraction','distinct','increasing','nondecreasing')
                    and t.get('unit'), name)
            size = t.get('length')
            if size is not None:
                require(integer(size, 1, 256) or (isinstance(size, list) and len(size) == 2
                        and integer(size[0], 1, 256) and integer(size[1], size[0], 256)), name)
            require(not t.get('rule') or size is not None, name)
            require(t.get('rule') != 'fraction' or size == 2, name)
            require(set(t) <= {'rust','unit','rule','min','max','enum','nonzero','length','first'}, name)
            require(('enum' in t) == (t['rust'] == 'StatusId'), name)
            if 'first' in t:
                require(size and integer(t['first'], t['min'], t['max']), name)
            if t['rust'] == 'StatusId':
                require(set(t['enum']) <= {'brn','frz','par','slp','psn','tox'}, name)
            else:
                low, high = {'u8': (0,255), 'i8': (-128,127), 'Type': (0,17),
                             'i32': (-2**31, 2**31-1)}.get(t['rust'], (0,2**32-1))
                require(integer(t['min'], low, high) and integer(t['max'], t['min'], high), name)
        for op, *args in self.constraints:
            require(op in ('le','distinct','product_le','pow_le','max_le') and len(args) == 3, (op,args))
            for x in args:
                require(integer(x, 0, 2**32-1) or (isinstance(x, str) and
                        (x in self.fields or re.fullmatch(r'core\.\d+\.power', x))), x)

    @staticmethod
    def path(group, n, field):
        return f'{n}.{field}' if group == 'mechanics' else f'{group}.{n}.{field}'

    def check_relations(self, values, *, complete=False):
        for op, *args in self.constraints:
            if not complete and any(isinstance(x, str) and x not in values for x in args):
                continue
            def resolve(x):
                if type(x) is int:
                    return x
                v = values.get(x)
                require(v is not None, x)
                return v
            a, b, c = map(resolve, args)
            if op == 'le':
                ok = a <= b * c
            elif op == 'max_le':
                ok = max(a) <= b * c
            elif op == 'product_le':
                ok = a * b <= c
            elif op == 'pow_le':
                ok = a ** b <= c
            else:
                ok = len({a,b,c}) == 3
            require(ok, (op, *args))

    def validate_params(self, group, data):
        layout = self.layouts[group]
        require(isinstance(data, dict), group)
        require(layout.keys() == data.keys(), (group, 'coverage', layout.keys() ^ data.keys()))
        result = {}
        for n, values in data.items():
            require(isinstance(values, dict) and layout[n].keys() == values.keys(), (group, n, 'fields'))
            for field, value in values.items():
                path = self.path(group, n, field)
                check_value(self.fields[path], value, path)
                result[path] = value
        self.check_relations(result)
        return result

    def validate(self, data):
        self.validate_params('mechanics', data)
        return {key: v for row in data.values() for key, v in row.items()}

    def validate_effects(self, abilities, items, parameters, forms, item_ids, moves, transitions):
        values = self.validate_params('moves', parameters)
        for kind, entries in [('abilities', abilities), ('items', items)]:
            require(all(isinstance(r, dict) and isinstance(r.get('params'), dict) for r in entries.values()), kind)
            values.update(self.validate_params(kind, {n:r['params'] for n,r in entries.items() if r['params']}))
        validate_bindings(abilities, items, parameters, forms, item_ids, moves, transitions)
        values.update({f'core.{n}.power': m['power'] for n,m in moves.items()})
        self.check_relations(values)
        return values

    def validate_catalog(self, common, abilities, items, parameters, forms, item_ids, moves, transitions):
        values = self.validate_effects(abilities, items, parameters, forms, item_ids, moves, transitions)
        values.update(self.validate_params('mechanics', common))
        self.check_relations(values, complete=True)
        for n in self.field_power_limits():
            require(integer(moves[n]['power']), f'core.{n}.power')

    def field_power_limits(self):
        result = {}
        for op, left, right, limit in self.constraints:
            if op == 'product_le' and isinstance(right, str) and right.startswith('core.'):
                n = int(right.split('.')[1])
                require(n not in result and left == f'moves.{n}.power_factor'
                        and integer(limit, 1, 2040) and self.fields[left]['max'] <= 8, left)
                result[n] = limit
        require(set(result) == {311,805}, 'dynamic field power contract')
        return result


FIELDS = set(('move_id power_mode accuracy_mode base_pp priority target flags crit_ratio multi_hit drain recoil heal '
              'status volatile_status boosts self_boosts self_volatile secondary_effects self_switch force_switch '
              'ohko self_destruct side_condition slot_condition weather terrain pseudo_weather native').split())
STATS = 'atk def spa spd spe accuracy evasion'.split()
TARGETS = ('normal adjacentFoe adjacentAlly adjacentAllyOrSelf any allAdjacentFoes allAdjacent self allies '
           'allySide foeSide all randomNormal allyTeam scripted').split()
FLAGS = ('allyanim bypasssub bite bullet cantusetwice charge contact dance defrost distance failcopycat failencore '
         'failinstruct failmefirst failmimic futuremove gravity heal metronome minimize mirror mustpressure noassist '
         'nonsky noparentalbond nosketch nosleeptalk pledgecombo powder protect pulse punch recharge reflectable '
         'slicing snatch sound wind').split()
POWER = set(('ohko weight relative_weight speed_ratio retaliation level half_hp remaining_hp party '
             'stockpile hp_difference held_item target_hp user_hp').split())


def validate_action(r, n):
    require(r['status'] in (None, 'slp', 'par', 'frz', 'psn', 'brn', 'tox'), n)
    for field in ('boosts', 'self_boosts'):
        boosts = r[field]
        if boosts is not None:
            require(isinstance(boosts, list) and boosts and all(
                isinstance(b, list) and len(b) == 2 and b[0] in STATS and integer(b[1], -6, 6) for b in boosts)
                and len({b[0] for b in boosts}) == len(boosts), (n, field))
    require(isinstance(r['native'], list) and all(re.fullmatch('[A-Za-z0-9]+', x) for x in r['native']), n)
    for field in ('volatile_status', 'self_volatile', 'weather', 'terrain', 'pseudo_weather', 'slot_condition', 'side_condition'):
        if r.get(field) is not None:
            require(re.fullmatch('[a-zA-Z0-9]+', r[field]), (n, field))


def validate_moves(rows, moves):
    index = {}
    for row in rows:
        n = row['move_id']
        require(integer(n, 1, 65535) and n in moves and n not in index and row.keys() == FIELDS, n)
        index[n] = row
        m = moves[n]
        require(integer(m['type_id'],0,17) and integer(m['category_id'],0,2)
                and (m['accuracy'] is None or integer(m['accuracy'],1,100))
                and (m['power'] is None or integer(m['power'])), (n, 'core fields'))
        modes = {'fixed'} if m['power'] is not None else {'none'} if m['category_id'] == 0 else POWER
        require(row['power_mode'] in modes and row['accuracy_mode'] == (
            'always_hit' if m['accuracy'] is None else 'check'), (n, 'mode'))
        require(integer(row['base_pp']) and integer(m['max_pp']) and integer(row['priority'], -7, 7)
                and integer(row['crit_ratio'], 0, 4) and row['target'] in TARGETS, n)
        require(isinstance(row['flags'], list) and set(row['flags']) <= set(FLAGS)
                and len(set(row['flags'])) == len(row['flags']), (n, 'flags'))
        for field in ('multi_hit', 'drain', 'recoil', 'heal'):
            pair = row[field]
            if pair is not None:
                require(isinstance(pair, list) and len(pair) == 2 and all(integer(x) for x in pair)
                        and (field != 'multi_hit' or pair[0] <= pair[1] <= 10), (n, field))
        require(row['self_switch'] in (None, 'switch', 'copyvolatile', 'shedtail') and
                all(type(row[k]) is bool for k in ('force_switch', 'ohko', 'self_destruct')), n)
        validate_action(row, n)
        # The event mask has eight bits. A held effect can append one flinch.
        require(isinstance(row['secondary_effects'], list) and len(row['secondary_effects']) <= 7,
                (n, 'secondary capacity'))
        for effect in row['secondary_effects']:
            require(effect.keys() == {'chance','status','volatile_status','boosts','self_boosts','native'}
                    and integer(effect['chance'], 0, 100), n)
            validate_action(effect, n)
    require(moves.keys() == index.keys(), 'move coverage')
    return index


def validate_bindings(abilities, items, parameters, forms, item_ids, moves, transitions):
    ids = {f'{v:03}' for r in forms.values() for v in r.get('ability_ids', {}).values()}
    require(abilities.keys() == ids and items.keys() == set(map(str, item_ids)), 'effect coverage')
    require(all(int(n) in moves for n in parameters), 'unavailable move parameters')
    for kind, entries in [('abilities', abilities), ('items', items)]:
        fields = ('flags suppress_weather' if kind == 'abilities' else
                  'is_berry is_choice is_gem ignore_klutz fling_power boosts')
        for n, r in entries.items():
            require(r.keys() == set(('native handlers params '+fields).split())
                    and re.fullmatch('[a-z0-9]+',r['native']) and isinstance(r['params'],dict)
                    and isinstance(r['handlers'],list), (kind,n))
            for h in r['handlers']:
                require({'event','prefix'} <= h.keys() <=
                        {'event','prefix','priority','order','sub_order','via_start'}
                        and re.fullmatch('[A-Z][a-zA-Z0-9]+',h['event'])
                        and h['prefix'] in ('On','Source','Ally','Foe','Any')
                        and integer(h.get('priority',0),-128,127)
                        and all(integer(h.get(k,0),0) for k in ('order','sub_order'))
                        and ('via_start' not in h or h['via_start'] is True), (kind,n,h))
            if kind == 'abilities':
                require(type(r['suppress_weather']) is bool and isinstance(r['flags'],list)
                        and len(set(r['flags'])) == len(r['flags'])
                        and set(r['flags']) <= {'FAIL_ROLE_PLAY','NO_RECEIVER','NO_ENTRAIN','NO_TRACE',
                            'FAIL_SKILL_SWAP','CANT_SUPPRESS','BREAKABLE','NO_TRANSFORM'}, (kind,n,'flags'))
            else:
                stages = r['boosts']
                require(all(type(r[k]) is bool for k in ('is_berry','is_choice','is_gem','ignore_klutz'))
                        and (r['fling_power'] is None or integer(r['fling_power']))
                        and (stages is None or isinstance(stages,list) and len(stages)==7
                             and all(integer(v,-6,6) for v in stages)), (kind,n,'metadata'))
    weather = set(abilities['059']['params'].values())
    require(weather == {forms[e['to']]['type_ids'][0] for e in transitions if e.get('ability_id')==59},
            'Forecast target types')
    seen = set()
    for edge in transitions:
        source, target = edge['from'], edge['to']
        require(forms[source]['status'] == 'selectable' and forms[target]['status']=='battle_only'
                and source[:4] == target[:4] and (source,target) not in seen, 'invalid transition')
        seen.add((source,target))
        if edge['trigger']=='mega':
            require(str(edge['item_id']) in items, 'unbound Mega Stone')
        else:
            require(edge['trigger']=='ability' and edge['ability_id'] in forms[source]['ability_ids'].values()
                    and abilities[f"{edge['ability_id']:03}"]['native'] in
                    ('forecast','stancechange','disguise','hungerswitch','zerotohero'), 'unknown form handler')
    require({b for _, b in seen} == {k for k,v in forms.items() if v['status']=='battle_only'},
            'missing battle-only target')


# Cross-references for effects that read a common duration, table or a
# condition owned by another move. Generic damage/status formulas are global.
SHARED = {
    'abilities': {
        '002 045 070 117 245': 'weather.weather_turns',
        '226 227 229 269': 'terrain.terrain_turns',
        '056': 'moves.213.chance', '130': 'moves.50.turns',
        '280': 'moves.268.power_q12', '295': 'moves.390.max_layers moves.390.toxic_layers',
    },
    'items': {},
    'moves': {
        '853': 'status.axe_kick_min_checks',
        '861': 'conditions.salt_cure_divisor conditions.salt_cure_weak_divisor conditions.salt_cure_weak_types',
        '880': 'moves.164.hp_divisor',
        '156': 'status.sleep_checks',
    },
}


def shared_fields(kind, key, effect, interactions):
    refs = [x for ids, fields in SHARED[kind].items() if key in ids.split() for x in fields.split()]
    if kind == 'items':
        if int(key) == interactions['screen_extender']:
            refs.append('conditions.screen_extended_turns')
        if any(int(key) == row['extend'] for row in interactions['weather'].values()):
            refs.append('weather.weather_extended_turns')
        if int(key) == interactions['terrain']['extend']:
            refs.append('terrain.terrain_extended_turns')
    if kind != 'moves':
        return refs
    if effect['multi_hit'] == [2, 5]:
        refs.append('damage.hit_distribution')
    if effect['weather']:
        refs.append('weather.weather_turns')
    if effect['terrain']:
        refs.append('terrain.terrain_turns')
    if effect['pseudo_weather'] in ('trickroom', 'magicroom', 'wonderroom', 'gravity'):
        refs.append('conditions.room_turns')
    if effect['side_condition'] in ('reflect', 'lightscreen', 'auroraveil'):
        refs.extend(['conditions.screen_turns', 'damage.screens_doubles_q12', 'damage.screens_singles_q12'])
    if effect['side_condition'] == 'tailwind':
        refs.extend(['conditions.tailwind_turns', 'conditions.tailwind_speed_q12'])
    if effect['volatile_status'] == 'partiallytrapped':
        refs.extend(['conditions.binding_divisor', 'conditions.binding_min_turns', 'conditions.binding_max_turns'])
    if effect['self_volatile'] == 'lockedmove':
        refs.extend(['conditions.locked_min_turns', 'conditions.locked_max_turns'])
    if effect['volatile_status'] in ('protect', 'endure', 'kingsshield', 'spikyshield', 'banefulbunker'):
        refs.extend(['conditions.protect_factor', 'conditions.protect_max_stage'])
    return refs


def effect_coverage(abilities, items, parameters, moves, transitions, core, interactions):
    report = {'abilities':{}, 'items':{}, 'moves':{}}
    for kind, entries in [('abilities',abilities),('items',items)]:
        for key, row in entries.items():
            metadata = {k:v for k,v in row.items() if k not in ('params','native','handlers')}
            report[kind][key] = dict(metadata=metadata, native=row['native'], events=row['handlers'],
                                     parameters=row['params'], shared=shared_fields(kind, key, row, interactions),
                                     mode='event' if row['handlers'] else 'passive')
    for edge in transitions:
        entry = (report['items'][str(edge['item_id'])] if edge['trigger']=='mega'
                 else report['abilities'][f"{edge['ability_id']:03}"])
        entry.setdefault('transitions',[]).append(edge)
    for m in moves:
        key = str(m['move_id'])
        fields = ('type_id', 'category_id', 'max_pp', 'power', 'accuracy')
        base = {f: core[m['move_id']][f] for f in fields}
        native = m['native'] + ['secondary:'+v for s in m['secondary_effects'] for v in s['native']]
        report['moves'][key] = dict(core=base, effect=m, shared=shared_fields('moves', key, m, interactions),
                                    mode='native' if native or key in parameters else 'standard',
                                    native=native, power_mode=m['power_mode'], parameters=parameters.get(key,{}),
                                    secondary_count=len(m['secondary_effects']))
    return report


def validate_interactions(data, moves, items, effects):
    """Only compile typed references into the locked core. No free-form code or names."""
    statuses = {'brn','par','frz','psn','tox','slp'}

    def keys(obj, names):
        require(isinstance(obj, dict) and obj.keys() == set(names.split()), ('interactions', names))

    def members(values, predicate, path, empty=True):
        require(isinstance(values, list) and (empty or values) and all(predicate(x) for x in values)
                and len(set(values)) == len(values), path)

    def element(v):
        return integer(v, 0, 17)

    def move(v):
        return type(v) is int and v in moves

    def status(v):
        return isinstance(v, str) and v in statuses

    def extender(v):
        return type(v) is int and str(v) in items and not items[str(v)]['is_berry']

    keys(data, 'status_immunity type_rules weather terrain screen_extender fling berry_cures mental_herb move_rules')
    keys(data['status_immunity'], 'brn par frz psn tox slp')
    for name, types in data['status_immunity'].items():
        members(types, element, name)
    keys(data['type_rules'], 'powder_immune toxic_always_hits toxic_spikes_absorb prankster_immune '
         'escape_trapping leech_seed_immune thaw_on_hit stealth_rock_type')
    for name, types in data['type_rules'].items():
        if name == 'stealth_rock_type':
            require(element(types), name)
        else:
            members(types, element, name)

    definitions = {
        'weather': {'sun':'boost weaken ball extend prevent', 'rain':'boost weaken ball extend always_hit',
                    'sand':'immune sp_def ball extend', 'snow':'defense ball extend always_hit'},
        'terrain': {'electric':'boost pulse prevent block_yawn', 'grassy':'boost pulse weaken_moves',
                    'psychic':'boost pulse block_priority', 'misty':'weaken pulse prevent block_confusion'}}
    for group, layout in definitions.items():
        rows = data[group]
        keys(rows, ' '.join(layout) + (' extend' if group == 'terrain' else ''))
        for name, fields in layout.items():
            row = rows[name]
            keys(row, fields)
            if 'boost' in row and 'weaken' in row:
                require(row['boost'] != row['weaken'], name)
            for field, v in row.items():
                path = f'{group}.{name}.{field}'
                if field == 'extend':
                    require(extender(v), path)
                elif field.startswith('block_'):
                    require(type(v) is bool, path)
                elif field in ('immune','always_hit','prevent','weaken_moves'):
                    members(v, {'immune':element,'always_hit':move,'prevent':status,'weaken_moves':move}[field], path)
                else:
                    require(element(v), path)
    # Both forms of poisoning share the native Immunity event ("psn").
    prevent = data['weather']['sun']['prevent']
    require(('tox' in prevent) == ('psn' in prevent), 'weather.sun.prevent')
    require(extender(data['terrain']['extend']) and extender(data['screen_extender']), 'extender')
    require(isinstance(data['fling'], dict), 'fling')
    for key, effect in data['fling'].items():
        require(key in items and items[key]['fling_power'] and not items[key]['is_berry']
                and (status(effect) or effect == 'flinch'), ('fling',key))
    # These seven items have native Update/Eat handlers. New handlers require explicit support.
    keys(data['berry_cures'], '149 150 151 152 153 156 157')
    for key, cures in data['berry_cures'].items():
        require(key in items and items[key]['is_berry'], key)
        members(cures, lambda x: status(x) or x == 'confusion', ('cures',key), False)
    members(data['mental_herb'], lambda x: x in ('attract','taunt','encore','torment','disable','heal_block'),
            'mental_herb', False)
    rules = data['move_rules']
    keys(rules, 'always_crit target_attack offensive_defense defensive_defense ignore_defensive ignore_evasion '
         'ignore_burn check_status_immunity ignore_type_immunity')
    resolved = {}
    markers = {
        'always_crit': 'willCrit', 'target_attack': 'overrideOffensivePokemon',
        'offensive_defense': 'overrideOffensiveStat', 'defensive_defense': 'overrideDefensiveStat',
        'ignore_defensive': 'ignoreDefensive', 'ignore_evasion': 'ignoreEvasion',
    }
    for name, source in rules.items():
        if isinstance(source, str):
            require(source == markers.get(name), name)
            ids = [r['move_id'] for r in effects if source in r['native']]
        else:
            ids = source
        resolved[name] = ids
        members(ids, move, name)
        require(all((moves[n]['category_id'] == 0) == (name == 'check_status_immunity') for n in ids), name)
    require(not set(resolved['ignore_type_immunity']).intersection(resolved['check_status_immunity']), 'immunity')
    return dict(data, move_rules=resolved)
