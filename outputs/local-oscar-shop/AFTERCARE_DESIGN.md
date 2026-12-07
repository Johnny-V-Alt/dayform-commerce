# DAYFORM 订单与售后 Agent：设计与取舍

日期：2026-12-05。当前已按追加要求改为三个独立 PraisonAI 专家，完整契约见 [AFTERCARE_MULTIAGENT.md](AFTERCARE_MULTIAGENT.md)。实现分支 `feature/order-aftercare-agent`，起点是本地 `feature/praisonai-product-pilot` 的 `58d8987`。本地 `main` / `origin/main` 跟踪记录为 `16d02a5`；本次没有 fetch/push，不把跟踪记录当作远端实时状态。商品内容试点不是远程 main 已有能力。本次保留其代码与迁移。

## ask-matt 如何参与

使用本机 `ask-matt` 路由 skill，按其指向的 `codebase-design` / `DESIGN-IT-TWICE` 进行三份独立只读设计比较。它不是远端 Matt 本人或额外模型产品。没有启动其完整 issue-tracker 初始化流程，没有创建 GitHub Issue 或修改全局 AGENTS 配置。

| 方案 | Interface 思路 | 收益 | 代价 |
| --- | --- | --- | --- |
| 最小入口 | open / act / read | 调用者只理解案件和有限动作 | 容易把任意字符串 dispatcher 藏进一个大方法 |
| 可扩展命令 | typed commands、查询投影、渠道 actor | 未来浏览器、MCP、客服可共享 | 当前只读 MCP 不需要完整通用命令总线 |
| 浏览器优先 | open / handle 返回页面所需状态 | 页面最薄，用户动作清楚 | Django request 会渗入未来渠道 |

选择共享售后 module、保留薄渠道 adapters；不引入通用命令总线或第二套业务模型。当前具体 Interface 是 `session_for` / `check_session`、只读查询及预览、`submit_return` 与任务 enqueue/retry。浏览器仍负责表单解析与展示，worker 私有 dispatcher 接收有限工具名；MCP 不获得确认能力。三入口方案是设计比较，不虚构已经实现同名 `AftercareCase` 类。

三份审查共同发现并修复：提交和任务完成分属两个事务、retry 绕过单活任务、旧 worker 缺少 fencing、失效预览无退出路径。另修复锁后授权、订单缓存复查、检索调用预算及外部检索占用任务 checkpoint 事务等问题。浏览器实际发现 `no-referrer` 导致 `Origin:null`，仅为新增助手页面改用 `same-origin`，CSRF 保持开启。

## Module、seam 与依赖

- `aftercare_tools`：订单授权、事实查询、退货校验与确认。进程内组合原有 `fulfilment_service`，不复制库存或金额账本。
- `aftercare_agent`：持久任务、限额、模型决策、工具观察和恢复。Django 数据库是执行事实的所有者。
- `aftercare_knowledge`：资料版本、适用条件、增量索引及三种检索策略。
- `aftercare_views` / `aftercare_mcp`：浏览器及本地 stdio adapters，共用订单会话授权。
- 模型 seam：`decision(payload, config)`；生产 adapter 调 PraisonAI，测试 adapter 返回确定结果，并另跑真实 SDK + HTTP 协议端点。
- 数据库是 local-substitutable；普通测试用 Django 测试数据库。PG 锁、extension、向量 SQL 仍需真实 PostgreSQL 验证。模型、embedding、rerank 是 true external；本地协议成功不等于供应商业务成功。

## 数据流

```mermaid
flowchart TD
    Browser[已登录买家或已验证访客] --> Auth[Django 授权 / CareSession]
    Auth --> Worker[持久任务 / worker lease]
    Worker --> OrderAgent[PraisonAI 订单查询 Agent]
    OrderAgent --> Facts[受限订单与物流工具]
    Facts --> OP[order_facts 持久交接]
    OP --> PolicyAgent[PraisonAI 政策检索 Agent]
    PolicyAgent --> KB[检索适用来源 / 版本 / 条件]
    KB --> PC[policy_evidence 持久交接]
    PC --> Coordinator[PraisonAI 售后协调 Agent]
    Coordinator --> Clarify[必要追问 / 证据不足转人工]
    Coordinator --> Preview[审批预览 / 等待明确确认]
    Preview --> Human[页面勾选并点击确认]
    Human --> TX[重新授权 / 锁订单 / 重验数量与政策]
    TX --> Native[原 request_return / 固定幂等键]
    Native --> Commit[同事务保存申请 / 审批 / 终态 / 回复 / outbox]
    Commit --> Result[实际编号 / 等待店铺审核]
```

PraisonAI 1.8.5 的三个独立 Agent 实例分别负责订单、政策及协调。每个实例用 Agent.start 作决策；有 schema 校验的 JSON 协议限制各自工具集合，Django 在两个持久交接点传递结构化结果。不是 SDK 原生自动 function-calling，也不是固定关键词路由；Django 是唯一持久编排所有者。

## 状态、确认与恢复

聊天历史 `CareMessage`；执行状态 `CareTask` / `CareEvent` / `CareCall`；审批记录 `CareApproval`；真实业务结果仍是 Oscar / `ReturnRequest` / `OrderNotification`。

`queued → running → completed | awaiting_confirmation | failed`；确认后 completed，拒绝后 declined，预览过期或政策变化后 needs_input。模型调用最多 12 次（含重试累计），每次网络超时 25 秒，决策执行上限 30 秒；每轮之间检查任务 120 秒时限，超时的在途调用可能延后返回。lease 为 5 分钟，每个 checkpoint 验证 token；重试最多 3 次领取。没有声称 Python 能强杀任意卡死的第三方代码。

取消/关闭或其他非已发货状态转人工；交接后政策更新时旧证据不能用于预览。审批绑定 actor、订单、商品行、数量、原因、payload hash、政策 hash、24 小时有效期及固定请求 UUID。提交、审批终态、任务终态、最终回复与邮件 outbox 同事务保存；重复确认返回同一个申请。模型无法调用 submit_return；MCP 不开放提交或退款。

worker 死亡后的运行中任务在 lease 到期后标记失败，用户显式重试；已保存观察继续使用，不把文件回滚或 SDK memory 当作恢复。结果不明的供应商调用保留费用预留，重新请求可能再次计费，但业务提交不会因此重复。

## 检索与费用边界

SQLite 只支持关键词。PostgreSQL 使用唯一向量存储 pgvector，采用 cosine distance；hybrid 用 reciprocal-rank fusion 合并关键词和向量候选；rerank 是可选 Cohere 风格 HTTP 接口。小型求职样本采用精确向量排序，没有宣称 HNSW 性能或线上规模。

来源包含 key/version/source/conditions/digest/active。索引命令按摘要增量更新；旧版和停用商品退出当前查询。商品或政策更新后运行 index 命令；没有后台自动索引同步守护。当前政策过滤支持 demo/production、国家和商品；正式商家的政策条款仍须配置，不把演示规则当作真实承诺。

Agent 检索调用写入 CareCall 并参与任务预算。embedding 保存供应商返回的 token；rerank 未返回 token 时标为 unknown，按配置的单请求金额估算。MCP 政策查询固定关键词且不重排，避免本地只读查询隐含外部调用费用。管理员显式批量建索引不属于单个客户任务预算，应另设供应商额度。

费用是配置单价乘用量或预留值，始终标为估算，不等于 New API 账单。上游超额返回、重试收费、计价币种和网关加价需实际账户核对。最终模型自然语言的正确性仍需真实模型评测；业务编号、状态和提交反馈由服务端生成。

## SDK 核查与复用

复用 Django/Oscar 的订单、数量事件、退货服务和邮件 outbox，PayPal 退款审核逻辑保持原样。新增能力依赖 `praisonaiagents[llm]==1.8.5`、`litellm==1.105.7`、`openai==2.54.0`，核对本机安装源码及官方 [Agent 配置](https://praison.ai/docs/configuration/execution-config/)。自定义 base_url 需要 llm extra；部分模型经 SDK 自动选择 Responses 接口，网关必须支持相应协议。

MCP 采用官方 [Python SDK](https://github.com/modelcontextprotocol/python-sdk) 的 `mcp==1.30.0`，明确锁定 v1 FastMCP，非未经验证的 v2 API。`dict[str, Any]` + structured_output=True 使客户端收到结构化结果；已用官方客户端验证内存协议和实际 stdio 子进程。

未发现本机已安装的 PraisonAI 官方 skill、mcp-builder、webapp-testing，按官方文档、安装源码及本地协议测试继续。使用 ask-matt 和 codebase-design，未声称执行完整 gstack 工程审查流程。没有直接复制 PraisonAI / MCP 的功能源码文件，也没有安装 SeaLeap 的整套 skills；原开源许可均保留。
