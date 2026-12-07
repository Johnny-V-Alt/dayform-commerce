# 订单与售后 Agent：安装、运行、验收

本功能源码位于 `feature/order-aftercare-agent` 分支，包含商品内容试点 `58d8987` 及后续订单售后实现。使用隔离数据；默认模型关闭。Windows/Python 3.11 已实测，完整依赖锁定在 `requirements-aftercare.lock.txt`。运行数据库、登录凭据和 API 密钥不随源码分发。

## Windows 快速开始

在仓库根目录打开 PowerShell：

```powershell
./aftercare.ps1 -Action Setup
./aftercare.ps1 -Action Web
```

另开窗口运行 worker：

```powershell
./aftercare.ps1 -Action Worker
```

页面：http://127.0.0.1:8006/accounts/login/ 。登录隔离买家后打开 http://127.0.0.1:8006/assistant/orders/DEMO-CARE-001/ 。本地凭据在 `work/aftercare/data/aftercare-demo-login.json`，不提交 Git。数据与配置在 `work/aftercare/data/`，虚拟环境在 `work/aftercare/.venv/`。这不是原商城 8001 的数据目录。

两个窗口分别 Ctrl+C 停止；重复运行 Web/Worker 即可重启。没有把开发服务器当作生产部署。

### 无 API 密钥的明确演示模式

在隔离 `aftercare.env` 增加 `AFTERCARE_LOCAL_FIXTURE=1`，保持真实模型 `AFTERCARE_ENABLED=0`。启动 Web，另一个窗口运行：

```powershell
./aftercare.ps1 -Action FixtureWorker
```

页面必须显示 LOCAL PROTOCOL FIXTURE。此模式使用真实 PraisonAI SDK 访问本地 HTTP 测试端点，返回编写好的顺序响应，**不能证明 AI 理解能力、泛化能力或真实供应商账单**。确认后仍会在隔离数据库创建真实 ReturnRequest。用于浏览器和业务验收，不用于伪装真实模型成果。

### 真实 New API / 模型

在隔离 `aftercare.env` 设置 enabled=1、base_url、model、api_key 和真实网关的 input/output 单价；local_fixture=0。不要将密钥发进聊天或提交源码。停止 fixture worker，重启普通 Worker 和 Web。

使用最小权限的模型令牌与网关额度上限。模型看到订单摘要、商品行、会话文字及工具结果；不发送地址、电话、支付密钥。先用虚构订单验证。真实 API smoke 命令：

```powershell
$env:DJANGO_SETTINGS_MODULE='shop.settings_handover'
$env:STOREFRONT_DATA_DIR=(Resolve-Path './work/aftercare/data').Path
./work/aftercare/.venv/Scripts/python.exe ./outputs/local-oscar-shop/manage.py probe_aftercare_model --session <页面会话UUID> --output ./work/aftercare/data/real-model.json
```

该命令会发生真实供应商调用，只准备草稿，不自动确认。填写报告中的 quality_review：工具选择、必要追问、解释是否有来源、人工确认后的业务结果；不自动编造成功率。费用为估算，账单需另核对。不要同时运行另一个 worker 竞争这条 probe。

## UI 操作与 3—5 分钟演示脚本

1. **0:00—0:40** 登录买家，打开上述订单助手入口并点击 Open assistant。说明底层是实际 Django/Oscar 数据，parcel 是明确标记的虚构样本。
2. **0:40—1:40** 输入 “Where is my order? One mug arrived broken. Can I return one?”。展示后台查询订单、包裹、政策及预览，展开来源查看版本与适用条件。真实模型若追问商品、数量或原因，按页面补充，不能假设它一定四步完成。
3. **1:40—2:30** 展示杯子 ×1、破损原因及确认控件。刷新或重启 Web 后回到同一会话，预览仍在。强调此时未提交、未退款。
4. **2:30—3:20** 勾选并点击 Confirm return request，展示实际 UUID 与等待店铺审核的后续步骤。模型无法代替此确认；重复提交返回原编号。
5. **3:20—4:30** 展示执行事件、供应商 token 与估算费用、失败重试、50 条场景及测试报告。用其他账户访问会话应被拒绝。说明真实模型和 pgvector 的实际验收边界。

普通订单的入口为 `/assistant/orders/<订单号>/`；访客通过 `/assistant/guest/<订单号>/<原订单verification_hash>/` 验证后绑定浏览器会话。不要公开访客链接或登录 cookie。助手入口也可从原 Tracking & returns 页面访问。

## 自动测试与报告

```powershell
./aftercare.ps1 -Action Test
```

生成实际 `evaluation.json`，包含逐项结果和耗时。`eval/aftercare-cases.json` 是 50 条确定性场景目录，断言在 `store/tests_aftercare.py`；这不是 50 条已由真实模型通过的样本。普通测试使用临时数据库与临时商品搜索索引，不修改当前订单。

多 Agent 最新测试结果见验收文件；旧基线为 212 项通过。详见 `AFTERCARE_ACCEPTANCE.md` 与 `eval/evidence/`。报告明确区分模型生成调用、工具调用和检索调用；供应商 token 未提供时显示 unknown，不填 0 冒充实际值。

## 知识库维护与 PostgreSQL

`aftercare-policies.demo.json` 只适用于 demo。正式政策需另编 JSON，声明 mode=production、source、适用国家或商品，先经业务确认。商品或政策变更后：

```powershell
./aftercare.ps1 -Action Index
./work/aftercare/.venv/Scripts/python.exe ./outputs/local-oscar-shop/manage.py index_aftercare --policies <政策JSON文件>
```

第二个命令先设置与上文相同的 DJANGO_SETTINGS_MODULE / STOREFRONT_DATA_DIR。相同摘要不增加版本；更新会停用旧版，停用商品不再检索。

SQLite 的 search=keyword。要验证 vector/hybrid，准备**独立** PostgreSQL 数据库，安装 pgvector extension，配置 embedding endpoint/key/model/dimensions 及可选 rerank endpoint/key/model。不要用生产数据库演练。

```powershell
$env:DJANGO_SETTINGS_MODULE='shop.settings_aftercare_postgres'
$env:AFTERCARE_DATABASE_URL='postgresql://<本机专用用户>:<密码>@127.0.0.1:5432/<专用库>'
# 推荐通过私有环境注入数据库 URL，不把密码写进脚本或历史记录。
$env:STOREFRONT_DATA_DIR='<隔离配置目录>'
$py='./work/aftercare/.venv/Scripts/python.exe'
$manage='./outputs/local-oscar-shop/manage.py'
& $py $manage migrate
& $py $manage provision_aftercare_vectors
& $py $manage seed_aftercare_demo
# Web/worker 同样使用以上 settings；aftercare.ps1 默认固定 SQLite demo，不用于这一步。
& $py $manage runserver 127.0.0.1:8007 --noreload
# 登录并创建一个会话，再运行：
& $py $manage probe_aftercare_vectors --session <会话UUID>
```

迁移 `0007` 仅在数据库已安装 `vector` extension 且当前 search_path 可解析 vector 类型时建立唯一向量表；未安装时跳过，因此普通 PostgreSQL 的关键词检索升级不需要 pgvector 或超级用户权限。启用向量检索前由数据库管理员安装 extension，再显式执行 `provision_aftercare_vectors`；该命令也适用于迁移后才安装 pgvector 的情况，重复执行保留已有向量。搜索和索引不会自动安装 extension 或修复表结构。模型与维度变化后重新运行索引。向量使用精确 cosine 排序，无 HNSW 规模性能承诺。索引命令会发生真实 embedding 请求，其费用不属于单个客户聊天预算。

## MCP

本地 stdio，只开放 get_order_summary、get_shipment_status、search_policy、preview_return。preview 不写审批；search 固定 keyword，无外部 embedding/rerank 费用。

客户端启动参数为 Python、manage.py、`run_aftercare_mcp --session <会话UUID>`；继承相同 settings/数据目录。`AFTERCARE_DJANGO_SESSION` 必须由本机安全环境注入一个现有合法 Django session cookie，禁止放在命令行、源码或日志。每次工具调用都重新加载认证并检查案件授权，登出/过期后不应继续使用。不能填写 user_id 获得他人订单。

本次实际验证了官方客户端内存协议及 stdio 子进程。尚未提供远程 HTTP/OAuth MCP；不能把本地 launcher 直接包装成未认证公网接口。

## 当前开发机位置

本次演练的 venv / 数据目录分别位于工作区外层 `work/aftercare-venv`、`work/aftercare-data`；不是源码仓库内默认安装目录。可用 `aftercare.ps1 -Python <该python绝对路径> -DataDir <该数据绝对路径>` 重用。当前浏览器已登录虚构买家，服务在 8006。本次源码没有同步进原 D 盘交付 ZIP。

三专职 Agent 的输入、输出、权限、交接与失败处理见 [AFTERCARE_MULTIAGENT.md](AFTERCARE_MULTIAGENT.md)。
