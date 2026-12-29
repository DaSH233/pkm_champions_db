# Pokémon Champions 共享游戏数据

提供宝可梦图鉴、形态映射、招式、特性、道具、图标、赛季规则和实战队伍，供图鉴工具、配队应用和对战引擎使用。

本仓库没有其他 PKM 项目依赖，见 [dependencies.json](dependencies.json)。外部数据来源由 [sources.lock.json](sources.lock.json) 固定。

**[使用指南](USAGE.md)** · [下载最新完整包](https://github.com/DaSH233/pkm_champions_db/releases/latest/download/full.zip) · [发布记录](https://github.com/DaSH233/pkm_champions_db/releases)

维护数据时，可[手动指定 UnityData APK](UPDATING.md#从-apk-更新)离线提取游戏文本和图标，审核后再应用到本地。使用已发布的数据无需游戏包。

核心表通过编号关联文本。查询名称、描述和形态标签需搭配同版 text，详见[迁移说明](CHANGELOG.md#迁移)。

## 固定版本下载

本版对应游戏 1.3.1（4119）。发布页仅提供下列六个数据 ZIP。每个包均包含许可和来源声明。变更见[更新日志](CHANGELOG.md)。

**DB 1.3.1-r4** · [发布说明](https://github.com/DaSH233/pkm_champions_db/releases/tag/bundle-v1.3.1-r4) · [版本清单与 SHA-256](https://raw.githubusercontent.com/DaSH233/pkm_champions_db/main/versions/1.3.1-r4.json) · [下载脚本](https://raw.githubusercontent.com/DaSH233/pkm_champions_db/main/download.py)

开发和联调可读取 [Snapshot 清单](https://github.com/DaSH233/pkm_champions_db/releases/download/snapshot/manifest.json)。本机用 `python3 -B scripts/build_db.py --snapshot build` 预览。推送 dev 并获发布授权后运行 `python3 -B scripts/publish_db.py --snapshot publish`，仅在交付内容变化时更新同一个公开的 `snapshot` 预发布，最后上传清单。正式版通过 PR 合入 `main` 后发布，使用 `bundle-v*` 和固定版本清单。测试包会被覆盖，复现实验时同时保存清单和按 SHA-256 缓存的 ZIP。

用 `python3 -B scripts/build_db.py --fingerprint` 查看已校验的各模块文件、许可及版本摘要。Snapshot 还核对正式基线和打包脚本。输入未变时跳过打包。构建后按六份 ZIP 的成员内容、模块版本及正式基线判断是否需要发布，忽略 ZIP 时间戳、提交号及流水号。本机在发布命令后加 `--force-build` 可以强制重建，相同内容仍不覆盖旧包。

向 main 提交 PR 时，`python3 -B scripts/build_db.py --check-release --stable-gate` 比较最近正式版的打包输入和已提交的版本索引。输入未变跳过分发打包，构建后六份 ZIP 内容相同跳过发布。变更须通过模块版本、修订号、迁移说明和索引检查。只有 dev 合入 main 后才能创建正式版。在已审核合并的 main 提交上，经授权用 `python3 -B scripts/publish_db.py --publish-merged` 发布。详见 [本地流程](RELEASING.md)。

Snapshot 标题为 `Champions DB <游戏版本>-r<修订号>-dev.N`。清单中的 bundle 使用下一修订号，本地预览序号仅供参考，发布时从现有标题续号，首次取 1。与正式包相同的模块保留正式版本。脚本在同一周期内沿用内容未变的模块测试版本，按核心包实际版本填写 `requires_core`。

在 DB 仓库中用 `python3 -B scripts/build_db.py --local dist/local-preview` 离线构建六个 ZIP，校验摘要和隐私后生成 `engine.lock.json` 与 `logs.lock.json`。目标目录必须为空或尚未创建。无需其他仓库。

本地用完整 Git 历史运行 `python3 -B scripts/build_db.py --snapshot build`，在 `dist/snapshot/` 检查六个包和发布说明。预览不读取线上测试记录。未指定运行序号时仅本地预览使用上个正式标签之后的提交数，发布必须提供运行序号。

| 数据包 | 数据包内容 | 固定版本下载 |
| --- | --- | --- |
| 基础数据 | 宝可梦图鉴、形态映射与变化条件，各形态的属性、种族值、体重、特性和可学招式，以及招式参数（威力、命中率、PP 等）、携带道具和性格修正 | [core.zip · 1.3.1-r14](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/core.zip) |
| 游戏文本 | [全部 10 种语言](USAGE.md#读取多语言游戏文本)的名称、描述、112 条出场称号、战斗消息和界面原文，欧洲和拉美西班牙语分别收录 | [text.zip · 1.3.1-r16](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/text.zip) |
| 图标 | 宝可梦普通与异色图标各 422 张、178 张[游戏内道具图标](USAGE.md#显示道具图标)和属性图集 | [icons.zip · 1.0.3](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/icons.zip) |
| 对战规则 | M-C、M-D 赛季规则、属性相克表、对战机制参数及招式、特性和道具的效果配置 | [rules.zip · 2.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/rules.zip) |
| 实战队伍 | M-A 至 M-D 各赛季的单打和双打队伍，按赛季和对战模式分类 | [teams.zip · 1.0.3](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/teams.zip) |
| 完整数据 | 包含以上五个数据包的全部内容及数据清单 | [full.zip · 1.3.1-r4](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/full.zip) |

## 许可与来源

本项目的原创代码和技术文档采用 [MIT 许可证](LICENSE)。游戏原文、图像、第三方队伍和其他上游资料的权利与使用条件见[数据许可范围](DATA_LICENSE.md)和[第三方版权声明](THIRD_PARTY_NOTICES)。MIT 许可不覆盖整套数据库。

本项目为非官方项目。完整包根目录和各子包的 `licenses/<包名>/` 目录均附有这三份文件。使用或再分发前，请核对涉及的具体材料。

## 参考文档

[更新日志](CHANGELOG.md) · [字段与编号约定](SCHEMA.md) · [赛季规则](battle/rules/README.md) · [排位统计](meta/README.md) · [采集与审核](UPDATING.md) · [发布规范](RELEASING.md)
