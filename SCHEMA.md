# Champions DB 2.0.0

## 当前版本

Core 1.3.1-r12（schema 8），Rules 1.0.1（schema 5，capability 8），Teams 1.0.1（schema 4），Icons 1.0.1，Text 1.0.0。下载锁 schema 3。

- 招式及附加效果删除 `native`。招式删除 `power_mode`、`accuracy_mode`。是否进行常规命中检查可由基础表中 `accuracy` 是否为 null 判断。特殊威力算法由引擎按编号绑定。
- 特性和道具按 ID 从引擎获取原生标记和事件表。特性只保留 params 和可选 timing，道具另保留 fling_power 和 boosts。树果归类取自 held_items.json 的 section。可选的 `timing` 只允许调整已有事件的 `priority`、`order`、`sub_order`。例如 `{"timing":{"On.SwitchIn":{"priority":-2}}}`。省略时沿用引擎默认值。事件作用范围和入场转发由引擎维护。
- `battle/interactions.json` 的 `move_rules` 中，always_crit、target_attack、offensive_defense、defensive_defense、ignore_defensive 和 ignore_evasion 缺省时由引擎推导。显式列表替换该项的全部编号，空列表表示清空。其他三项仍须提供。
- DB 的 `coverage.json` 仅列数据和参数引用。查询完整回调和计算模式请使用引擎 SDK 的 `effect_coverage()`。

## 多语言游戏文本

`text.zip` 可单独使用，也随 `full.zip` 分发。自 2.0.0 起，`core.zip` 保留原有图鉴和战斗参数表，`battle/text.json` 移至文本包，读取路径不变。

`battle/locales/{sch,tch,usa,jpn}.json` 各自包含一个语言的游戏原文。原有实体表和 `battle/text.json` 的格式、内容均保留。参见[读取示例](USAGE.md#读取多语言游戏文本)。

| 字段 | 键和含义 |
| --- | --- |
| language | sch 简体中文、tch 繁体中文、usa 美式英文、jpn 日文 |
| names.species、names.forms | 四位图鉴编号、游戏形态键（如 `0006:001`）。形态标签可为空字符串，此时仅显示物种名 |
| names.moves、abilities、held_items、natures、types、categories | 对应数据库整数 ID 的十进制字符串。types 按数据库编号读取，游戏原表跳过 009。categories 的 0、1、2 分别为变化、物理、特殊 |
| descriptions.moves、abilities、held_items | 同名实体编号，保留原始换行。缺少原文时不含该键 |
| move_description_variants | 招式 174 仅提供 `WAZAINFO_SYN_174_00` 和 `WAZAINFO_SYN_174_01` 两种描述，按原标签读取 |
| move_classes | 游戏 `wazaclassification` 的 12 个招式分类标签，如拳类、声音类 |
| rows | 882 条战斗原文，字段同 `battle/text.json`。按 dataset 和 label_name 配对，保留各自的 index、label_hash、original_text 和 text_infos |
| ui_rows | 与 rows 同格式，每种语言 381 条游戏界面文本。保留全半角、换行、占位符和控制信息 |

界面文本覆盖 `btl_reception`、`btl_preparation`、`btl_pokeselect`、`rank`、`btl_app`、`btl_pokelist`、`btl_result`、`btl_condition` 和 `btl_state_syn`。用 `dataset` 和 `label_name` 共同定位，勿按行号或显示文字跨语言关联。比如 `btl_app/msg_ui_btl_item` 的繁中原文与特性横幅不同。

`battle/locales/coverage.json` 记录游戏版本、资源摘要、语言映射、战斗与界面文本数量和各语言的 reports。counts 按表计数，missing 列出各表未收录的数据库编号（招式 174 的两种描述另存）。legacy_name_differences 保存旧名称和游戏原文，parameter_differences 和 ui_parameter_differences 分别按战斗与界面数据集及标签保存简中及当前语言的有序参数。读取时不要假定各语言使用相同数量和顺序的占位符。

## 队伍清单与字段

[队伍清单](teams/manifest.json) 使用 schema 4。按 `seasons.<赛季>.modes.<模式>` 获取队伍文件的 `file` 和 `sha256`。赛季键为 `ma` 至 `md`，模式为 `singles` 或 `doubles`。当前对战规则支持 M-C 和 M-D。

队伍文件以队伍 ID 为键。`members` 按登记顺序保存六名成员。`form` 是战斗形态键，`item_id`、`ability_id`、`nature_id` 和 `move_ids` 中的编号是整数，无道具时 `item_id` 为 null。`sp` 依次对应 HP、攻击、防御、特攻、特防、速度。详见[抽队示例](USAGE.md#抽取完整队伍)。

## 游戏形态与战斗身份

图鉴保留 254 个物种、433 个原始游戏形态。展示、识别和保存队伍时使用原始键。组队校验、对战和训练时使用战斗键。图鉴中的 battle_form_id 字段已移至独立的[映射表](pokemon/game_to_battle.json)，表中直接给出完整战斗键。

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
assert original["labels"]["zh"] == "心形造型"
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
- 旧版图鉴内的种族值、属性、特性、体重和参战状态已集中到 `battle/forms.json`。每个战斗键只保存一条记录。stats 依次为 HP、攻击、防御、特攻、特防、速度。weight_hg 为整数，每单位 100 克。type_ids 为有序属性编号。ability_ids 用 primary、secondary、hidden 标记特性槽。
- 图鉴保留物种名称 names、形态标签 labels 和外观 appearances。default 或 M、F 分别指定默认或性别外观。图片分别位于 icons/pokemon/normal 和 icons/pokemon/shiny。火炎狮的普通形态有两种性别外观。谜拟丘现形缺少独立图标，appearances 为空。共用图标不决定战斗身份。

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
| battle/abilities.json | 整数 ability_id。气闸编号为 76。灾祸之鼎、剑、简、玉依次为 284–287 |
| battle/held_items.json | 整数 item_id。图像使用 icons/items/{item_id}.png，icon_file 保留来源文件名 |
| battle/text.json（text 包） | index 与 label_hash 为整数，text_infos 是结构化数组，original_text 保留原文和换行 |
| battle/types.json | 属性 type_id 为整数 0–17，18 为星晶占位。category_id 的 0、1、2 分别为变化、物理、特殊 |
| battle/typechart.json | 规则包的属性倍率表，攻击为行、防御为列，JSON 键为编号的十进制字符串，缺省倍率 1 |
| battle/moves.json | move_id、type_id、category_id 和 max_pp 均为整数。max_pp 已按 Champions 计算，不能重复加成。power 和 accuracy 为 null 时表示没有固定值，命中率使用整数百分数 |
| battle/learnsets.json | 每个可选战斗键对应已展开、去重、升序的整数招式列表。对战中变化的形态沿用进场配招 |
| battle/rules/ | [赛季预设、白名单和实验定义](battle/rules/README.md) |

`in_text_export` 仅标记原文收录情况。`battle_supported` 反映基础招式状态。522 个标记可用的招式中，520 个出现在学习表中。拍击和挣扎没有当前可选形态的学习记录。组队时检查形态学习表和赛季规则。若需要判断多个招式、特性、道具组合及事件执行，仍需对战引擎。

## 来源与核验

形态键、体重和文本来自 Android 1.3.1（4119）的已核验表。原图鉴和图标参考神奇宝贝百科与 PokéAPI。战斗参数、形态关系、学习表和赛季限制按 [Pokémon Showdown 24c80ee](https://github.com/smogon/pokemon-showdown/tree/24c80eefdadc02bbcac1d3a3e69c9f89dad244f7) 的 Champions 模组核对。游戏文本和图像权利归原权利人。Showdown 的许可见 battle/NOTICE.txt。详见[数据核验与打包](RELEASING.md)。

## 历史迁移说明

以下版本号、字段和示例均来自版本重置前的资料，仅供转换已有存档。旧标签和下载附件已移除。新项目请使用[当前版本](#当前版本)的字段与编号。

### 版本重置前的历史说明（旧 4.0.0）

组合包 4.0.0 使用 core 1.3.1-r11（schema 8）、rules 4.0.0（schema 5）、teams 4.0.0（schema 4）和 icons 1.0.1。下载锁仍为 schema 3，参数协议仍为 capability 6。旧的核心包、规则包和队伍包不能与新版混装。游戏版本和战斗形态键不变。

### 从 3.0.0 迁移

| 数据 | 4.0 读取方式 |
| --- | --- |
| 形态 | 从 dex 外层键和 forms 子键读取原始编号。移除行内重复的 dex_id 和 form_id。组队仍用战斗键。eligibility 由 forms.status 派生。 |
| 特性和道具 | 表内编号、形态槽、变化条件、白名单、延长效果和实验定义的 validate_as_id 均为整数。JSON 对象键仍为字符串，特性效果和参数表用三位键，如 `f"{ability_id:03}"`。 |
| 名称与说明 | 招式、特性和道具使用 names.zh、names.en、names.ja。空描述和双横线统一为 null。特性的 common_count、hidden_count 只保留在原始来源中。按赛季统计时遍历 allow.forms 的特性槽并检查 allow.abilities。 |
| 招式 | available 改为 battle_supported。登记资格取学习表和赛季白名单交集。 |
| 性格 | battle/natures.json 按引擎 Nature 顺序编号 0–24。increased_stat 和 decreased_stat 使用 stats 下标 0–5（HP、攻击、防御、特攻、特防、速度）。中性性格的两个值均为 null。0 是有效性格。 |
| 队伍 | form、sp 不变。item、ability、moves、nature 改为 item_id、ability_id、move_ids、nature_id。无道具用 null。读取首个来源的 paste 用 `team["sources"][0].get("paste")`。保留原始 rank 文本，包括 Top 8 等区间。 |
| 战斗文本 | battle/text.json 顶层为 language 和 rows，language 是 sch。 |
| 本地排位统计 | 清单 schema 2。items、abilities、natures 各行的 id 为整数。性格修正查性格表，缺少使用率时省略 usage_pct。 |

将旧 full.zip 解压到独立目录。以下命令在新版源码根目录执行。第二条仅在本地已有旧版排位表时使用，会先校验所有摘要和分组，再整体替换。保留旧快照以便旧环境复现。已迁移或全新拉取的统计无需重复转换。最后一条需要完整本地排位数据。

```sh
python3 -B scripts/migrate_v4.py --check-teams /path/to/extracted-v3
python3 -B scripts/migrate_v4.py --rankings
python3 -B scripts/update_data.py --check
```

转换自存的 3.0 标准成员可调用 `scripts.migrate_v4.member(row)`。这只转换字段，登记合法性由引擎校验。下文历次迁移说明按当时版本记录。

### 从本地预览 2.12 迁移

规则清单 schema 4 删除赛季字段 `bring`。每个赛季只配置一次登记、等级、白名单、超级进化、公开队表与回合上限（120）。引擎按模式决定选出、站位和结算。

M-C 和 M-D 的单打队伍池与双打池绑定相同的赛季规则。形态变化表补充了牵绊变身甲贺忍蛙使用甲贺忍蛙进化石的路径，原始形态和战斗编号均未改变。

### 从本地预览 2.11 迁移

规则 2.10.0 要求 capability 6。参数协议共 495 个字段。新增怨恨的 PP 扣减量（180，drain_pp，默认 4）、轮唱的连携威力倍率（496，combo_power_factor，默认 2）和花粉团的友方治疗分母（676，ally_heal_divisor，默认 2）。换用新规则时同步导出校验器并更新引擎锁。

战斗关系中每个招式标记只能用于对应字段，也可以显式列出招式 ID。延长天气、场地与墙的道具引用按当前战斗关系生成，一件道具可以同时延长多种效果。

### 从本地预览 2.10 迁移

规则 2.9.0 要求 capability 5。新增 [战斗关系](battle/interactions.json)，由 DB 打包和引擎构建共用同一份引用校验。属性使用 0 至 17 的整数，招式使用数字 ID，道具使用原有字符串键。字段分工如下。

| 字段 | 用途 |
| --- | --- |
| status_immunity、type_rules | 异常状态免疫、粉末、剧毒、毒菱、恶作剧之心、逃脱、寄生种子、解冻及隐形岩属性 |
| weather、terrain、screen_extender | 招式属性转换、增减伤、天气必中、场地阻挡、延长道具。倍率和回合数仍在 mechanics.json |
| fling、berry_cures、mental_herb | 投掷的附加效果、七种树果的治愈范围和心灵香草的解除顺序 |
| move_rules | 直接使用 effects/moves.json 中已有的原生标记，或显式指定招式 ID 列表。新增事件类型仍需引擎支持 |

[形态变化表](pokemon/form_changes.json) 的 96 条记录中，89 条由超级进化触发，7 条由特性触发。超级进化按超级石的来源形态和目标逐条导出。例如甲贺忍蛙的 0658:000、0658:001 都可用道具 2577 变为 0658:003，登记资格仍按赛季分别检查。赛季开关与白名单各自独立。天气免疫事件共用中毒标识，因此日照的 prevent 必须同时包含或同时省略 psn 和 tox。

气象球和大地波动保留 1 至 255 的基础威力，生效时按 32 位无符号整数计算。倍率为 1 至 8，乘积上限 2040。锁定连续行动为 2 至 254 回合，最小值不得超过最大值。旧引擎继续使用原锁。

### 从本地预览 2.9 迁移

规则 2.8.0 要求 capability 4。规则清单将 [参数协议](battle/parameter_protocol.json) 列入 resources，并以 `validator_sha256` 记录校验器源码按 LF 规范化后的摘要。引擎独立声明支持的能力版本，构建时核对协议和本地校验器。旧引擎继续使用原锁。

- 协议按分组和编号声明字段、类型、单位、取值范围、数组长度及联合约束。数值仍在 mechanics.json 和 effects 下的三张参数表中。完整的 [参数表](dist/reports/parameters.md) 由打包脚本生成。
- 规则 2.8.0 中气象球和大地波动的威力乘积上限为 255，该限制在 2.9.0 中已放宽。PP 恢复量与熟成倍率的乘积仍不能超过 255。持续回合上限为 254，255 留作特殊值。
- `one_based` 只在生成 Rust 数组时补下标 0。大将的零倒下档固定为 4096。替身的判定、消耗与耐久共用向下取整后至少为 1 的 HP 值。取整、事件顺序、随机数和状态判断由引擎维护。

### 从本地预览 2.8 迁移

队伍模块 3.1.0 的 [清单](teams/manifest.json) 使用 schema 3。原来读取 `seasons.md.file` 的双打客户端改读 `seasons.md.modes.doubles.file`，单打使用 `seasons.md.modes.singles.file`。文件路径相对 DB 根目录。客户端应检查该模式是否存在。[抽样脚本](scripts/sample_team.py) 默认双打，每套完整配置在指定池中等概率抽取一次。

- 先按赛制分组，再分单打和双打。每个池有独立的 `file`、`count`、`sha256`、`rule` 和各来源的 `sources` 统计。当前 M-C 和 M-D 的单打、双打均通过各自赛季的同一份规则白名单。其他池的 `rule` 为 null，表示只做基础数据和组队检查。
- 队伍键沿用 VGCPastes ID，其他来源用 `battleteamtrace-原编号` 或 `pokemonchamp-原编号`。每队的 `sources` 数组保留所有匹配记录的来源、编号及可用的 paste。顶层 `player`、`date`、`event`、`rank` 取首条记录，`paste` 可为 null。成员结构见 2.6 迁移说明。
- 同池按六只成员的形态、道具、特性、性格、能力点和招式去重，忽略成员与招式的排列。优先保留 VGCPastes，其次 BattleTeamTrace，最后口袋训练家图鉴，同一来源按编号排序。不同赛制或模式互不合并。
- 清单顶层 `sources` 锁定输入摘要。各池按来源列出候选数 `total`、净新增数 `added` 和过滤原因 `excluded`，其中 `duplicate` 和 `cross_source` 分别记录站内及跨来源重复。口袋训练家图鉴另在清单顶层 `sources.pokemonchamp` 记录快照总数 `total` 和按赛制列出的待核验编号 `unverified`，后者不计入各池候选数。该来源的各池统计还会在有无效配置时提供 `rejected`，按编号给出过滤原因。重复记录可在保留队伍的 `sources` 中找到。详见[更新队伍](RELEASING.md#更新队伍)。

### 从本地预览 2.7 迁移

规则清单的 capability 升至 3。旧引擎请继续使用原锁。组队白名单与 `mega` 字段不变。独立参数和原生绑定使用以下三张表。JSON 对象的键均为字符串。

| 路径 | 键与职责 |
| --- | --- |
| battle/effects/abilities.json | 三位特性编号。覆盖可选和战斗限定形态实际拥有的 228 个特性 |
| battle/effects/items.json | 道具编号。覆盖 178 件道具，含投掷威力、类别、能力变化等 |
| battle/effects/move_parameters.json | 十进制招式编号。记录 123 个招式的特殊参数，含变威力分档、持续回合、状态抽样和 PP |

`native` 标识原生处理逻辑。引擎按 DB 编号绑定，校验对应处理器。每条 `handlers` 记录给出事件、作用范围及可选顺序参数。空数组表示引擎在特定流程直接判定，例如飘浮的免疫。可调数值位于 `params`，当前分别有 133 个特性和 65 件道具带有独立参数。其余效果仍可通过事件、标签、道具表或形态关系关联原生逻辑。新增回调需要同步修改引擎并核验来源锁。

倍率以 4096 为单位，生命宝珠为 5324，强行特性为 5325。概率使用分子、分母二元数组。HP 门槛按整数百分比比较，回复或扣血的分母存为 `*_divisor`。分档威力的 thresholds 升序排列，达到阈值时进入下一档。打草结和踢倒按 0.1 kg 计重，重磅冲撞和高温重压使用重量比。天气预报通过属性编号选择形态，变化目标统一查 pokemon/form_changes.json。

`dist/reports/coverage.json` 逐编号列出原生绑定、参数、事件和形态变化。它是核对清单，每个招式的 core 记录基础字段，effect 含完整附加效果。特性和道具的 metadata 含标签、投掷威力或能力变化。shared 指向共用规则或其他招式的条件参数。登记时使用赛季白名单，战斗中取得的特性及形态不据此获得组队资格。

#### 参数约定

- `chance` 和 `physical_chance` 为分子与分母。`flinch_percent` 是追加畏缩的整数百分比。孢子的 `status_cutoffs` 是睡眠、麻痹、中毒的累计上界，依次与同一次 0 到 99 的抽样结果比较。
- `_stages` 表示有符号的等级变化。`_factor` 为整数倍数，`_q12` 表示以 4096 为一倍的倍率。`damage_halves` 以半点伤害为单位。大将和节拍器按次数索引六档表，最大档位不超过 5。
- `hit_distribution` 按数组位置等概率抽取 2 到 5 次的连击次数，重复项表示权重。`binding_min_turns` 至 `binding_max_turns` 表示束缚伤害持续回合，`locked_min_turns` 至 `locked_max_turns` 表示连续行动的回合数，上下界均含。
- `turns` 按相应效果的计时点计算。例如灭亡之歌是初始倒数，睡觉含苏醒检查，祈愿和预知未来是延迟回合。引擎负责结算时机、取整、形态和条件判定。修改规则后必须重新打包、更新引擎锁并重建。

### 从本地预览 2.6 迁移

`teams` 是独立可选模块，也包含在完整包中。2.0.0 取消 `teams/templates.json` 单体模板。依赖旧模板的引擎应继续锁定原来的 teams 1.0.0。2.0.0 读取端从 [teams/manifest.json](teams/manifest.json) 的 `seasons` 选择赛制，再按 `file` 读取相对 DB 根目录的 JSON，每次等概率抽一条完整队伍。示例见 [sample_team.py](scripts/sample_team.py)。

- 赛制键与规则文件使用相同的短名，如 `md`。每项给出 `format`、`rule`、文件名、收录数、来源总数、过滤统计、源包与队伍文件的 SHA-256。M-C 和 M-D 通过对应规则的四组白名单检查。M-A 和 M-B 只做基础检查，`rule` 为 null，不能据此认定通过历史赛制校验。
- 文件以 VGCPastes Team ID 为键。每队包含 `player`、分享日期 `date`、赛事 `event`、名次 `rank`、`paste` 和六个 `members`。访问 https://pokepast.es/ 后接 paste 值即可查看来源。分享日期不代表月度排位赛季。投稿样本的出现次数不能代表天梯使用率。
- 成员字段为战斗键 `form`、道具字符串编号或 null `item`、三位特性编号 `ability`、四个整数招式编号 `moves`、英文性格 `nature` 和六个整数能力点 `sp`（HP、攻击、防御、特攻、特防、速度）。保留原始出场列表和招式顺序。仅在形态与超级石能确定登记形态且初始特性有效时接受超级形态记录。
- 整队过滤缺项、非法数值、招式学习或特性不符、重复物种或道具、非本作配置及白名单冲突。每队只统计首个过滤原因。同一赛制按成员和招式排序后去重，其余配置参与比较，保留字典序最小的 Team ID。更新步骤见 [RELEASING.md](RELEASING.md#更新队伍)。

### 从本地预览 2.4 迁移

核心数据和图标不变。规则 schema 3 删除 `ban`，按赛季显式列出 `allow.forms`、`allow.moves`、`allow.abilities` 和 `allow.items`。旧配置须按原来允许的范围重建。不要直接把禁用编号复制到白名单。超级进化由 `mega` 控制。详见[组队准入](battle/rules/README.md)。

规则清单的 resources 锁定属性表及以下两个文件。capability 表示引擎支持的规则能力版本，showdown 记录生成时的源码提交。

- `battle/effects/moves.json` 用 move_id 关联所有可用招式。power_mode 和 accuracy_mode 明确威力、命中率的处理方式。base_pp 用于基础 PP，实战最大 PP 直接读取核心表的 max_pp。需要原生逻辑的行为通过 native 与引擎核对。
- `battle/mechanics.json` 记录能力点数、伤害、异常状态、天气、场地及其他持续效果的参数。`_q12` 以 4096 表示 1 倍。sleep_checks 为等概率抽样列表，包含醒来时的检查，重复值代表权重。取整、判定顺序和事件处理由引擎执行。

### 从本地预览 2.3 迁移

核心数据的 schema 从 6 升至 7。招式、特性、战斗文本由 CSV 或 TSV 迁至同名 JSON 数组。道具仍是 JSON 数组。四张表中的 `available` 和 `in_text_export` 字段出现时均为 JSON 布尔值。编号与学习表、规则中的引用类型保持一致，保留前导零的编号始终按字符串读取。现有图鉴、映射、战斗键、属性表、变化关系和学习表的读取方式不变。图标包保持原格式。

```python
import json
from pathlib import Path

moves = {m["move_id"]: m for m in json.loads(Path("battle/moves.json").read_bytes())}
assert moves[1]["available"] is True
assert moves[1]["power"] == 40
```

根清单的 `sources_sha256` 对应来源锁经键排序、无多余空白、ASCII 转义的 JSON 的 SHA-256。构建输入和审阅记录保留在仓库中，不随 ZIP 分发。详见[版本更新步骤](RELEASING.md#来源锁与版本更新)。
