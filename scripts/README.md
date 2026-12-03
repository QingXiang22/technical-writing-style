# 工作流脚本参考

`writing_workflow.py` 负责路由写作规范、调用 Vale 检查并核对修订前后的 Markdown 结构。所有子命令均输出 UTF-8 编码的 JSON（`schema_version: "1.0"`）。

运行脚本需要 Python 3.10+ 和 Vale CLI。下文中 `<SKILL_DIR>` 表示 `technical-writing-style` 目录的绝对路径。

## 子命令与参数

| 子命令 | 必填参数 | 可选参数 | 说明 |
| --- | --- | --- | --- |
| `init` | `--scenario`、`--mode` | `--lang <zh\|en\|auto>`（默认 `auto`）、`--file <path>`、`--state-file <path>`、`--vale-bin <path>` | 检查 Vale 可用性，返回必读参考清单；`--mode revise` 配合 `--file` 时保存结构基线。 |
| `check` | `--file <path>` 或 `--stdin` | `--lang <zh\|en\|auto>`（默认 `auto`）、`--baseline <path>` 或 `--source-file <path>`、`--no-baseline`、`--strict-headings`、`--ext <ext>`（默认 `.md`）、`--vale-bin <path>` | 运行 Vale 规则与可选结构检查，输出告警明细与汇总计数。 |
| `self-test` | 无 | `--vale-bin <path>` | 对 `tests/fixtures/` 中的四个内置样本执行端到端规则校验。 |

常用枚举参数取值范围：

| 参数 | 可选值 |
| --- | --- |
| `--scenario` | `code-review`、`problem-solving`、`technical-docs`、`general` |
| `--mode` | `draft`、`revise`、`audit` |
| `--lang` | `zh`、`en`、`auto`（默认） |

## 常用调用示例

起草或修订文档：

```powershell
# 起草中文技术文档
python "<SKILL_DIR>/scripts/writing_workflow.py" init --scenario technical-docs --mode draft --lang zh

# 修订已有文档（自动保存结构基线）
python "<SKILL_DIR>/scripts/writing_workflow.py" init --scenario technical-docs --mode revise --lang auto --file "<target.md>"

# 交付前执行门禁检查
python "<SKILL_DIR>/scripts/writing_workflow.py" check --file "<target.md>" --lang auto
```

检查短文本或单条 PR 评论时，可直接通过 `--stdin` 输入。Windows PowerShell 需先设定 UTF-8 编码：

```powershell
[Console]::OutputEncoding = $OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$draft | python "<SKILL_DIR>/scripts/writing_workflow.py" check --stdin --lang auto
```

macOS 或 Linux Shell 可直接通过管道输入：

```bash
printf '%s\n' "$draft" | python "<SKILL_DIR>/scripts/writing_workflow.py" check --stdin --lang auto
```

## 退出码

| 退出码 | JSON `status` | 含义与处理方式 |
| --- | --- | --- |
| `0` | `ok` | 初始化成功、门禁通过或自检通过。 |
| `1` | `failed` | 存在 Vale `error`、结构错误或自检未通过。修改内容后重跑 `check`。 |
| `2` | `invalid_args` / `env_error` | 参数无效、文件或基线不可读、Vale 缺失或执行超时（单次超时 10 秒）。排查环境或参数后重跑，不得跳过门禁或假称通过。 |

## 语言判定与 Vale 查找顺序

### 自动语言判定（`--lang auto`）

脚本先剥离围栏代码块与行内代码，再统计正文汉字：

- 正文含 10 个及以上汉字，或汉字占可见非空白字符比例达到 15% 时，按 `zh` 检查。
- 其余情况按 `en` 检查。
- 未提供文本时默认 `zh`。

### Vale 可执行文件查找顺序

脚本按以下顺序查找 Vale：

1. 命令行参数 `--vale-bin`
2. 环境变量 `WRITING_SKILL_VALE_BIN`
3. 环境变量 `VALE_BIN`
4. 系统 `PATH` 中的 `vale`
5. Skill 目录及其上级目录中 `temp/output/vale-install-*` 下的本地安装

## 修订基线与 Markdown 结构检查

`markdown_structure.py` 在修订模式中提取并对比以下元素：

| 级别 | 检查项 | 校验内容 |
| --- | --- | --- |
| 阻断（`strict_checks`） | `frontmatter` | YAML frontmatter 文本一致 |
| 阻断（`strict_checks`） | `fenced_code` | 围栏代码块内容与顺序一致 |
| 阻断（`strict_checks`） | `inline_code` | 行内代码片段及重复出现次数一致 |
| 阻断（`strict_checks`） | `link_targets` | Markdown 链接目标集合一致 |
| 阻断（`strict_checks`） | `explicit_ids` | 显式 HTML `id` 属性一致 |
| 阻断（`strict_checks`） | `headings` | 默认校验标题层级序列；传入 `--strict-headings` 时校验完整标题文本 |
| 提示（`advisory_checks`） | `table_row_count` | 表格行数变化（仅报告，不阻断） |
| 提示（`advisory_checks`） | `ordered_step_count` | 有序步骤条数变化（仅报告，不阻断） |

任意一项阻断检查不匹配，都会计入 `structure_error_count` 并返回退出码 `1`。

基线加载规则：

- **默认读取**：`check --file` 按目标文件绝对路径自动读取 `init --mode revise` 存入临时目录的基线。
- **自定义路径**：若 `init` 使用 `--state-file "<state.json>"`，运行 `check` 时配对传入 `--baseline "<state.json>"`。
- **对比指定原稿**：需要直接与另一份原稿对比结构时，传入 `--source-file "<original.md>"`。
- **跳过基线**：只需运行 Vale 检查时，传入 `--no-baseline`。
- **清理基线**：对同一文件运行 `init --mode draft` 或 `init --mode audit` 会删除默认基线。
