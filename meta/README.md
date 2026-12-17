# 游戏内排位统计

Battle data provided by [Pokémon Champions Battle Data](https://championsbattledata.com/)。[Pokémon Zone 赛季目录](https://www.pokemon-zone.com/champions/ranked-seasons/)用于核对赛季、规则、参榜数量、榜首和榜首第一招。两站的统计更新时间可能不同。

每个赛季保留数据包提供的最后一份排位快照。已结束的赛季采用最后一次收录值。进行中的赛季随脚本刷新。数据不包含逐日历史，也不包含赛事或模拟器样本。按[提供方使用规则](https://championsbattledata.com/api-rules/)，生成的数据用于本地分析，Git 和发布脚本均不分发这些快照。新建工作副本需要运行一次全量更新。

## 更新

在仓库根目录执行。在线更新依赖 Python 3.10+ 和 curl。离线核验只需 Python 标准库。

```sh
# 统一更新排位统计和三个队伍来源
python3 -B scripts/update_data.py
python3 -B scripts/update_data.py --reg M-D --dry-run
python3 -B scripts/update_data.py --check

# 只更新排位统计，默认读取全部赛季和两种模式
python3 -B scripts/update_meta.py
python3 -B scripts/update_meta.py --season M-9 --mode doubles
python3 -B scripts/update_meta.py --reg M-C --mode singles
python3 -B scripts/update_meta.py --check
```

`--season`、`--reg`、`--mode` 各自可重复，条件之间取交集。`--dry-run` 只预览。`--check` 不联网也不改文件，默认要求完整收录全部分组。统一更新会等两部分都校验通过后再写入，写入异常时回滚。队伍来源各自沿用[队伍更新策略](../RELEASING.md#更新队伍)。

更新时读取[排位数据服务](https://championsbattledata.com/api_guide)的日期索引和名次列表，再按月份与模式各取一份统计，逐项校验名称、排名、来源版本、日期、数组顺序、百分比和能力点。可用 `--from-dir DIR` 导入相同结构的本地文件，包含 `index.json`（data/meta/index.json）、`rankings.json`（data/api/rankings.json）和对应日期的 `M9-Doubles.json` 等文件。不要把文件的下载时间当作统计日期。

新赛季需要先在 [season_catalog.json](season_catalog.json) 登记 Pokémon Zone 的赛季编号、规则、起始日、排名总数及单打和双打抽查值。该站的当前赛季链接会随赛季滚动，赛季结束后应补上历史链接。全量更新如果发现未登记赛季，会停止并保留原快照。

## 读取

[manifest.json](manifest.json) 的 `seasons.m09.modes.doubles` 对应 M-9 双打，`seasons.m09.regulation` 为 `md`。每组列出相对仓库根目录的文件路径、条数、SHA-256、实际数据来源及日期、Pokémon Zone 抽查值和核验提示。以 `source.as_of` 为准，`zone_reference` 的日期只对应人工核对时的页面。只比较榜首及其第一招，不能据此推断两站整表一致。

```python
from scripts import catalog

index = catalog.load('meta/manifest.json')
group = index['seasons']['m09']['modes']['doubles']
ranked = catalog.load(group['file'])
mon = ranked['0812:000']  # 轰擂金刚猩
print(group['source']['as_of'], mon['rank'], mon['moves'], mon['teammates'])
```

每份表以 DB 战斗形态键索引。读取排名用 `rank`。各列表按来源名次从高到低排列，百分数用 0 到 100 的数值。来源仅给热门条目时保留原有精度与截断，不补足至 100%。

| 字段 | 含义 |
| --- | --- |
| rank / usage_pct | 游戏内排位使用名次，从 1 开始。没有整体使用率百分比，usage_pct 固定为 null |
| moves | 整数招式 ID 及该宝可梦携带该招式的百分比。多招并存，总和可以超过 100% |
| items / abilities | 字符串道具或特性 ID 和采用百分比，保留编号前导零 |
| natures | 英文性格、采用百分比、提升及降低的能力。中性性格的 up 和 down 为空字符串 |
| teammates | 常见队友的战斗形态键，按来源顺序给出，无搭配概率 |
| spreads | 能力点数组 sp 及采用百分比。顺序为 HP、攻击、防御、特攻、特防、速度 |

这些字段是各自的分布。需要完整配置、配招组合或多只宝可梦的共现频率时，请使用[实战队伍库](../teams/manifest.json)。历史统计可能与当前学习表冲突，清单的 `warnings` 记录相关宝可梦和招式，统计模块不会修改组队准入规则。
