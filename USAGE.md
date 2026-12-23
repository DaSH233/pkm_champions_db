# Champions DB 使用指南

这份指南面向图鉴、配队工具和模拟器开发者，示例按组合包 2.0.0 编写。只运行已安装的对战引擎时，SDK 已包含它构建时锁定的数据，无需再下载本库。

## 选择下载方式

- **完整数据**。下载 [full.zip · 2.0.0](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v2.0.0/full.zip) 并解压，保留目录结构。在包含 `pokemon/` 和 `battle/` 的目录运行[查询示例](#从游戏形态查询战斗数据)。
- **按需下载**。图鉴查询用 [core.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/v1.3.1-r12/core.zip)，读取游戏文本加 [text.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/text-v1.0.0/text.zip)，展示图片加 [icons.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/icons-v1.0.1/icons.zip)，查询组队限制加 [rules.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/rules-v1.0.1/rules.zip)，抽取实战队伍加 [teams.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/teams-v1.0.1/teams.zip)。将所选模块解压到同一个新目录。完整包已包含四个模块，无需重复下载。
- **固定项目版本**。将随 [DB 2.0.0](https://github.com/DaSH233/pkm_champions_db/releases/tag/bundle-v2.0.0) 发布的 [download.py](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v2.0.0/download.py) 放入调用方项目，用 Python 3.10+ 运行。脚本只依赖标准库。下载器和[抽队脚本](scripts/sample_team.py) 不在数据 ZIP 内。

手动下载时，请按 [versions.json](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v2.0.0/versions.json) 核对文件大小和 SHA-256。使用过版本重置前的同名包时，请重新生成锁文件并使用新的解压目录。字段变化见[历史迁移说明](SCHEMA.md#历史迁移说明)。

### 首次锁定与日常同步

下面的命令在存放 `download.py` 的目录执行。示例锁定组合包中的基础资料、文本、规则和队伍，不下载图片。

```sh
python3 download.py lock core text rules teams --bundle 2.0.0
python3 download.py sync
python3 download.py verify
```

`lock` 生成 `champions.lock.json`，将它和下载器提交到调用方项目。其他机器拿到锁文件后只需运行 `sync`。它按锁下载缺少的 ZIP，校验大小和 SHA-256，再解压到 `.champions/` 下。`verify` 离线核验压缩包和已解压文件。两条命令都会输出数据根目录，应用应使用这个路径，避免写死缓存目录名。

在 Python 中也可以直接取得路径。把返回的 `root` 用作后续示例中的数据根目录。

```python
from pathlib import Path
import download

root = download.sync(Path("champions.lock.json"), Path(".champions"))
print(root)
```

### 更新锁定版本

`lock` 每次都会替换整份模块选择。需要升级时，从下面的命令中选一条，然后重新执行 `sync` 和 `verify`。先检查锁文件差异并跑完项目测试，再提交新锁。

```sh
# 各模块使用明确版本，适合复现已知组合
python3 download.py lock core@1.3.1-r12 text@1.0.0 rules@1.0.1 teams@1.0.1

# 解析当前最新组合，保留四个模块
python3 download.py lock core text rules teams

# 切换到含图片的完整包
python3 download.py lock full --bundle 2.0.0
```

文本、规则和队伍各自声明 `requires_core`，版本冲突时应一起调整。`sync` 和 `verify` 都不会自动升级。若缓存被修改，可用 `sync --cache .champions-new` 在新目录重新校验下载，后续 `verify` 也要指定同一目录。

## 本地使用

在仓库根目录直接运行[查询示例](#从游戏形态查询战斗数据)，或用 Python 3.10 及以上版本生成与发行包相同结构的文件。

```sh
python3 -B scripts/release.py
```

完整包在 `dist/full/full.zip`，模块包在 `dist/<模块名>/<模块名>.zip`。版本索引和 SHA-256 见 `dist/full/versions.json`。本地打包不会上传文件。

## 从游戏形态查询战斗数据

以下数据示例按顺序运行。手动解压时使用 `Path(".")`。使用下载器时保留上一步得到的 `root`，跳过下方 `root = Path(".")`。源码仓库根目录也可直接运行。

```python
import json
from pathlib import Path

root = Path(".")

def read(name):
    return json.loads((root / name).read_bytes())

dex = read("pokemon/dex.json")
mapping = read("pokemon/game_to_battle.json")
forms = read("battle/forms.json")

dex_id, form_id = "0670", "005"
appearance = dex[dex_id]["forms"][form_id]
key = mapping[f"{dex_id}:{form_id}"]
if key is None:
    raise ValueError("这个游戏形态没有对应的战斗资料")

print(appearance["labels"]["zh"], key)  # 永恒之花 0670:001
print(forms[key]["stats"])             # [74, 65, 67, 125, 128, 92]
```

全国图鉴编号保留四位，形态编号保留三位。种族值依次是 HP、攻击、防御、特攻、特防、速度。图鉴中的原始形态只转换一次。白名单、队伍成员和形态变化表已经使用战斗键，直接查 `battle/forms.json`。

| 花叶蒂的游戏键 | 战斗键 | 用途 |
| --- | --- | --- |
| `0670:001` 至 `0670:004` | `0670:000` | 普通花色共用数据，当前不可登记 |
| `0670:005` | `0670:001` | 永恒之花，可按赛季登记 |
| `0670:006` | `0670:002` | 超级花叶蒂，仅在战斗中变化 |

未知游戏键会触发 `KeyError`。已收录但没有战斗映射的形态返回 `None`。两种情况都不能回退到 `000`。展示外观时请保存原始形态、性别和异色信息，多个外观可能共用一个战斗键。

如果安装了图标包，永恒之花的普通图标路径为 `root / "icons/pokemon/normal" / appearance["appearances"]["default"]["normal_icon"]`。有性别差异的外观使用 `M` 或 `F` 分支。其他图片和字段见[编号与关联表](SCHEMA.md#游戏形态与战斗身份)。

## 查询赛季准入和招式

以下示例需要 `core` 和 `rules`。使用 M-D 基础规则，检查永恒之花是否可登记，并查出它在该赛季可以学习的招式名称。

```python
rule = read("battle/rules/md.json")
allow = rule["allow"]
selectable = forms[key]["status"] == "selectable" and key in allow["forms"]
print(rule["format"], selectable, rule["mega"])  # M-D True True

moves = {m["move_id"]: m["names"]["zh"] for m in read("battle/moves.json")}
learnsets = read("battle/learnsets.json")
legal_ids = sorted(set(learnsets.get(key, [])) & set(allow["moves"]))
print([moves[i] for i in legal_ids[:5]])
```

登记一整队还需检查特性、道具、招式组合、队伍规模和重复限制。招式、特性和道具编号都是整数。`mega` 允许发动超级进化时，仍要满足 `pokemon/form_changes.json` 中对应的形态和道具条件。继承预设如 `no_mega` 需先读取 `extends` 指向的基础包，详见[规则包说明](battle/rules/README.md)。

## 抽取完整队伍

队伍包包含 M-A 至 M-D 的单打和双打队伍，当前规则包提供 M-C、M-D 两个赛季。以下示例同时使用 `core` 的性格表和 `teams` 的队伍数据，从 `teams` 包读取 M-D 双打池，保留完整六人配置和成员顺序。

```python
import random

index = read("teams/manifest.json")
entry = index["seasons"]["md"]["modes"]["doubles"]
teams = read(entry["file"])
team_id = random.Random(7).choice(sorted(teams))
members = teams[team_id]["members"]
print(team_id, [member["form"] for member in members])
natures = {r["nature_id"]: r["names"]["zh"] for r in read("battle/natures.json")}
print(natures[members[0]["nature_id"]], members[0]["move_ids"])
```

在源码仓库根目录还可以直接用脚本抽队。指定 `--root` 可读取另一个已解压的数据目录。

```sh
python3 scripts/sample_team.py M-D --mode singles --seed 7
python3 scripts/sample_team.py M-D --mode doubles --seed 7
```

复现实验时保存模块版本、赛季、模式、队伍 ID 和完整配置。不同版本的候选池可能变化，同一个种子可能抽到不同队伍。单打六选三和双打六选四由对战引擎在预览时处理。

## 更多资料

- [字段与编号约定](SCHEMA.md)
- [维护、核验与发布](RELEASING.md)
- [本地排位统计](meta/README.md)，统计结果未收入发行包

## 读取多语言游戏文本

从 DB 2.0.0 起，`battle/text.json` 和 `battle/locales/` 在 text 包内。请使用新版下载器。仅需文本时可单独运行以下命令。若已有其他模块，请在同一条 lock 命令中列出所有需要的模块。

```sh
python3 download.py lock text --bundle 2.0.0
python3 download.py sync
python3 download.py verify
```

在解压后的 text 或 full 根目录运行以下示例。先按物种编号读取名称，再按数据集与标签读取战斗原文和指令标题。

```python
import json
from pathlib import Path

for code in ("sch", "tch", "usa", "jpn"):
    data = json.loads(Path(f"battle/locales/{code}.json").read_bytes())
    messages = {(r["dataset"], r["label_name"]): r for r in data["rows"]}
    fainted = messages["btl_set", "BTL_STRID_SET_Dead"]
    ui = {(r["dataset"], r["label_name"]): r for r in data["ui_rows"]}
    title = ui["btl_app", "msg_ui_btl_command_00"]["original_text"]
    print(code, data["names"]["species"]["0006"], fainted["original_text"], title)
```

名称和描述可能缺失。先查 `battle/locales/coverage.json`，再由调用方决定如何回退。原文中的换行和标点均有保留。生成对战日志或解析 OCR 时应按对应语言的 `text_infos` 读取参数。详见[多语言字段](SCHEMA.md#多语言游戏文本)。
