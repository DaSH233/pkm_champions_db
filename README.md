# Pokémon Champions 共享游戏数据

**[下载最新完整包 full.zip](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/full.zip)** · [最新版本清单](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/versions.json) · [下载工具](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/download.py) · [历史版本](https://github.com/DaSH233/pkm_champions_db/releases)

完整包可直接解压使用。只需要图鉴和招式时，下载下表的 **core.zip** 即可。以上三个下载链接始终指向最新发布的组合版本。

本库提供可离线使用的游戏数据。1.3.1-r2 取自 Android 1.3.1（4119）及补充资料。宝可梦名单以本地冠军图鉴为准。图鉴中收录的形态、历史招式和特性不代表某一赛季全部可用。

## 按需下载与锁定版本

无需 SDK、Git 或 GitHub 账号。下表提供各模块的固定版本链接，适合项目锁定依赖。把选定的模块解压到同一空目录即可保留仓库相对路径。升级时使用新目录，避免旧文件残留。

| 内容 | 固定版本下载 | 解压后的主要路径 |
| --- | --- | --- |
| 图鉴、招式、特性、道具、战斗文本 | [core.zip · 1.3.1-r2](https://github.com/DaSH233/pkm_champions_db/releases/download/v1.3.1-r2/core.zip) | `pokemon/`、`battle/` 下的基础表 |
| 图片与来源索引 | [icons.zip · 1.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/icons-v1.0.0/icons.zip) | `icons/` |
| 双打规则、Lua 和属性表 | [rules.zip · 1.0.1](https://github.com/DaSH233/pkm_champions_db/releases/download/rules-v1.0.1/rules.zip) | `battle/rules/`、`battle/typechart.json` |
| 所有数据及原始根清单 | [full.zip · 1.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.0.0/full.zip) | 上述全部路径和 `manifest.json` |

### 不安装工具时如何锁定版本

1. 首次接入或主动升级时读取顶部的最新版本清单，也可选择[固定的 1.0.0 清单](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.0.0/versions.json)。
2. 将清单中的 `schema` 和需要的 `packages` 条目保存为项目锁文件，随项目提交。选择规则时核对 `requires_core`。
3. 日常构建只读取锁文件中的固定 `url`，下载后核对 `bytes` 和 `sha256` 再解压。回退时恢复旧锁文件。每个 ZIP 同级的 `manifest.json` 还列出包内各文件的摘要。

### 可选的命令行工具

[download.py](download.py) 仅使用 Python 3.10+ 标准库。以下命令在引用项目根目录运行，示例选择基础数据和规则，跳过图片。

```sh
curl -fL https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.0.0/download.py -o download.py
python3 download.py lock core rules --bundle 1.0.0
python3 download.py sync
python3 download.py verify
```

- `lock` 创建或替换 `champions.lock.json`，每次列出项目需要的全部包。使用 `lock core rules` 可显式更新到最新组合。也可以指定独立版本，如 `lock core@1.3.1-r2 icons@1.0.0`。选整包时仅写 `lock full`。
- 将锁文件和工具随项目提交，忽略 `.champions/`。构建时只运行 `sync`。标准输出是实际数据目录，可以用 `DB_DIR=$(python3 download.py sync)` 获取。相同 ZIP 按摘要复用。
- `verify` 只在本地核对缓存及解压后的文件。回退时恢复旧锁文件并运行 `sync`。保留旧缓存即可离线回退。损坏时移走对应缓存目录并重新同步。可对 `sync` 和 `verify` 使用相同的 `--cache 目录`。
- 所有命令支持 `--lock 文件名`。新包锁使用 schema 3，已有 Git 版 schema 2 锁继续有效，试用时请用 `--lock champions.packages.lock.json` 分开存放。旧工具依赖完整根清单时请选择 `full`。
- 规则可单独下载。同时选择 `core` 和 `rules` 时，工具检查 `requires_core`。使用规则模拟对战时另需匹配的引擎，读取和校验数据无需引擎。

维护者请参阅[发布步骤](RELEASING.md)。

## 数据内容

| 文件 | 内容 |
| --- | --- |
| pokemon/dex.json | 254 个物种，425 条形态记录。键为四位全国编号，保留前导零 |
| pokemon/base_form_aliases.json | 基础形态的别名 |
| pokemon/names.csv | 这 254 个物种的简中、英语、日语游戏原名 |
| pokemon/forms.csv | 限图鉴物种的形态文本与体重，按游戏编号和形态编号合并。439 行含空值，不能按数组位置与图鉴对齐 |
| battle/text.csv | 简中战斗原文，保留标签、索引、占位符、控制符、换行和 TextInfos。btl_set 766 条，btl_std 116 条 |
| battle/moves.tsv | 835 条招式，含多语言名称、分类、威力、命中率、PP 和描述 |
| battle/abilities.tsv | 319 条特性，含多语言名称和说明 |
| battle/held_items.json | 178 件对战携带物，排除票券 |
| icons/pokemon | 普通和异色图标各 422 张。部分形态共用图标，来源见 manifest.tsv |
| icons/items | 148 张可用道具图标，文件名使用道具 ID。部分道具缺图 |
| icons/types | 属性图集和来源说明 |

图鉴中形态的 profile 缺省时使用 base_profile。stats 依次为 HP、攻击、防御、特攻、特防、速度。types 按 0 至 17 依次为一般、格斗、飞行、毒、地面、岩石、虫、幽灵、钢、火、水、草、电、超能力、冰、龙、恶、妖精。

## 使用与更新

从 v1.3.1-r2 起，pokemon 保存冠军图鉴与形态资料，battle 保存对战资料与原文，icons 保存按用途分组的图片。该版只调整路径，1,003 个游戏文件均与 v1.3.1-r1 逐字节一致。旧项目可继续锁定 v1.3.1-r1。

使用 Git 提交或版本标签锁定整份数据，按 manifest.json 的 files 校验 SHA-256。文本为 UTF-8，校验时将 CRLF 转为 LF，CSV 和 TSV 需按带引号的多行字段解析。in_text_export 标识游戏文本中是否存在该记录，available 标识整理时的可用性。对局记录、模拟引擎、识别规则、特征索引和模型由使用方管理。

## 来源

- 游戏内文本来自 Pokémon Champions Android 版。名称和描述优先采用游戏文本，缺失字段有保留空值和使用历史资料补齐两种情况。
- 冠军图鉴、形态、招式参数及部分道具和特性资料参考 [神奇宝贝百科](https://wiki.52poke.com/)，基础资料补充自 [PokéAPI](https://pokeapi.co/)。
- 宝可梦图片来源逐张记录于 [清单](icons/pokemon/manifest.tsv)。道具图片来自 [PokéAPI sprites](https://github.com/PokeAPI/sprites/tree/master/sprites/items)。属性图集见 [来源](icons/types/SOURCE.txt)。
- 游戏名称、文本与图像的权利归原权利人。此为非官方整理的数据集。

## 双打模拟规则

[规则包与更新说明](battle/rules/README.md)由独立清单 battle/rules/manifest.json 管理。规则版 1.0.1 对应标签 rules-v1.0.1 和基础数据 1.3.1-r2，包括 M-C、M-D 预设、实验包 lab、Lua 脚本及参考属性表。原有游戏文件和根清单保持不变，只使用基础数据的客户端可继续锁定原标签。
