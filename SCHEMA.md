# Champions DB 1.3.1-r4

## 当前版本

Core 1.3.1-r14（schema 9），Rules 2.0.0（schema 5，capability 8），Teams 1.0.3（schema 4），Icons 1.0.3，Text 1.3.1-r16。full、core 和 text 共享游戏版本，各自维护修订号。

版本索引与下载锁均使用 schema 4。`bundle` 是 full 版本，`packages` 按包名记录 `version`、`url`、`bytes` 和 `sha256`。索引包含 full 和五个子包，锁只包含选定的包。所有 URL 指向同一个 `bundle-vX.Y.Z-rN`。text、rules 和 teams 还记录 `requires_core`，与 core 同时选择时必须匹配。

## 效果与参数

- `battle/effects/moves.json` 用整数 `move_id` 关联招式。基础表的 `accuracy` 为 null 时跳过常规命中检查。特殊威力算法由引擎按编号绑定。
- `battle/effects/` 中，`abilities.json` 的键为三位特性编号字符串，`items.json` 和 `move_parameters.json` 的键分别为道具和招式编号字符串。形态槽、队伍和赛季白名单中的引用使用整数。
- `battle/mechanics.json` 保存机制参数。字段名、单位和约束见[参数协议](battle/parameter_protocol.json)及打包生成的 `dist/reports/parameters.md`。`_q12` 以 4096 表示一倍，`_stages` 表示有符号的等级变化。概率使用分子与分母或字段注明的百分比。触发时机、条件和取整由引擎处理。
- 特性和道具按 ID 从引擎获取原生标记和事件表。特性只保留 params 和可选 timing，道具另保留 fling_power 和 boosts。树果归类取自 held_items.json 的 section。可选的 `timing` 只允许调整已有事件的 `priority`、`order`、`sub_order`。例如 `{"timing":{"On.SwitchIn":{"priority":-2}}}`。省略时沿用引擎默认值。事件作用范围和入场转发由引擎维护。
- `battle/interactions.json` 的 `move_rules` 中，always_crit、target_attack、offensive_defense、defensive_defense、ignore_defensive 和 ignore_evasion 缺省时由引擎推导。显式列表替换该项的全部编号，空列表表示清空。其他三项仍须提供。
- `dist/reports/coverage.json` 仅列数据和参数引用。查询完整回调和计算模式请使用引擎 SDK 的 `effect_coverage()`。

## 多语言游戏文本

`text.zip` 可单独使用，也随 `full.zip` 分发。游戏原文位于 `battle/locales/{语言代号}.json`，`coverage.json` 汇总覆盖情况。许可文件位于 `licenses/text/`。参见[读取示例](USAGE.md#读取多语言游戏文本)。

| 语言 | 游戏资源代号 | 语言标签 |
| --- | --- | --- |
| 简体中文 | sch | zh-Hans |
| 繁体中文 | tch | zh-Hant |
| 美式英语 | usa | en-US |
| 日语 | jpn | ja |
| 韩语 | kor | ko |
| 法语 | fra | fr |
| 德语 | deu | de |
| 意大利语 | ita | it |
| 西班牙语（西班牙） | esp | es-ES |
| 西班牙语（拉丁美洲） | latam | es-419 |

| 字段 | 键和含义 |
| --- | --- |
| language | 上表的游戏资源代号，与文件名一致。对应的语言标签见 `coverage.json` 的 `languages` |
| names.species、names.forms | 四位图鉴编号、游戏形态键（如 `0006:001`）。形态标签可为空字符串，此时仅显示物种名 |
| names.stats | 战斗播报中 `Name.Status` 参数的名称，来自 `btl_tag_status` 正文。键依次为 `kougeki`（攻击）、`bougyo`（防御）、`tokukou`（特攻）、`tokubou`（特防）、`subayasa`（速度）、`meichu`（命中率）、`kaihi`（闪避率）。按键读取，界面短标签见 `ui_rows` 的 `btl_app` 表 |
| names.moves、abilities、held_items、natures、types、categories | 对应数据库整数 ID 的十进制字符串。types 按数据库编号读取，游戏原表跳过 009。categories 的 0、1、2 分别为变化、物理、特殊 |
| descriptions.moves、abilities、held_items | 同名实体编号，保留原始换行。缺少原文时不含该键 |
| move_description_variants | 招式 174 仅提供 `WAZAINFO_SYN_174_00` 和 `WAZAINFO_SYN_174_01` 两种描述，按原标签读取 |
| move_classes | 游戏 `wazaclassification` 的 12 个招式分类标签，如拳类、声音类 |
| rows | 884 条战斗原文，含 `btl_set` 766 条、`btl_std` 116 条和 `btl_attack_syn` 2 条。按 dataset 和 label_name 配对，保留各自的 index、label_hash、original_text 和 text_infos |
| title_rows | 与 rows 同格式，每种语言 112 条宝可梦出场称号。取 `another_name` 的 111 条和 `another_name_syn` 的 1 条，使用 `dataset/label_name` 作为跨语言称号 ID。所有模板的 `{0}` 表示宝可梦，`msg_another_name_110` 另有训练家参数 `{1}`，顺序因语言而异 |
| ui_rows | 与 rows 同格式，每种语言 381 条游戏界面文本。保留全半角、换行、占位符和控制信息 |

`btl_attack_syn` 中的 `ATKMSG_M_0001_syn` 和 `ATKMSG_E_0001_syn` 分别用于我方和对手的招式播报。全部 10 种语言中 `{0}` 都是宝可梦的显示名称，`{1}` 都是招式名。换行和全角空格以各语言原文为准。

界面文本覆盖 `btl_reception`、`btl_preparation`、`btl_pokeselect`、`rank`、`btl_app`、`btl_pokelist`、`btl_result`、`btl_condition` 和 `btl_state_syn`。用 `dataset` 和 `label_name` 共同定位，勿按行号或显示文字跨语言关联。比如 `btl_app/msg_ui_btl_item` 的繁中原文与特性横幅不同。

`battle/locales/coverage.json` 记录游戏版本、资源摘要、语言映射、战斗与界面文本数量和各语言的 reports。counts 按表计数，missing 列出各表未收录的数据库编号（招式 174 的两种描述另存）。titles 记录各称号表数量。parameter_differences、ui_parameter_differences 和 title_parameter_differences 分别按战斗、界面与称号数据集及标签保存简中及当前语言的有序参数。读取时不要假定各语言使用相同数量和顺序的占位符。

## 队伍清单与字段

[队伍清单](teams/manifest.json) 使用 schema 4。按 `seasons.<赛季>.modes.<模式>` 获取队伍文件的 `file` 和 `sha256`。赛季键为 `ma` 至 `md`，模式为 `singles` 或 `doubles`。当前对战规则支持 M-C 和 M-D。

队伍文件以队伍 ID 为键。`members` 按登记顺序保存六名成员。`form` 是战斗形态键，`item_id`、`ability_id`、`nature_id` 和 `move_ids` 中的编号是整数，无道具时 `item_id` 为 null。`sp` 依次对应 HP、攻击、防御、特攻、特防、速度。详见[抽队示例](USAGE.md#抽取完整队伍)。

每支队伍的 `sources` 记录来源与原始编号。可用 `team["sources"][0].get("paste")` 读取首个来源的分享标识。每个池按来源统计候选、收录、重复和过滤原因，`rule` 为 null 表示只进行基础检查。候选池不代表天梯使用率。详见[更新队伍](RELEASING.md#更新队伍)和[排位统计](meta/README.md)。

## 游戏形态与战斗身份

图鉴保留 254 个物种、433 个原始游戏形态。展示、识别和保存队伍时使用原始键。组队校验、对战和训练时使用战斗键。[映射表](pokemon/game_to_battle.json)按原始游戏键给出完整战斗键。

| 用途 | 数据来源 | 例子 |
| --- | --- | --- |
| 还原玩家选择的外观 | pokemon/dex.json 中的 dex_id 与 form_id | 多丽米亚心形造型 0676:001 |
| 获取共用战斗参数 | 按原始键查 pokemon/game_to_battle.json，结果用于查 battle/forms.json | 0676:000 |
| 获取组队资格和招式 | battle/eligibility.json 与 battle/learnsets.json 按战斗键查找 | 0676:000 |

以解压后的完整包为工作目录，使用 Python 3.10 及以上版本。

```python
from pathlib import Path
import json

def read(path):
    return json.loads(Path(path).read_bytes())

dex = read("pokemon/dex.json")
game_to_battle = read("pokemon/game_to_battle.json")
profiles = read("battle/forms.json")
learnsets = read("battle/learnsets.json")
eligible = read("battle/eligibility.json")

def battle_key(number, form_id):
    return game_to_battle[f"{number}:{form_id}"]

original = dex["0676"]["forms"]["001"]
assert read("battle/locales/sch.json")["names"]["forms"]["0676:001"] == "心形造型"
key = battle_key("0676", "001")
assert key == battle_key("0676", "009") == "0676:000"
assert key in eligible["selectable"]
assert len(learnsets[key]) == 40
assert profiles[key]["weight_hg"] == 280
assert battle_key("0778", "002") is None
assert battle_key("0670", "001") == "0670:000"  # 黄花
assert battle_key("0670", "005") == "0670:001"  # 永恒之花
assert battle_key("0670", "006") == "0670:002"  # 超级花叶蒂
assert "0670:000" not in eligible["selectable"]
```

- 图鉴外层键是四位全国图鉴编号，forms 下的键是三位原始游戏编号。两者都用字符串保留前导零。编号可跳号，只有物种编号时不能推断形态。
- `pokemon/game_to_battle.json` 覆盖全部 433 个原始键，包括同号映射。431 个原始键指向 384 个战斗键，谜拟丘 002 和 003 显式映射为 null。缺失的键表示未知编号，应报错，不能回退到同号或 000。
- 战斗键由全国编号和三位战斗编号组成。只做一次转换。例如原始键 `0670:005` 对应战斗键 `0670:001`。将结果再次送入映射表会误读为黄花。学习表、形态变化和白名单中的战斗键可直接使用。
- 多个外观可以指向同一战斗键。由战斗键无法反推出玩家选择的外观，保存队伍时应保留原始 form_id、性别和异色标记。训练或随机组队需要按战斗身份去重时，直接枚举 eligibility 的 selectable 列表。
- `battle/forms.json` 记录种族值、属性、特性、体重和参战状态。每个战斗键只保存一条记录。stats 依次为 HP、攻击、防御、特攻、特防、速度。weight_hg 为整数，每单位 100 克。type_ids 为有序属性编号。ability_ids 用 primary、secondary、hidden 标记特性槽。
- 图鉴仅保留形态键、未确认状态和外观 appearances。显示名称和形态标签取自 text。default 或 M、F 分别指定默认或性别外观。图片分别位于 icons/pokemon/normal 和 icons/pokemon/shiny。火炎狮的普通形态有两种性别外观。谜拟丘现形缺少独立图标，appearances 为空。共用图标不决定战斗身份。

## 已核验的外观分组

| 物种 | 原始 form_id | 战斗编号 |
| --- | --- | --- |
| 0666 彩粉蝶 | 000–019 | 000 |
| 0670 花叶蒂普通花色 | 001 黄花、002 橙花、003 蓝花、004 白花 | 000，未开放 |
| 0670 永恒之花 | 005 | 001，组队可选 |
| 0670 超级花叶蒂 | 006 | 002，仅战斗变化 |
| 0671 花洁夫人 | 000–004 | 000 |
| 0676 多丽米亚 | 000–009 | 000 |
| 0855 怖思壶 | 000、001 | 000 |
| 0869 霜奶仙 | 000–008 | 000 |
| 0931 怒鹦哥 | 绿 000、蓝 001 | 000，隐藏特性 062 |
| 0931 怒鹦哥 | 黄 002、白 003 | 002，隐藏特性 125 |
| 1013 来悲粗茶 | 000、001 | 000 |

其余有战斗数据的形态沿用自身编号。米立龙的姿势会影响上菜的效果，三个超级形态各有对应的进化起点。一家鼠的两种形态体重不同。超能妙喵的雌雄形态拥有不同的隐藏特性和学习表。这些差异都需要保留独立战斗身份。

## 参战资格与形态变化

| status | 原始形态数 | 战斗记录数 | 含义 |
| --- | ---: | ---: | --- |
| selectable | 333 | 289 | 组队时可选，另需检查赛季限制 |
| battle_only | 94 | 94 | 只能在对战中变化得到 |
| unavailable | 4 | 1 | 花叶蒂四种普通花色共用一条不可用标记 |
| unconfirmed | 2 | 0 | 谜拟丘 002/003 无可靠形态资料，保留编号 |

前三类的 status 在 battle/forms.json，未确认记录的 status 在图鉴内。花叶蒂原始表没有红花 000，战斗键 `0670:000` 只保存 unavailable 状态，没有种族值、体重或学习表。仅当战斗键列入 selectable 时才能组队。

永恒之花的游戏键 `0670:005` 映射到战斗键 `0670:001`，超级花叶蒂的游戏键 `0670:006` 映射到 `0670:002`。只有永恒之花可以携带道具 2579 触发这条超级进化。

`battle/eligibility.json` 按 selectable 和 battle_only 列出不重复的战斗键。学习表有 17,538 条关系。按原始形态展开后仍有 19,458 条。`pokemon/form_changes.json` 用战斗键记录 89 条超级进化和 7 条特性变化的起点、目标与触发道具或特性。具体事件时机和逆向切换由战斗机制决定。

## 关联表

| 文件 | 键及取值 |
| --- | --- |
| battle/natures.json | 整数 nature_id 为 0–24。increased_stat 和 decreased_stat 是 stats 的下标 0–5，中性性格的两项均为 null。0 是有效编号 |
| battle/abilities.json | 整数 ability_id。编号可不连续。灾祸之鼎、剑、简、玉依次为 284–287 |
| battle/held_items.json | 整数 item_id。图像使用 icons/items/{item_id}.png。kind 使用 berry、mega_stone、battle 或 type_boost |
| battle/locales/{语言代号}.json | index 与 label_hash 为整数，text_infos 是结构化数组，original_text 保留原文和换行 |
| battle/types.json | 属性 type_id 为整数 0–17，值为稳定的协议标识。category_id 的 0、1、2 分别为变化、物理、特殊 |
| battle/typechart.json | 规则包的属性倍率表，攻击为行、防御为列，JSON 键为编号的十进制字符串，缺省倍率 1 |
| battle/moves.json | move_id、type_id、category_id 和 max_pp 均为整数。max_pp 已按 Champions 计算，不能重复加成。power 和 accuracy 为 null 时表示没有固定值，命中率使用整数百分数 |
| battle/learnsets.json | 每个可选战斗键对应已展开、去重、升序的整数招式列表。对战中变化的形态沿用进场配招 |
| battle/rules/ | [赛季预设、白名单和实验定义](battle/rules/README.md) |

核心表不存显示文本。按 ID 从 `battle/locales/{code}.json` 的 `names` 与 `descriptions` 读取名称和描述，缺失的描述不含对应键。`battle_supported` 反映基础招式状态。522 个标记可用的招式中，520 个出现在学习表中。拍击和挣扎没有当前可选形态的学习记录。组队时检查形态学习表和赛季规则。若需要判断多个招式、特性、道具组合及事件执行，仍需对战引擎。

## 来源与核验

根清单的 `sources_sha256` 是来源锁经键排序、无多余空白、ASCII 转义的 JSON 的 SHA-256。构建输入和审阅记录保留在仓库中，不随 ZIP 分发。

许可文件由打包脚本加入，记录在本地构建目录的 `<包名>.manifest.json` 中，不属于游戏数据表或规则资源。完整包根目录提供 [LICENSE](LICENSE)、[DATA_LICENSE.md](DATA_LICENSE.md) 和 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)。子包把相同的三份文件放入 `licenses/<包名>/`。业务代码按本指南中的具体路径读取数据。

形态键、体重和文本来自 Android 1.3.1（4119）的已核验表。原图鉴和图标参考神奇宝贝百科与 PokéAPI。图标也可从游戏包提取。`icons/pokemon/manifest.tsv` 的 url 列可以是图片网址或 `unity://` 本地资源标识，属性图集的分段来源见 `icons/types/SOURCE.txt`。战斗参数、形态关系、学习表和赛季限制按 [Pokémon Showdown 24c80ee](https://github.com/smogon/pokemon-showdown/tree/24c80eefdadc02bbcac1d3a3e69c9f89dad244f7) 的 Champions 模组核对。游戏文本和图像权利归原权利人。Showdown 的许可见 battle/NOTICE.txt。详见[数据核验与打包](RELEASING.md)。
