# 更新数据

在 DB 仓库根目录使用 Python 3.10+。统一入口为 `scripts/update_data.py`，采集器在 `scripts/collectors/`，不依赖识别应用或它的发布缓存。更新过程不创建标签、不打包、不发布。

## 从 APK 更新

在本机准备对应游戏版本的 UnityData APK。分包安装时选文件名以 `-UnityData.apk` 结尾的资源包。Base 和 Arm64 分包不含所需资源。首次提取可在当前 Python 环境运行 `python3 -m pip install UnityPy==1.25.2 Pillow`，Pillow 需支持 WebP。离线校验和常规打包无需这些依赖。

```sh
apk=/path/to/PokemonChampions-1.3.1-UnityData.apk
# 预览十语文本与图标
python3 -B scripts/update_data.py --game-package "$apk" --only text,icons --offline --dry-run

# 生成图鉴、基础表、文本和图标四组候选，后续按下文审核
python3 -B scripts/update_data.py --game-package "$apk" --offline --stage dist/apk-review
```

脚本从 APK 的 `assets/AssetAssistant/syn.bin` 解出资源目录，按已审核的游戏版本、构建号和目录 SHA-256 校验。只提取所选组需要的资源，四组共 14 个包（10 个语言包、1 个共用物种名包和 3 个图标包）。文件只写入临时副本，结束后自动清理。请将 APK、解包目录和原始导出留在仓库外。资源目录不匹配、同尺寸文件无法唯一定位、编号或纹理不匹配时停止，需人工复核。

## 快速核验

```sh
# 验证现有来源锁、清单、编号、十语文本、图片、规则、队伍和本机已有的排位数据
python3 -B scripts/update_data.py --check
# 离线重建全部可派生数据，检查能否复现
python3 -B scripts/update_data.py --all --offline --check-updates
```

`--check` 只读本地文件。`--dry-run` 在临时副本中运行，发现有效变更也返回 0。`--check-updates` 在无变化时返回 0，有候选变化时返回 1，输入或验证失败时返回 2。可配合 `--stage` 保留结果。`--offline` 禁止在线采集，可读取本地镜像。全库离线重建无需游戏包。显式更新 text 或 icons 时需提供相应来源。零差异仅适用于本次实际读取的来源。

## 采集范围

使用 `--only` 选择一个或多个组，用英文逗号分隔。`--all` 选择全部九组。指定 APK 或游戏目录时，默认只选 pokemon、tables、text、icons。其他外部输入需明确指定范围。各组共用同一份临时数据库，更新后统一核对跨表依赖。选择部分组也会刷新受影响的派生表和清单。

| 组 | 数据来源和处理 | 人工审核重点 |
| --- | --- | --- |
| pokemon | 游戏名称、形态标签和体重索引，按 DB 图鉴映射外观 | 新增形态、外观分组、游戏编号与战斗编号、特性触发条件 |
| tables | 游戏文本配合已有战斗参数，按需从 Wiki 补充元数据。生成招式、特性、携带道具和性格名称 | 票券排除、缺失参数、可用性、属性分类和倍率表 |
| showdown | 固定提交或导出 JSON，按现有映射生成战斗参数、学习表、可选资格和形态变化 | 分组冲突、赛季禁表、提交与学习表格式 |
| text | 十语游戏原文、简中战斗 CSV、界面文本及覆盖报告 | 游戏构建、目录摘要、标签、行数和参数 |
| icons | 游戏包普通与异色图片、属性图集和道具图标 | 来源索引、尺寸、错图、镜像和 PNG 摘要 |
| rules | 经复核的赛季、白名单、实验规则和 Lua 文件，生成规则清单 | 正式赛季需显式列出准入项，上游新增内容不自动放行 |
| effects | 从 Showdown 导出招式声明，导入特性、道具、招式参数、机制、交互和协议 | Native 回调、参数范围、能力版本和引擎回归 |
| teams | [三个队伍来源和镜像格式](RELEASING.md#更新队伍)，离线可从快照重建 | 样本下降、未核验队伍、来源回退 |
| meta | [排位统计与本地镜像](meta/README.md)，离线只校验已有快照 | 赛季目录、来源日期、参榜数量。统计快照和含快照的审核目录须留在本机 |

## 生成和应用候选

```sh
python3 -B scripts/update_data.py --only pokemon,tables,text --offline \
  --text-export /path/to/text_data_export --stage dist/review-1

# 查看 review.json 和 changes.json，并将 files/ 中的文件与仓库原件对比
# 人工审核通过后，将下方参数换成生成时打印的完整 Approval SHA-256
python3 -B scripts/update_data.py --apply dist/review-1 --approve "$APPROVAL_SHA256"
python3 -B scripts/update_data.py --check
```

常规候选命令只在有差异时创建 `dist/updates/<摘要>/`。显式指定 `--stage` 时用全新目录，放在 `dist/` 内或仓库外。`review.json` 记录基线、选择范围、验证结果与文件摘要。`files/` 仅含发生变化的文件。有效变更另有 `changes.json`，按稳定编号展示对战表、规则和队伍差异。图片和多语言包按摘要列示，来源表、参考表、版本和本地排位的具体差异请直接对照文件。

`valid: false` 的候选不能应用。零差异无需审批。不要直接编辑候选，修正输入后换目录重跑。应用时离线复核工作区基线、候选摘要和全库一致性，验证通过才写回，替换失败会回滚。删除文件、复用退役编号或修改原始编号基线不由更新器自动处理。

## 游戏图标和来源核对

用 Android 1.3.1（4119）复核的结果如下。

| 资源 | 游戏包内的位置 | 处理方式 |
| --- | --- | --- |
| 普通、异色 | `uisprites/personal/l` 的标准和雌性图标表 | 各 422 张 128×128 PNG。按全国编号、形态、性别和颜色映射到现有文件名。共用图片的形态必须逐像素相同 |
| 属性 | `preload/ui` 下的 `ui_TypeIcon_01_*` | 按属性编号及英文名核对 18 张 64×64 纹理。缩放到图集前 18 格，保留本地原图集末 3 格，保持 50×1050 WebP 布局 |
| 道具 | `uisprites/item/l` 下的 `MDIcon02_item.iconSheet` | 按道具 ID 提取全部 178 张 PNG，保留游戏纹理原始尺寸，不缩放。逐项核对 `tests/reference/items.tsv` 中的来源和摘要 |

游戏包候选会在 `icons/pokemon/manifest.tsv` 的 url 列和 `icons/types/SOURCE.txt` 记录 `unity://` 来源标识，包含版本、构建号、资源包路径和 SHA-256。宝可梦条目还列出纹理名。来源标识用于本地追溯，无法通过 HTTP 下载。首次切换来源时重点检查异色、性别、共用形态和识别效果。图像编码或像素可能与 Wiki 版本不同。采集不会修改当前发布包。

## 准备其他上游数据

`--game-package`、`--game-dir`、`--text-export` 三选一。游戏包和解包目录均可独立离线工作，采集失败时不会自动转向网络。

- `--game-dir` 指向含 `assets/AssetAssistant/syn/` 及 `assets/AssetAssistant/syn.bin` 或根目录 `catalog.json` 的解包目录。若已有 `catalog.json`，可运行 `python3 -B -m scripts.collectors.export_game_text /path/to/UnityData` 单独保留原文导出。
- `--text-export` 可复用含 `source.json` 和[全部 10 种语言](SCHEMA.md#多语言游戏文本)的原始 JSON 导出，自动重算 CSV。它不含图片。
- `--wiki` 联网读取 52poke，`--wiki-cache DIR` 改读 HTML 缓存。提供游戏包或游戏目录时，Wiki 只用于补充 tables 的招式参数等元数据，缓存需要 `champions_moves_page.html`、`champions_items_page.html`、`abilities_page.html`。也可用 `--tables-dir` 导入已合并的 `champions_moves.tsv`、`champions_items.tsv`、`abilities.tsv`。
- 未提供游戏包或目录时，可显式选择 Wiki 采集图鉴或图标。pokemon 需要 `champions_page.html` 与 `national_dex_page.html`，icons 需要 `champions_page.html`。复用 HTML 时仍会下载图片，增加 `--offline` 后只处理图片索引和本地图片。
- `--showdown-dir` 指向已审阅、提交匹配的本地 Showdown 工作树。需要 Bun，会执行该工作树中的代码。也可用 `--input` 提供已导出的快照和效果。新增行为需按[效果维护](RELEASING.md#参数协议与效果维护)在引擎中验证。

```sh
python3 -B scripts/update_data.py --only tables,text --offline \
  --text-export /path/to/text_data_export --wiki-cache /path/to/cache --check-updates
python3 -B scripts/update_data.py --only showdown,effects --offline \
  --showdown-dir /path/to/pokemon-showdown --stage dist/showdown-review
python3 -B scripts/update_data.py --only rules,effects --offline \
  --input /path/to/reviewed --stage dist/rules-review
```

## 人工输入

`--input DIR` 按相对路径提供完整文件。更新器先导入，再运行所选采集器。避免同时提供覆盖同一文件的两个来源。未知路径和未选中的组会被拒绝。请将独立复核值与采集结果分别核对，程序不会用生成结果回填参考表。

| 范围 | 可提供的文件 |
| --- | --- |
| pokemon | `pokemon/dex.json`、`pokemon/game_to_battle.json`、`battle/forms.json`、`sources/ability_changes.json` |
| tables | `sources/moves.tsv`、`sources/abilities.tsv`、`sources/held_items.json`、`battle/{types,typechart,natures}.json` |
| showdown | `sources/showdown.json` |
| icons | `icons/pokemon/manifest.tsv`、普通与异色 PNG、`icons/items/<ID>.png`、`icons/types/{MST_SV.webp,SOURCE.txt}` |
| rules | `battle/rules/` 下的 JSON 预设和 Lua 脚本，清单由程序生成 |
| effects | `battle/effects/` 下的四张表及 `battle/{interactions,mechanics,parameter_protocol}.json` |
| meta | `meta/season_catalog.json` |
| 独立复核 | `tests/reference/` 下已有的参考表和可选的 `DIR/update.json` 配置 |

`update.json` 仅填写本轮要调整的字段。换游戏时同时提供 `game` 对象（`version` 和整数 `build`）、`text_catalog_sha256`、新导出和匹配的 `core`、`text`、`bundle` 版本，复核 `scripts/locales.py` 中的映射与各表行数。Showdown 用 `revision` 和 `learnset_format`，赛季用 `default_season`。编号变化必须同时提供新版 `bundle` 和 `reason`，由脚本追加迁移记录。`icons`、`teams`、`rules` 可显式指定版本。程序不自动决定版本号。正式发布前按[发布规范](RELEASING.md)复核子包及 full 的版本、协议、更新日志和引擎兼容性。

## 队伍和排位

无参数或仅用 `--reg` 时沿用日常联合刷新，两个来源组都通过后直接写回。加 `--dry-run` 仅预览。如需先审核，显式使用 `--only teams,meta`。`--teams-dir` 和 `--meta-dir` 分别指定本地镜像。`--source` 筛选队伍来源，`--season` 和 `--mode` 筛选排位，`--reg` 对两组生效。未下载排位数据时，全库离线检查会提示跳过，`--only meta --check` 会报缺失。

```sh
python3 -B scripts/update_data.py --reg M-D --dry-run
python3 -B scripts/update_data.py --only teams --source battleteamtrace --reg M-D --dry-run
python3 -B scripts/update_data.py --only meta --season M-9 --mode singles --dry-run
```
