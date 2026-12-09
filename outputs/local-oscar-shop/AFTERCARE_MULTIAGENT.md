# 三个 PraisonAI Agent 的协作契约

本文件取代早期单 Agent 循环的设计描述。实现仍在 `feature/order-aftercare-agent`；新增迁移 `0008_aftercare_specialists`。一个任务实际创建 **3 个独立的 PraisonAI Agent 实例**，具有不同 name、instructions、上下文和允许的工具集合；不是给一个 Agent 传入所有工具。

## 职责和权限

| Agent | 输入 | 唯一允许的工具 | 结构化输出与交接条件 | 失败处理 |
| --- | --- | --- | --- | --- |
| `Order_query_agent` | 客户问题、服务端绑定订单的会话、本人阶段已有观察 | get_order_summary、get_shipment_status | 两项成功后返回 `{"handoff":"policy"}`。服务器封装 `order_facts={order_summary,shipment_status}`，含订单行、可申请数量和包裹记录 | 缺任一事实不得交接；工具错误保留，任务失败可显式重试；不得自行解释政策或生成审批 |
| `Policy_retrieval_agent` | 客户问题、order_facts、本阶段检索观察 | search_policy | 检索至少一次后返回 `{"handoff":"coordinator"}`。服务器封装 policy_evidence：citations、version、source、conditions、warning、conflict、return_policy_ids | 无资料或冲突也能携 warning 交接，协调者只能追问/转人工；接口超时失败可恢复；最多两种不同检索查询 |
| `Aftercare_coordinator_agent` | 客户问题、order_facts、policy_evidence | preview_return | `{"answer":"...","citations":[id]}`，或 `{"tool":"preview_return","arguments":{"line_id":1,"quantity":1,"reason":"..."}}`。预览成功后立即进入等待明确确认 | 缺信息则追问；引用不属于交接证据会失败；无适用退货政策引用、冲突或 warning 时禁止创建预览 |

三个 Agent 都没有 SQL、Python 执行、文件、任意 HTTP、订单写入或退款工具。工具选择采用受校验的 JSON 决策协议，角色权限由服务器再次强制执行。PraisonAI 负责各专家的模型调用，Django 负责唯一的持久编排；没有同时维护 AgentFlow 与另一套业务流程。

模型的 handoff 只是交接意图，不能带任意改写的金额或规则。handoff 的实际数据由服务器从成功工具结果封装。禁止 order 跳过查询、policy 跳过检索、coordinator 回头访问订单/政策工具。当前物流是数据库中的承运商/店铺记录，不宣称实时向承运商发起查询。

## 避免重复工作

1. order 完成订单和包裹各一次；policy 读取这个结果，不重新查询订单。
2. coordinator 读取两个已保存交接包，不重新做订单或政策工作。
3. 同一角色的相同工具参数复用已保存观察，记录 tool_reused，不重新执行工具。
4. CareTask.agent_role 与 handoffs 同事务保存；恢复后从 policy 或 coordinator 继续，不从头运行 order。
5. 三个 SDK 实例只在一个 worker 执行期间存活；进程重建时恢复数据库状态。调用前清空 SDK 的重复 chat_history，以已保存的显式 payload 为准；token 用量取 SDK 累积计数的本次差值，避免重复累计费用。

一个正常 fixture 运行是：order 查询 → order 查包裹 → order 交接 → policy 检索 → policy 交接 → coordinator 预览，即 **6 次模型调用、4 次业务/检索工具执行、2 次交接**。这只是协议 fixture 的实际记录，不是对真实模型调用次数的保证。全任务上限 12 次模型调用（含恢复重试累计），共用金额预算、超时及 lease fencing。

## 人工确认后的确定性执行

```text
3 Agents → CareApproval.pending → 页面勾选并点击确认
 → 重新加载身份及订单 → 锁订单 → 校验 policy hash / payload hash / 有效期
 → 校验订单状态及实际可退数量 → 原 request_return(固定 request_id)
 → 同事务提交申请 / 审批 / 任务完成 / 最终回复 / 邮件 outbox
```

自然语言“同意”、模型输出 confirm=true、工具参数中的 user_id 都没有提交权限。MCP preview 仍是只读试算，不产生审批。只有服务端认证、CSRF 保护的页面确认入口调用 submit_return；重复确认返回相同申请，退款继续由原有店铺审核流程负责。

## 集成验证

`store/tests_aftercare.py` 的真实 SDK HTTP 测试断言构造 3 个不同名称的 Agent，6 次请求分别来自 order/order/order/policy/policy/coordinator，并验证两条持久 handoff 和实际退货结果。额外集成契约覆盖：角色越权、缺事实提前交接、policy 阶段失败后的恢复不重复订单查询、缺政策证据时协调者无法预览。原 50 条安全/业务场景继续运行。

在仓库根目录运行 `./aftercare.ps1 -Action Test` 重新生成报告；管理命令为 `evaluate_aftercare --all-store --output <报告路径>`，需要按使用说明配置 Python、settings 和数据目录。运行记录见 `eval/evidence/multiagent-runtime.json`。旧 `acceptance.json` / `business.json` 是早期单 Agent 基线，不能当成本次多 Agent 成功证据。最新报告与浏览器截图在 AFTERCARE_ACCEPTANCE.md 指向的文件中。

12/05 的协议结果不代表真实模型效果。后续真实本机 Qwen、PG/E5/CrossEncoder 的历史测量见 AFTERCARE_EVALUATION.md；12/08 当前优化见 AFTERCARE_OPTIMIZATION.md。云模型和供应商账单仍未验证。

## 本轮决策归属与纠正

| 执行记录 | 决定者及责任 |
| --- | --- |
| queued / recover / lease fencing | 程序：持久化、执行资格和恢复 |
| model_decision | 当前 PraisonAI 专家：工具、交接或回答意图 |
| tool_started / tool_result / tool_reused | 程序：权限校验后执行或复用事实，结果不由模型改写 |
| agent_handoff | 模型请求交接；程序检查先决条件并封装事实 |
| decision_rejected | 程序：保守检查拒绝，模型承担纠正调用预算 |
| awaiting_confirmation | 程序：预览成功即停止 Agent 执行 |
| return_submitted | 用户明确确认后，确定性业务服务复验并提交 |

三个 SDK 实例和 JSON 分发保持不变，不是原生 function-calling。当前轮 request 优先于旧 history；明确、完整且数量可用的申请应由模型选择 preview_return。模型每次输出保存 model_decision（decided_by=model）；程序负责权限、语法、业务和保守答复检查，拒绝时保存 decision_rejected（decided_by=program）。最多一次纠正，仍计入12次调用、超时及费用预算。程序不会因为自然语言答复声称“已退货”就写业务数据。

规则检查仅覆盖明确的虚构上传/自动退款、英文请求的中文答复、无来源 ISO 日期与订单/物流号混淆；未覆盖的数量、状态与政策语义需要逐主张审阅，不能把有引用ID或未命中规则当作全部主张有证据。
