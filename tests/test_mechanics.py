"""Locked Champions effects, eligibility and capability contract."""
from copy import deepcopy
import unittest

from scripts import catalog, mechanics, rules


class MechanicsTests(unittest.TestCase):
    def test_seasons_and_mega(self):
        manifest = rules.build(catalog.load('battle/rules/manifest.json')['version'])
        self.assertEqual(manifest['default'], catalog.load('sources.lock.json')['default_season'])
        self.assertEqual(set(manifest['resources']), set(mechanics.RESOURCES))
        packs = catalog.packs()
        self.assertEqual(packs['no_mega'], dict(format='M-D', extends='md', mega=False))
        self.assertTrue(packs['md']['mega'])
        self.assertTrue(packs['mc']['mega'])
        for k, pack in packs.items():
            self.assertNotIn('ban', pack)
            if 'extends' not in pack:
                self.assertEqual(pack['allow'].keys(), {'forms', 'abilities', 'items', 'moves'}, k)

    def test_bad_mechanics(self):
        params = catalog.load('battle/mechanics.json')
        for group, name, value in [('damage', 'roll_min', 101), ('status', 'sleep_checks', []),
                                   ('stats','max_moves',5), ('stats','fixed_iv',True),
                                   ('conditions','salt_cure_weak_types',[18]),
                                   ('status','thaw_chance',[1,0]), ('damage','stab_q12',1.5),
                                   ('weather','weather_turns',0), ('terrain','grassy_heal_divisor',0)]:
            with self.subTest(field=name), self.assertRaises(ValueError):
                invalid = deepcopy(params)
                invalid[group][name] = value
                rules.protocol().validate(invalid)

    def test_full_move_rows(self):
        moves = {m['move_id']:m for m in catalog.load('battle/moves.json') if m['battle_supported']}
        rows = catalog.load('battle/effects/moves.json')
        effects = mechanics.validate_moves(rows, moves)
        self.assertEqual(len(effects), 522)
        self.assertEqual(effects[157]['secondary_effects'][0]['chance'], 20)
        for row in rows:
            self.assertTrue({'power_mode', 'accuracy_mode', 'native'}.isdisjoint(row))
            self.assertTrue(all('native' not in s for s in row['secondary_effects']))
        for invalid in [rows[:-1], rows+[rows[0]], [dict(rows[0], flags=['unknown']), *rows[1:]],
                        [dict(rows[0], priority=True), *rows[1:]],
                        [dict(rows[0], accuracy_mode='always_hit'), *rows[1:]]]:
            with self.assertRaises(ValueError):
                mechanics.validate_moves(invalid,moves)

    def test_coverage_includes_passives_and_battle_only_abilities(self):
        data = rules.coverage()
        self.assertEqual({k:len(v) for k,v in data.items()}, dict(moves=522, abilities=228, items=178))
        self.assertEqual(data['abilities']['026']['timing'], {})
        self.assertEqual(data['abilities']['209']['transitions'][0]['to'], '0778:001')
        self.assertEqual(data['items']['660']['transitions'][0]['to'], '0006:001')
        self.assertEqual(data['items']['270']['parameters']['damage_q12'], 5324)
        self.assertNotIn('native', data['moves']['161'])
        self.assertEqual(sum(len(r.get('transitions', [])) for group in data.values() for r in group.values()), 96)

    def test_all_effect_fields_and_shared_references(self):
        data = rules.coverage()
        common = catalog.load('battle/mechanics.json')
        self.assertEqual(sum(map(len, common.values())), 60)
        self.assertEqual({k: sum(bool(r['parameters']) for r in rows.values()) for k, rows in data.items()},
                         dict(abilities=133, items=65, moves=123))
        for kind, rows in data.items():
            for key, row in rows.items():
                for ref in row['shared']:
                    with self.subTest(kind=kind, key=key, ref=ref):
                        group, field = ref.split('.', 1)
                        if group == 'moves':
                            move, field = field.split('.')
                            self.assertIn(field, data[group][move]['parameters'])
                        else:
                            self.assertIn(field, common[group])
        self.assertEqual(data['items']['269']['shared'], ['conditions.screen_extended_turns'])
        self.assertEqual(data['moves']['880']['shared'], ['moves.164.hp_divisor'])
        self.assertEqual(data['items']['639']['metadata']['boosts'], [2,0,2,0,0,0,0])
        for effect in catalog.load('battle/effects/moves.json'):
            row = data['moves'][str(effect['move_id'])]
            self.assertEqual(effect, row['effect'])
            self.assertEqual(set(row['core']), {'type_id','category_id','power','accuracy','max_pp'})

    def test_parameter_bounds_are_enforced(self):
        for group, key, field, value in [
                ('abilities','027','status_cutoffs',[11,9,30]), ('abilities','009','chance',[2,1]),
                ('abilities','037','attack_q12',True), ('abilities','293','max_fallen',6),
                ('items','277','max_repeats',6), ('items','221','flinch_percent',101),
                ('moves','191','layer_divisors',[8,0,4]), ('moves','164','hp_divisor',1),
                ('moves','195','turns',255), ('moves','390','toxic_layers',3),
                ('moves','502','max_denominator',2), ('moves','889','max_power',4097)]:
            with self.subTest(group=group, key=key, field=field):
                rows = rules.coverage()[group]
                params = {k: r['parameters'] for k,r in rows.items() if r['parameters']}
                self.assertIn(field, params[key])
                params[key][field] = value
                with self.assertRaises(ValueError):
                    rules.protocol().validate_params(group, params)
        for group, key, value in [('conditions','binding_max_turns',3),
                                  ('conditions','locked_min_turns',4), ('damage','hit_distribution',[1, 6])]:
            params = catalog.load('battle/mechanics.json')
            params[group][key] = value
            with self.assertRaises(ValueError):
                rules.protocol().validate(params)

    def test_bad_native_effects_cannot_be_compiled(self):
        core = catalog.read_core()
        original = [catalog.load('battle/effects/'+n+'.json') for n in ('abilities','items','move_parameters')]
        def check(rows):
            rules.protocol().validate_effects(*rows, core['battle_forms'], {r['item_id'] for r in core['items']},
                                       {m['move_id']:m for m in core['moves'] if m['battle_supported']}, core['changes'])
        check(original)
        for case in [lambda a,i,m: a.pop('209'), lambda a,i,m: i.pop('158'),
                     lambda a,i,m: i['234']['params'].update(heal_divisor=0),
                     lambda a,i,m: a['022'].update(timing={'On.Start':{'priority':128}}),
                     lambda a,i,m: a['022'].update(timing={'On.Start':{'via_start':True}}),
                     lambda a,i,m: a['022'].update(handlers=[]),
                     lambda a,i,m: a['022'].update(flags=[]),
                     lambda a,i,m: i['149'].update(is_berry=True),
                     lambda a,i,m: i['270'].update(native='lifeorb'),
                     lambda a,i,m: a['137']['params'].update(power_q12=1.5),
                     lambda a,i,m: a['059']['params'].update(rain_type=9),
                     lambda a,i,m: i['270']['params'].update(unknown=3),
                     lambda a,i,m: m['447'].update(thresholds=[200,100,500,1000,2000]),
                     lambda a,i,m: m['161'].update(statuses=['brn','frz','typo']),
                     lambda a,i,m: m['227'].update(turns=255)]:
            data=deepcopy(original)
            case(*data)
            with self.assertRaises(ValueError):
                check(data)

    def test_protocol_coverage_and_export(self):
        from scripts import export_protocol
        from hashlib import sha256
        p = rules.protocol()
        common = catalog.load('battle/mechanics.json')
        paths = set(p.validate_params('mechanics', common))
        for group, rows in rules.coverage().items():
            params = {k: v['parameters'] for k, v in rows.items() if v['parameters']}
            paths.update(p.validate_params(group, params))
        self.assertEqual(len(paths), 495)
        self.assertEqual(paths, p.fields.keys())
        manual = export_protocol.manual()
        for path, t in p.fields.items():
            with self.subTest(path=path):
                self.assertIn(f'| `{path}` |', manual)
                with self.assertRaises(ValueError):
                    mechanics.check_value(t, True, path)
        _, stamp, body = export_protocol.render().split('\n', 2)
        meta = catalog.load('battle/rules/manifest.json')
        self.assertEqual(stamp, '# Protocol SHA-256 ' + meta['resources'][mechanics.PROTOCOL_FILE])
        self.assertEqual(sha256(body.encode()).hexdigest(), meta['validator_sha256'])

    def test_invalid_protocol_declarations(self):
        for mutate in [
                lambda s: s['abilities'].append(s['abilities'][0]),
                lambda s: s['types']['turns'].update(max=256),
                lambda s: s['types']['chance'].update(length=1),
                lambda s: s['types']['hits'].update(length=[3, 1]),
                lambda s: s['types']['hits'].update(rule='unknown'),
                lambda s: s['constraints'].append(['le', 'damage.unknown', 1, 2]),
                lambda s: s['constraints'].append(['unknown', 1, 1, 2])]:
            spec = catalog.load(mechanics.PROTOCOL_FILE)
            mutate(spec)
            with self.assertRaises(ValueError):
                mechanics.Protocol(spec)

    def test_dynamic_power_and_recovery_limits(self):
        core = catalog.read_core()
        moves = {m['move_id']: m for m in core['moves'] if m['battle_supported']}
        items = {r['item_id'] for r in core['items']}
        common = catalog.load('battle/mechanics.json')
        abilities, held, params = [catalog.load(f'battle/effects/{n}.json')
                                   for n in ('abilities','items','move_parameters')]
        protocol = rules.protocol()

        def check():
            protocol.validate_catalog(common, abilities, held, params, core['battle_forms'],
                                      items, moves, core['changes'])

        for n in [311, 805]:
            with self.subTest(move=n):
                self.assertEqual(moves[n]['power'], 50)
                params[str(n)]['power_factor'] = 8
                for raw in (50,127,128,150,255):
                    moves[n]['power'] = raw
                    check()
                params[str(n)]['power_factor'] = 9
                with self.assertRaisesRegex(ValueError, f'moves.{n}.power_factor'):
                    check()
                params[str(n)]['power_factor'] = 8
                moves[n]['power'] = 256
                with self.assertRaisesRegex(ValueError, f'core.{n}.power'):
                    check()
                moves[n]['power'] = 50
        abilities['247']['params']['pp_factor'] = 3
        held['154']['params']['recover_pp'] = 85
        check()
        held['154']['params']['recover_pp'] = 86
        with self.assertRaisesRegex(ValueError, 'items.154.recover_pp'):
            check()

    def test_protocol_extremes(self):
        p = rules.protocol()
        for key, valid, invalid in [
                ('conditions.locked_min_turns', 2, 1),
                ('conditions.locked_max_turns', 254, 255),
                ('weather.weather_turns', 254, 255),
                ('abilities.009.chance', [0,1], [0,0]),
                ('abilities.009.chance', [1,1], [2,1]),
                ('abilities.022.attack_stages', -6, 0),
                ('abilities.293.multipliers', [4096]*6, [4000]*6),
                ('damage.hit_distribution', [5]*256, [5]*257),
                ('damage.crit_denominators', [1]*4, [1]*3),
                ('moves.164.hp_divisor', 255, 1)]:
            with self.subTest(key=key):
                mechanics.check_value(p.fields[key], valid, key)
                with self.assertRaises(ValueError):
                    mechanics.check_value(p.fields[key], invalid, key)

    def test_interaction_constraints(self):
        data = catalog.load(mechanics.INTERACTIONS)
        core = {m['move_id']:m for m in catalog.load('battle/moves.json') if m['battle_supported']}
        items = catalog.load('battle/effects/items.json')
        berries = mechanics.berry_ids(catalog.load('battle/held_items.json'))
        self.assertEqual(len(berries), 28)
        resolved = mechanics.validate_interactions(data, core, items, berries)
        alternative = deepcopy(data)
        alternative['screen_extender'] = alternative['terrain']['extend'] = 284
        relations = mechanics.validate_interactions(alternative, core, items, berries)
        self.assertEqual(mechanics.shared_fields('items', '269', items['269'], relations), [])
        self.assertEqual(mechanics.shared_fields('items', '879', items['879'], relations), [])
        self.assertEqual(mechanics.shared_fields('items', '284', items['284'], relations),
                         ['conditions.screen_extended_turns', 'weather.weather_extended_turns',
                          'terrain.terrain_extended_turns'])
        self.assertNotIn('target_attack', resolved['move_rules'])
        alternative['move_rules'].update(target_attack=[492], always_crit=[])
        rules = mechanics.validate_interactions(alternative, core, items, berries)['move_rules']
        self.assertEqual(rules['target_attack'], [492])
        self.assertEqual(rules['always_crit'], [])
        for path, value in [
                ('unknown', {}), ('weather.sun.boost', 10), ('weather.rain.extend', 149),
                ('weather.sun.prevent', ['tox']), ('weather.sand.immune', [4,4]),
                ('weather.snow.always_hit', [True]), ('terrain.grassy.weaken_moves', [99999]),
                ('terrain.psychic.block_priority', 1), ('status_immunity.par', [18]),
                ('type_rules.thaw_on_hit', [True]), ('type_rules.stealth_rock_type', -1),
                ('screen_extender', '99999'), ('terrain.extend', '879'), ('berry_cures.149', ['xyz']),
                ('berry_cures.153', []), ('berry_cures.158', ['brn']), ('fling.149', 'par'),
                ('fling.273', 'unknown'), ('mental_herb', ['taunt','taunt']), ('mental_herb', ['unknown']),
                ('move_rules.target_attack', 'willCrit'), ('move_rules.ignore_burn', 'ignoreEvasion'),
                ('move_rules.unrecognized', []), ('move_rules.target_attack', 'unknown'), ('move_rules.always_crit', [182]),
                ('move_rules.check_status_immunity', [58]), ('move_rules.ignore_burn', [False])]:
            candidate = deepcopy(data)
            other = candidate
            *keys, field = path.split('.')
            for key in keys:
                other = other[key]
            other[field] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                mechanics.validate_interactions(candidate, core, items, berries)

    def test_all_parameter_domains(self):
        """Probe the declared field domain separately from cross-record constraints."""
        for path, spec in rules.protocol().fields.items():
            with self.subTest(path=path):
                size = spec.get('length')
                lo, hi = size if isinstance(size, list) else (size, size)
                if 'enum' in spec:
                    valid = [[v] * lo for v in spec['enum']]
                    invalid = [['unknown'] * lo]
                else:
                    a, b = spec['min'], spec['max']
                    valid = [a, b]
                    invalid = [a-1, b+1]
                    if spec.get('nonzero'):
                        invalid.append(0)
                    if size:
                        valid = [[a] * lo, [b] * hi]
                        if spec.get('rule') in ('increasing', 'distinct'):
                            valid = [list(range(a, a+lo)), list(range(b-hi+1, b+1))]
                        elif spec.get('rule') == 'fraction':
                            valid = [[0,1], [b,b]]
                        if 'first' in spec:
                            for row in valid:
                                row[0] = spec['first']
                        invalid = [valid[0][:-1]+[v] for v in invalid]
                if size:
                    invalid += [valid[0][:-1], valid[-1]+[valid[-1][-1]], valid[0][:-1]+[True]]
                for v in valid:
                    mechanics.check_value(spec, v, path)
                for v in invalid + [None, True, 1.5]:
                    with self.assertRaises(ValueError):
                        mechanics.check_value(spec, v, path)

    def test_all_cross_field_guards(self):
        p = rules.protocol()
        for op, a, b, c in p.constraints:
            with self.subTest(op=op, left=a):
                if op in ('le', 'max_le'):
                    values = {a: b+1 if op == 'le' else [1,b+1], c: 1}
                elif op == 'distinct':
                    values = {a: 1, b: 2, c: 1}
                elif op == 'product_le':
                    values = {a: 2, b: c//2+1}
                elif op == 'pow_le':
                    values = {a: 2, b: c.bit_length()}
                else:
                    self.fail(f'Untested constraint {op}')
                with self.assertRaisesRegex(ValueError, a):
                    p.check_relations(values)
        for cap in (0, 2041, True):
            spec = catalog.load(mechanics.PROTOCOL_FILE)
            next(row for row in spec['constraints'] if row[1]=='moves.311.power_factor')[3] = cap
            with self.assertRaises(ValueError):
                mechanics.Protocol(spec).field_power_limits()
