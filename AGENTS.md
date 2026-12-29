# Champions DB 项目规则

## 隐私与发布

- 每个新克隆先执行 `git config --local core.hooksPath .githooks`，再用 `git config --local user.email "<GitHub noreply 地址>"` 设置自己的 GitHub 隐私邮箱。用 `git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT` 确认两者均为 GitHub noreply 地址。
- 提交前运行 `python3 -B .githooks/privacy.py staged` 检查暂存区。不要提交个人路径、工作邮箱、凭证、本地缓存、调试产物或历史备份。保留第三方署名、选手信息和队伍来源。
- 推送前由 pre-push 检查待推送的每次提交及标签。可用 `python3 -B .githooks/privacy.py history` 复查分支、远端跟踪引用和标签历史。规则更新推送和正式交付自动全查。新分支和新标签需要完整历史。
- 发布前用 `python3 -B .githooks/privacy.py files <文件路径...>` 检查最终产物。检查失败时停止提交、推送或发布，修复后重试。误报只允许针对具体样例增加例外并补测试，不跳过整类文件。不要在日志中打印敏感值。
- DB 必须通过 `scripts/build_db.py` 生成、通过 `scripts/publish_db.py` 发布，检查所有模块及完整 ZIP 和发布说明。不要发布原始本地导出或未纳入发布清单的数据。

## 分支与发布

- 日常开发使用 `dev` 或从它创建的功能分支。功能分支合入 `dev`，Actions 只测试。获授权后按 RELEASING.md 在本机用 scripts/build_db.py 构建、scripts/publish_db.py 发布。
- `main` 只通过已审核的 PR 合并，禁止直接推送、强推、删除或绕过保护。正式发布从 `dev` 向 `main` 提交 PR。合并后仅使用正式版本和锁定的正式依赖，正式标签和附件不可覆盖。发布后把 `main` 合回 `dev`。
- 新克隆配置 `git config --local core.hooksPath .githooks`。远端为 `main` 启用必须通过 PR 合并、禁止强推和删除、无绕过权限的规则。保留各仓库原有验收、签名、隐私和分发授权要求。未经明确授权不推送。
