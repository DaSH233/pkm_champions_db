# Champions DB 更新日志

## 1.3.1-r4

- Text 1.3.1-r16 为全部十种语言增加宝可梦出场称号。每份语言文件的 `title_rows` 包含 `another_name` 111 条和 `another_name_syn` 1 条，保留游戏原文、标签和参数顺序。
- 覆盖报告增加称号数量和各语言的参数差异。已有战斗消息、界面文本和其他模块保持不变。

## 1.3.1-r3

- Core schema 9 将图鉴、外观、招式、道具、特性、性格和属性的显示文字移至 text。按游戏编号关联，保留原始形态、图标与战斗键。
- 移除游戏名称表中没有的 88 个特性、1 个招式（编号 147，蘑菇孢子）和 1 个属性（编号 18）。保留 834 个招式、230 个特性、178 个道具和 18 种属性。其余编号、可用性和学习表不变。

- 从 Android 1.3.1（4119）补充韩语、法语、德语、意大利语、西班牙语（西班牙）和西班牙语（拉丁美洲）。十种语言均包含名称和描述、884 条战斗消息和 381 条界面原文。原有四份语言文件未变。
- 在 `battle/locales/coverage.json` 中按语言记录来源摘要、缺项和参数差异。欧洲版 `esp` 与拉美版 `latam` 分别保留各自的术语、换行和参数。
- 更新所有包共用的许可和来源说明，随之递增各包版本。图标和队伍数据未变。

### 迁移
从同一版获取 core 和 text。按 ID 读取 `battle/locales/{code}.json` 的 `names`、`descriptions` 和 `move_description_variants`。道具分类改用 `kind`，图标按道具 ID 定位。属性和类别的值为协议标识。使用新版引擎和 Rules 2.0.0 读取新结构。

## 1.3.1-r2

- 为简中、繁中、英文和日文补齐七项战斗能力名称。读取 `names.stats` 可得到播报中的日文汉字、简繁中文的命中率和闪避率全称，以及英文的句中写法。状态详情页原文仍保留在 `ui_rows`。

## 1.3.1-r1

- 为简体中文、繁体中文、英文和日文补充我方与对手使用招式的播报模板。每种语言现有 884 条战斗文本和 381 条界面文本。
- 将 35 张道具图标替换为游戏原图。全部 178 张道具图标均保留游戏内尺寸，编号和路径不变。
- 统一由 `scripts/update_data.py` 调度九组数据更新，支持从本地 UnityData APK 提取四语文本、图鉴名称和图标，并在应用前审核差异。
- 将完整包和五个子包合并到同一条 Release，版本清单和下载脚本移至仓库。每个 ZIP 随附许可文件和第三方版权声明。

### 迁移

使用仓库中的 [download.py](https://raw.githubusercontent.com/DaSH233/pkm_champions_db/main/download.py)，在新路径生成 schema 4 锁。以下命令按需下载基础数据和文本。需要全部数据时把 `core text` 换成 `full`。

```sh
python3 download.py lock core text --bundle 1.3.1-r1 --lock db-game.lock.json
python3 download.py sync --lock db-game.lock.json
python3 download.py verify --lock db-game.lock.json
```

从 `battle/locales/{sch,tch,usa,jpn}.json` 的 `rows` 和 `ui_rows` 读取战斗与界面文本。按 `dataset` 和 `label_name` 匹配同一条原文。

## 2.0.0

独立发布四语 text 数据，收录 Android 1.3.1（4119）的简体中文、繁体中文、英文和日文原文。每种语言包含 882 条战斗文本和 9 张表的 381 条界面文本，保留标签、换行、参数顺序及实体名称和描述。

## 1.0.1

更新 113 张道具图标。41 张超级石改用 128×128 图像，72 张其他道具改用 48×48 图像。道具编号和图片路径保持不变。

## 1.0.0

首次发布图鉴、图标、赛季规则、战斗参数和单双打队伍。对应 core 1.3.1-r11 和 Battle SDK 1.0.0。
