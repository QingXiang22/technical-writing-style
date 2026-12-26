# technical-writing-style

面向软件工程师和 AI Agent 的技术写作风格指南，涵盖通用文字写法、文档结构组织，以及 PR、PRD、技术方案、ADR、README、故障复盘和异步沟通等常见工程场景。

## 如何使用

在对话中起草、润色或修订技术文档、PR 描述、评审意见或异步消息时，直接要求 Agent 使用 `technical-writing-style`。Agent 会先读取 [SKILL.md](SKILL.md) 确定文体，加载通用文字指南与对应场景指南，编写长手册或多页文档时再按需加读文档结构指南。

需要安装到其他 Agent 环境时，将本目录复制到目标 skills 目录即可，例如 `~/.agents/skills/technical-writing-style` 或 `~/.codex/skills/technical-writing-style`。本 Skill 为纯文档指南，无需安装额外命令行工具或依赖。

## 写作指南目录

| 文档 | 适用场景 |
| --- | --- |
| [SKILL.md](SKILL.md) | Agent 路由入口与通用写作底线 |
| [guides/core-prose.md](guides/core-prose.md) | 标题、句法、语态、去防御套话、现象与判断、禁用词与排版 |
| [guides/engineering-guide-craft.md](guides/engineering-guide-craft.md) | 长手册结构、文档模式划分、多页拆分与可核对条款，按需加读 |
| [guides/pull-requests.md](guides/pull-requests.md) | PR 拆分、标题与正文写法、验证步骤、评审沟通与 PR 模板 |
| [guides/prd-and-specs.md](guides/prd-and-specs.md) | 问题定义、投入上限、非目标、方案颗粒度与验收标准 |
| [guides/design-docs.md](guides/design-docs.md) | Design Doc、RFC、方案对比、上线与回滚、方案模板 |
| [guides/system-architecture.md](guides/system-architecture.md) | 现行系统架构、上下文与容器视图、运行时流程、部署与技术债 |
| [guides/adr.md](guides/adr.md) | 架构决策背景、备选方案、代价风险、状态演进与 ADR 模板 |
| [guides/readme-and-docs.md](guides/readme-and-docs.md) | README、操作指南、步骤顺序与 API 参考手册 |
| [guides/incident-and-postmortem.md](guides/incident-and-postmortem.md) | 值班排障手册、回滚确认、内外故障通报与无指责复盘 |
| [guides/async-communication.md](guides/async-communication.md) | 进度更新、异步决策与复现求助，暂保留待重写 |

## 目录结构

```text
technical-writing-style/
├── SKILL.md
├── README.md
└── guides/
    ├── core-prose.md
    ├── engineering-guide-craft.md
    ├── pull-requests.md
    ├── prd-and-specs.md
    ├── design-docs.md
    ├── system-architecture.md
    ├── adr.md
    ├── readme-and-docs.md
    ├── incident-and-postmortem.md
    └── async-communication.md
```
