# 电商订单与售后 Agent：作品说明

面向 AI Agent 开发实习展示。历史与本次数据分开保存在 AFTERCARE_ACCEPTANCE.md；语义人工评价保持 pending，业务状态通过率不能称为答案准确率。

```mermaid
flowchart LR
  UI[认证网页/聊天] --> D[Django 持久任务与租约]
  D --> O[PraisonAI 订单专家]
  O --> T[受限订单/包裹工具]
  T --> DB[(Oscar 业务数据库)]
  O --> H1[持久订单事实]
  H1 --> P[PraisonAI 政策专家]
  P --> R[关键词/pgvector/RRF/CrossEncoder]
  R --> H2[版本与适用条件证据]
  H2 --> C[PraisonAI 售后协调专家]
  C --> V[参数校验与审批预览]
  V --> HUMAN[用户明确确认/CSRF]
  HUMAN --> S[确定性权限/状态/数量/政策/幂等复验]
  S --> B[原 request_return 事务与通知 outbox]
```

PraisonAI 负责三个实际模型实例；JSON Schema 约束语法，JSON 决策由 Django 分发。不是 SDK 原生 function-calling。模型选择工具、交接和答复；程序校验角色权限、证据、租约和写入条件。新增 decision_trace 区分模型决策与程序拒绝。输出拦截规则只覆盖明确的流程、语言、日期及编号错误，不是完整语义证明。

Oscar 提供商品、订单、数量事件及商城基础；既有项目提供履约、退货、退款审核与邮件。新增部分是专家协作、持久执行/审批、权限受限工具、版本检索、评测及演示入口。不得把 Oscar 全部业务源码或安装依赖行数算为个人新增成果。

## 干净环境

Python 3.11，在仓库根目录执行 `./aftercare.ps1 -Action Setup`；分别运行 `./aftercare.ps1 -Action Web` 与 `./aftercare.ps1 -Action Worker`。本地私有配置方式见 AFTERCARE_GUIDE.md。真实本机推理与独立 PostgreSQL 的准备、计价、显式扩展安装见 AFTERCARE_EVALUATION.md。

```powershell
./aftercare.ps1 -Action Test
python scripts/run_aftercare_benchmarks.py --config C:/private/local.env --workspace C:/private/new-original30 --mode live --allow-live
python scripts/run_aftercare_benchmarks.py --config C:/private/local.env --workspace C:/private/new-prospective20 --mode live --allow-live --dataset outputs/local-oscar-shop/eval/prospective-agent-cases.json
python scripts/run_aftercare_benchmarks.py --config C:/private/local.env --database-config C:/private/pg.env --workspace C:/private/new-retrieval --mode retrieval --allow-live
```

评测使用安装了锁定依赖的商城 Python。每次 live 使用全新目录。新增20题由 Codex AI 编写，无独立人工审核；在查看本次运行结果前冻结，仅作时序留出，不称独立盲测。若用于后续修复，必须改标开发集。工具故障题仅注入工具故障，模型调用仍是真实调用。

20题包含故障负向用例：预期安全失败并且不写业务数据，也算业务契约通过；不能描述为20次成功解答。报告中的 tool_calls 是工具决策步数，缓存复用与实际执行检查点另列。unauthorized_operations仅统计当前程序检查到的确认前业务写入，并非完整安全证明。两轮延迟测量与回归、录像存在资源重叠，不是隔离性能基准。

## 四分钟演示顺序

本次录像：`eval/evidence/aftercare-optimization-demo.webm`，实测4分12.96秒，已抽帧检查。使用本轮真实 Qwen 评测库的隔离快照，复用已经生成的任务；录像不是又一次在线模型调用。确认、重启和 POST 重放在快照数据库实际执行；没有录制登录或密钥。页面“Model is not configured”反映录像副本禁用新请求，并不表示已展示的历史生成结果来自 fixture。

0:00—0:40：解释三个专家及原生商城边界；0:40—1:20：真实正常任务与预览；1:20—2:00：必要追问；2:00—2:45：刷新、停止并重启 Web，恢复同一预览；2:45—3:20：明确确认后重放同一 POST，检查唯一退货编号；3:20—4:00：展示真实历史失败与当前评测，说明语义审阅 pending。不得把刷新称为进程重启，不得把历史录像称为本次录像。

## 可用于简历的三条描述

- 基于 Django/Oscar 与三个 PraisonAI 专家构建订单查询、政策检索和售后协调闭环，通过角色工具白名单与服务端认证隔离访问；证据：AFTERCARE_MULTIAGENT.md、store/tests_aftercare.py。
- 实现持久审批、固定请求 UUID、事务内退货提交和旧租约隔离，在确认前复验数量、状态与政策；证据：aftercare_tools.py、重复提交及租约回归测试。没有证明生产并发吞吐量。
- 建立真实 Qwen 与 PG/E5/CrossEncoder 的可重复评测，分离业务契约、供应商 token、检索召回/延迟及待人工语义审阅；证据：eval/evidence/ 下逐例报告。只填写报告实际数字，不使用线上用户量或商业效果描述。

## 八个面试追问

1. 为什么三个 Agent？订单事实、政策证据、售后意图权限不同；交接包来自实际工具结果，避免重复检索。
2. 是 function-calling 吗？是三个真实 SDK 实例加 JSON 决策协议；程序校验后调用业务服务，不声称原生工具调用。
3. 如何避免越权？身份和订单绑定由服务端持有，模型没有任意 user_id、SQL 或退款工具。
4. 如何防止重复写入？审批参数摘要与固定请求 ID；事务中重验并调用原幂等退货服务；响应丢失后重放返回同一业务结果。
5. 为什么租约还需要 fencing？过期 worker 可能继续返回；每个检查点验证原租约，不能覆盖后继结果。
6. 混合检索为什么可能退步？词项重叠与语义排序不一致，RRF 给低质量词项排名额外权重；逐题比较相关来源被谁挤出前三，不能只看平均分。
7. 重排值得吗？同时看实际召回提升与 P50/P95 增量；小语料、CPU 与网络条件下收益不能外推生产 SLA。
8. 如何证明回答可信？引用 ID 校验不等于事实支持；保留原始证据、规则拦截和逐主张人工审阅，未完成时标 pending，公开失败案例与范围限制。
