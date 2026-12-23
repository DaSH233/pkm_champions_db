# Pokémon Champions 共享游戏数据

提供宝可梦图鉴、形态映射、招式、特性、道具、图标、赛季规则和实战队伍，供图鉴工具、配队应用和对战引擎使用。

**[使用指南](USAGE.md)** · [下载最新完整包](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/full.zip) · [发布记录](https://github.com/DaSH233/pkm_champions_db/releases)

## 固定版本下载

**DB 2.0.0** · [发布说明](https://github.com/DaSH233/pkm_champions_db/releases/tag/bundle-v2.0.0) · [版本清单与 SHA-256](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v2.0.0/versions.json) · [下载脚本](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v2.0.0/download.py)

| 数据包 | 数据包内容 | 固定版本下载 |
| --- | --- | --- |
| 基础数据 | 宝可梦图鉴、形态映射与变化条件，各形态的属性、种族值、体重、特性和可学招式，以及招式参数（威力、命中率、PP 等）、携带道具和性格修正 | [core.zip · 1.3.1-r12](https://github.com/DaSH233/pkm_champions_db/releases/download/v1.3.1-r12/core.zip) |
| 游戏文本 | [简中、繁中、英文和日文](USAGE.md#读取多语言游戏文本)的实体名称、描述、战斗原文和游戏界面文本，以及原版简中 battle/text.json | [text.zip · 1.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/text-v1.0.0/text.zip) |
| 图标 | 宝可梦各形态的普通与异色图标、道具图标和属性图标 | [icons.zip · 1.0.1](https://github.com/DaSH233/pkm_champions_db/releases/download/icons-v1.0.1/icons.zip) |
| 对战规则 | M-C、M-D 赛季规则、属性相克表、对战机制参数及招式、特性和道具的效果配置 | [rules.zip · 1.0.1](https://github.com/DaSH233/pkm_champions_db/releases/download/rules-v1.0.1/rules.zip) |
| 实战队伍 | M-A 至 M-D 各赛季的单打和双打队伍，按赛季和对战模式分类 | [teams.zip · 1.0.1](https://github.com/DaSH233/pkm_champions_db/releases/download/teams-v1.0.1/teams.zip) |
| 完整数据 | 包含以上五个数据包的全部内容及数据清单 | [full.zip · 2.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v2.0.0/full.zip) |

从 DB 1.x 升级时，读取 `battle/text.json` 的项目请按[迁移说明](releases/2.0.0.md#迁移)添加 text 包。完整包的文件路径不变。

## 参考文档

[字段与编号约定](SCHEMA.md) · [赛季规则](battle/rules/README.md) · [排位统计](meta/README.md) · [数据更新与发布](RELEASING.md)
