# technical-writing-style

本 Skill 提供对LLM的输出内容审查的自动门禁，在准确性的同时删去模型回复中的防御性套话。

适用场景包括：

- 技术文档与操作指南的起草和修订
- 代码评审意见与 PR 行内评论
- 问题排查、故障复盘与方案讨论

## 改写效果示例

<!-- vale off -->
| 防御性原句 | 规范改写 |
| --- | --- |
| 目前现有日志有限，无法合理排除连接池耗尽的可能，但不代表一定是数据库故障，后续视情况而定。 | **已验证**：高峰期日志出现集中连接超时。<br>**推测**：故障由连接池耗尽引起。<br>**待验证**：需检查数据库慢查询和连接数监控，再确认是否为数据库故障。 |
| 这并不是说当前实现一定有问题，但可能在极端并发下不保证线程安全，不宜直接合并，仅供参考。 | **必须**：合入前为 `cache` 加锁，或改用并发安全容器。高并发写入时当前 `map` 会触发数据竞争。 |
| 本工具并不是用来替代测试框架的，它只是用来校验记录格式，不保证命令能成功运行。 | 本工具只校验记录格式，不执行记录中的命令。使用者需另行运行测试并填入实际结果。 |
<!-- vale on -->

## 环境准备与安装

运行自动检查需要 Python 3.10+ 和 Vale CLI，已在 Vale `3.29.0` 上验证。英文 `Google` 风格包已随目录打包，离线环境可直接校验，无需执行 `vale sync`。

下文中的 `<SKILL_DIR>` 表示安装后的 `technical-writing-style` 目录绝对路径。

1. 安装 [Vale](https://vale.sh/)，并将 `vale` 所在目录加入系统 `PATH`。不便修改 `PATH` 时，可设置环境变量 `WRITING_SKILL_VALE_BIN` 或 `VALE_BIN` 指向 `vale` 二进制路径。
2. 将 `technical-writing-style` 目录复制到目标 Agent 的 skills 目录，例如 `~/.agents/skills/technical-writing-style` 或 `~/.codex/skills/technical-writing-style`。
3. 运行内置自检，验证环境与规则集可用：

   ```powershell
   python "<SKILL_DIR>/scripts/writing_workflow.py" self-test
   ```

   退出码为 `0`，且输出 JSON 的顶层与 `fixtures` 各项均返回 `"passed": true`，表示安装就绪。

## 快速上手

### 在对话中使用

起草、润色或审阅技术内容时，在对话中直接要求 Agent 使用 `technical-writing-style` 即可。Agent 侧执行流程见 [SKILL.md](SKILL.md)。

### 扩展术语白名单或新增规则

遇到误报或需要补充团队禁词时，可以直接扩展本地规则：

- **放行专有术语**：将技术名词逐行加入 `vale/styles/config/vocabularies/TechnicalTerms/accept.txt`。
- **配置带理由的词条**：在 `vale/styles/TechnicalWritingZH/CustomErrors.yml`（阻断）或 `CustomWarnings.yml`（警告）中按 `词条: 理由` 追加，检查时理由会直接传给 LLM。
- **新增独立规则集**：在 `vale/styles/TechnicalWritingZH/`（中文）或 `vale/styles/AntiDefensiveEN/`（英文）下新增规则 YAML，并在 [`.vale.ini`](.vale.ini) 或 [`.vale.en.ini`](.vale.en.ini) 中配置告警级别。

完整步骤、分级边界与测试命令见 [Vale 规则维护与测试指南](vale/README.md)。

## 相关文档

| 主题 | 文档链接 |
| --- | --- |
| Agent 工作流入口 | [SKILL.md](SKILL.md) |
| 通用写作原则与词表 | [表达原则](references/principles.md)、[RFC 受控词表](references/rfc-vocabulary.md) |
| 场景输出规范 | [代码评审](references/scenarios/code-review.md)、[问题分析与方案](references/scenarios/problem-solving.md)、[技术文档](references/scenarios/technical-docs.md) |
| 中英文规则细则 | [中文细则](references/languages/zh.md)、[英文细则](references/languages/en.md) |
| 脚本命令行参考 | [scripts/README.md](scripts/README.md) |
| Codex Hook 集成 | [hooks/README.md](hooks/README.md) |
| 测试与规则维护 | [vale/README.md](vale/README.md) |

## 目录结构

```text
technical-writing-style/
├── SKILL.md                          # Agent 主入口：工作流、路由表与核心不变量
├── README.md                         # 本说明文档
├── .vale.ini                         # 中文 Vale 配置
├── .vale.en.ini                      # 英文 Vale 配置
├── references/
│   ├── principles.md                 # 通用表达原则
│   ├── rfc-vocabulary.md             # RFC 风格中文受控词表
│   ├── languages/
│   │   ├── zh.md                     # 中文表达细则与 Vale 规则映射
│   │   └── en.md                     # 英文风格指南与 Vale 规则说明
│   └── scenarios/
│       ├── code-review.md            # 代码评审输出风格
│       ├── problem-solving.md        # 问题排查、进展与方案讨论输出风格
│       └── technical-docs.md         # 技术文档与操作说明输出风格
├── scripts/
│   ├── README.md                     # 命令行参数、退出码与 Vale 查找说明
│   ├── writing_workflow.py           # CLI 主脚本（init / check / self-test）
│   └── markdown_structure.py         # Markdown 结构对比脚本
├── hooks/
│   ├── README.md                     # Codex Hook 安装与环境变量说明
│   ├── codex-hooks.json              # Codex Hook 配置模板
│   └── codex_writing_hook.py         # PostToolUse / Stop 门禁脚本
├── vale/
│   ├── README.md                     # 规则维护、词表扩展与测试指南
│   └── styles/
│       ├── TechnicalWritingZH/       # 中文黑/灰名单规则集
│       ├── AntiDefensiveEN/          # 英文反防御规则集
│       ├── Google/                   # 随仓打包的 Google 英文风格包（见 UPSTREAM.md）
│       └── config/vocabularies/TechnicalTerms/  # 技术术语白/黑名单词表
└── tests/
    ├── test_workflow.py              # 工作流与 Hook 验收测试
    └── fixtures/                     # 中英文规则验证夹具与改写用例
```
