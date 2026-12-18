# Pokémon Champions 共享游戏数据

提供宝可梦图鉴、形态映射、招式、特性、道具、图标、赛季规则和实战队伍，供图鉴工具、配队应用和对战引擎使用。

**[使用指南](USAGE.md)** · [本地打包](USAGE.md#本地使用) · [发布记录](https://github.com/DaSH233/pkm_champions_db/releases)

## 固定版本下载

当前源码对应 **DB 1.0.0**。首次发布前请[本地打包](USAGE.md#本地使用)。发布后可在 [Releases](https://github.com/DaSH233/pkm_champions_db/releases) 按下表的标签下载对应附件。旧发布序列的同名包需重新生成下载锁并校验 SHA-256。

| 数据包 | 数据包内容 | 发行标签与文件 |
| --- | --- | --- |
| 基础数据 | 宝可梦图鉴、形态映射与变化条件，各形态的属性、种族值、体重、特性和可学招式，以及招式参数（威力、命中率、PP 等）、携带道具、性格修正和简体中文对战文本 | `v1.3.1-r11` · `core.zip` |
| 图标 | 宝可梦各形态的普通与异色图标、道具图标和属性图标 | `icons-v1.0.0` · `icons.zip` |
| 对战规则 | M-C、M-D 赛季规则、属性相克表、对战机制参数及招式、特性和道具的效果配置 | `rules-v1.0.0` · `rules.zip` |
| 实战队伍 | M-A 至 M-D 各赛季的单打和双打队伍，按赛季和对战模式分类 | `teams-v1.0.0` · `teams.zip` |
| 完整数据 | 包含以上四个数据包的全部内容及数据清单 | `bundle-v1.0.0` · `full.zip` |

## 参考文档

[字段与编号约定](SCHEMA.md) · [赛季规则](battle/rules/README.md) · [排位统计](meta/README.md) · [数据更新与发布](RELEASING.md)
