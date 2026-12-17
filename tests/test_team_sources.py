"""No network calls. Exercise adapters before the shared ID and deduplication checks."""
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from scripts import battleteamtrace as trace, catalog, pokemonchamp as club, team_pool, update_teams


class TeamSources(unittest.TestCase):
    def test_battle_format_and_missing_event(self):
        fields = dict(regulationName='regulation-m-c', lineupId='a', battleFormat='single', detail='full')
        index = dict(regulationName=fields['regulationName'],
                     lineups=[dict(fields, category='rank', event='season-m-7')])
        mon = dict(name='indeedee-female', ability='psychic-surge', candidateMoves=['protect'],
                   nature='calm', evs=dict(hp=32, atk=0, spa=0, spd=32, spe=0, **{'def':2}))
        data = dict(regulationName=fields['regulationName'],
                    event=dict(category='rank', key='season-m-7', label='M-7', heldAt='2026-11-01'),
                    lineups=[dict(fields, source=dict(player='A', rank=1), slots=[[mon]]*6)])
        def read(path):
            if path == 'p/threats':
                return b'<a href="/p/threats/regulation-m-c">M-C</a>'
            return json.dumps(index if path.endswith('index.json') else data).encode()
        self.assertEqual(trace.fetch(read, {'md'}), {})
        team = trace.fetch(read, set())['mc'][0]
        self.assertEqual(team['mode'], 'singles')
        self.assertEqual(team['sets'][0][0], 'Indeedee-F')
        self.assertEqual(team['sets'][0][6], [32, 0, 2, 0, 32, 0])
        data['lineups'][0]['battleFormat'] = 'double'
        with self.assertRaisesRegex(ValueError, 'classification'):
            trace.fetch(read, set())
        data['lineups'].clear()
        with self.assertRaisesRegex(ValueError, 'partial event'):
            trace.fetch(read, set())

    def test_club_public_card(self):
        # Six repeated slots test parsing only. The pool rejects duplicate species.
        slot = """<h2><a>奇麒麟</a></h2><dl><dt>道具</dt><dd>文柚果</dd><dt>特性</dt>
        <dd>尾甲</dd><dt>性格</dt><dd>温和（特防↑、攻击↓）</dd><dt>努力值</dt>
        <dd>HP 29 / 攻击 0 / 防御 12 / 特攻 0 / 特防 25 / 速度 0</dd>
        <dt>能力值</dt><dd>224 / 99 / 102 / 130 / 126 / 80</dd></dl>
        <span>精神强念</span><span>戏法空间</span><span>帮助</span><span>守住</span><a>图鉴</a>"""
        docs = {'teams/': '共 2 个可用页面 · 第 1/1 页 <span>M-9 · 双打</span><a href="/teams/5448/">构筑</a>'
                          'M-9 · 待核验<a href="/teams/55/">待核验</a>',
                'teams/5448/': '<link rel="canonical" href="/teams/5448/"><span>M-D · 1979分</span>'
                               '玩家 cona 2026-12-13 租借码 123456789A' + slot * 6,
                'teams/55/': '<link rel="canonical" href="/teams/55/">' + slot * 6}
        def read(path):
            return docs[path].encode()
        row, pending = club.fetch(read, {'md'}, {})['md']
        self.assertEqual(pending['mode'], 'unverified')
        self.assertEqual(row['rental'], '123456789A')
        self.assertEqual(row['player'], 'cona')
        missing_date = club.Chinese().parse('5448', 'M-9', 'doubles',
                                             ['玩家', 'Trainer', '完整配置'] + club.Page((slot * 6).encode()).lines)
        self.assertEqual(missing_date[1]['player'], 'Trainer')
        self.assertEqual(len(row['card']), 6)
        self.assertEqual(row['card'][0]['name'], '奇麒麟')
        self.assertEqual(row['mode'], 'doubles')
        self.assertEqual(row['sets'][0], ['Farigiraf','Sitrus Berry','Armor Tail','','Calm',
                                         ['Psychic','Trick Room','Helping Hand','Protect'],
                                         [29,0,12,0,25,0],None])
        original = docs['teams/']
        docs['teams/'] = original.replace('共 2', '共 3')
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            club.fetch(read, set(), {})
        docs['teams/'] = original.replace('/55/', '/5448/')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            club.fetch(read, set(), {})
        docs['teams/'] = original
        docs['teams/55/'] = docs['teams/5448/']
        with self.assertRaisesRegex(ValueError, 'Wrong PokemonChamp'):
            club.fetch(read, set(), {})
        docs['teams/'] = '第 1/1 页 <a href="/teams/5448/">丢失分类</a>'
        with self.assertRaises(ValueError):
            club.fetch(read, set(), {})

    def test_club_request_and_accounting(self):
        with patch.object(update_teams.download, 'read_url', return_value=b'html') as http, \
             patch.object(update_teams.time, 'sleep'):
            reader = update_teams.reader('pokemonchamp', club.BASE, None)
            self.assertEqual(reader('teams/'), b'html')
            req = http.call_args.args[0]
            self.assertEqual(req.full_url, club.BASE + 'teams/')
            self.assertIn('ChampionsDB', req.get_header('User-agent'))
            self.assertIn('text/html', req.get_header('Accept'))
        data = catalog.load('teams/manifest.json')
        meta = data['sources']['pokemonchamp']
        accounted = [tid for ids in meta['unverified'].values() for tid in ids]
        total = len(accounted)
        for season in data['seasons'].values():
            for mode in season['modes'].values():
                source = mode['sources'].get('pokemonchamp', {})
                total += source.get('total', 0)
                accounted.extend(source.get('rejected', {}))
                for team in catalog.load(mode['file']).values():
                    accounted.extend(r['id'] for r in team['sources'] if r['source'] == 'pokemonchamp')
        self.assertEqual(meta['total'], total)
        snapshot = team_pool.snapshots()['pokemonchamp']
        self.assertEqual(meta['total'], sum(map(len, snapshot.values())))
        self.assertCountEqual(accounted, [r['id'] for rows in snapshot.values() for r in rows])
        self.assertEqual(len(accounted), len(set(accounted)))
        for rows in snapshot.values():
            for row in rows:
                self.assertEqual(len(row['card']), 6)

    def test_sparse_points_and_transient_failure(self):
        self.assertEqual(club.stats('HP8 特攻32 速度26', points=True), [8,0,0,32,0,26])
        self.assertEqual(club.stats('17 HP / 32 防御 / 2 特攻 / 15 特防', points=True), [17,0,32,2,15,0])
        for bad in ['HP8 特攻32', 'HP32 攻击32 攻击2', 'HP8 未知12 特攻32 速度26']:
            with self.assertRaises(club.Excluded):
                club.stats(bad, points=True)
        with patch.object(update_teams.download, 'read_url', side_effect=[TimeoutError(), b'ok']) as http, \
             patch.object(update_teams.time, 'sleep'):
            reader = update_teams.reader('pokemonchamp', club.BASE, None)
            self.assertEqual(reader('teams/'), b'ok')
            self.assertEqual(http.call_count, 2)
            http.side_effect = HTTPError(club.BASE,403,'Forbidden',{},None)
            with self.assertRaises(HTTPError):
                reader('teams/')
            self.assertEqual(http.call_count, 3)

    def test_network_failure_preserves_snapshot(self):
        previous = team_pool.snapshots()
        with patch.object(club, 'fetch', side_effect=HTTPError(club.BASE,403,'Forbidden',{},None)), \
             patch.object(trace, 'fetch', return_value={}):
            _, updated = update_teams.refresh({}, previous, {'md'}, set(team_pool.WEB), None)
            self.assertEqual(updated, team_pool.snapshots())
            with self.assertRaises(HTTPError):
                update_teams.refresh({}, previous, {'md'}, {'pokemonchamp'}, None)

    def test_distinct_regulations_modes_and_duplicate_provenance(self):
        teams = team_pool.snapshots()
        sample = teams['battleteamtrace']['ma']
        conv = club.Converter()
        usable = catalog.load('teams/singles/ma.json')
        row = next(t for t in sample if 'battleteamtrace-' + t['id'] in usable)
        with self.assertRaisesRegex(ValueError, 'Wrong format'):
            team_pool.combine(conv, 'ma', 'doubles', {'battleteamtrace': [row]})
        inputs = {'battleteamtrace': [row], 'pokemonchamp': [dict(row, id='555')]}
        for reg in ['ma','mb']:
            for mode in team_pool.MODES:
                grouped = {source: [dict(x, mode=mode) for x in lst] for source,lst in inputs.items()}
                pool, stats = team_pool.combine(conv, reg, mode, grouped)
                self.assertEqual(len(pool), 1)
                self.assertEqual(len(next(iter(pool.values()))['sources']), 2)
                self.assertEqual(stats['pokemonchamp']['excluded'], {'cross_source':1})
