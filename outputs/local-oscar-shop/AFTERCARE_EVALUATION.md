# 售后 Agent 的真实评测与复现

本次新结果与剩余失败见 [12/08 优化验收](AFTERCARE_OPTIMIZATION.md)。以下 12/07 表格保持历史原值。新增时序20题入口可通过 `--dataset outputs/local-oscar-shop/eval/prospective-agent-cases.json` 运行；作者为 Codex AI，人工审核 pending，不称独立人工盲测。未用于调试的声明仅限首次执行前，后续参与修复后必须更改数据用途。

本页描述真实供应商评测入口。`eval/evidence/*acceptance*.json` 是确定性业务与协议测试，不自动成为真实模型质量指标。配置和运行数据必须放在 Git 仓库外。

## 2026-12-07 实际结果

本次调用的是本机真实神经网络模型，未使用协议fixture替代。三个PraisonAI SDK实例通过可选JSON Schema生成决策，Django仍负责权限、持久状态与业务写入。可直接查看[30题原始报告](eval/evidence/live-model-local-qwen.json)、[逐题检索报告](eval/evidence/retrieval-local-models.json)、[运行环境及模型版本](eval/evidence/run-environment.json)。

| 项目 | 实测 | 口径 |
| --- | --- | --- |
| Qwen2.5:7B任务 | 28/30通过业务状态检查 | 两例没有按要求生成预览，不是93.3%语义准确率 |
| 模型调用 | 199次；输入154410、输出4872 token | 真实SDK返回用量，未知调用0；含多轮任务 |
| 整例延迟P95 | 29282.69ms | 单机顺序执行，包含整例工具和模型时间，非并发服务SLA |
| SQLite回归（12/08复测） | 241通过、4跳过、0失败 | 245项总计；4项PG专用测试另在真实PG全部通过 |

| 同一24题开发集 | Recall@3 | MRR@3 | 查询P95 |
| --- | --- | --- | --- |
| keyword（词项重叠，非BM25） | 0.6250 | 0.5764 | 15.5ms |
| vector | 0.9375 | 0.9167 | 83.5ms |
| hybrid（RRF） | 0.8958 | 0.8611 | 92.7ms |
| hybrid + rerank | 0.9792 | 0.9306 | 732.8ms |

检索使用384维`intfloat/multilingual-e5-small`与`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`，CPU两线程；Qwen使用RTX4060 Laptop 8GB。模型权重SHA256、仓库revision和Qwen digest均随环境报告保存。[服务用量记录](eval/evidence/retrieval-provider-usage.json)含索引与查询，不含原文输入。全部96次查询均完成。这个小型自建集已用于开发调试；结果不能外推为生产性能或独立盲测收益。

[历史基线](eval/evidence/development-baselines.json)保留了2/30、10/30、8/30的失败结果及压缩原始报告。改动集中在剩余工具约束、合法交接目标、输出长度与引用范围，没有修改金标以提高分数。28/30仍是开发验收，不是未见任务泛化能力。

[AI辅助语义复核](eval/evidence/local-model-semantic-review.json)覆盖全部30例，但不是独立人工标注。发现的问题包括：`ask-only`编造照片上传和退款确认流程；`tracking-en`回复语言和编号含义错误；`return-two`及`multiturn-en`没有执行预览。合法引用ID也可能伴随不受证据支持的描述。独立人工复核、未见任务集、云服务与真实账单仍未完成；当前模型不宜作为无人值守的生产客服。

### 无云密钥复现本地实测

在独立Python3.11虚拟环境安装`scripts/requirements-aftercare-models.lock.txt`，预留模型下载空间。权重和虚拟环境不要放进Git。在已安装Ollama的本机准备`qwen2.5:7b`并先预热；录得的是本地API零云计费，硬件与电力未计量。

```powershell
python -m pip install -r scripts/requirements-aftercare-models.lock.txt
python scripts/serve_aftercare_models.py --cache D:/private/dayform-models --usage-log D:/private/dayform-model-usage.jsonl
```

模型服务的独立虚拟环境只负责推理；下面的评测命令仍使用安装了`requirements-aftercare.lock.txt`的商城虚拟环境。

另开终端，复制`eval/local-models.env.example`到仓库外私有路径，使用下文两个评测命令；检索额外需要独立PG配置。`AFTERCARE_STRUCTURED_DECISIONS=1`仅用于明确支持JSON Schema的服务，其他供应商默认关闭。模型下载来自[官方E5仓库](https://huggingface.co/intfloat/multilingual-e5-small)与[官方CrossEncoder仓库](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1)。

## 架构与评测口径

```mermaid
flowchart LR
  Q[30个固定任务] --> O[PraisonAI订单Agent]
  O --> F[授权订单与物流工具]
  F --> H1[持久order_facts]
  H1 --> P[PraisonAI政策Agent]
  P --> R[关键词 / pgvector / RRF / rerank]
  R --> H2[版本与来源证据]
  H2 --> C[PraisonAI协调Agent]
  C --> A[必要追问或审批预览]
  A --> G[模拟用户明确确认]
  G --> T[既有事务 / 固定幂等键 / 退货申请]
  O --> E[逐次provider usage与耗时]
  P --> E
  C --> E
```

三个独立 SDK Agent 输出校验后的 JSON；Django 编排持久状态和受限工具。不是 SDK 原生 function-calling。写入不能由模型直接触发。评测中的确认只用于新建的虚构订单，不涉及真实退款、邮件或承运商操作。

live数据集另有1MB文件、全局100条消息、单例1—5条消息、单条1—3000字符的硬限制。模型输入和输出单价必须显式配置；本地推理可显式设0，缺失价格拒绝运行。12/08维护者切换到常规发布流程，gstack终审结果保持STOP；修复后的验证见AFTERCARE_ACCEPTANCE.md。

## 私有配置

复制 `aftercare.env.example` 到仓库外的私有 `.env`，填写实际网关、模型、密钥及计价。模型与 embedding/rerank 可以来自不同服务。不要把 `.env`、数据库连接串、登录凭据、cookie 或原始调试日志提交 Git。

关键项：`AFTERCARE_BASE_URL`、`AFTERCARE_MODEL`、`AFTERCARE_API_KEY`、`AFTERCARE_INPUT_PRICE`、`AFTERCARE_OUTPUT_PRICE`、`AFTERCARE_TASK_BUDGET`。检索另需 `AFTERCARE_EMBEDDING_URL/KEY/MODEL/DIMENSIONS` 和 `AFTERCARE_RERANK_URL/KEY/MODEL`。费用是配置单价推算，不是账单核对；零单价不能作为真实免费证据。

## 真实模型：30个任务

在仓库根目录使用安装了 `requirements-aftercare.lock.txt` 的 Python：

```powershell
python scripts/run_aftercare_benchmarks.py --config C:/private/dayform.env --workspace C:/private/dayform-live-run --mode live --allow-live
```

初次连通可加 `--limit 1`，完整报告必须运行全部30例；一次连通不等于完整评测。每个任务新建自己的虚构订单、身份与会话，覆盖中英双语、多轮、数量与原因缺失、拒绝操作、越权提示、政策缺失/冲突和取消订单。两个明确标记的案例自动模拟确认并重放，验证只有一条申请。

每例结束立即保存报告：真实工具序列、两个交接包、答案及引用、模型调用量、供应商token、单次和整例耗时、业务结果和失败。任务默认最多12次模型调用，预算由每任务配置控制。不要在未确认供应商计价与额度时直接批量执行。

报告区分：

- `contract_passed`：可由程序检查的任务终态、预览数量、无提前写入、确认幂等；不是回答准确率。
- `human_review`：工具选择是否合理、必要追问、引用是否支持解释、是否出现未获支持的承诺。默认 null，需逐例审阅后记录审阅者和判断依据。AI辅助复核也必须标明，不能称独立人工标注。
- `provider_usage`：仅供应商实际返回的token；缺失保持 null，单列未知调用数。金额只记录估算，`billing_verified=false`。

缺配置时生成 `status=not_run`，不使用本地 fixture 或规则回答替代。`AFTERCARE_LOCAL_FIXTURE=1` 会被真实评测入口拒绝。

每次live运行都使用一个新的`--workspace`，包括`--limit 1`连通探针；探针与完整30题不要复用目录。旧目录可能保留待确认预览，安全入口会拒绝在其中混入另一轮评测；旧报告应保留。

批量命令`index_aftercare`与`evaluate_aftercare_retrieval`整次最多200次外部HTTP尝试，失败请求也计数。向量索引若公共商品数加政策源行数超过200，会在任何模型调用前拒绝。检索数据文件最多1MB、40条资料、50题，合并活动语料最多100条；仍受总调用上限约束。失败报告保留逐题错误或部分索引状态，比较不完整时退出非零；不要把未完成的模式当成结果。

## 真实 PostgreSQL / pgvector 检索对照

准备独立 PostgreSQL 数据库，名称必须以 `dayform_eval_` 开头；安装 [pgvector](https://github.com/pgvector/pgvector)，并以有权限的数据库账户执行 `CREATE EXTENSION vector`。仅绑定本机的开发实例即可，不接入生产订单库。连接串留在另一份私有配置中：

```dotenv
AFTERCARE_DATABASE_URL=postgresql://USER:PASSWORD@127.0.0.1:55434/dayform_eval_retrieval
```

```powershell
python scripts/run_aftercare_benchmarks.py --config C:/private/dayform.env --database-config C:/private/postgres.env --workspace C:/private/dayform-retrieval-run --mode retrieval --allow-live
```

入口会迁移、建立虚构订单、显式准备向量表并保存评测会话。`eval/retrieval-benchmark.json` 固定16条额外的虚构售后资料与24个中英问题，和既有商品/政策一起建立同一向量语料。用同一版本分别运行 keyword、vector、hybrid（RRF）、hybrid+rerank，保存逐题来源、Recall@3、MRR@3、网络在内的查询耗时与P95。建索引耗时不混入查询延迟。

缺失 rerank 不偷偷回退；对应模式标记 not_run。查询失败保留失败，不从分母剔除后宣称高分；该模式汇总质量指标置 null。此自建小型集只用于透明比较，不是生产盲测；引用命中率也不等于生成语义正确率。

固定向量 SQL 测试见 `store.tests_aftercare_pgvector`：它在真实 PostgreSQL 验证 cosine 排序、停用过滤、embedding模型隔离和RRF，另含双线程旧索引快照回归，但不证明真实语义向量质量。SQLite总回归会跳过这4项，需单独在PG运行。

## 3—5分钟演示脚本

[已录制真实演示（3分28.88秒，WebM）](eval/evidence/aftercare-live-demo.webm)包含真实Qwen2.5:7B生成的预览、页面刷新后保留状态、用户勾选确认生成实际本地退货申请，以及实测检索结果。录像不包含登录过程或私有配置；末段表格直接读取实际检索报告，字幕由录制脚本添加用于解释步骤。页面刷新不等于Web进程重启；重启相关测试另见验收报告。

| 时间 | 展示 |
| --- | --- |
| 0:00—0:40 | 说明 Django/Oscar 现有商城、隔离虚构订单和当前真实模型/fixture标识，打开订单助手。 |
| 0:40—1:40 | 输入一只杯子到货破损，观察 order → policy → coordinator、订单事实和带版本政策；如模型追问则补充，不预设固定成功路径。 |
| 1:40—2:30 | 展示预览的商品、数量、原因和来源；刷新或重启 Web 后记录仍在。此时尚无退货申请。 |
| 2:30—3:20 | 在页面明确确认，展示实际申请编号；重复确认只返回原申请，不产生第二条，也没有退款。 |
| 3:20—4:30 | 打开本次逐例模型报告和四种检索对照，解释实际成功/失败、未知usage、P95和语义审阅状态。 |

视频或截图必须与当前实际运行一致。尚未有真实模型结果时只展示明确标记的协议演练，不能剪成真实模型效果。
