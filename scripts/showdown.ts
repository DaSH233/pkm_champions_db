// Offline audit against the same Showdown revision used for the DB reference tables.
// Run with Bun. Only the reviewed mapping of game form IDs to source forme tags is external.
import { execFileSync } from 'node:child_process';
import { resolve } from 'node:path';
import { readFileSync } from 'node:fs';
import { strict as assert } from 'node:assert';

const root = resolve(process.argv[2]);
const lock = JSON.parse(readFileSync(resolve(import.meta.dir, '../sources.lock.json'), 'utf8'));
const {revision} = lock.showdown;
const git = (...args: string[]) => execFileSync('git', ['-C', root, ...args], {encoding:'utf8'}).trim();
assert.equal(git('rev-parse', 'HEAD'), revision);
assert.equal(git('status', '--porcelain', '--', 'data', 'sim', 'config'), '');
const { Dex } = await import(resolve(root, 'sim/dex.ts'));
const { TeamValidator } = await import(resolve(root, 'sim/team-validator.ts'));
const dex = Dex.mod('champions');
const validator = new TeamValidator(lock.showdown.learnset_format);
const rows = readFileSync(resolve(import.meta.dir, '../tests/reference/profiles.tsv'), 'utf8')
    .trimEnd().split(/\r?\n/).slice(1).map(line => line.split('\t'));
const byForm = new Map();
for (const s of dex.species.all()) {
    if (s.isNonstandard) continue;
    for (const p of [s, ...(s.cosmeticFormes || []).map((name: string) => dex.species.get(name))]) {
        byForm.set(p.num + ':' + p.forme, p);
    }
}
const keys = new Map();
const species = new Map();
for (const [number, form, tags] of rows) {
    const key = number + ':' + form;
    for (const tag of tags.split(',')) {
        const s = byForm.get(Number(number) + ':' + tag);
        assert(s && !s.isNonstandard && !keys.has(s.id), key + ' ' + tag);
        keys.set(s.id, key);
        species.set(s.id, s);
    }
}
const typeIDs = 'Normal Fighting Flying Poison Ground Rock Bug Ghost Steel Fire Water Grass Electric Psychic Ice Dragon Dark Fairy'.split(' ');
const keyOf = (name: string) => keys.get(dex.species.get(name).id);
const result: any = {revision, profiles:{}, learnsets:{}, changes:[], bans:{}};
const slotNames: any = {0:'primary', 1:'secondary', H:'hidden'};
for (const [id, s] of species) {
    const key = keys.get(id);
    const slots: any = {};
    for (const [slot, name] of Object.entries(s.abilities)) {
        // Battle Bond has its own DB form.
        if (slot === 'S' && id === 'greninja') continue;
        assert(slotNames[slot]);
        const ability = dex.abilities.get(name);
        assert(ability.exists);
        slots[slotNames[slot]] = String(ability.num).padStart(3, '0');
    }
    const data = {
        stats: Object.values(s.baseStats), type_ids: s.types.map((t: string) => typeIDs.indexOf(t)),
        ability_ids: slots, weight_hg: Math.round(s.weightkg * 10),
        status: s.battleOnly ? 'battle_only' : 'selectable',
    };
    if (result.profiles[key]) assert.deepEqual(result.profiles[key], data);
    result.profiles[key] = data;
    if (s.battleOnly) {
        const from = keyOf(s.battleOnly);
        assert(from, s.id);
        if (s.requiredItem) {
            // battleOnly identifies the display base. One stone can also accept
            // other registered formes, e.g. Greninja-Bond. Match the target too.
            const item = dex.items.get(s.requiredItem);
            assert(item.exists && s.forme.includes('Mega') && item.megaStone);
            const origins = new Set<string>();
            for (const [base, target] of Object.entries(item.megaStone)) {
                if (target !== s.name) continue;
                const origin = keyOf(base);
                assert(origin, base);
                origins.add(origin);
            }
            assert(origins.has(from), s.id);
            for (const origin of origins) {
                result.changes.push({from:origin, to:key, item_id:String(item.num)});
            }
        } else {
            result.changes.push({from, to:key});
        }
        continue;
    }
    const moves = new Set<number>();
    for (const source of dex.species.getFullLearnset(s.id)) {
        if (source.species.isNonstandard) continue;
        for (const [moveID, methods] of Object.entries(source.learnset)) {
            const move = dex.moves.get(moveID);
            assert(move.exists && !move.isNonstandard && (methods as string[]).includes('9M'), id + ':' + moveID);
            const errors = validator.validateSet({
                species:s.name, ability:s.abilities[0], level:50, nature:'Hardy',
                evs:{hp:32, atk:32, def:2}, moves:[move.name],
            }, {});
            assert(!errors, id + ':' + moveID + ' ' + errors);
            moves.add(move.num);
        }
    }
    assert(moves.size, id);
    const learned = [...moves].sort((a,b) => a-b);
    if (result.learnsets[key]) assert.deepEqual(result.learnsets[key], learned, key);
    result.learnsets[key] = learned;
}
for (const name of Object.keys(lock.seasons)) {
    const table = dex.formats.get('gen9championsvgc2026reg' + name);
    const singles = dex.formats.get('gen9championsbssreg' + name);
    assert(table.exists && singles.exists);
    assert.deepEqual([...singles.banlist].sort(), [...table.banlist].sort(), name);
    const bans: any = {species:[], forms:[], items:[], moves:[], abilities:[]};
    for (const value of table.banlist) {
        const item = dex.items.get(value);
        if (item.exists) bans.items.push(String(item.num));
        else {
            const s = dex.species.get(value);
            const key = keys.get(s.id);
            assert(key, value);
            if (s.forme) bans.forms.push(key);
            else bans.species.push(key.split(':')[0]);
        }
    }
    for (const k of Object.keys(bans)) bans[k].sort();
    result.bans[name] = bans;
}
// Recheck registration against every pinned season.
for (const name of Object.keys(lock.seasons)) {
    for (const prefix of ['gen9championsvgc2026reg', 'gen9championsbssreg']) {
        const season = new TeamValidator(prefix + name);
        for (const [id, s] of species) {
            const key = keys.get(id);
            if (s.battleOnly) continue;
            const move = dex.moves.all().find((m: any) => m.num === result.learnsets[key][0]);
            const errors = season.validateSet({
                species:s.name, ability:s.abilities[0], level:50, nature:'Hardy',
                evs:{hp:32, atk:32, def:2}, moves:[move.name],
            }, {});
            const banned = result.bans[name].species.includes(key.slice(0,4)) || result.bans[name].forms.includes(key);
            assert.equal(Boolean(errors), banned, key + ' ' + errors);
        }
    }
}
console.log(JSON.stringify(result));
