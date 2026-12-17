# Pokémon Champions 共享游戏数据

提供宝可梦图鉴、形态映射、招式、特性、道具、图标、赛季规则和实战队伍，供图鉴工具、配队应用和对战引擎使用。

**[下载最新完整包](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/full.zip)** · [历史版本](https://github.com/DaSH233/pkm_champions_db/releases)

## 快速使用

解压完整包并保留目录结构。在解压目录运行以下 Python 示例，按全国图鉴编号和游戏形态编号查询永恒之花花叶蒂的种族值。

```python
import json
from pathlib import Path

mapping = json.loads(Path("pokemon/game_to_battle.json").read_text(encoding="utf-8"))
forms = json.loads(Path("battle/forms.json").read_text(encoding="utf-8"))
key = mapping["0670:005"]  # 对应战斗编号 0670:001
print(forms[key]["stats"])  # [74, 65, 67, 125, 128, 92]
```

3.0 改用了新的 JSON 结构。编号需保留前导零，纯外观差异共用战斗数据。组队时还需检查[赛季白名单和超级进化开关](battle/rules/README.md)。升级旧项目请先查看[字段与编号约定](SCHEMA.md)。

## 按需下载

| 数据包 | 固定版本下载 |
| --- | --- |
| 基础数据 | [core.zip · 1.3.1-r10](https://github.com/DaSH233/pkm_champions_db/releases/download/v1.3.1-r10/core.zip) |
| 图标 | [icons.zip · 1.0.1](https://github.com/DaSH233/pkm_champions_db/releases/download/icons-v1.0.1/icons.zip) |
| 对战规则 | [rules.zip · 3.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/rules-v3.0.0/rules.zip) |
| 实战队伍 | [teams.zip · 3.1.0](https://github.com/DaSH233/pkm_champions_db/releases/download/teams-v3.1.0/teams.zip) |
| 完整数据 | [full.zip · 3.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v3.0.0/full.zip) |

规则和队伍需搭配表中的基础数据使用。克隆仓库后，可用 Python 3.10+ 运行 `python3 scripts/sample_team.py M-D --mode singles --seed 7` 抽取单打队伍，双打使用 `--mode doubles`。

[数据更新与发布](RELEASING.md) · [排位统计指南](meta/README.md)（排位统计仅在本地生成，未收录于发行包）
