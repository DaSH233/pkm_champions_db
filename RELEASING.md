# 发布数据

## 来源锁与版本更新

`sources.lock.json` 记录游戏版本及构建号、Showdown 提交和四类语义摘要、正式赛季参数、编号基准摘要、来源与参考文件的 SHA-256。常规校验和打包离线执行，不会替你接受数据变更。来源文件在 `sources/`，独立参考表在 `tests/reference/`。只要来源有变化，先审阅再刷新清单。

1. 在旧版 DB 上对比新资料。形态表使用下文的 `check_forms.py`。以下三条命令分别用于候选资料目录、Showdown 导出、完整包，任选相应输入。输出 JSON，退出码 0 表示无差异，1 表示发现差异。目录内识别 `moves.tsv`、`abilities.tsv`、`held_items.json`、`text.csv`、`showdown.json` 及 `battle/rules/*.json` 预设。目录模式只核对已提供的表，每张表应提供全量记录。完整包模式覆盖 schema 6、7 和 8，可检查整表删除、图片摘要、规则脚本和形态关系。

```sh
python3 -B scripts/changes.py /tmp/new-inputs
python3 -B scripts/changes.py /tmp/champions-source.json
python3 -B scripts/changes.py /tmp/new-full.zip
```

2. 复核差异。Showdown 的 `SPLIT_REVIEW` 表示共用战斗编号的形态在参数、学习表、禁表或变化路径上可能需要拆分。若出现不同学习表，生成器会拒绝合并。特性、招式和道具效果可对比数据表中的描述、参数和规则，实际机制另行验证。更新来源锁中的游戏版本、构建号和来源提交，按需更新 `sources/`、独立参考表、图鉴、映射、战斗形态和规则。只有确认该赛季约束改变时才调整锁中的 seasons。Showdown 指定提交的实际导出放在 `sources/showdown.json`。
3. 先设定 `release.json` 中的新 bundle。只有原始键映射变化时才执行下面的编号记录命令，示例版本请换成目标 bundle。脚本按版本追加变更及原因。原始编号快照保留来源版本 2.3.0，在新发布序列中对应 1.0.0。记录中每个原始键的二元数组依次为旧值、新值，`-` 表示该键不存在，null 表示资料未确认。同一批次内原始键换号可保留战斗键。失去全部原始键的战斗编号永久保留，不得在后续版本重新分配。

```sh
python3 -B scripts/derive.py --record-ids 1.1.0 --reason "游戏调整原始形态编号"
```

4. 仅在复核完来源变更后运行 `python3 -B scripts/derive.py --review-sources`。该操作核对指定提交、编号历史、正式规则、共用数据和展开后的来源，更新文件摘要及派生表。查看来源锁差异并核对独立参考值。常规检查运行 `python3 -B scripts/derive.py`，从已锁定输入重建使用 `--write`。后续按版本约定刷新清单再测试、打包。不要直接改派生表。

| 派生表 | 构建输入 |
| --- | --- |
| battle/eligibility.json | battle/forms.json 的状态 |
| battle/learnsets.json | Showdown 每个游戏形态的学习表和 game_to_battle.json |
| pokemon/form_changes.json | Showdown 变化关系及道具、游戏形态映射、sources/ability_changes.json 中按游戏目标键复核的触发特性 |
| battle/moves.json、abilities.json、held_items.json、text.json | sources 中的同名来源表，统一数字、布尔值、空值和文本结构 |

## 版本约定

本地预览运行下方检查和打包命令即可，不需要提交、打标签或上传。正式发布时只推送一个新的 `bundle-vX.Y.Z` 标签。该组合版本用于完整包、下载工具和版本索引。各模块独立编号，未改变的模块沿用原版本。已发布的标签与文件保持不变。

| 模块 | 版本来源 | 发行标签 |
| --- | --- | --- |
| core | 根目录 `manifest.json` 中的 `version` | `v1.3.1-r12` |
| text | `release.json` 中的 `text` | `text-v1.0.0` |
| icons | `release.json` 中的 `icons` | `icons-v1.0.1` |
| rules | `battle/rules/manifest.json` 中的 `version` | `rules-v1.0.1` |
| teams | `release.json` 中的 `teams` | `teams-v1.0.1` |
| full | `release.json` 中的 `bundle` | `bundle-v2.0.0` |

1. 修改基础表、文本或图标时更新根清单中的文件摘要和数量。文本按 UTF-8 读取，CRLF 转 LF 后计算 SHA-256。使用 `python3 -B scripts/release.py --refresh-core 1.3.1-r12` 根据已复核的文件更新根清单。仅修改 `battle/text.json` 或 `battle/locales/` 时更新 text 版本，刷新根清单时沿用 core 版本。core 变更时同步更新 text、rules、teams 的版本及其依赖。只有基础表更新才增加 core 版本，只有图片或图片来源索引更新才增加 icons 版本。
2. 规则、属性表或依赖的 core 版本改变时，在仓库根目录运行 `python3 scripts/rules.py --write 1.0.1`，把示例版本换成新的规则版本。打包前会核对依赖和规则清单。
3. 首版使用 1.0.0，后续发布递增 `release.json` 中的 bundle。同步更新 README 的标签与文件表，以及对应版本的[更新日志](#正式版本与更新日志)。运行以下命令检查内容和生成本地预览。不要提交 `dist/`。

```sh
python3 -B scripts/rules.py
python3 -B -m unittest discover -s tests -v
python3 -B scripts/release.py
cat dist/full/versions.json
```

打包自动在 `dist/reports/` 写入 `changes.json` 和 `changes.md`。更换版本时将本地上一版完整包保留为 `previous.zip`，相同版本重复打包沿用该基准。也可运行 `python3 -B scripts/release.py --previous /path/to/full.zip` 显式选取旧版完整包。首版 1.0.0 默认忽略缓存的历史包，仅列本版数据量。正式发布会附上 changes.json、changes.md、parameters.md 和 release.md，历史包只保留在本地。规则预设按原文件比较，招式学习记录分别列出新增与移除的编号。

4. 提交并推送到 main，确认检查通过后给同一个提交打标签。以组合版本 1.0.0 为例：

```sh
git tag bundle-v1.0.0
git push origin refs/tags/bundle-v1.0.0
```

[GitHub Actions](https://github.com/DaSH233/pkm_champions_db/actions/workflows/release.yml) 先验证数据准确性和文件清单，再测试锁定与下载，再为新增模块发布 ZIP 和逐文件清单。已有发行版仅在附件摘要一致时复用。最后发布完整包和 `versions.json`，将该组合设为 Latest。首次发布由工作流为各模块创建标签，包括保留原版本号的 Core。发布仅使用仓库自带的工作流令牌。

网络失败时可重跑失败的标签工作流。若发现同名草稿，先检查上传情况并清理未发布的草稿，再重跑。若已发布文件摘要冲突，检查版本号、数据和压缩环境，保留旧附件并使用新版本。不要移动已发布标签。历史构建按固定 URL 及锁文件校验，无需访问 Latest。

## 清单的区别

根目录 schema 8 清单覆盖基础表、游戏文本和图片，规则清单覆盖规则、属性表、招式、特性、道具效果和机制参数。ZIP 同级的发行版清单只覆盖对应 ZIP，清单本身无需放入解压目录。完整包附带原始根清单和规则清单。

## 数据来源

数据来自 Pokémon Champions Android 1.3.1（4119）、神奇宝贝百科和 PokéAPI。游戏名称、文本与图像的权利归原权利人。

## 数据核验

运行 `python3 -B tests/test_accuracy.py -v` 可以单独检查游戏数据。普通 main 推送与拉取请求只检查规则、README 下载链接和版本约定。推送 bundle-v 标签或手动运行工作流时才执行完整测试和发布预检。手动运行不会发布。发布任务必须等待检查通过。核验只使用标准库，参考文件保存在 `tests/reference/`，不随数据包分发。更新游戏版本时单独审阅来源和差异，不能把待检查的表直接复制为参考值。

- `weights.tsv` 保留 Android 1.3.1 的形态键、原始体重索引和重量。图鉴按四位全国编号和三位形态编号组织。须先将 ZKN_WEIGHT 的[游戏内部编号](https://bulbapedia.bulbagarden.net/wiki/List_of_Pok%C3%A9mon_by_index_number_in_Generation_IX)映射到全国编号，再以全国编号、形态编号匹配 ZKN_FORM。参考表中 `-` 代表无体重来源。427 项有值的体重均与对应形态的 Showdown 记录核对。
- `abilities.tsv` 使用同版游戏文本中的 230 个特性编号和简中名称。所有特性 ID 均为唯一的三位数字字符串。气闸沿用 [PokéAPI 的 76 号](https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/abilities.csv)。
- `profiles.tsv` 、`moves.tsv` 和 `typechart.tsv` 依据 [Pokémon Showdown 24c80ee](https://github.com/smogon/pokemon-showdown/tree/24c80eefdadc02bbcac1d3a3e69c9f89dad244f7/data) 的图鉴和 Champions 修正表核对种族值、属性、324 项属性倍率、招式分类、威力、命中与 PP。纯外观形态共用对战数值，PP 使用 Champions 换算。此检查不判定赛季合法性。
- 战斗文本对照 Android 1.3.1 原始导出文件的 SHA-256，同时检查每个数据集内的索引、标签名和标签哈希唯一性。
- `items.tsv` 以游戏道具 ID 关联简中名称和已复核的 PNG 摘要。其中 35 张沿用 icons 1.0.0 的 160×160 图标，另 143 张来自 Android 1.3.1 的 `uisprites/item/l`。按 `MDIcon02_item.iconSheet` 中的道具 ID 定位 Sprite 和 Texture2D，并核对纹理名末尾的道具 ID。读取本地文件使用数字 ID，`icon_file` 保留来源文件名。

## 参数协议与效果维护

只调整数值时，修改 battle/mechanics.json 或 battle/effects 下相应的参数，按版本更新步骤打包并更新引擎的 rules 锁，保留独立锁定的其他模块。检查 dist/reports/parameters.md 中的单位、边界与联合约束。生成器会验证整组数据，包括对 core 基础威力的依赖。

字段、类型或约束变更时，维护 battle/parameter_protocol.json。通用校验逻辑只在 scripts/mechanics.py 修改。复核不兼容变更并同步提升协议 capability 和引擎 SUPPORTED_CAPABILITY。审阅后从 DB 根目录导出本地校验器，并检查两端一致性。

```sh
python3 scripts/export_protocol.py ../pkm_battle_engine/tools/mechanics.py
python3 scripts/export_protocol.py ../pkm_battle_engine/tools/mechanics.py --check
```

引擎只加载本地校验器。规则清单记录校验器摘要，导出的文件记录协议摘要。修改任一文件后刷新规则清单，执行两端测试。引擎完成一次锁定构建后，运行 `python3 tools/test_rule_variants.py behavior.json`，在临时目录重建两种有效规则，另检查一组越界规则被拒绝。behavior.json 记录锁定版本和各组变参的测试结果。变更 battle/interactions.json 后需核查引用编号和对应场景，更新规则版本及组合包版本。

打包后在引擎项目运行 `python3 tools/audit_effects.py bindings.json`，检查锁定数据的每个独立参数和通用字段能否找到原生引用。该报告不验证条件能否触发，仍需运行对战回归。

按 [效果表格式](SCHEMA.md#当前版本) 维护 battle/effects 下的数据。新增原生回调、调整转发路径或更改特殊威力算法时，在引擎项目中更新对应的生成表、tools/db_compiler 和原生结算。DB 保留可调参数、道具投掷威力和能力变化。timing 只填写偏离默认值的顺序项。变更事件顺序后需要重建引擎。

在引擎运行 champions_effects_have_native_owners、champions_bound_parameters_are_executed 和 champions_modifiers_follow_the_compiled_rules 测试。查看 dist/reports/coverage.json 与 changes.json，确认变更范围。引擎的 effect_coverage() 提供包含原生绑定的完整视图。

## 更新队伍

在仓库根目录使用 Python 3.10+ 标准库执行。默认更新全部来源和赛制，合并时按赛制和单打、双打分别去重。详见[清单格式](SCHEMA.md#队伍清单与字段)。

```sh
python3 -B scripts/update_teams.py --dry-run
python3 -B scripts/update_teams.py
python3 -B scripts/update_teams.py --reg M-D
python3 -B scripts/update_teams.py --source battleteamtrace --reg M-C
python3 -B scripts/update_teams.py --source pokemonchamp
python3 -B scripts/update_teams.py --source pokemonchamp --from-dir DIR
python3 -B scripts/update_teams.py --offline
python3 -B scripts/update_teams.py --check
python3 -B scripts/sample_team.py M-D --mode singles --seed 7
python3 -B scripts/sample_team.py M-C --mode doubles
```

`--reg` 和 `--source` 均可重复，未选的来源和赛制保留本地数据。`--dry-run` 只预览，`--offline` 从快照重建，`--check` 离线逐文件核对。提交写入前先校验候选，替换失败时回滚。

| 来源 | 采集范围 | 本地镜像相对 DIR 的路径 |
| --- | --- | --- |
| [VGCPastes](https://docs.google.com/spreadsheets/d/1axlwmzPA49rYkqXh7zHvAtSP-TKbM0ijGYBPRflLSWw/) | 通过 [MunchStats](https://github.com/PizzaTimeJoshua/munchstats/tree/teams-data/app) 获取 Champions VGC 双打包，检查大小、摘要、格式和条数 | `vgcpastes/index.json` 和 `vgcpastes/champions-m*.json.gz`，兼容这两类文件直接放在 DIR 下的旧镜像 |
| [BattleTeamTrace](https://battleteamtrace.goriwaku.com/p/threats) | 按赛制索引加载有完整配置的赛事，以 battleFormat 区分单双打，跳过只有阵容或多种备选配置的记录 | `battleteamtrace/p/threats` 文件及 `battleteamtrace/official-threats/regulation-m-*/` 下的 index.json 和赛事 JSON |
| [口袋训练家图鉴](https://www.pokemonchamp.club/teams/) | 从列表取单双打标签，待核验记录只进快照。优先读取赛制字母，月赛 M-1 至 M-2、M-3 至 M-5、M-6 至 M-8、M-9 分别对应 M-A、M-B、M-C、M-D。新月赛须核对后补充映射 | `pokemonchamp/teams/index.html`、`pokemonchamp/teams/page/2/index.html` 等分页和 `pokemonchamp/teams/编号/index.html` |

运行 `python3 -B scripts/update_teams.py --source pokemonchamp` 单独刷新高分队伍库。脚本标识 ChampionsDB 客户端，按简体中文 HTML 逐页限速读取公开列表和详情，不需要登录。同步范围为 `/teams/` 全部分页，不包含独立的赛事目录。2026-12-16 首次完整同步覆盖 17 页、398 个编号。每次刷新核对页码、总数、唯一编号和详情页规范链接，再按范围整体替换该来源。遇到超时、连接中断或 502、503、504 最多再试两次。403 不重试。单独更新失败时保留原快照并报错。多来源刷新遇到该站网络异常会警告并沿用原快照。

`sources/pokemonchamp.json.gz` 按赛制保存每支队伍的编号、模式、月赛、公开租借码（如有）、六只成员的卡片字段 `card` 和转换结果 `sets`。未能转换时记录 `parse_error`。标注待核验的队伍保留为 `unverified`，不猜测对战模式。快照总数等于清单 `sources.pokemonchamp.unverified` 各赛制的编号数加上各个池的该来源候选数。只有通过配置和规则检查、去重后的队伍进入抽样池。

一起审阅 `sources/vgcpastes/`、`sources/battleteamtrace.json.gz`、`sources/pokemonchamp.json.gz` 和 `teams/` 的改动。两个新增来源保存标准化记录，不保存网页。仅 `teams/` 下的清单、队伍和来源说明进入发布包。检查[各池统计](teams/manifest.json)，尤其是收录数下降时。队伍内容或 core 依赖改变时递增 release.json 的 teams 和 bundle，按上文测试并运行 `python3 -B scripts/release.py`。仅更新队伍无需变更规则版本。

## 赛季与招式维护

新增赛季时在 sources.lock.json 的 seasons 登记参数，独立维护各赛季的四组白名单。审阅通过后以 scripts/catalog.py 的 `digest(allow)` 更新对应 allow_sha256。default_season 控制默认赛季，showdown.learnset_format 单独指定学习表来源。上游原始禁表用于审计，新增内容不会自动入选。改动机制参数时同步检查引擎支持的范围和能力版本。

将 SD 指向锁定提交的 Showdown 工作目录。在仓库根目录导出并比较招式行为。

```sh
bun --tsconfig-override="$SD/tsconfig.json" scripts/move_effects.ts "$SD" > /tmp/champions-move-effects.json
diff -u battle/effects/moves.json /tmp/champions-move-effects.json
```

审阅通过后替换 battle/effects/moves.json，以文件原始字节计算 move_effects_sha256。复核 battle/interactions.json 的 move_rules 覆盖列表，未覆盖的原生规则随引擎默认值更新。新增原生回调须同步实现并登记到引擎 tools/db_compiler/native_moves.json。使用 export_protocol.py --check 核对引擎校验器，刷新规则清单并运行两端测试。

## 数据来源复核

[字段与编号约定](SCHEMA.md)列出了当前数据结构与旧存档迁移说明。tests/reference/profiles.tsv 以全国编号和游戏形态编号为键，showdown_forme 仅供复核来源。一个游戏形态对应多个模拟器形态时，所有战斗参数必须相同。对照文件与打包输出分离，常规检查不需要安装引擎。

对照已固定提交的 Pokémon Showdown 工作目录进行深度复核时使用 Bun 和 Python。导出路径放在本仓库的数据目录之外。

```sh
bun scripts/showdown.ts /path/to/pokemon-showdown > /tmp/champions-source.json
python3 -B scripts/verify_showdown.py /tmp/champions-source.json
```

脚本确认来源提交与工作区，按编号和形态标记查找模拟器记录。它展开 Champions 学习表并用 M-D 分别验证每个单招组合，再用 M-C 检查所有可选形态。M-C 和 M-D 禁表来自同一版本的 config/formats.ts。变更来源版本时先审查新旧数据、形态映射和来源提交，再按来源锁更新步骤复核摘要。导出数据与库中记录不一致时拒绝刷新。

常规 CI 使用上述摘要复核战斗参数、学习表、形态变化与禁表。形态标签、名称和图标按稳定编号另行检查。旧版 forms.csv、names.csv、base_form_aliases.json 已从发布包移除。数据生成和验证都不依赖旧版 SDK。

## 游戏更新时核对形态

先将新版本完整形态表整理成 UTF-8 TSV 或 CSV，包含 `dex_id`（四位全国编号）和 `form_id`（三位原始形态编号）。保留前导零。可选列 `zh`、`en`、`ja`、`normal_icons` 和 `weight_sch` 分别沿用 tests/reference/form_labels.tsv 和 weights.tsv 的格式。另支持 weight_index、showdown_forme、weight_hg、status、stats、type_ids、ability_ids、learnset。stats、type_ids 和 learnset 是英文逗号分隔的整数，ability_ids 是带特性槽的 JSON 对象，缺失战斗值用 `-`。默认输入为完整表。对部分形态导出加 `--partial` 跳过删除判断，例如 `python3 -B scripts/check_forms.py tests/reference/profiles.tsv --partial`。未知列和重复表头会被拒绝。

```sh
python3 -B scripts/check_forms.py /tmp/new-game-forms.tsv
```

脚本只读取文件。退出码 0 表示所提供的字段一致，1 表示有差异，2 表示输入有误。只提供两列编号时无法检测同号形态的内容变化，建议同时提供标签、图标和体重。检查结果不代替对战机制核验。

| 输出 | 复核操作 |
| --- | --- |
| ADD | 为新增原始键补充图鉴和映射。先核实战斗行为，再决定共用已有战斗键、分配新键或标记为未确认 |
| REMOVE | 检查导出是否完整、原始编号是否变更以及是否还有其他外观共用战斗键 |
| REVIEW | 同一编号下的字段变化。按输出的战斗键检查是否影响共用数据，特别留意游戏复用了原始编号的情形 |

若游戏仅调整原始编号，保留现有战斗键，更新图鉴、映射和按原始编号索引的来源对照表，再重新核验。不要按编号顺序重排战斗键。更新后重跑检查，按上面的步骤刷新清单和打包。

### 外观分组核验

`pokemon/game_to_battle.json` 是随 core 和 full 分发的唯一映射。打包时检查重复键、未覆盖或多余的原始键、跨物种引用、缺少目标的映射以及无人引用的战斗记录。tests/reference/cosmetic_forms.json 是独立复核清单，仅供仓库校验。每个键是战斗键，值按升序列出同物种中对应的全部原始形态编号，包括与战斗编号相同的成员。单一原始编号与战斗编号相同时可省略。战斗编号独立于原始编号，校验时将战斗键反查为原始形态后再与上游核对。

新增分组前对照原始形态的种族值、属性、体重、特性槽、学习表、赛季限制、形态变化和专属机制。数值相同也要核对招式与特性的形态分支，例如米立龙。出现独立行为时拆分战斗记录，继续保留全部游戏编号。更新图鉴、战斗记录、资格列表和学习表后，在复核清单中记录分组。打包时按原始编号重新展开参数和学习表，逐项对照分组前的来源摘要。若只有外观分组变化，来源摘要应保持不变。

## 正式版本与更新日志

Bundle、Rules、Teams 和 Icons 各自使用 X.Y.Z。不兼容的格式或协议变更升主版本，兼容的新数据、赛季或平衡调整升次版本，纠错升补丁版本。Core 保留游戏版本和 -r 修订号。Bundle 至少按变更最大的模块升级。同版内容不可替换。Rules 的 schema、Capability 或校验器摘要变化会影响已有引擎的检查，需升 Rules 主版本。

为每个 Bundle 新增 releases/X.Y.Z.md，描述实际行为变化。主版本升级时必须有「## 迁移」及操作说明。预览仅使用本地 dist 或 CI 产物，避免给预览打正式标签。

运行 `python3 -B scripts/release.py --check-release` 会通过已认证的 gh 下载版本号最高的正式 Bundle，并核对完整包摘要。后续版本离线比较可加 `--previous /path/to/previous/full.zip`，同目录须有 versions.json。检查 dist/reports/release.md 与 changes.json 后再打 bundle-vX.Y.Z 标签。发布时重新获取基线，自动生成 GitHub Release 正文，完整包附带差异和参数报告。首次发布时，GitHub 查询成功且无正式 Bundle，除 Core 外所有模块必须为 1.0.0。此时忽略本地历史包，仅生成首版数据量。后续缺少基线或校验失败会阻止发布。

与 SDK 联动时先做本地联合验证，再发布 DB。等待线上 versions.json 和模块 ZIP 可下载后再推送 SDK 版本更新。

## 重建四语游戏文本

使用 pkm_logs 的 `scripts/champions/export_game_text.py` 从 Android 1.3.1（4119）UnityData 包导出原文。目录中应有 source.json 和 sch、tch、usa、jpn 四个 JSON，均包含各自的 monsname_syn。导出按照资源路径区分同名的宝可梦名称表。

```sh
export_dir=../pkm_logs/.runtime/champions-md/PokemonChampions-1.3.1-UnityData/text_data_export
python3 -B scripts/locales.py --source "$export_dir" --write
python3 -B scripts/locales.py --source "$export_dir"
python3 -B scripts/locales.py
```

第一条命令重建 text 包的 `battle/locales/`，其中 rows 来自两张战斗原文表，ui_rows 来自 [9 张界面文本表](SCHEMA.md#多语言游戏文本)，第二条逐字节复核，第三条无需原包即可离线验证。检查 coverage.json 中的缺项、名称和参数差异后，按版本约定刷新根清单并更新相应模块版本。更换游戏版本时重新核对 catalog 摘要、属性编号、分类标签及战斗文本基准。
