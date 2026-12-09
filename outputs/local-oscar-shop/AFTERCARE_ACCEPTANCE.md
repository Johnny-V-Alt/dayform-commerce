# 本轮 Agent 优化验收：2026-12-08

起点 e003884，无未提交用户改动。当前实际结果与逐例证据见 [本轮优化报告](AFTERCARE_OPTIMIZATION.md)。249项回归：245通过、4项PG专用跳过；真实PG另行4/4通过。真实Qwen原30题业务状态29/30，新增20题20/20；这不是语义准确率。ask-only仍为失败，未发布虚构照片流程。独立人工审阅保持pending。

本轮4分12.96秒录像使用真实Qwen评测库的隔离快照：必要追问、同一预览刷新/进程重启恢复、明确确认和POST重放实际执行。新进程查库：退货1、通知1、退款0；证据见 eval/evidence/optimization-20261208/demo-verification.json。未验收生产部署和真实国际支付/物流。下面保持历史原文及原始数字。

---

# 普通发布修复验证：2026-12-08（本轮之前）

维护者明确结束本轮已到上限的gstack流程，改用常规修复、测试与代码复核。4项终审问题已修复：live数据最多100条消息且单例最多5条、模型价格必须显式配置、演示凭据以0600权限创建、索引失败时初始化回滚且重试重新核对索引。全量245项中241通过、4项PG专用跳过；真实PG4项已单独通过。Windows运行验证未等同于POSIX部署验收。gstack原终审保持STOP，不记录为通过。模型与检索测量仍为12/07的实际结果。

# 真实模型与检索验收：2026-12-07

本轮完整回归245项：**241通过、4跳过、0失败**。跳过的是仅适用于PostgreSQL的4项测试，这4项已在专用真实PostgreSQL/pgvector测试数据库中另行通过。新增评测边界测试覆盖隔离、真实调用许可、fixture拒绝、确认重放、失败时保留用量、错误脱敏和检索失败不抬高指标；新增真实SDK省略usage回归，以及真实PG双线程旧索引快照回归。

证据：[本轮完整回归](eval/evidence/evaluation-harness-acceptance.json)、[实际PG SQL集成](eval/evidence/pgvector-sql-integration.json)。实际数据库使用pgvector0.8.7；固定测试向量验证SQL行为，不代表语义检索效果。

真实本地Qwen2.5:7B完成30题，业务状态检查28/30通过，199次真实模型调用、154410输入token、4872输出token，整例P95为29282.69ms。两个失败为return-two、multiturn-en；AI辅助语义复核另发现虚构流程、语言不匹配等问题。不能将状态检查通过率称为回答准确率。两个模拟确认案例均确认重放后仍只有一条退货申请。

真实E5 embedding和多语言CrossEncoder在同一PG语料上完成24题四策略对照，全部查询执行成功；Recall@3依次为0.625、0.9375、0.8958、0.9792。混合检索本身低于纯向量，重排改善召回但增加延迟，不预设所有优化都有效。详细指标、逐题结果、历史失败基线及限制见[评测指南](AFTERCARE_EVALUATION.md)。本地推理没有云API账单，硬件、电力成本未计量；未核验任何云模型或独立人工语义标签。以下保留旧版本验收，旧的“尚未验证”仅指当时状态。

---

# 推送前补充验收：2026-12-06

本次最终完整回归 **224 / 224 通过，失败 0**，含 60 项售后测试。报告总墙钟时间 104.328 秒，包含测试数据库建立和清理；不是线上性能指标。证据：[最终推送前报告](eval/evidence/push-acceptance.json)。

发布审查修正了普通 PostgreSQL 无 pgvector 或扩展类型不在 search_path 时的迁移兼容性；向量表仅在类型可用时建立，后续可显式运行 provision_aftercare_vectors。同时修正旧任务恢复丢失原始请求，以及商品内容 worker 的尝试次数覆盖和后继 lease 误用。新增 8 项回归及边界测试覆盖这些问题、商品停用/适用条件、异常检索响应与执行限制。并发测试采用确定性的交错模拟，不代表已完成真实 PostgreSQL 多进程压测。

本机受限运行曾因 HTTP fixture 通信超时而中止；最终报告来自允许本机测试端点通信后的完整运行。真实模型、供应商账单、真实 embedding/rerank 和 pgvector 运行仍未验证。下方保留此前 216 项验收和更早单 Agent 基线，便于区分版本。

---

# 最新多 Agent 验收：2026-12-05

**216 / 216 测试通过，失败 0**，含 54 条售后测试（原 50 条场景 + 4 条协作集成测试）。报告墙钟总耗时 106.89 秒，不是线上性能指标。

- 真实 SDK 集成测试断言创建 Order_query_agent、Policy_retrieval_agent、Aftercare_coordinator_agent 三个不同实例。
- 独立浏览器演练实际发生 6 次 SDK fixture 调用：order, order, order, policy, policy, coordinator。
- 两次持久交接：order → policy → coordinator。订单、物流、政策各执行一次，没有回头查询；协调 Agent 生成审批预览。
- Web 重启后等待确认状态和两个 handoff 包仍在；随后在浏览器明确勾选确认。
- 实际隔离退货编号 **e786b973-8be7-405f-8792-13061936c503**；确认重放后该订单仍只有 1 条申请、1 条通知、0 条退款。剩余可申请数量 1，任务状态 completed。
- 最新会话：`9b21ed4e-bdf9-4d73-a95f-b14d6c810d97`，http://127.0.0.1:8006/assistant/sessions/9b21ed4e-bdf9-4d73-a95f-b14d6c810d97/ 。需要本机登录演示买家。

证据：[全量报告](eval/evidence/multiagent-acceptance.json)、[实际交接及调用](eval/evidence/multiagent-runtime.json)、[业务重放计数](eval/evidence/multiagent-business.json)、[完整浏览器截图](eval/evidence/multiagent-confirmed.jpg)。职责、输入输出、工具权限、交接条件和失败处理见 [多 Agent 契约](AFTERCARE_MULTIAGENT.md)。

安装脚本另在第二个全新数据目录完成依赖安装、全部迁移、示例商品与 4 个知识来源初始化。check、迁移一致性与 pip check 通过。PraisonAI 等依赖版本未升级；新增迁移 0008。最后增加确认前订单状态校验后，又定向运行 3 项关键测试（订单状态、三实例 SDK 闭环、政策版本），全部通过，见 [定向结果](eval/evidence/final-focused.txt)。

**仍未验证**：真实模型理解/生成质量、真实 New API 用量账单、真实 embedding/rerank 供应商、PostgreSQL/pgvector 及 PG 并发锁。没有凭据和可运行 PG 实例；本地 HTTP fixture 的文本、token 与费用不是供应商效果或真实账单。提供的 probe 命令可继续真实验收。

以上为 `feature/order-aftercare-agent` 的本地验收记录，GitHub 分支的源码发布不等于主分支合并或公网部署。D 盘原交付 ZIP 未更新。下面保留旧基线以区分版本；不能把旧单 Agent 结果充作多 Agent 结果。

---

# 历史单 Agent 基线（已由下述多 Agent 验收取代）

源码位于本地 `feature/order-aftercare-agent`，尚未提交、推送或创建 PR。起点为本地商品内容试点 `58d8987`；原主分支跟踪记录 `16d02a5`。D 盘旧交付包未更新。

## 已运行并通过

- 全量 **212 / 212** 确定性测试通过，失败 0；其中新增售后场景 **50** 条。报告总墙钟时间 114.688 秒，包含测试数据库建立和清理，不是接口延迟或线上吞吐量。
- 新隔离 venv：Python 3.11、Django 5.2.19、Oscar 4.2.1、PraisonAI Agents 1.8.5、LiteLLM 1.105.7、OpenAI 2.54.0、MCP 1.30.0。pip check 无依赖冲突；Django check 无问题，makemigrations --check 未发现遗漏迁移。
- 身份及权限：客户本人、其他客户拒绝、访客 verification_hash、浏览器会话隔离、CSRF、GET 不产生提交。
- 退货：缺原因、无效或超额数量、外部行、变更参数、过期预览、政策变化、不适用/冲突资料、重复确认、实时重新校验及邮件 outbox。
- 执行：8 次调用上限、预算不足不请求网络、未知 token 不假装免费、超时失败、worker 过期、显式 retry、lease fencing 和单会话活跃任务。
- SDK：真实 PraisonAI 实例请求本地 HTTP fixture、工具选择/结果循环；embedding 与 rerank 适配器请求实际本地 HTTP 端点。
- MCP：官方客户端发现四个工具，返回 structuredContent；无权限拒绝。另跑实际 stdio 子进程客户端（见 mcp-stdio.json）。
- 浏览器：买家登录 → 查询破损杯子 → 四次 SDK fixture 调用 → 展示来源/预览 → 停止及重启 Web → 同一审批仍在 → 勾选并点击确认 → 实际申请编号。
- 新进程复查和确认重放：退货 **1** 条，退货通知 **1** 条，退款 **0** 条，剩余可申请数量 **1**。任务 completed；再次确认返回 HTTP 302，未增加业务记录。

演示会话：`3482d0b3-07ca-409d-8cbb-ecc4ad6cf5ff`；实际隔离退货编号：`4227571b-f8b2-4d72-b407-924f7c5000e9`。该数据在本机隔离 SQLite，不是远程或真实客户订单。

## 未验证与外部配置

| 项目 | 实际状态 / 原因 |
| --- | --- |
| New API / 真模型的理解、工具选择、解释质量 | 无 endpoint/model/key，未请求真实供应商；提供 probe_aftercare_model 和人工评分字段 |
| 实际供应商 token 与账单一致性 | 本地 fixture 返回合成 usage；费用只是估算，不能作为真实账单证据 |
| PostgreSQL / pgvector 向量和混合检索 | 代码、迁移与 driver 已备；Docker CLI 存在但 Linux engine 未运行，无可用 PG 实例；未报告通过 |
| 真 embedding / rerank 供应商 | HTTP 适配及协议 fixture 通过；真实 key/model 缺失 |
| PostgreSQL 并发锁与压力测试 | 当前回归为 SQLite；未宣称生产多 worker 并发能力 |
| 真实退款/扣款、真实邮件、真实承运商 | 本功能不触发；保留已有审核与集成，需要原项目各自的外部配置 |
| 线上用户量 / 稳定性 / 商业成功率 | 没有证据，不填数字 |

## 证据与复现

- [逐项测试结果](eval/evidence/acceptance.json)
- [实际业务计数与重放结果](eval/evidence/business.json)
- [MCP stdio 结果](eval/evidence/mcp-stdio.json)
- [浏览器完整截图](eval/evidence/confirmed-return.jpg)
- [50 条场景目录](eval/aftercare-cases.json)：包含安全、恢复和协议场景，不是 50 个真实模型成功样本。
- [配置与命令](AFTERCARE_GUIDE.md)、[ask-matt 设计比较](AFTERCARE_DESIGN.md)。

## 复用和新增

复用原有 4 类核心能力：Oscar 订单/数量事件、现有退货申请、既有通知 outbox、现有登录及访客校验语义；退款服务不改。新增 5 项工具职责，模型可选择前 4 项，submit_return 仅经人工确认入口执行。MCP 暴露 4 个只读工具（preview 只试算）。

新增 7 个执行/知识模型及两份迁移；不是第二套商品、订单、库存或退款账本。新增 worker、审批 UI、版本知识库、评测命令、配置、文档与隔离启动脚本。SDK 通过依赖直接复用，无复制上游功能源码文件，不能把安装依赖的全部行数算成本次新增量。
