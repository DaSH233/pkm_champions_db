# 发布数据

日常采集、候选生成、差异审核和本地应用见[更新数据](UPDATING.md)。应用后先核对版本和变更记录。本文保留分步核验、手动维护与正式发布流程。统一入口已重建相应清单、派生表和来源摘要，无需重复记录编号迁移。

## 来源锁与版本更新

`sources.lock.json` 记录游戏版本及构建号、Showdown 提交和四类语义摘要、正式赛季参数、编号基准摘要、来源与参考文件的 SHA-256。常规校验和打包离线执行，不会替你接受数据变更。来源文件在 `sources/`，独立参考表在 `tests/reference/`。只要来源有变化，先审阅再刷新清单。

1. 在当前 DB 上对比新资料。形态表使用下文的 `check_forms.py`。以下三条命令分别用于候选资料目录、Showdown 导出、完整包，任选相应输入。输出 JSON，退出码 0 表示无差异，1 表示发现差异。目录内识别 `moves.tsv`、`abilities.tsv`、`held_items.json`、`text.csv`、`showdown.json` 及 `battle/rules/*.json` 预设。目录模式只核对已提供的表，每张表应提供全量记录。完整包模式使用根清单 schema 9，可检查整表删除、图片摘要、规则脚本和形态关系。

```sh
python3 -B scripts/changes.py /tmp/new-inputs
python3 -B scripts/changes.py /tmp/champions-source.json
python3 -B scripts/changes.py /tmp/new-full.zip
```

2. 复核差异。Showdown 的 `SPLIT_REVIEW` 表示共用战斗编号的形态在参数、学习表、禁表或变化路径上可能需要拆分。若出现不同学习表，生成器会拒绝合并。特性、招式和道具效果可对比数据表中的描述、参数和规则，实际机制另行验证。更新来源锁中的游戏版本、构建号和来源提交，按需更新 `sources/`、独立参考表、图鉴、映射、战斗形态和规则。只有确认该赛季约束改变时才调整锁中的 seasons。Showdown 指定提交的实际导出放在 `sources/showdown.json`。
3. 先设定 `release.json` 中的新 bundle。只有原始键映射变化时才执行下面的编号记录命令，示例版本请换成目标 bundle。脚本按版本追加变更及原因。记录中每个原始键的二元数组依次为旧值、新值，`-` 表示该键不存在，null 表示资料未确认。同一批次内原始键换号可保留战斗键。失去全部原始键的战斗编号永久保留，不得在后续版本重新分配。

```sh
python3 -B scripts/derive.py --record-ids 1.3.1-r2 --reason "游戏调整原始形态编号"
```

4. 仅在复核完来源变更后运行 `python3 -B scripts/derive.py --review-sources`。该操作核对指定提交、编号历史、正式规则、共用数据和展开后的来源，更新文件摘要及派生表。查看来源锁差异并核对独立参考值。常规检查运行 `python3 -B scripts/derive.py`，从已锁定输入重建使用 `--write`。后续按版本约定刷新清单再测试、打包。不要直接改派生表。

| 派生表 | 构建输入 |
| --- | --- |
| battle/eligibility.json | battle/forms.json 的状态 |
| battle/learnsets.json | Showdown 每个游戏形态的学习表和 game_to_battle.json |
| pokemon/form_changes.json | Showdown 变化关系及道具、游戏形态映射、sources/ability_changes.json 中按游戏目标键复核的触发特性 |
| battle/moves.json、abilities.json、held_items.json | sources 中的同名来源表，统一数字、布尔值、空值和文本结构 |
| battle/locales/ | [十语游戏原文导出](#重建十语游戏文本)，用 sources/text.csv 独立复核简中战斗文本 |

## 版本约定

**每次发布只创建一条 GitHub Release，标签为 `bundle-vX.Y.Z-rN`。** 任何子包的内容、依赖或版本改变，都必须递增 `release.json` 中的 `bundle`，同步构建并发布 `full.zip`。五个子包都作为同一条 Release 的附件，禁止为子包单独打发布标签或创建 Release。未变更的子包沿用版本和 ZIP 摘要，下载地址随 bundle 更新。已发布的标签和附件不可覆盖。

| 包 | 版本来源 | 当前版本 |
| --- | --- | --- |
| full | `release.json` 的 `bundle` | 1.3.1-r4 |
| core | 根目录 `manifest.json` 的 `version` | 1.3.1-r14 |
| text | `release.json` 的 `text` | 1.3.1-r16 |
| icons | `release.json` 的 `icons` | 1.0.3 |
| rules | `battle/rules/manifest.json` 的 `version` | 2.0.0 |
| teams | `release.json` 的 `teams` | 1.0.3 |

full 版本格式为 `X.Y.Z-rN`。前三段必须与 `sources.lock.json` 的 `game.version` 相同。首次启用本规则从 r1 开始。同一游戏版本每次正式发布将 N 加一，多个子包一起变更也只加一次。游戏升级时重置为 r1，例如 1.3.1-r2 → 1.4.0-r1。仅构建号变化仍按同一游戏版本递增。本地预览和内容一致的重试不消耗修订号。打包时校验游戏版本，发布预检拒绝回退、跳号和同版修改。

core 和 text 都使用 `游戏版本-r修订号`，游戏版本取自 `sources.lock.json`。同一游戏版本下各自递增整数修订号。仅改文本时递增 text 和 bundle，保留 core 版本。core 更新时，text、rules 和 teams 的 `requires_core` 随之变化，三个子包也要升版。例如仅修正文本时，可将 text 从 1.3.1-r13 升至 1.3.1-r14，core 仍为 1.3.1-r13，full 从 1.3.1-r1 升至 1.3.1-r2。

Rules、Teams 和 Icons 各自使用 X.Y.Z。不兼容的格式或协议变更升主版本，兼容的新数据、赛季或平衡调整升次版本，纠错升补丁版本。full 始终遵循[游戏版本与修订号规则](#版本约定)。同版内容不可替换。Rules 的 schema、Capability 或校验器摘要变化会影响已有引擎的检查，需升 Rules 主版本。

### 本地构建

1. 修改基础表、文本或图标后，运行 `python3 -B scripts/build_db.py --refresh-core 1.3.1-r14`，把参数换成目标 core 版本。命令刷新根清单中的文件摘要与数量。文本按 UTF-8 读取，CRLF 转 LF 后计算 SHA-256。图标或图片来源索引变化时递增 icons。
2. 规则、属性表或依赖的 core 版本改变时，在仓库根目录运行 `python3 scripts/rules.py --write 2.0.0`，把示例版本换成新的规则版本。打包前会核对依赖和规则清单。
3. 更新 bundle 和各变更子包的版本，同步更新 README、使用指南、字段文档和上表，以及对应版本的[更新日志](#正式版本与更新日志)。运行以下命令检查内容和生成本地预览。不要提交 `dist/`。

```sh
python3 -B scripts/rules.py
python3 -B -m unittest discover -s tests -v
python3 -B scripts/build_db.py
cat dist/full/versions.json
```

打包自动在 `dist/reports/` 写入 `changes.json` 和 `changes.md`。更换版本时将本地上一版完整包保留为 `previous.zip`，相同版本重复打包沿用该基准。也可运行 `python3 -B scripts/build_db.py --previous /path/to/full.zip` 显式选取旧版完整包。报告和逐文件清单仅保留在本地。`release.md` 用作 GitHub Release 正文。规则预设按原文件比较，招式学习记录分别列出新增与移除的编号。

### 正式版本与更新日志

在[更新日志](CHANGELOG.md)顶部为目标版本增加唯一的二级标题，例如 `## 1.3.1-r1`。标题下用列表写本次新增、修复和变更。下载锁 schema 变化、子包不兼容变更或规则协议变化时，在最后的 `### 迁移` 下写明操作步骤。GitHub Release 正文只取本版更新内容。迁移步骤留在更新日志中，下载入口和许可说明见 README。预览无需推送标签。

运行 `python3 -B scripts/build_db.py --check-release` 通过已认证的 gh 获取最新正式完整包，核对摘要和版本。按游戏版本和修订号的数值排序，排除草稿和预发布。切换到游戏版本规则时，以 2.0.0 为基线。离线预检可指定同目录带有 `versions.json` 的完整包。

```sh
python3 -B scripts/build_db.py --check-release --previous dist/baseline/bundle-v2.0.0/full.zip
```

核对 `dist/reports/release.md` 和 `changes.json`。预检新版本时运行 `python3 -B scripts/build_db.py --check-release --write-index`，将生成的 `versions/<版本>.json` 与本次更新一起提交。脚本不会覆盖已有的不同清单。若尚未发布的候选有调整，请先复核并更新对应清单。已发布的清单不得改写。发布作业会校验仓库中的清单与实际 ZIP 的版本、大小、SHA-256 和依赖一致。

与 SDK 联动时先完成本地联合验证，等线上版本清单和 ZIP 可用后再推送 SDK 更新。Actions 仅运行部分测试。先启用本仓库 .githooks 并配置 GitHub noreply 身份。用 `python3 -B scripts/build_db.py --snapshot build` 本地试编，推送到 dev 后经授权用 `python3 -B scripts/publish_db.py --snapshot publish` 构建、检查并更新公开预发布。正式发布前在 `dev` 准备好版本、变更日志和精确索引，提交到 `main` 的 PR。禁止直接推送 `main` 或手动推送正式标签。本机用 `python3 -B scripts/build_db.py --check-release --stable-gate` 全查历史、核对版本与产物。审核合并后获授权运行 `python3 -B scripts/publish_db.py --publish-merged` 在干净的合并提交上创建正式标签和 Release，内容未变时跳过。发布后将 `main` 合回 `dev`，让下一轮测试版本从新标签开始计数。

在本机运行 `python3 -B -m unittest discover -s tests`，先验证数据准确性和文件清单，再测试锁定与下载。预检通过后只上传 `full.zip`、`core.zip`、`text.zip`、`icons.zip`、`rules.zip` 和 `teams.zip`，设为 Latest。下载器从 main 分支获取，版本清单按版本号存放在 `versions/`，许可文件随每个 ZIP 分发。GitHub 自动生成的源码下载项不属于上传附件。版本索引内的全部 ZIP 地址均为 `releases/download/bundle-vX.Y.Z-rN/<包名>.zip`。本机 gh 需具备对应的仓库权限。

网络失败时可在原合并提交上重跑本地发布命令。若发现同名草稿，先检查上传情况并清理未发布的草稿，再重跑。若已发布文件摘要冲突，检查版本号、数据和压缩环境，保留旧附件并使用新版本。不要移动已发布标签。历史构建按固定 URL 及锁文件校验，无需访问 Latest。

### 构建目录

`dist/<包名>/` 保存当前预览，`dist/reports/` 保存本次报告和用于重复比较的 `previous.zip`。最新正式版的 `full.zip`、`versions.json` 成对保存在 `dist/baseline/<标签>/`。核对新基线后可清除已替换的缓存。原始来源、独立参考表和本地排位快照分别维护在 `sources/`、`tests/reference/` 和 `meta/`，不要混入构建目录。

### 清单的区别

根目录 schema 9 清单覆盖基础表、游戏文本和图片，规则清单覆盖规则、属性表、招式、特性、道具效果和机制参数。本地 ZIP 同级的发行版清单只覆盖对应 ZIP，清单本身无需放入解压目录。完整包附带原始根清单和规则清单。

## 许可文件与发布检查

- 根目录 [LICENSE](LICENSE) 是项目原创代码及技术文档的 MIT 许可。[DATA_LICENSE.md](DATA_LICENSE.md) 划定适用范围，[THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES) 记录第三方版权、来源和上游许可。新增来源时先核实使用及再分发条件，再更新声明。不能仅凭公开可下载或已注明来源判断可再分发。
- `battle/NOTICE.txt` 和 `teams/NOTICE.txt` 随对应数据保留。变更时同步维护第三方声明中的全文。检查 Showdown 提交、图片来源、游戏版本和站点链接。修改项目 MIT 声明时同步更新 `download.py` 的文件头。
- 构建会拒绝缺失或空白的许可文件，以及未同步原始声明的第三方声明。full 根目录包含一套许可文件，子包各自使用 `licenses/<包名>/`。逐文件清单覆盖这些文件。打包后在 `dist/full/` 核对三份许可文件与源码一致。
- 三份公共文件中的任一内容变化都会改变全部 ZIP 的摘要。对照上次正式发布递增五个子包版本并更新 full。发布前运行全套测试和 `--check-release`，核验合并解压、离线验证和版本依赖。数据差异报告只比较数据内容，许可变更另写入更新日志。

## 数据核验

运行 `python3 -B tests/test_accuracy.py -v` 可以单独检查游戏数据。dev 推送与拉取请求运行规则和部分数据测试。完整测试和发布预检均在本机执行，通过后再发布。核验只使用标准库，参考文件保存在 `tests/reference/`，不随数据包分发。更新游戏版本时单独审阅来源和差异，不能把待检查的表直接复制为参考值。

- `weights.tsv` 保留 Android 1.3.1 的形态键、原始体重索引和重量。图鉴按四位全国编号和三位形态编号组织。须先将 ZKN_WEIGHT 的[游戏内部编号](https://bulbapedia.bulbagarden.net/wiki/List_of_Pok%C3%A9mon_by_index_number_in_Generation_IX)映射到全国编号，再以全国编号、形态编号匹配 ZKN_FORM。参考表中 `-` 代表无体重来源。427 项有值的体重均与对应形态的 Showdown 记录核对。
- `abilities.tsv` 使用同版游戏文本中的 230 个特性编号和简中名称。参考表中的三位特性编号按整数与数据库匹配。气闸沿用 [PokéAPI 的 76 号](https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/abilities.csv)。
- `profiles.tsv` 、`moves.tsv` 和 `typechart.tsv` 依据 [Pokémon Showdown 24c80ee](https://github.com/smogon/pokemon-showdown/tree/24c80eefdadc02bbcac1d3a3e69c9f89dad244f7/data) 的图鉴和 Champions 修正表核对种族值、属性、324 项属性倍率、招式分类、威力、命中与 PP。纯外观形态共用对战数值，PP 使用 Champions 换算。此检查不判定赛季合法性。
- 战斗文本对照 Android 1.3.1 原始导出文件的 SHA-256，同时检查每个数据集内的索引、标签名和标签哈希唯一性。
- `items.tsv` 以游戏道具 ID 关联简中名称和已复核的 PNG 摘要。178 张图标全部来自 Android 1.3.1 的 `uisprites/item/l`，保留原始尺寸（93 张 48×48、85 张 128×128）。按 `MDIcon02_item.iconSheet` 中的道具 ID 定位 Sprite 和 Texture2D，并核对纹理名末尾的道具 ID。读取本地文件使用数字 ID，`icon_file` 保留来源文件名。

### 核对 Showdown 导出

[字段与编号约定](SCHEMA.md)列出了当前数据结构。tests/reference/profiles.tsv 以全国编号和游戏形态编号为键，showdown_forme 仅供复核来源。一个游戏形态对应多个模拟器形态时，所有战斗参数必须相同。对照文件与打包输出分离，常规检查不需要安装引擎。

对照已固定提交的 Pokémon Showdown 工作目录进行深度复核时使用 Bun 和 Python。导出路径放在本仓库的数据目录之外。

```sh
bun scripts/showdown.ts /path/to/pokemon-showdown > /tmp/champions-source.json
python3 -B scripts/verify_showdown.py /tmp/champions-source.json
```

脚本确认来源提交与工作区，按编号和形态标记查找模拟器记录。它展开 Champions 学习表并用 M-D 分别验证每个单招组合，再用 M-C 检查所有可选形态。M-C 和 M-D 禁表来自同一版本的 config/formats.ts。变更来源版本时先审查新旧数据、形态映射和来源提交，再按来源锁更新步骤复核摘要。导出数据与库中记录不一致时拒绝刷新。

## 参数协议与效果维护

只调整数值时，修改 battle/mechanics.json 或 battle/effects 下相应的参数，递增 rules 和 bundle 后打包，在引擎中按同一 bundle 重新锁定所需模块。检查 dist/reports/parameters.md 中的单位、边界与联合约束。生成器会验证整组数据，包括对 core 基础威力的依赖。

字段、类型或约束变更时，维护 battle/parameter_protocol.json。通用校验逻辑只在 scripts/mechanics.py 修改。复核不兼容变更并同步提升协议 capability 和引擎 SUPPORTED_CAPABILITY。审阅后从 DB 根目录导出本地校验器，并检查两端一致性。

```sh
python3 scripts/export_protocol.py ../pkm_battle_engine/tools/mechanics.py
python3 scripts/export_protocol.py ../pkm_battle_engine/tools/mechanics.py --check
```

引擎只加载本地校验器。规则清单记录校验器摘要，导出的文件记录协议摘要。修改任一文件后刷新规则清单，执行两端测试。引擎完成一次锁定构建后，运行 `python3 tools/test_rule_variants.py behavior.json`，在临时目录重建两种有效规则，另检查一组越界规则被拒绝。behavior.json 记录锁定版本和各组变参的测试结果。变更 battle/interactions.json 后需核查引用编号和对应场景，更新规则版本及组合包版本。

打包后在引擎项目运行 `python3 tools/audit_effects.py bindings.json`，检查锁定数据的每个独立参数和通用字段能否找到原生引用。该报告不验证条件能否触发，仍需运行对战回归。

按 [效果表格式](SCHEMA.md#效果与参数) 维护 battle/effects 下的数据。新增原生回调、调整转发路径或更改特殊威力算法时，在引擎项目中更新对应的生成表、tools/db_compiler 和原生结算。DB 保留可调参数、道具投掷威力和能力变化。timing 只填写偏离默认值的顺序项。变更事件顺序后需要重建引擎。

在引擎运行 champions_effects_have_native_owners、champions_bound_parameters_are_executed 和 champions_modifiers_follow_the_compiled_rules 测试。查看 dist/reports/coverage.json 与 changes.json，确认变更范围。引擎的 effect_coverage() 提供包含原生绑定的完整视图。

## 更新队伍

在仓库根目录使用 Python 3.10+ 标准库执行。默认更新全部来源和赛制，合并时按赛制和单打、双打分别去重。详见[清单格式](SCHEMA.md#队伍清单与字段)。

```sh
python3 -B scripts/update_data.py --only teams --dry-run
python3 -B scripts/update_data.py --only teams
python3 -B scripts/update_data.py --only teams --reg M-D
python3 -B scripts/update_data.py --only teams --source battleteamtrace --reg M-C
python3 -B scripts/update_data.py --only teams --source pokemonchamp
python3 -B scripts/update_data.py --only teams --source pokemonchamp --teams-dir DIR
python3 -B scripts/update_data.py --only teams --offline
python3 -B scripts/update_data.py --only teams --check
python3 -B scripts/sample_team.py M-D --mode singles --seed 7
python3 -B scripts/sample_team.py M-C --mode doubles
```

`--reg` 和 `--source` 均可重复，未选的来源和赛制保留本地数据。`--dry-run` 只预览，`--offline` 从快照重建，`--check` 离线逐文件核对。更新命令会生成候选。按[审核流程](UPDATING.md)应用，替换失败时回滚。

| 来源 | 采集范围 | 本地镜像相对 DIR 的路径 |
| --- | --- | --- |
| [VGCPastes](https://docs.google.com/spreadsheets/d/1axlwmzPA49rYkqXh7zHvAtSP-TKbM0ijGYBPRflLSWw/) | 通过 [MunchStats](https://github.com/PizzaTimeJoshua/munchstats/tree/teams-data/app) 获取 Champions VGC 双打包，检查大小、摘要、格式和条数 | `vgcpastes/index.json` 和 `vgcpastes/champions-m*.json.gz`，兼容这两类文件直接放在 DIR 下的旧镜像 |
| [BattleTeamTrace](https://battleteamtrace.goriwaku.com/p/threats) | 按赛制索引加载有完整配置的赛事，以 battleFormat 区分单双打，跳过只有阵容或多种备选配置的记录 | `battleteamtrace/p/threats` 文件及 `battleteamtrace/official-threats/regulation-m-*/` 下的 index.json 和赛事 JSON |
| [口袋训练家图鉴](https://www.pokemonchamp.club/teams/) | 从列表取单双打标签，待核验记录只进快照。优先读取赛制字母，月赛 M-1 至 M-2、M-3 至 M-5、M-6 至 M-8、M-9 分别对应 M-A、M-B、M-C、M-D。新月赛须核对后补充映射 | `pokemonchamp/teams/index.html`、`pokemonchamp/teams/page/2/index.html` 等分页和 `pokemonchamp/teams/编号/index.html` |

运行 `python3 -B scripts/update_data.py --only teams --source pokemonchamp` 单独刷新高分队伍库。脚本标识 ChampionsDB 客户端，按简体中文 HTML 逐页限速读取公开列表和详情，不需要登录。同步范围为 `/teams/` 全部分页，不包含独立的赛事目录。2026-12-16 首次完整同步覆盖 17 页、398 个编号。每次刷新核对页码、总数、唯一编号和详情页规范链接，再按范围整体替换该来源。遇到超时、连接中断或 502、503、504 最多再试两次。403 不重试。单独更新失败时保留原快照并报错。多来源刷新遇到该站网络异常会警告并沿用原快照。

`sources/pokemonchamp.json.gz` 按赛制保存每支队伍的编号、模式、月赛、公开租借码（如有）、六只成员的卡片字段 `card` 和转换结果 `sets`。未能转换时记录 `parse_error`。标注待核验的队伍保留为 `unverified`，不猜测对战模式。快照总数等于清单 `sources.pokemonchamp.unverified` 各赛制的编号数加上各个池的该来源候选数。只有通过配置和规则检查、去重后的队伍进入抽样池。

一起审阅 `sources/vgcpastes/`、`sources/battleteamtrace.json.gz`、`sources/pokemonchamp.json.gz` 和 `teams/` 的改动。两个新增来源保存标准化记录，不保存网页。仅 `teams/` 下的清单、队伍和来源说明进入发布包。检查[各池统计](teams/manifest.json)，尤其是收录数下降时。队伍内容或 core 依赖改变时递增 release.json 的 teams 和 bundle，按上文测试并运行 `python3 -B scripts/build_db.py`。仅更新队伍无需变更规则版本。

## 赛季与招式维护

新增赛季时在 sources.lock.json 的 seasons 登记参数，独立维护各赛季的四组白名单。审阅通过后由统一入口以 `digest(source_allow(allow))` 更新对应 allow_sha256。default_season 控制默认赛季，showdown.learnset_format 单独指定学习表来源。上游原始禁表用于审计，新增内容不会自动入选。改动机制参数时同步检查引擎支持的范围和能力版本。

将 SD 指向锁定提交的 Showdown 工作目录。在仓库根目录导出并比较招式行为。

```sh
bun --tsconfig-override="$SD/tsconfig.json" scripts/move_effects.ts "$SD" > /tmp/champions-move-effects.json
diff -u battle/effects/moves.json /tmp/champions-move-effects.json
```

审阅通过后替换 battle/effects/moves.json，以文件原始字节计算 move_effects_sha256。复核 battle/interactions.json 的 move_rules 覆盖列表，未覆盖的原生规则随引擎默认值更新。新增原生回调须同步实现并登记到引擎 tools/db_compiler/native_moves.json。使用 export_protocol.py --check 核对引擎校验器，刷新规则清单并运行两端测试。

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

## 复核游戏图标

按[游戏图标和来源核对](UPDATING.md#游戏图标和来源核对)从本地 UnityData APK 生成候选。核对宝可梦图标的性别、异色和共用外观，检查属性图集末三格仍与原件一致。确认识别应用可用后再应用。图标或来源索引变化需按版本约定更新 icons 和 full。

## 重建十语游戏文本

使用 [统一更新入口](UPDATING.md) 从 Android UnityData APK、已解包目录或已导出的十语 JSON 重建。下面两种命令任选一种。导出按资源路径区分同名宝可梦名称表。

```sh
python3 -B scripts/update_data.py --only text --offline --game-package /path/to/UnityData.apk --stage dist/text-review
python3 -B scripts/update_data.py --only text --offline --text-export /path/to/text_data_export --check-updates
```

检查 `sources/text.csv`、十语 `rows`、`ui_rows`、`title_rows` 和 `coverage.json` 的缺项、标签及参数差异。战斗原文来自 `btl_set`、`btl_std` 和 `btl_attack_syn`，出场称号来自 `another_name` 和 `another_name_syn`，界面原文来自 [9 张界面表](SCHEMA.md#多语言游戏文本)。应用后用 `python3 -B scripts/locales.py` 离线复核。游戏换版时重新核对目录摘要、属性编号、分类标签、数据集和行数。
