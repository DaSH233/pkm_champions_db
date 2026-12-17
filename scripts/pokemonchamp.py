"""Import the public high-ranked team cards from 口袋训练家图鉴."""
from html.parser import HTMLParser
import re
from unicodedata import normalize
from urllib.parse import urlsplit

from scripts.catalog import require
from scripts.vgcpastes import Converter, Excluded, check, token

BASE = 'https://www.pokemonchamp.club/'
HEADERS = {'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'zh-CN,zh;q=0.9',
           'User-Agent': 'Mozilla/5.0 (compatible; ChampionsDB/3.0; +https://github.com/DaSH233/pkm_champions_db)'}
MODES = {'单打': 'singles', '双打': 'doubles', '待核验': 'unverified'}
SEASONS = {**dict.fromkeys(('M-1','M-2'), 'ma'), **dict.fromkeys(('M-3','M-4','M-5'), 'mb'),
           **dict.fromkeys(('M-6','M-7','M-8'), 'mc'), 'M-9':'md'}
NATURES = dict(zip(
    '勤奋 怕寂寞 勇敢 固执 顽皮 大胆 坦率 悠闲 淘气 乐天 胆小 急躁 认真 爽朗 天真 内敛 慢吞吞 冷静 害羞 马虎 温和 温顺 自大 慎重 浮躁'.split(),
    ('Hardy Lonely Brave Adamant Naughty Bold Docile Relaxed Impish Lax Timid Hasty Serious Jolly Naive '
     'Modest Mild Quiet Bashful Rash Calm Gentle Sassy Careful Quirky').split(), strict=True))
FIELDS = ('道具','特性','性格','努力值','能力值')


def norm(text):
    return re.sub(r'\s+', '', normalize('NFKC', text))


class Page(HTMLParser):
    """Keep visible text and the relative positions of team links."""
    def __init__(self, raw):
        super().__init__()
        self.lines, self.links, self.skip = [], [], False
        self.canonical = None
        self.forms = []
        self.feed(raw.decode('utf-8-sig'))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript'):
            self.skip = True
        if not self.skip and tag == 'link' and dict(attrs).get('rel') == 'canonical':
            self.canonical = urlsplit(dict(attrs).get('href') or '').path
        if not self.skip and tag == 'a':
            path = urlsplit(dict(attrs).get('href') or '').path
            if 'member-image' in (dict(attrs).get('class') or '').split():
                self.forms.append(path.strip('/').split('/')[-1])
            if re.fullmatch(r'/teams/(?:page/)?\d+/?', path):
                self.links.append(path.strip('/') + '/')

    def handle_endtag(self, tag):
        if tag in ('script','style','noscript'):
            self.skip = False

    def handle_data(self, text):
        if not self.skip and text.strip():
            self.lines.append(text.strip())


def listing(page, number=1):
    text = ''.join(page.lines)
    count = re.search(r'第\s*(\d+)\s*/\s*(\d+)\s*页', text)
    total = re.search(r'共\s*(\d+)\s*(?:个可用页面|条)', text)
    matches = list(re.finditer(r'(M-\w{1,2})\s*·\s*(单打|双打|待核验)', text, re.ASCII))
    links = [p.split('/')[1] for p in page.links if not p.startswith('teams/page/')]
    require(count and total and int(count[1]) == number and number <= int(count[2]) <= 500
            and len(links) == len(matches) > 0,
            'Unrecognized pokemonchamp team list or missing format labels')
    return int(count[2]), int(total[1]), [(tid, m[1], MODES[m[2]]) for tid, m in zip(links, matches)]


def stats(text, *, points=False):
    if re.fullmatch(r'\s*\d+(?:\s*/\s*\d+){5}\s*', text):
        return [int(n) for n in text.split('/')]
    values = re.findall(r'(HP|攻击|防御|特攻|特防|速度)\s*(\d+)', text)
    fields = ['HP','攻击','防御','特攻','特防','速度']
    if points and re.fullmatch(r'\d+\s*(?:HP|攻击|防御|特攻|特防|速度)(?:\s*/\s*\d+\s*(?:HP|攻击|防御|特攻|特防|速度))*', text):
        return stats(' '.join(k + n for n, k in re.findall(r'(\d+)\s*(HP|攻击|防御|特攻|特防|速度)', text)),
                     points=True)
    if points and 0 < len(values) < 6:
        # Older cards omit zeroes. Fill only when the entire budget is accounted for.
        supplied = {key: int(value) for key, value in values}
        check(len(supplied) == len(values) and sum(supplied.values()) == 66
              and norm(text) == ''.join(k + v for k, v in values), 'stats')
        return [supplied.get(k, 0) for k in fields]
    check([k for k, _ in values] == fields, 'stats')
    return [int(n) for _, n in values]


class Chinese:
    def __init__(self):
        self.converter = Converter()
        core = self.converter.core
        self.names = {r['names']['zh']: r['names']['en'] for r in core['dex'].values()}
        self.moves = {norm(r['name_zh']): r['name_en'] for r in core['moves'] if r['available']}
        self.moves['地狱突刺'] = 'Throat Chop'
        self.items = {norm(r['name_zh']): r['name_en'] for r in core['items']}
        self.items['凸凹头盔'] = 'Rocky Helmet'
        self.abilities = {norm(r['name_zh']): r['name_en'] for r in core['abilities']}
        self.abilities['诅咒之躯'] = 'Cursed Body'
        self.prefixes = {}
        for m in self.moves:
            self.prefixes.setdefault(m[0], []).append(m)

    def moveset(self, text):
        # Some cards render four adjacent links with no delimiters.
        def split(rest, moves):
            if len(moves) == 4:
                if not rest:
                    yield moves
                return
            for move in self.prefixes.get(rest[:1], ()):
                if rest.startswith(move):
                    yield from split(rest[len(move):], moves + [self.moves[move]])
        candidates = list(split(norm(text), []))
        check(len(candidates) == 1, 'moves')
        return candidates[0]

    def member(self, name, fields, moves, slug=None):
        item, ability, nature, points, actual = fields
        held = '' if item in ('无','无道具') else self.items.get(norm(item))
        aid = self.abilities.get(norm(ability))
        nature = NATURES.get(norm(nature).split('(')[0])
        check(held is not None and aid and nature, 'labels')
        name = norm(name).removeprefix('超级')
        base, _, form = name.partition('(')
        base = base.removesuffix('X').removesuffix('Y').removesuffix('Z')
        suffix = {'雄性)': '', '雌性)': '-F', '上弓姿势)': '', '下垂姿势)': '-Droopy',
                  '平挺姿势)': '-Stretchy', 'StretchyFormTatsugiri)': '-Stretchy',
                  '羁绊变身)': '-Bond', '牵绊变身)': '-Bond', '洗翠的样子)': '-Hisui',
                  '阿罗拉的样子)': '-Alola', '伽勒尔的样子)': '-Galar'}
        check(base in self.names and (not form or form in suffix), 'form')
        species = self.names[base]
        if base == '花叶蒂':
            species = 'Floette-Eternal'
        sp = stats(points, points=True)
        moves = self.moveset(moves)
        if form:
            species += suffix[form]
        elif slug == 'maushold-family-of-four' and species == 'Maushold':
            species = 'Maushold-Four'
        elif slug and slug.startswith(species.lower() + '-') and (
                token(slug) in self.converter.ids['forms']
                and self.converter.ids['forms'][token(slug)] in self.converter.core['learnsets']):
            # A regional form can have a generic Chinese label, but a distinct dex link.
            species = slug
        elif species in ('Ninetales','Arcanine','Rotom','Typhlosion','Goodra','Samurott',
                         'Slowking','Slowbro','Decidueye','Zoroark','Raichu','Basculegion',
                         'Indeedee','Gourgeist','Meowstic','Lycanroc','Tauros','Avalugg','Persian'):
            # A card can omit the regional form or sex. Match displayed stats and
            # learnability instead of assuming the first form in the dex.
            observed = stats(actual) if actual else None
            matches = []
            for alias, key in self.converter.ids['forms'].items():
                if not alias.startswith(species.lower()) or key not in self.converter.core['learnsets']:
                    continue
                try:
                    self.converter.member([alias, held, aid, '', nature, moves, sp, None], None)
                except Excluded:
                    continue
                keys = [key] + [to for to, stone, src in self.converter.mega
                               if src == key and stone == self.converter.ids['items'].get(token(held))]
                if observed is None or any(matches_stats(self.converter.core['battle_forms'][k]['stats'], sp, nature, observed)
                       for k in keys):
                    matches.append(alias)
            check(len(matches) == 1, 'ambiguous_form')
            species = matches[0]
        return [species, held, aid, '', nature, moves, sp, None]

    def parse(self, tid, season, mode, lines, forms=()):
        slots = [i for i, s in enumerate(lines) if s == '道具']
        require(len(slots) == 6, f'Expected six PokemonChamp member cards: {tid}')
        require(not forms or len(forms) == 6, f'Incomplete PokemonChamp dex links: {tid}')
        header = ' '.join(lines[:slots[0]])
        label = re.search(r'M-([A-Z])\s*·', header)
        reg = 'm' + label[1].lower() if label else SEASONS.get(season)
        if re.fullmatch('M-[A-Z]', season):
            reg = 'm' + season[-1].lower()
        require(reg and mode in MODES.values(), f'Missing PokemonChamp classification: {tid}')
        header_lines = lines[:slots[0]]
        if '玩家' in header_lines:
            player = header_lines[header_lines.index('玩家') + 1]
        else:
            match = re.search(r'玩家\s+(.*?)\s+20\d\d-\d\d-\d\d', header)
            player = match[1] if match else ''
        date = re.search(r'20\d\d-\d\d-\d\d', header)
        card = []
        code = re.search(r'租借码\s+([A-Z0-9]{6,16})\b', header)
        for start, stop in zip(slots, slots[1:] + [len(lines)]):
            chunk = lines[start:stop]
            end = next((i for i, s in enumerate(chunk) if s.startswith('图鉴')), len(chunk))
            labels = FIELDS if '能力值' in chunk[:end] else FIELDS[:-1]
            require(start > 0 and all(tag in chunk[:end] for tag in labels),
                    f'Incomplete PokemonChamp member: {tid}')
            indices = [chunk.index(tag) for tag in labels]
            require(indices == sorted(indices) and end > indices[-1]+1,
                    f'Invalid PokemonChamp field order: {tid}')
            values = [''.join(chunk[a+1:b]) for a, b in zip(indices, indices[1:])]
            split = indices[-1]+2
            if len(labels) == len(FIELDS):
                # Some older cards omit stats entirely, others split stats over spans.
                split = next((i for i in range(split, end)
                              if len(re.findall(r'\d+', ''.join(chunk[indices[-1]+1:i]))) == 6), split)
            values.append(''.join(chunk[indices[-1]+1:split]))
            card.append(dict(name=lines[start-1], item=values[0], ability=values[1],
                             nature=values[2], points=values[3], stats=values[4] if len(values)>4 else '',
                             slug=forms[len(card)] if forms else None, moves=chunk[split:end]))
        row = dict(id=tid, mode=mode, player=player,
                   date=date[0] if date else '', event=season, rank='', rental=code[1] if code else None,
                   card=card)
        try:
            row['sets'] = [self.member(m['name'], [m[k] for k in ('item','ability','nature','points','stats')],
                                       ''.join(m['moves']), m['slug']) for m in card]
        except Excluded as exc:
            row.update(sets=[], parse_error=str(exc))
        return reg, row


def matches_stats(base, sp, nature, observed):
    # Level 50 Champions. Nature indices follow atk/def/spe/spa/spd.
    order = (1, 2, 5, 3, 4)
    up, down = divmod(list(NATURES.values()).index(nature), 5)
    values = [base[0] + 75 + sp[0]]
    for i in range(1, 6):
        scale = 10 + (order[up] == i) - (order[down] == i)
        values.append((base[i] + 20 + sp[i]) * scale // 10)
    return values == observed


def fetch(read, selected, previous):
    parser = Chinese()
    pages, total, first = listing(Page(read('teams/')))
    cards = {}
    for page in range(1, pages+1):
        count, size, entries = ((pages, total, first) if page == 1 else
                                listing(Page(read(f'teams/page/{page}/')), page))
        require((pages, total) == (count, size), 'PokemonChamp pagination changed during refresh')
        for tid, season, mode in entries:
            require(tid not in cards, f'Duplicate PokemonChamp team across pages: {tid}')
            cards[tid] = (season, mode)
    require(len(cards) == total, f'Incomplete PokemonChamp list: {len(cards)}/{total}')
    result = {}
    for tid, (season, mode) in cards.items():
        if selected and season in SEASONS and SEASONS[season] not in selected:
            continue
        path = f'teams/{tid}/'
        raw = Page(read(path))
        require(raw.canonical == '/' + path, f'Wrong PokemonChamp detail page: {tid}')
        reg, row = parser.parse(tid, season, mode, raw.lines, raw.forms)
        if not selected or reg in selected:
            result.setdefault(reg, []).append(row)
    for reg, rows in result.items():
        rows.sort(key=lambda row: row['id'])
        require(any(r['sets'] for r in rows), f'No readable PokemonChamp teams: {reg}')
    # A partial refresh must not leave the same ID under a second regulation.
    untouched = {r['id'] for reg, rows in previous.items() if selected and reg not in selected for r in rows}
    require(not any(r['id'] in untouched for rows in result.values() for r in rows),
            'PokemonChamp team changed regulation. Run a full refresh')
    require((previous.keys() & (selected or previous.keys())) <= result.keys(),
            'An existing PokemonChamp regulation disappeared')
    return result
