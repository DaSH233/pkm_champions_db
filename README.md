# Pokémon Champions 共享游戏数据

本库为工具和 SDK 提供可离线使用的游戏数据。1.3.1-r2 取自 Android 1.3.1（4119）及补充资料。宝可梦名单以本地冠军图鉴为准。图鉴中收录的形态、历史招式和特性不代表某一赛季全部可用。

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
- 游戏名称、文本与图像的权利归原权利人。此为私人整理的数据集。

## 双打模拟规则

[规则包与更新说明](battle/rules/README.md)由独立清单 battle/rules/manifest.json 管理。规则版 1.0.0 对应标签 rules-v1.0.0 和基础数据 1.3.1-r2，包括 M-C、M-D 预设、实验包 lab、Lua 脚本及参考属性表。原有游戏文件和根清单保持不变，只使用基础数据的客户端可继续锁定原标签。
