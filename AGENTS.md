# Champions DB 项目规则

## 隐私与发布

- 每个新克隆先执行 `git config --local core.hooksPath .githooks`，再用 `git config --local user.email "<GitHub noreply 地址>"` 设置自己的 GitHub 隐私邮箱。用 `git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT` 确认两者均为 GitHub noreply 地址。
- 提交前运行 `python3 -B .githooks/privacy.py staged` 检查暂存区。不要提交个人路径、工作邮箱、凭证、本地缓存、调试产物或历史备份。保留第三方署名、选手信息和队伍来源。
- 推送前由 pre-push 检查待推送的每次提交及标签。可用 `python3 -B .githooks/privacy.py history` 复查当前分支完整历史。新分支和新标签需要完整历史。
- 发布前用 `python3 -B .githooks/privacy.py files <文件路径...>` 检查最终产物。检查失败时停止提交、推送或发布，修复后重试。误报只允许针对具体样例增加例外并补测试，不跳过整类文件。不要在日志中打印敏感值。
- DB 必须通过 `scripts/release.py` 生成和发布，检查所有模块及完整 ZIP 和发布说明。不要发布原始本地导出或未纳入发布清单的数据。
