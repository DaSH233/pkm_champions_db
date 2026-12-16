# 发布数据

## 版本约定

每次发布只推送一个新的 `bundle-vX.Y.Z` 标签。该组合版本用于完整包、下载工具和版本索引。各模块独立编号，未改变的模块沿用原版本。已发布的标签与文件保持不变。

| 模块 | 版本来源 | 发行标签 |
| --- | --- | --- |
| core | 根目录 `manifest.json` 中的 `version` | `v1.3.1-r4` |
| icons | `release.json` 中的 `icons` | `icons-v1.0.1` |
| rules | `battle/rules/manifest.json` 中的 `version` | `rules-v1.0.3` |
| full | `release.json` 中的 `bundle` | `bundle-v1.0.2` |

1. 修改基础表或图标时更新根清单中的文件摘要和数量。文本按 UTF-8 读取，CRLF 转 LF 后计算 SHA-256。只有基础表更新才增加 core 版本，只有图片或图片来源索引更新才增加 icons 版本。
2. 规则、属性表或依赖的 core 版本改变时，在仓库根目录运行 `python3 scripts/rules.py --write 1.0.3`，把示例版本换成新的规则版本。打包前会核对依赖和规则清单。
3. 递增 `release.json` 中的 bundle，并同步 README 下载表中各包的版本号和固定链接。顶部的 latest 链接会随发布自动切换。运行以下命令检查内容和生成本地预览。不要提交 `dist/`。

```sh
python3 -B scripts/rules.py
python3 -B -m unittest discover -s tests -v
python3 -B scripts/release.py
cat dist/full/versions.json
```

4. 提交并推送到 main，确认检查通过后给同一个提交打标签。以组合版本 1.0.2 为例：

```sh
git tag bundle-v1.0.2
git push origin refs/tags/bundle-v1.0.2
```

[GitHub Actions](https://github.com/DaSH233/pkm_champions_db/actions/workflows/release.yml) 先验证数据准确性和文件清单，再测试锁定与下载，再为新增模块发布 ZIP 和逐文件清单。已有发行版仅在附件摘要一致时复用。最后发布完整包和 `versions.json`，将该组合设为 Latest。首次发布沿用已有的基础数据及规则标签。发布仅使用仓库自带的工作流令牌。

网络失败时可重跑失败的标签工作流。若发现同名草稿，先检查上传情况并清理未发布的草稿，再重跑。若已发布文件摘要冲突，检查版本号、数据和压缩环境，保留旧附件并使用新版本。不要移动已发布标签。历史构建按固定 URL 及锁文件校验，无需访问 Latest。

## 清单的区别

根目录的旧清单覆盖基础表和图片，规则清单覆盖规则和属性表。ZIP 同级的发行版清单只覆盖对应 ZIP，清单本身无需放入解压目录。完整包附带原始根清单和规则清单，方便兼容旧项目。

## 数据来源

数据来自 Pokémon Champions Android 1.3.1（4119）、神奇宝贝百科和 PokéAPI。游戏名称、文本与图像的权利归原权利人。

## 数据核验

运行 `python3 -B tests/test_accuracy.py -v` 可以单独检查游戏数据。推送、拉取请求与发布标签均会运行这组测试。发布任务必须等待检查通过。核验只使用标准库，参考文件保存在 `tests/reference/`，不随数据包分发。更新游戏版本时单独审阅来源和差异，不能把待检查的表直接复制为参考值。

- `weights.tsv` 保留 Android 1.3.1 的形态键、原始体重索引和重量。形态表按全国编号组织。须先将 ZKN_WEIGHT 的[游戏内部编号](https://bulbapedia.bulbagarden.net/wiki/List_of_Pok%C3%A9mon_by_index_number_in_Generation_IX)映射到全国编号，再以全国编号、形态编号匹配 ZKN_FORM。参考表中 `-` 代表无体重来源。427 项有值的体重均与对应形态的 Showdown 记录核对。
- `abilities.tsv` 使用同版游戏文本中的 230 个特性编号和简中名称。所有特性 ID 均为唯一的三位数字字符串。气闸沿用 [PokéAPI 的 76 号](https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv/abilities.csv)。
- `profiles.tsv` 、`moves.tsv` 和 `typechart.tsv` 依据 [Pokémon Showdown 24c80ee](https://github.com/smogon/pokemon-showdown/tree/24c80eefdadc02bbcac1d3a3e69c9f89dad244f7/data) 的图鉴和 Champions 修正表核对种族值、属性、324 项属性倍率、招式分类、威力、命中与 PP。纯外观形态共用对战数值，PP 使用 Champions 换算。此检查不判定赛季合法性。
- 战斗文本对照 Android 1.3.1 原始导出文件的 SHA-256，同时检查每个数据集内的索引、标签名和标签哈希唯一性。
- `items.tsv` 以游戏道具 ID 关联简中名称和已复核的 PNG 摘要。148 张沿用 icons-v1.0.0，新增 30 张来自 Android 1.3.1 的 `uisprites/item/l`，按纹理名末尾的道具 ID 对应。读取本地文件使用数字 ID，`icon_file` 保留来源文件名。

## 兼容性

1.0.1 组合使用“结冰洛托姆”。旧版引擎 0.2.0 的外部种族值导入逻辑只识别“结霜洛托姆”，显式导入 Rotom-Frost 前需让使用方兼容新名称。规则包本身不依赖这一形态导入。新版本保持原来的文件路径和锁定方式。
