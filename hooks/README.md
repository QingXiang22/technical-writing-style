# Codex Harness Hook 配置说明

启用 `codex-hooks.json` 中的 Hook 后，Codex 会在交付前检查最终回复和本轮改过的 Markdown 文件。检查需要 Python 3.10+ 和 Vale。

## 工作机制

1. `PostToolUse` 登记匹配的文件编辑工具报告的 `.md` 路径。
2. `Stop` 对最终回复和已登记的文件运行 Vale。有写作错误时，Hook 要求 Codex 修正后重试。即使续跑换了 `turn_id`，Hook 仍会检查待修文件，通过后清除登记。结构保真由显式运行的 `check` 检查。
3. 状态文件损坏时，Hook 报告问题并重置登记。单个文件无法读取时，Hook 报告文件路径并继续检查。若 Vale 无法运行，Hook 向 `stderr` 报告原因并放行，同时保留登记。

## 安装方式

1. 将 `codex-hooks.json` 复制到项目根目录的 `.codex/hooks.json`，或用户目录的 `%USERPROFILE%\.codex\hooks.json`（Linux/macOS 为 `~/.codex/hooks.json`）。已有配置时，合并 `PostToolUse` 和 `Stop` 条目。
2. 把配置中的 `<SKILL_DIR>` 替换为 `skills/technical-writing-style` 的绝对路径。
3. 在 Codex 中运行 `/hooks`，审查并信任这两条 Hook。

## 跳过文件或调整阻断级别

- 默认跳过 `codex-skills/`、`tests/fixtures/`、`temp/`、`.git/`、`node_modules/` 和 `CHANGELOG.md`。通过 `WRITING_HOOK_IGNORE_GLOBS` 添加用逗号分隔的路径模式，路径分隔符用 `/`，例如 `examples/*.md`。
- 在文件开头添加 `<!-- vale off -->` 或 `<!-- writing-hook: ignore -->`，可跳过该文件的 Hook 检查。
- 设置 `WRITING_HOOK_STRICT_WARNINGS=1` 后，Vale 警告也会阻断交付。临时关闭 Hook 时，设置 `WRITING_HOOK_DISABLED=1`。
