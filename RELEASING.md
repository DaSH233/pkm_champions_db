# 发布数据

## 版本约定

每次发布只推送一个新的 `bundle-vX.Y.Z` 标签。该组合版本用于完整包、下载工具和版本索引。各模块独立编号，未改变的模块沿用原版本。已发布的标签与文件保持不变。

| 模块 | 版本来源 | 发行标签 |
| --- | --- | --- |
| core | 根目录 `manifest.json` 中的 `version` | `v1.3.1-r2` |
| icons | `release.json` 中的 `icons` | `icons-v1.0.0` |
| rules | `battle/rules/manifest.json` 中的 `version` | `rules-v1.0.1` |
| full | `release.json` 中的 `bundle` | `bundle-v1.0.0` |

1. 修改基础表或图标时更新根清单中的文件摘要和数量。文本按 UTF-8 读取，CRLF 转 LF 后计算 SHA-256。只有基础表更新才增加 core 版本，只有图片或图片来源索引更新才增加 icons 版本。
2. 规则、属性表或依赖的 core 版本改变时，在仓库根目录运行 `python3 scripts/rules.py --write 1.0.2`，把示例版本换成新的规则版本。打包前会核对依赖和规则清单。
3. 递增 `release.json` 中的 bundle，并同步 README 下载表中各包的版本号和固定链接。顶部的 latest 链接会随发布自动切换。运行以下命令检查内容和生成本地预览。不要提交 `dist/`。

```sh
python3 -B scripts/rules.py
python3 -B -m unittest discover -s tests -v
python3 -B scripts/release.py
cat dist/full/versions.json
```

4. 提交并推送到 main，确认检查通过后给同一个提交打标签。以组合版本 1.0.1 为例：

```sh
git tag bundle-v1.0.1
git push origin refs/tags/bundle-v1.0.1
```

[GitHub Actions](https://github.com/DaSH233/pkm_champions_db/actions/workflows/release.yml) 先验证文件清单、测试锁定与下载，再为新增模块发布 ZIP 和逐文件清单。已有发行版仅在附件摘要一致时复用。最后发布完整包和 `versions.json`，将该组合设为 Latest。首次发布沿用已有的基础数据及规则标签。发布仅使用仓库自带的工作流令牌。

网络失败时可重跑失败的标签工作流。若发现同名草稿，先检查上传情况并清理未发布的草稿，再重跑。若已发布文件摘要冲突，检查版本号、数据和压缩环境，保留旧附件并使用新版本。不要移动已发布标签。历史构建按固定 URL 及锁文件校验，无需访问 Latest。

## 清单的区别

根目录的旧清单覆盖基础表和图片，规则清单覆盖规则和属性表。ZIP 同级的发行版清单只覆盖对应 ZIP，清单本身无需放入解压目录。完整包附带原始根清单和规则清单，方便兼容旧项目。
