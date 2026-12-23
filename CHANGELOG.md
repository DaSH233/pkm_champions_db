# Champions DB 更新日志

## 1.3.1-r1

本版对应游戏 1.3.1（4119），接续 DB 2.0.0。full 首次使用游戏版本和修订号，因此版本号变为 1.3.1-r1。今后同一游戏版本每次发布递增一次修订号。

### 下载与版本

每次发布只创建一条 bundle Release，提供完整包和五个可单独下载的子包。需要全部数据时下载 `full.zip`，需要部分数据时按[版本清单](https://raw.githubusercontent.com/DaSH233/pkm_champions_db/main/versions/1.3.1-r1.json)选择子包并核对 SHA-256。core 和 text 各自按游戏版本递增修订号。

### 四语文本

简体中文、繁体中文、英文和日文各收录 884 条战斗文本及 381 条界面文本。新增 `btl_attack_syn` 中我方与对手使用招式的两条播报模板。覆盖报告和四份语言文件随 text 和 full 分发。

### 道具图标

将 35 张 160×160 道具图标换成 Android 1.3.1 游戏原图。34 张为 128×128，妖精之羽为 48×48。全部 178 张道具图标均按游戏纹理原始尺寸保存，编号和相对路径不变。宝可梦图标与属性图集沿用上一版。

### 维护工具

`scripts/update_data.py` 统一调度九组数据。可用 `--game-package` 指定本地 UnityData APK，离线提取四语文本、图鉴名称和图标。候选数据在临时副本中校验，人工审核后按摘要应用。日常使用发行包无需提供 APK。

### 迁移

使用仓库中的 [download.py](https://raw.githubusercontent.com/DaSH233/pkm_champions_db/main/download.py)，在新路径生成 schema 4 锁。以下命令按需下载基础数据和文本。需要全部数据时把 `core text` 换成 `full`。

```sh
python3 download.py lock core text --bundle 1.3.1-r1 --lock db-game.lock.json
python3 download.py sync --lock db-game.lock.json
python3 download.py verify --lock db-game.lock.json
```

从 `battle/locales/{sch,tch,usa,jpn}.json` 的 `rows` 和 `ui_rows` 读取战斗与界面文本。按 `dataset` 和 `label_name` 匹配同一条原文。

### 许可文件

完整包根目录和各子包的 `licenses/<包名>/` 目录均附有 MIT 许可证、数据许可范围和第三方版权声明。游戏原文、图片和第三方数据的权利归各自权利人所有。

## 2.0.0

独立发布四语 text 数据，收录 Android 1.3.1（4119）的简体中文、繁体中文、英文和日文原文。每种语言包含 882 条战斗文本和 9 张表的 381 条界面文本，保留标签、换行、参数顺序及实体名称和描述。

## 1.0.1

更新 113 张道具图标。41 张超级石改用 128×128 图像，72 张其他道具改用 48×48 图像。道具编号和图片路径保持不变。

## 1.0.0

首次发布图鉴、图标、赛季规则、战斗参数和单双打队伍。对应 core 1.3.1-r11 和 Battle SDK 1.0.0。
