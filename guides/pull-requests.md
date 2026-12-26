# 写好 Pull Request 与代码评审

一份 Pull Request 描述是代码变更的公开记录，下文简称为 PR。它同时服务今天决定是否合并的评审者，也服务几个月后在 `git log` 里排查线上故障的同事。很多时候，那位未来的同事就是你自己。

源码只能告诉读者程序现在在做什么，却很少说明这段逻辑为什么存在。花几分钟把背景、方案和验证方式写清楚，能节省评审者的精力，也能让历史记录在几年后依然可检索。

## 先拆分改动，再写描述

写描述之前，先检查改动本身的粒度。一个 PR 解决一个逻辑问题。如果描述越写越长，或者你发现自己反复在写“顺便修复了另一个问题”，说明这个 PR 塞进了太多东西，应该拆开。

- 独立的意图分开提交。把故障修复和性能优化拆成两个 PR，把新增接口和使用该接口的新模块拆成两个 PR。反过来，如果一个逻辑改动需要同步修改十个文件，把它们留在同一个 PR 里。
- 移动代码和修改逻辑分开。把一段代码从一个文件搬到另一个文件时，先提交一个纯移动的改动，再在下一个提交或 PR 里修改它的实现。这样评审者能一眼看清真正改动了哪些逻辑，`git blame` 也能保留完整历史。
- 让每个提交都能独立编译并通过测试。当一个改动拆成多个连续提交时，不要在中间提交里留下破坏编译的状态。后续排查回归的工程师使用 `git bisect` 时，随时可能停在你的任意一个中间提交上。
- 如果当前 PR 依赖另一个未合并的 PR，在正文开头直接注明依赖关系。
- 发起评审前先跑完代码风格和静态检查。检查工具是辅助，如果某条告警在当前语境下不合理，保留代码并在描述里说明原因。

## 写好标题和第一行

PR 标题和提交说明的第一行，会单独出现在提交历史、发布说明和代码搜索结果里。读者扫一眼列表，就应该知道这次改动做了什么，以及它和相邻提交有什么区别。

用祈使句写出完整的一句话，像是在对代码库下达指令。比如写“移除 X”或“修复 Y”，不写“正在移除 X”或“这个 PR 修复了 Y”。尽量简短聚焦，英文控制在 70 个字符以内，中文控制在清晰的一句话内。写提交说明时，在第一行之后空一行再写正文。

不要把文件名当成标题，也不要在一组相关 PR 里反复使用同一句笼统的标题。

下面是几类没有信息量的反例：

```text
Fix bug
修复构建问题
Moving code from A to B
Phase 1
Add convenience functions
更新订单逻辑
```

这些标题虽然短，但谁都看不出修了什么问题、动了哪个模块，几个月后也无从检索。改成具体行为后，读者不需要点开 diff 就能理解重点：

```text
RPC: Remove size limit on RPC server message freelist
sql: avoid full table scan when partition filter uses IN subquery
order: reject duplicate refund requests after settlement
```

如果你需要用标签给 PR 分类，比如用模块前缀 `rpc:` 或状态前缀 `[WIP]` 标明尚未完成，保持标签简短。过多或过长的标签会把真正的摘要挤出视野：

```text
// 简短标签可以放在标题开头
[WIP] auth: migrate session lookup to Redis cluster
[banner] Trim leading whitespace in announcement title

// 标签过长会淹没重点，应缩短标签或移到正文和平台 Labels 中
[announcement-banner-service][frontend-layout-engine] Fix title spacing
```

## 在正文说清问题、方案和取舍

第一行交代做了什么，正文用来补全完整上下文。说清触发这次改动的问题，让评审者明白这件事为什么值得做。

写正文时按读者理解的顺序展开：

1. **描述问题与用户影响**。崩溃和死锁一眼就能看出严重性，其他缺陷需要你把影响写明。说明这个改动是否改变用户或外部调用方可见的行为，比如命令输出、接口返回值或延迟变化，并对比修改前后的表现。如果属于纯文档更新或内部重构且不影响外部行为，直接写明“无用户可见变化”。
2. **用平实的话解释实现机制**。简述你具体改了什么，帮助评审者核对代码是否真的实现了你的意图。如果重构调整了类或模块的继承与依赖关系，附上简短的结构变化说明。
3. **量化收益，同时交代代价**。声称提升了性能、降低了内存占用或缩减了包体积时，给出实测数据和测试条件。优化很少是免费的，它会带来内存、可读性或其他负载下的代价。写出已知的缺点。
4. **坦诚说明过渡妥协**。大型重构往往分步落地，当前 PR 的设计可能并不完美。直接写清这是分步迁移的中间步骤，以及后续计划如何清理。
5. **让描述能够独立阅读**。可以附上工单号、设计文档或历史讨论的链接，但要在正文里概括关键结论。外部链接会失效，权限也会变更，未来的读者不应该为了看懂一次改动而翻遍四个外部系统。

引用历史提交时，至少保留前 12 位哈希并附上该提交的标题。仓库变大后短哈希容易碰撞，带上标题也能让评审者省去查日志的步骤：

```text
Commit e21d2170f366 ("video: remove unnecessary platform_set_drvdata()") removed
the call, leaving the variable "dev" unused. Remove the unused variable.

Fixes: 54a4f0239f2e ("KVM: MMU: make kvm_mmu_zap_page() return the number of pages it actually freed")
```

贴故障日志或调用栈时，删掉时间戳、寄存器转储和无关帧，只保留报错行和触发路径。这样既方便评审者聚焦，也让未来搜索报错信息的工程师能直接定位到这个提交：

```text
unchecked MSR access error: WRMSR to 0xd51 (tried to write 0x0000000000000064)
at rIP: 0xffffffffae059994 (native_write_msr+0x4/0x20)
Call Trace:
 mba_wrmsr
 update_domains
 rdtgroup_mkdir
```

### 完整正文参考实例

#### 功能与性能改动实例

```text
RPC: Remove size limit on RPC server message freelist

Servers like FizzBuzz handle large messages that exceed the current 64 KB
freelist cap, causing frequent allocations under peak traffic.

Remove the size cap so large message buffers can be reused. Add a background
goroutine that trims idle entries every 30s so idle servers release memory
back to the runtime.

Benchmark on 128 KB payload (4 cores, Go 1.22):
- allocs/op dropped from 14 to 2
- p99 handler latency dropped from 18.4 ms to 11.2 ms

Trade-off: peak RSS increases by ~40 MB on bursty workloads before the 30s
trim cycle runs.
```

这个示例开头点明问题根源，接着说明具体改动，用带条件的压测数据支撑收益，最后坦诚列出峰值内存上涨的代价。

#### 分步重构实例

```text
Construct Task with a TimeKeeper to supply Now and TimeStr

Add a Now method on Task so OOMCandidate no longer calls borglet().Now().
This removes the borglet() getter from Task and stops delegating time lookups
through Borglet.

Supplying Now from Task is an intermediate step to break the dependency on
Borglet. Callers should eventually depend on TimeKeeper directly, but routing
through Task keeps this migration small enough to review and roll back safely.
```

重构很少一步到位。这段描述写清了改动目的，直接承认当前方案属于过渡形态，并交代了最终方向，避免评审者在方案上反复纠结。

#### 小型改动补充上下文实例

```text
Create a Python 3 build rule for status.py

Consumers already migrating to Python 3 currently define ad-hoc copies of this
rule inside their own directories. Adding a shared Python 3 target next to the
existing status.py rule lets them depend on one maintained definition and
simplifies the ongoing automated build-file migration.

No user-facing change.
```

即使代码改动只有十几行，几句背景说明也能让评审者立刻明白为什么要在此时加上这个规则，而不是删掉或合并它。

## 写清验证方式和复现步骤

评审者需要确认改动确实有效，并在必要时自己复现一遍。不要只写“本地测过了”或“单元测试通过”。

- 新增或修改了自动化测试时，写明测试类或测试命令，说明是否覆盖了正常路径和异常输入。
- 如果验证方式超出了常规单元测试，给出可以直接复制运行的步骤和预期输出，让评审者和未来的维护者按步骤就能复现。
- 如果附带了性能基准测试，注明运行环境、命令和数据集，保证结果可复现。
- 如果某类改动确实难以编写自动化测试，直接说明原因以及你采取了哪些替代验证手段，不要把这一节留空。
- 如果改动由生成式 AI 工具辅助完成，注明使用的工具，并确认你已经逐行检查和验证过最终代码。

下面是可以直接参考的验证说明写法：

```text
### 如何验证

1. 运行新增单元测试，覆盖正常退款、重复回调和超时重试三条路径：
   `pytest tests/order/test_refund.py -k "idempotent"`
2. 本地模拟并发重复回调验证锁行为：
   `python scripts/replay_webhook.py --order-id ORD-1002 --concurrency 5`
   预期结果：1 次返回 200，其余 4 次返回 409，数据库仅生成 1 条退款记录。
```

## 帮评审者快速进入状态

组织或社区里的任何人，在今天或一年后都可能点开这个 PR。不要默认读者看过昨天的群聊，也不要把一整个 diff 扔给评审者让他们自己猜你想听什么意见。

- 在开头一两句点明 PR 的性质，让读者立刻知道这次提交的目标：

```text
这是一次技术验证，用来评估把队列切到 Redis Stream 的可行性。
这次改动简化了账单导出流程。
这次改动修复了订单明细为空数组时的空指针崩溃。
```

- 明确说出你需要哪类反馈，以及什么时候需要。你是想要大家先看一眼设计方向，还是检查安全风险、核对文案，或是做合并前的最终评审？如果代码还没完工，把 PR 设为 Draft 或在标题加上 `[WIP]`。
- 点名邀请个人或团队时，写清为什么要叫他们。只贴一堆 `@` 列表会让每个人以为别人会看，最后没人看：

```text
/cc @linwei 请确认这里的幂等键规则是否和订单重试逻辑一致。
/cc @team-security 这个接口新增了回调地址校验，请帮忙评估是否存在 SSRF 风险。
```

- 区分永久记录和临时评审说明。只对当前评审轮次有意义的信息，比如改动清单、待确认的疑问，以及 `v1` 到 `v2` 的修改摘要，放在 PR 评论区，或在使用邮件补丁工作流时写在 `---` 分隔线下方。这样在提交合并进仓库时，这些过程信息不会污染永久的提交历史。

## 评审讨论与回应意见

PR 是双向协作过程。代码写得再好，沟通受阻也会拖慢合并。

### 当你收到评审意见

- 逐条回应评论。忽略评审意见会让评审者失去继续投入时间的意愿。
- 先肯定评审者投入的时间，再直接针对技术问题本身回复。
- 没看懂时直接追问，不要靠猜去改代码，比如问对方“这里我没完全理解，你是建议把缓存移到调用方，还是缩短当前的过期时间？”。
- 采纳建议后，在回复里附上对应的提交哈希，方便评审者核对，比如回复“好建议，已在 `1682851` 修改。”。
- 如果某条评论没有引发代码修改，但暴露了理解障碍，把你向评审者做的解释补进代码注释或 PR 描述里。今天有一个人在这里卡住，下个月还会有第二个人卡住。
- 提交新一轮修改后，简要列出本轮相对上一轮变了什么，并通知此前参与讨论的评审者，避免他们从头重读整个 diff。
- 线下或语音讨论达成一致后，把最终结论和依据总结回 PR 评论区，让其他关注者也能看到。
- 代码没有变化只是重新提醒评审时，明确说明这是原样重提，避免评审者白找差异。

### 当你给出评审意见

- 评论代码前，先读完 PR 描述和关联的工单，理解作者面对的约束。
- 单条评论按“分级与对象、触发条件与后果、可执行动作”组织，短评论用两三句说完。比如先写 `**必须**：合并前为 cache 加锁`，再写 `高并发写入时当前 map 会触发数据竞争`。只看了部分模块时，在总评用 `**未覆盖**：` 列出没检查的范围。
- 用提问和解释替代命令，并说明要求修改的理由，写清这是团队规范、潜在缺陷，还是个人偏好。比起说“不要这样写”，改为“如果把这两段解析合并成一个函数，错误路径会不会更清楚？”。
- 避免“愚蠢”“绝对不要”这类贬低或极端用词。线上纯文字沟通容易显得生硬，读到中性句时对方往往会往负面理解。看到写得干净的地方，直接肯定出来。

## 合并前更新描述，并用模板固化习惯

经过几轮评审后，PR 的实现常常已经和最初版本不一样。按下合并按钮前，重读一遍标题和正文，把过时的方案描述、失效的链接和变化后的影响范围同步更新。如果 PR 描述是工具自动生成的，也要按同样标准修改，把机械的文件列表补成能说明白意图和取舍的正文。

把这些写作要求放进仓库的 `.github/PULL_REQUEST_TEMPLATE.md`，每次提 PR 时按提示填空，不用临时回忆漏了哪些信息：

```markdown
<!--
提交前提示：
1. 未完成的 PR 请设为 Draft，或在标题前加上 [WIP]。
2. 标题用祈使句概括核心改动，不要只写“修复问题”或文件名。
3. 经过多轮评审修改后，合并前记得同步更新这份描述。
-->

### 这次改动做了什么
<!--
简述具体改动和实现方式。
- 重构涉及类或模块关系调整时，附上简短结构说明。
- 有关联设计文档、工单或前置 PR 时，附上链接并概括结论。
-->

### 为什么需要这次改动
<!--
说明触发改动的问题、使用场景，以及权衡后的取舍或已知代价。
-->

### 是否影响用户或外部行为
<!--
涵盖新功能、缺陷修复、报错文案或性能变化。纯文档更新写“无”。
如有影响，说明修改前后的行为差异，并尽量给出输出对比。
-->

### 如何验证
<!--
列出新增的自动化测试，或可复制运行的复现与验证步骤。
如果未添加自动化测试，说明原因以及替代验证方式。
-->

### 需要哪类评审反馈
<!--
写明希望评审者重点关注的地方；@提及个人或团队时说明原因。
-->

### 是否使用生成式 AI 工具辅助
<!--
如未使用写“无”；如已使用，注明工具名称并确认已完成人工核查与验证。
-->
```
