# Vale 规则维护与测试指南

本指南说明如何调整技术术语词表、新增或修改中英文 Vale 规则，以及运行验收测试。操作前确认本机已安装 Python 3.10+ 和 Vale CLI。

## 规则集与配置文件

两种语言配置均自动跳过代码和引用块区域，并加载术语白名单 `styles/config/vocabularies/TechnicalTerms/accept.txt`。嵌入式列表规则默认跳过 Markdown 表格。

| 语言 | 配置文件 | 阻断规则（`error`） | 审阅规则（`warning` / `suggestion`） |
| --- | --- | --- | --- |
| 中文 | [`.vale.ini`](../.vale.ini) | `TechnicalWritingZH.Boilerplate`、`MetaCommentary`、`StackedHedging`、`CustomErrors` | `TechnicalWritingZH.RFCModality`、`RFCEvidence`、`DefensiveNegation`、`ProcessSlogans`、`EmbeddedList`（同句 2 个及以上顿号）、`CustomWarnings` |
| 英文 | [`.vale.en.ini`](../.vale.en.ini) | `AntiDefensiveEN.BoilerplateEN`、`StackedHedgingEN` | `AntiDefensiveEN.DefensiveFramingEN`、`EmbeddedListEN`（4 项及以上逗号并列）及随仓打包的 `Google.*` 规则（上游排版类错误已调为 `warning`） |

## 添加专有术语

英文拼写或大小写规则误报合法技术名词时，按以下步骤加入白名单：

1. 打开 `styles/config/vocabularies/TechnicalTerms/accept.txt`。
2. 另起一行填入目标术语（例如 `WebSocket` 或 `gRPC`），保持按字母序排列。
3. 仅当某个词在任何上下文都必须阻断、且不需要附带改写理由时，才写入同目录的 `reject.txt`。

## 配置带理由的自定义词表（`error` / `warning`）

如果希望为单个词条填写明确理由，让 LLM 修改时直接看到判断依据，不要把词条写进纯文本 `reject.txt`，改用基于 Vale `substitution` 的自定义词表：

- **自定义 `error` 词表**：编辑 `styles/TechnicalWritingZH/CustomErrors.yml`
- **自定义 `warning` 词表**：编辑 `styles/TechnicalWritingZH/CustomWarnings.yml`

每条采用 `词条或正则: 理由说明` 格式。Vale 检查时会将右侧的理由原样输出到 `writing_workflow.py check` 的 `message` 字段以及 Codex Hook 提示中：

```yaml
extends: substitution
message: '%s'
level: warning
nonword: true
swap:
  不得假称: 可能意味着文档目标受众是 AI 而非人类读者，需额外审查受众是否错位。
```

英文规则如需按词填写理由，可在 `styles/AntiDefensiveEN/` 下新建同类 `substitution` 规则（去掉 `nonword: true`），并在 [`.vale.en.ini`](../.vale.en.ini) 中注册为 `error` 或 `warning`。

## 新增或调整 Vale 规则

### 确定告警级别

新增规则前，先准备一对对照样例：一条必须命中的反例，一条保留真实边界的正例。

- **设为 `error`**：能稳定命中零信息套话，且删除后不损伤事实边界。
- **设为 `warning`**：同一模式既可能出现于防御话术，也可能承载真实限定，需由作者结合语境判断。

### 修改步骤

1. 在目标风格目录下新增或编辑规则 YAML：
   - 中文规则：`styles/TechnicalWritingZH/`
   - 英文规则：`styles/AntiDefensiveEN/`
2. 在 [`.vale.ini`](../.vale.ini) 或 [`.vale.en.ini`](../.vale.en.ini) 中显式声明该规则的告警级别（`error`、`warning` 或 `suggestion`）。
3. 在 `../tests/fixtures/` 中补充对应正反样例，并在 `../tests/test_workflow.py` 中增加断言。
4. 同步更新 [中文细则](../references/languages/zh.md) 或 [英文细则](../references/languages/en.md) 中的规则表。

### 保持上游 Google 风格包只读

`styles/Google/` 来自 [errata-ai/Google](styles/Google/UPSTREAM.md)，采用 MIT 许可。调整英文上游规则的级别时，统一写在 [`.vale.en.ini`](../.vale.en.ini) 中，不直接修改 `styles/Google/` 下的 YAML 文件。

## 运行测试

在 Skill 根目录或仓库根目录运行以下两项检查（`<SKILL_DIR>` 为 `technical-writing-style` 目录路径）：

1. 运行内置夹具自检：

   ```powershell
   python "<SKILL_DIR>/scripts/writing_workflow.py" self-test
   ```

   退出码为 `0` 且输出 JSON 中 `"passed": true`，表示四份内置规则夹具全部通过。

2. 运行完整验收测试套件：

   ```powershell
   python -m unittest discover -s "<SKILL_DIR>/tests"
   ```

   终端输出 `OK` 且退出码为 `0`，表示工作流脚本、规则集与 Codex Hook 验收测试全部通过。
