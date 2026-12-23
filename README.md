# Pokémon Champions 共享游戏数据

提供宝可梦图鉴、形态映射、招式、特性、道具、图标、赛季规则和实战队伍，供图鉴工具、配队应用和对战引擎使用。

**[使用指南](USAGE.md)** · [下载最新完整包](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/full.zip) · [发布记录](https://github.com/DaSH233/pkm_champions_db/releases)

维护数据时，可[手动指定 UnityData APK](UPDATING.md#从-apk-更新)离线提取游戏文本和图标，审核后再应用到本地。使用已发布的数据无需游戏包。

## 固定版本下载

本版对应游戏 1.3.1（4119）。完整包和五个子包来自同一条正式发布记录。需要比较上一版时，查看[数据变更](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/changes.md)和[对战参数](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/parameters.md)。

**DB 1.3.1-r1** · [发布说明](https://github.com/DaSH233/pkm_champions_db/releases/tag/bundle-v1.3.1-r1) · [版本清单与 SHA-256](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/versions.json) · [下载脚本](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/download.py)

| 数据包 | 数据包内容 | 固定版本下载 |
| --- | --- | --- |
| 基础数据 | 宝可梦图鉴、形态映射与变化条件，各形态的属性、种族值、体重、特性和可学招式，以及招式参数（威力、命中率、PP 等）、携带道具和性格修正 | [core.zip · 1.3.1-r13](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/core.zip) |
| 游戏文本 | [简中、繁中、英文和日文](USAGE.md#读取多语言游戏文本)的实体名称、描述、战斗原文和游戏界面文本 | [text.zip · 1.3.1-r13](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/text.zip) |
| 图标 | 宝可梦普通与异色图标各 422 张、178 张[游戏内道具图标](USAGE.md#显示道具图标)和属性图集 | [icons.zip · 1.0.2](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/icons.zip) |
| 对战规则 | M-C、M-D 赛季规则、属性相克表、对战机制参数及招式、特性和道具的效果配置 | [rules.zip · 1.0.2](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/rules.zip) |
| 实战队伍 | M-A 至 M-D 各赛季的单打和双打队伍，按赛季和对战模式分类 | [teams.zip · 1.0.2](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/teams.zip) |
| 完整数据 | 包含以上五个数据包的全部内容及数据清单 | [full.zip · 1.3.1-r1](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r1/full.zip) |

每个版本只发布一条 `bundle-vX.Y.Z-rN` 记录。任一子包更新时同步发布 `full.zip`，五个子包均可在同一页单独下载。full、core 和 text 使用游戏版本与各自的修订号。full 每次正式发布加一，游戏版本变化后从 r1 开始。详见[发布规范](RELEASING.md#版本约定)。

## 许可与来源

本项目的原创代码和技术文档采用 [MIT 许可证](LICENSE)。游戏原文、图像、第三方队伍和其他上游资料的权利与使用条件见[数据许可范围](DATA_LICENSE.md)和[第三方版权声明](THIRD_PARTY_NOTICES)。MIT 许可不覆盖整套数据库。

本项目为非官方项目。完整包根目录和各子包的 `licenses/<包名>/` 目录均附有这三份文件。使用或再分发前，请核对涉及的具体材料。

## 参考文档

[更新日志](CHANGELOG.md) · [字段与编号约定](SCHEMA.md) · [赛季规则](battle/rules/README.md) · [排位统计](meta/README.md) · [采集与审核](UPDATING.md) · [发布规范](RELEASING.md)
