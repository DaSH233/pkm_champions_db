// Export declarative fields only. The engine owns callback and power dispatch.
import {strict as assert} from 'node:assert';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';

const root = resolve(process.argv[2]);
const read = (path: string) => JSON.parse(readFileSync(resolve(import.meta.dir, '..', path), 'utf8'));
const revision = read('sources.lock.json').showdown.revision;
const git = (...args: string[]) => execFileSync('git', ['-C', root, ...args], {encoding:'utf8'}).trim();
assert.equal(git('rev-parse', 'HEAD'), revision);
assert.equal(git('status', '--porcelain', '--', 'data', 'sim', 'lib', 'config'), '');
const {Dex} = await import(resolve(root, 'sim/dex.ts'));
const dex = Dex.mod('champions');
const moves = dex.moves.all();
// An ordered array preserves the order of boost messages across canonical JSON encoders.
const boosts = (v:any) => v ? Object.entries(v) : null;
const secondary = (s:any) => ({
    chance:s.chance ?? 100, status:s.status ?? null, volatile_status:s.volatileStatus ?? null,
    boosts:boosts(s.boosts), self_boosts:boosts(s.self?.boosts),
});
const rows = [];
for (const r of read('battle/moves.json').filter((r:any)=>r.battle_supported)) {
    const matches = moves.filter((m:any)=>m.num===r.move_id && !m.isZ && !m.isMax);
    assert.equal(matches.length,1,r.move_id);
    const m=matches[0], raw=dex.data.Moves[m.id];
    assert.equal(r.accuracy, m.accuracy === true ? null : m.accuracy, m.id);
    assert.equal(r.power ?? 0, m.basePower, m.id);
    const row = {move_id:r.move_id,
        base_pp:m.pp, priority:m.priority, target:m.target, flags:Object.keys(m.flags).sort(), crit_ratio:m.critRatio ?? 1,
        multi_hit:Array.isArray(m.multihit)?m.multihit:m.multihit?[m.multihit,m.multihit]:null,
        drain:m.drain ?? null, recoil:m.recoil ?? null, heal:m.heal ?? null,
        status:m.status ?? null, volatile_status:m.volatileStatus ?? null, boosts:boosts(m.boosts),
        self_boosts:boosts(raw.self?.boosts), self_volatile:raw.self?.volatileStatus ?? null,
        secondary_effects:(m.secondaries ?? []).map(secondary), self_switch:m.selfSwitch===true?'switch':m.selfSwitch||null,
        force_switch:!!m.forceSwitch, ohko:!!m.ohko, self_destruct:!!m.selfdestruct,
        side_condition:m.sideCondition ?? null, slot_condition:m.slotCondition ?? null, weather:m.weather ?? null,
        terrain:m.terrain ?? null, pseudo_weather:m.pseudoWeather ?? null};
    rows.push(JSON.stringify(row));
}
console.log('[\n  '+rows.join(',\n  ')+'\n]');
