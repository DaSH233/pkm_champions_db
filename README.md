# Pokémon Champions 共享游戏数据

## 下载

**[下载最新完整包](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/full.zip)** · [历史版本](https://github.com/DaSH233/pkm_champions_db/releases)

| 固定版本下载 | 数据内容 |
| --- | --- |
| [core.zip · 1.3.1-r3](https://github.com/DaSH233/pkm_champions_db/releases/download/v1.3.1-r3/core.zip) | 254 个物种、425 条图鉴形态、835 个招式、319 条特性、178 件携带物和 882 条简中战斗文本 |
| [icons.zip · 1.0.1](https://github.com/DaSH233/pkm_champions_db/releases/download/icons-v1.0.1/icons.zip) | 普通和异色宝可梦图标各 422 张、178 张道具图标、属性图集 |
| [rules.zip · 1.0.2](https://github.com/DaSH233/pkm_champions_db/releases/download/rules-v1.0.2/rules.zip) | M-C、M-D 双打预设，lab 实验规则、Lua 脚本和属性克制表，配套 core 1.3.1-r3 |
| [full.zip · 1.0.1](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.0.1/full.zip) | 上述全部数据及文件校验清单 |

## 数据说明

- **图鉴** `pokemon/dex.json` 使用四位全国图鉴编号。形态未指定 `profile` 时沿用 `base_profile`。种族值依次为 HP、攻击、防御、特攻、特防、速度。属性编号 0–17 依次为一般、格斗、飞行、毒、地面、岩石、虫、幽灵、钢、火、水、草、电、超能力、冰、龙、恶、妖精。
- **名称与体重** `pokemon/names.csv` 收录简中、英语和日语名称。`pokemon/forms.csv` 按全国编号和形态编号关联，共 433 行，含 427 条体重，空值表示原始数据未提供。冰属性洛托姆统一称为“结冰洛托姆”。
- **对战数据** `battle/` 收录招式、特性、携带物和战斗文本。特性 ID 按字符串读取，`076` 为气闸，`gen3-076` 为历史特性杂音。`in_text_export` 表示游戏原文中有此记录，`available` 表示整理时的可用性，实际参赛资格随赛季变化。
- **图标与规则** 宝可梦图标位于 `icons/pokemon/{normal,shiny}/`，部分形态共图。道具图标按 `icons/items/{id}.png` 查找。`battle/typechart.json` 的行是攻击属性，列是防御属性，未列出的倍率为 1。

数据来自 Pokémon Champions Android 1.3.1（4119）、神奇宝贝百科和 PokéAPI。游戏名称、文本与图像的权利归原权利人。
