---
name: technical-writing-style
description: 规范技术文档、代码评审意见、问题排查与方案讨论的中文及英文输出风格。去除无实质内容的防御性措辞与空话，保留事实边界与证据强度，并通过 Python 工作流脚本与 Vale 强制校验。适用于起草、润色或审阅技术输出。
---

# 技术写作与工程输出规范

让 LLM 的工程输出直接、准确且易读。先删去没有实质信息的防御性套话，再用明确分级和简单句保留真实边界。

## 1. 工作流与双粒度门禁

本 skill 采用「脚本初始化 → 按需读规范 → 起草/改写 → 脚本门禁」的闭环流程。`SKILL_DIR` 指本 `SKILL.md` 所在目录。

### 完整闭环模式

适用于以下场景：

- 技术文档与设计方案起草
- 既有文件修订
- 长篇代码评审与故障复盘

1. **初始化上下文**：先运行工作流脚本获取本次必读的参考页、Vale 配置和结构基线。

```powershell
python "<SKILL_DIR>/scripts/writing_workflow.py" init --scenario <code-review|problem-solving|technical-docs|general> --mode <draft|revise|audit> --lang <zh|en|auto> [--file "<target.md>"]
```

2. **按清单读规范**：仅读取 `init` 返回的 `required_references` 列表，不一次性加载全部文件。
3. **起草、改写或审阅**：
   - `draft` / `revise`：直接产出目标文本或修改文件；
   - `audit`：只报告位置、读者影响和可执行修改建议，不直接改写原文件。
4. **运行自动化门禁**：交付前必须运行 `check`。

```powershell
python "<SKILL_DIR>/scripts/writing_workflow.py" check --file "<target.md>" --lang <zh|en|auto>
```

默认基线按目标文件的绝对路径存入系统临时目录，后续 `check --file` 自动读取。若 `init` 使用了 `--state-file`，检查时传入 `--baseline` 指定该文件。只想跳过自动加载时，使用 `--no-baseline`。

开始下一次修订时，重新运行 `init --mode revise` 以捕获当时原稿的结构。早期版本生成的基线只记录了每种行内代码是否出现，重新生成后才会校验重复次数。对目标文件运行 `init --mode draft` 或 `init --mode audit` 会清理它的默认基线。

### 轻量门禁模式

适用于极短的即时回复或单条 PR 行内评论。可直接起草并通过标准输入执行门禁：

```powershell
[Console]::OutputEncoding = $OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$draft | python "<SKILL_DIR>/scripts/writing_workflow.py" check --stdin --lang <zh|en|auto>
```

### 硬性质量约束

- **必须**：`check` 返回的 `error_count` 和 `structure_error_count` 必须均为 `0`（退出码 `0`）后才可交付。存在任何 `error` 时，修改文本并重新运行 `check` 直至清零。
- **必须**：对每条 `warning` 结合上下文判定。属于无实质信息的防御或模糊措辞时，按 [RFC 受控词表](references/rfc-vocabulary.md) 改写；属于真实事实边界或工程术语时保留。
- **禁止**：脚本返回退出码 `2`（环境或配置异常）时，不得假称检查通过；直接说明缺失的组件或错误原因。

## 2. 场景与语言路由

`init` 脚本会自动返回对应路径；手动查阅时按此表加载：

| 维度 | 选项 | 参考文件 |
| --- | --- | --- |
| 通用基础 | 全部任务必读 | [表达原则](references/principles.md)、[RFC 受控词表](references/rfc-vocabulary.md) |
| 场景输出风格 | 代码评审意见 | [代码评审输出风格](references/scenarios/code-review.md) |
| 场景输出风格 | 问题排查、进展与方案讨论 | [问题分析与方案输出风格](references/scenarios/problem-solving.md) |
| 场景输出风格 | 技术文档与操作说明 | [技术文档输出风格](references/scenarios/technical-docs.md) |
| 输出语言 | 中文（默认） | [中文细则](references/languages/zh.md)（配合 `.vale.ini`） |
| 输出语言 | 英文 | [英文细则](references/languages/en.md)（配合 `.vale.en.ini`） |

## 3. 核心不变量

任何改写或润色都按以下优先级执行，冲突时靠前条款优先：

1. **事实与证据保真**：保留原文事实、数据与证据强度，同时维持触发条件与比较对象、归因来源与时间状态不变。不把推测改成定论，不把相关改成因果，不把计划改成现状，也不补造原文未提供的数字或来源。
2. **黑名单直接删，灰名单受控改**：黑名单（`error`）为零信息量套话，直接删除；灰名单（`warning`）承载模糊限定或防御性否定，**禁止**裸删导致结论扩大，改用简单句与 [RFC 受控词表](references/rfc-vocabulary.md) 精确表达。
3. **一句一事，禁止嵌套**：单句只承担一个主要意思。将观察现象与初步推测，以及推理依据和证据缺口拆成独立简单句，不把补充条件硬塞进括号或长定语。
4. **保护代码与结构**：改写已有文件时，保持以下受保护内容原样不变，并默认保留标题层级与原样引用块：
   - 代码块、行内代码与命令
   - 文件路径、URL 与链接目标
   - 显式 HTML `id` 与 YAML frontmatter
5. **只交付最终文本**：完成检查后直接交付成稿或评审意见，不附带“我已严格按照规范修改”“以下为润色过程”等过程播报或自评分。
