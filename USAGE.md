# Champions DB 使用指南

这份指南面向图鉴、配队工具和模拟器开发者，示例按组合包 1.3.1-r4 编写。只运行已安装的对战引擎时，SDK 已包含它构建时锁定的数据，无需再下载本库。

## 选择下载方式

从 schema 9 起，core 只存结构数据。下文所有显示名称的示例均需同时解压同版 text。

- **完整数据**。下载 [full.zip · 1.3.1-r4](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/full.zip) 并解压，保留目录结构。在包含 `pokemon/` 和 `battle/` 的目录运行[查询示例](#从游戏形态查询战斗数据)。
- **按需下载**。图鉴查询用 [core.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/core.zip)，读取游戏文本加 [text.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/text.zip)，展示图片加 [icons.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/icons.zip)，查询组队限制加 [rules.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/rules.zip)，抽取实战队伍加 [teams.zip](https://github.com/DaSH233/pkm_champions_db/releases/download/bundle-v1.3.1-r4/teams.zip)。将所选模块解压到同一个新目录。完整包已包含五个模块，无需重复下载。
- **固定项目版本**。将仓库中的 [download.py](https://raw.githubusercontent.com/DaSH233/pkm_champions_db/main/download.py) 放入调用方项目，用 Python 3.10+ 运行。脚本只依赖标准库。下载器和[抽队脚本](scripts/sample_team.py) 不在数据 ZIP 内。

手动下载时，请按 [版本清单](https://raw.githubusercontent.com/DaSH233/pkm_champions_db/main/versions/1.3.1-r4.json) 核对文件大小和 SHA-256。full 的版本由游戏版本和发布修订号组成，例如 `1.3.1-r4` 表示游戏 1.3.1 的第 3 个发布修订版。所有 ZIP 都来自同一条 `bundle-vX.Y.Z-rN` 发布记录。每个 `<包名>.manifest.json` 列出对应 ZIP 内各文件的摘要。使用仓库源码时也可以[在本地打包](#本地使用)。

### 许可文件

[MIT 许可证](LICENSE)适用于项目原创代码和技术文档。使用数据库前请核对[数据许可范围](DATA_LICENSE.md)和[第三方声明](THIRD_PARTY_NOTICES)。完整包在根目录提供这三份文件，按需下载的子包分别存放在 `licenses/core/`、`licenses/text/`、`licenses/icons/`、`licenses/rules/` 和 `licenses/teams/`。多个子包可以解压到同一目录。请保留适用的许可和来源声明。

单独复制 `download.py` 时保留文件开头的完整 MIT 声明。若将生成的校验器或其他大段项目代码纳入应用，也请一并保留项目版权和许可声明。

### 首次锁定与日常同步

下面的命令在存放 `download.py` 的目录执行。示例锁定组合包中的基础资料、文本、规则和队伍，不下载图片。

```sh
python3 download.py lock core text rules teams --bundle 1.3.1-r4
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
# 指定完整包版本，同时检查所选模块版本
python3 download.py lock core@1.3.1-r14 text@1.3.1-r16 rules@2.0.0 teams@1.0.3 --bundle 1.3.1-r4

# 解析当前最新组合，保留四个模块
python3 download.py lock core text rules teams

# 切换到含图片的完整包
python3 download.py lock full --bundle 1.3.1-r4
```

`--bundle` 选择一条发布记录，省略时通过 GitHub API 查询 Latest 的标签，再从仓库 `versions/<版本>.json` 读取清单。`名称@版本` 用于核对该记录中的子包版本，版本不符时锁文件保持不变。完整包 `full` 只能单独选择。下载锁使用 schema 4，记录 bundle 和所选包。已有其他格式的锁时，请在 lock、sync 和 verify 命令中用 `--lock` 指定同一个新文件。

文本、规则和队伍各自声明 `requires_core`，版本冲突时应一起调整。`sync` 和 `verify` 都不会自动升级。若缓存被修改，可用 `sync --cache .champions-new` 在新目录重新校验下载，后续 `verify` 也要指定同一目录。

清单和下载脚本已移至源码仓库。已有 schema 4 锁文件的项目可继续使用原锁执行 `sync` 和 `verify`。重新生成锁前请先更新下载脚本。直接请求清单的工具请使用 `download.index_url(bundle)` 或 `download.release_index(bundle)`，后者会校验包名、版本、依赖和下载地址。

## 本地使用

在仓库根目录直接运行[查询示例](#从游戏形态查询战斗数据)，或用 Python 3.10 及以上版本生成与发行包相同结构的文件。

```sh
python3 -B scripts/build_db.py
```

完整包在 `dist/full/full.zip`，模块包在 `dist/<模块名>/<模块名>.zip`。版本索引和 SHA-256 见 `dist/full/versions.json`，各包的逐文件清单位于对应 ZIP 同级目录。参数报告和变更报告在 `dist/reports/`。与上一版对比请参考[发布预检](RELEASING.md#正式版本与更新日志)。本地打包不会上传文件。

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

print(read("battle/locales/sch.json")["names"]["forms"][f"{dex_id}:{form_id}"], key)  # 永恒之花 0670:001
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

### 显示道具图标

使用 `battle/held_items.json` 中的整数 `item_id` 拼接 `icons/items/{item_id}.png`。DB 1.3.1-r4 的 178 张道具图标均来自游戏包，其中 93 张为 48×48，85 张为 128×128。请按实际图片尺寸等比缩放。

```python
items = read("battle/held_items.json")
feather = next(item for item in items if item["item_id"] == 2401)
print(read("battle/locales/sch.json")["names"]["held_items"][str(feather["item_id"])], root / "icons/items" / f"{feather['item_id']}.png")
```

## 查询赛季准入和招式

以下示例需要 `core`、`text` 和 `rules`。使用 M-D 基础规则，检查永恒之花是否可登记，并查出它在该赛季可以学习的招式名称。

```python
rule = read("battle/rules/md.json")
allow = rule["allow"]
selectable = forms[key]["status"] == "selectable" and key in allow["forms"]
print(rule["format"], selectable, rule["mega"])  # M-D True True

moves = {int(k): v for k, v in read("battle/locales/sch.json")["names"]["moves"].items()}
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
natures = {int(k): v for k, v in read("battle/locales/sch.json")["names"]["natures"].items()}
print(natures[members[0]["nature_id"]], members[0]["move_ids"])
```

在源码仓库根目录还可以直接用脚本抽队。指定 `--root` 可读取另一个已解压的数据目录。

```sh
python3 scripts/sample_team.py M-D --mode singles --seed 7
python3 scripts/sample_team.py M-D --mode doubles --seed 7
```

复现实验时保存模块版本、赛季、模式、队伍 ID 和完整配置。不同版本的候选池可能变化，同一个种子可能抽到不同队伍。单打六选三和双打六选四由对战引擎在预览时处理。

## 读取多语言游戏文本

text 包的游戏数据位于 `battle/locales/`，包括 10 份语言文件和覆盖报告。用 `coverage.json` 的 `languages` 映射选择语言文件。西班牙语（西班牙）使用 `esp.json`，西班牙语（拉丁美洲）使用 `latam.json`。仅需文本时可单独运行以下命令。若已有其他模块，请在同一条 lock 命令中列出所有需要的模块。

```sh
python3 download.py lock text --bundle 1.3.1-r4
python3 download.py sync
python3 download.py verify
```

在解压后的 text 或 full 根目录运行以下示例。先按物种编号读取名称，再按数据集与标签读取战斗原文和指令标题。

```python
import json
from pathlib import Path

folder = Path("battle/locales")
languages = json.loads((folder / "coverage.json").read_bytes())["languages"]
for code, tag in languages.items():
    data = json.loads((folder / f"{code}.json").read_bytes())
    messages = {(r["dataset"], r["label_name"]): r for r in data["rows"]}
    fainted = messages["btl_set", "BTL_STRID_SET_Dead"]
    ui = {(r["dataset"], r["label_name"]): r for r in data["ui_rows"]}
    title = ui["btl_app", "msg_ui_btl_command_00"]["original_text"]
    titles = {r["dataset"] + "/" + r["label_name"]: r["original_text"] for r in data["title_rows"]}
    species = data["names"]["species"]["0006"]
    entrance = titles["another_name/msg_another_name_85"].format(species)
    owned = titles["another_name/msg_another_name_110"].format(species, "Alex")
    print(tag, species, fainted["original_text"], title, entrance, owned)
```

能力变化播报用 `data["names"]["stats"]` 查询七项能力名称。例如日文的 `tokukou` 是「特攻」，状态详情页的 `ui["btl_app", "msg_ui_btl_tokukou"]["original_text"]` 是「とくこう」。

两种西班牙语的招式名、播报和参数也会有差异。例如“挑衅”提示 `btl_set/BTL_STRID_SET_ChouhatuWarn` 在 `esp` 中使用 `{0}` 和 `{1}`，在 `latam` 中只使用 `{1}`。

名称和描述可能缺失。先查 `battle/locales/coverage.json`，再由调用方决定如何回退。原文中的换行和标点均有保留。生成对战日志或解析 OCR 时应按对应语言的 `text_infos` 读取参数。详见[多语言字段](SCHEMA.md#多语言游戏文本)。

## 更多资料

- [更新日志](CHANGELOG.md)
- [字段与编号约定](SCHEMA.md)
- [维护、核验与发布](RELEASING.md)
- [本地排位统计](meta/README.md)，统计结果未收入发行包
