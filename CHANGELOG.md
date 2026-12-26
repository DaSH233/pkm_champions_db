# Champions DB 更新日志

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
