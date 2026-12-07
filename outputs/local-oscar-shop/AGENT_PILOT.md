# 商品内容三 Agent 试点

本功能使用 PraisonAI 1.8.5 的三个 Agent：资料整理、英文内容生成、结果检查。Django 负责持久化调度、权限、预算账本和人工审核。尚未接入真实商家数据或验证真实 New API 账户，不把本机模型接口夹具生成的内容当作真实模型效果。

## 页面及操作

后台导航 **AI product assistant**，地址 `/dashboard/product-agents/`。选择商品、填写任务预算，点击 Prepare English content。任务依次执行 facts、writer、checker，页面显示已完成阶段、输入资料、缺失字段、检查意见、调用记录和估算费用。

- Save draft：保存编辑后的标题和介绍，不改商品。
- 勾选事实审核确认，再点 Apply reviewed copy to product：只修改这个商品的标题和介绍；价格、SKU、库存和属性不变。
- 商品在任务创建后被其他人修改时，禁止用旧快照覆盖，需新建任务。
- 失败时 Retry unfinished stages：保留已完成阶段，最多三次执行尝试。超时/崩溃后的请求可能已经在中转计费，重试会保留原调用的费用预留。
- 普通顾客不能访问；员工需 `catalogue.view_product` 和 `store.view_productagentrun`。创建需 `store.add_productagentrun`，编辑/重试需 `store.change_productagentrun`，发布另需 `catalogue.change_product`。每人只能读取自己的任务。

## Windows 安装和启动

先按仓库说明运行 `01-setup.cmd` 安装基础商城。然后在仓库根目录 PowerShell 执行：

```powershell
.\setup-product-agents.ps1
```

此步骤需要联网安装可选的 `praisonaiagents[llm]==1.8.5`，原 wheelhouse 不包含这些新增依赖。脚本执行数据库迁移，首次复制配置模板到 `outputs/local-oscar-shop/data/product-agents.env`，不会覆盖已填写文件。

已测试的适配版本为 LiteLLM 1.105.7、OpenAI Python 2.54.0。PraisonAI 对部分 OpenAI 模型会选择 `/v1/responses`，其他模型可走 `/v1/chat/completions`；你的 New API 和上游模型必须支持所选协议。本次本机夹具验证了实际 SDK 路径，不代表真实网关已验证。

在本机配置文件填写 New API 的 HTTPS `/v1` 地址、三个 Agent 各自的模型名及受限调用密钥、输入和输出的实际 USD/百万 token 价格。模型名按中转平台提供的原名填写；程序添加内部 `openai/` 前缀让 SDK 走 OpenAI 兼容协议。设置 `PRODUCT_AGENTS_ENABLED=1` 才可创建任务。不要把配置文件、管理员账户或数据库提交到仓库。

启动商城 `02-start.cmd`。另开 PowerShell：

```powershell
.\start-product-agents.ps1
```

保持 worker 窗口打开，Ctrl+C 停止。商城和 worker 读取同一个 data 目录，修改配置后需分别重启。默认商城启动脚本不会自动启动新 Agent worker，也不会调用模型。

## 恢复与费用

任务、草稿、阶段结果、调用记录都保存在商城 SQLite/PostgreSQL 数据库中。停止或重启服务不会清除。没有完成记录的调用可能有不确定费用；账本保留保守预留值，不标成免费。worker 重启后会把租约已过期（15 分钟）的 running 任务标为 failed；只有用户显式重试才再次调用。已完成阶段不重复生成。

每次调用前按最大上下文/输出估算预留费用，收到 usage 后按配置价格计入估算。一次调用后发现用量超预算时停止后续阶段。模型/网关价格、缓存、隐藏计费与第三方实际账单可能不同；这不是保证不超付费金额的金融账本，应同时配置 New API 密钥额度。缺失 usage 时停止，不把未知当零。SDK 工具调用、浏览器、代码执行、记忆、自主循环和输出续写在本试点关闭；每个阶段一次生成，网络故障不在应用内自动重发。

无模型凭据时页面显示未配置，不能生成。测试夹具只存在于测试模块，不会作为生产模式的隐式降级。

## 源码及复用

- `store/product_agents.py`：三个真实 PraisonAI `Agent` 实例，资料输入、结构检查、预算预留、分阶段恢复和人工写回。
- `store/product_agent_views.py`、`templates/store/product_agents/`：后台创建、进度、编辑、重试和明确发布。
- `store/migrations/0005_productagentrun.py`：持久任务、阶段结果和调用账本。
- `store/tests_product_agents.py`：本机 OpenAI 兼容 HTTP 夹具驱动真实 SDK，含五个商品，另测权限、预算、源数据冲突、恢复和可疑输出。

PraisonAI 按 MIT 许可通过 Python 依赖复用，没有复制其框架源码。SeaLeap 的工作流作为设计参考，本次没有直接复制它的代码或安装 602 个 Skill。数值计算、权限和库存仍由原有 Django/Oscar 代码处理。

## 验收边界

本机 HTTP 夹具可以验证三个 Agent 是否按顺序发出请求、分别使用指定凭据、传递资料、记录 usage、保存和恢复；它不能证明真实模型生成质量、翻译自然度或真实中转账单准确性。真实 New API 和商家验收需单独完成。自动事实检查只是辅助，无法覆盖所有无依据的语义声明。

## 2026-12-04 本机验收结果

- 最终 `test store`：162 项通过。
- 5 个真实示例商品，15 次真实 PraisonAI SDK 请求发往本机固定响应接口；分别验证阶段顺序、凭据选择、usage 与资料读取。
- 独立 Python 进程重启检查：5 个任务、15 个阶段结果及费用记录、已编辑草稿保留；未重复调用模型。
- 浏览器确认后台入口、任务详情、夹具标识、发布禁用，以及草稿编辑保存和刷新保留。
- 原商城 8001 使用原数据库；试点 8005 使用工作目录外的独立 data 目录。
- 本轮没有真实模型调用、真实 New API 鉴权或账单验证。
