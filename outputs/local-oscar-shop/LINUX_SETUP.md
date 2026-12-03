# Linux 容器验收：当前进度与重启后的继续方法

2026-11-25（Asia/Shanghai）。**WSL 已安装，Windows 要求重启；容器实际构建/启动尚未执行。**

## 本轮已实际完成

- 检查 Windows 11 家庭中文版、AMD Ryzen 7 7735H、约 16 GB 内存；硬件虚拟化已开启。
- 确认原先 WSL 未安装、VirtualMachinePlatform 关闭，安装需要 Windows 管理员权限。
- 内置 `wsl --install --web-download` 下载返回 HTTP 403，未用它成功安装。
- 切换为 Microsoft 官方 WSL 3.0.5 x64 MSI，SHA256 与官方发布一致，Windows Authenticode 状态 `Valid`、签名者 `Microsoft Corporation`。
- 提权启用 VirtualMachinePlatform，安装 WSL MSI；MSI 日志返回 0，包装脚本因系统组件待重启返回 3010。没有自动重启、没有禁用证书/安全软件或改 BIOS。
- 下载 Ubuntu 24.04.5 官方 WSL 镜像并比对 Microsoft 官方发行清单 SHA256；尚未导入运行。
- 准备独立 Compose 项目 `dayform-linux-lab`、命名数据卷、镜像标签和资源限制；只绑定本机 `8005`/`8445`，数据库验收端口仅本机 `55435`。
- 官方独立 Compose CLI 已实际解析并验证配置。已编写 Docker Engine 官方 apt 安装步骤、构建/迁移/启动/停止/备份/恢复工具，复用已有 HTTPS 购物验收脚本。

## 当前唯一的系统前置阻塞

Windows 明确要求手动重启后激活 VirtualMachinePlatform。证据在 `evidence/linux/wsl-install-result.json`，`RestartRequired=true`、`AutomaticRestart=false`。

请先保存工作，再手动重启 Windows。重启会结束当前商城进程，但数据库/媒体保存在磁盘上；前面的重启恢复演练仍有效。重启后在本聊天说“继续 Linux 容器验收”即可接着完成，不需要重新提供密码或商户密钥。

## 重启后使用的命令

在本项目目录打开 PowerShell，先完成项目专用 Ubuntu 与 Docker Engine：

```powershell
.\setup-linux-runtime.ps1
```

该脚本只导入名为 `CodexShopLinuxLab` 的 WSL2 发行版，文件保存在 `deploy/.linux-lab/wsl/`；使用 Ubuntu 官方镜像和 Docker 官方 apt 源。不安装 Docker Desktop，不修改其他发行版，不执行 `wsl --unregister` 或自动重启。

然后构建并启动容器：

```powershell
..\..\work\.venv\Scripts\python.exe deploy/linux_lab.py up
..\..\work\.venv\Scripts\python.exe deploy/linux_lab.py status
```

`up` 先构建应用、PostgreSQL 和备份镜像，再迁移，向新数据卷导入之前已验证的离线示例数据，最后启动 Web、邮件/PayPal 后台任务、NGINX 和 Traefik。有业务数据而没有种子标记时会拒绝重新导入。

这些命令已完成语法和配置校验，但**尚未在运行中的 WSL/Docker 上执行**；需要在下一轮实际运行并解决发现的问题，不能把脚本文件当作运行验收通过。

## 计划执行的实际验收

1. 构建成功并确认容器健康、应用非 root 运行、应用数据库角色非超级用户。
2. 运行 `python deploy/linux_lab.py verify`：实际通过本地 CA 验证 HTTPS，复用商品、购物车、国际结算、无真实付款下单和后台检查；查询容器中的真实 PostgreSQL。
3. 运行 `python deploy/linux_lab.py stop` 再 `up`，随后运行 `python deploy/linux_lab.py persistence`，核对订单、SKU、库存和金额快照保留。
4. 运行 `python deploy/linux_lab.py backup`：短暂停止写入，复用上游 `pg_dump` 脚本、restic 加密及 `check --read-data`。
5. 运行 `python deploy/linux_lab.py restore`：只创建新数据库和恢复目录；之后仍需实际比对业务数据、媒体及恢复环境可操作性。脚本会明确提示这项验收没有自动完成。
6. 主动结束容器进程，验证重启策略和异常恢复，核对日志、存储权限和资源使用。

## 入口、文件与日志

预期 HTTPS 地址为 `https://localhost:8445/`，HTTP `8005` 跳转 HTTPS。当前容器没有运行，因此还不能访问；浏览器默认不信任本地 CA，不应忽略安全提示，自动验收会显式使用 `deploy/.linux-lab/tls/ca.pem`。

| 内容 | 项目目录下的位置 |
|---|---|
| 生产基础 Compose | `deploy/compose.yml` |
| 本机 Linux 覆盖配置 | `deploy/compose.local.yml` |
| Windows WSL 安装步骤 | `deploy/windows/enable-wsl.ps1` |
| Docker Engine 安装 | `deploy/linux/install-docker-engine.sh` |
| 控制器/数据导入 | `deploy/linux_lab.py`、`deploy/linux/lab_seed.py` |
| 私有配置、证书、镜像、WSL 虚拟磁盘 | `deploy/.linux-lab/`，已排除 Git/Docker 构建 |
| 构建和运行日志 | `deploy/.linux-lab/logs/` |
| 公开校验信息和安装结果 | `evidence/linux/` |

容器数据将保存到这个专用 WSL 环境的 Docker 命名卷中，属于 `dayform-linux-lab` 项目。`stop` 不删除卷。Docker API 只通过该发行版内的本地 Unix socket 操作，不开放 TCP 管理接口。

本机验收配置强制 `PRODUCTION_REHEARSAL=1`，PayPal/承运商凭据被禁用，邮件写入本地文件。原 Windows `8001` 和 `8003`/`8004` 数据库没有被修改；这些服务重启电脑后需要按原说明重新启动。

## 复用与验证边界

继续复用原 Cookiecutter Django 生产基础、Gunicorn/PostgreSQL/NGINX/Traefik/restic 镜像、既有 Python 依赖，以及已有完整 HTTPS 购物与持久化验收脚本。新增加的是本地覆盖配置、WSL/Docker 安装编排和空卷导入保护。

本轮真正运行的是 Windows 系统安装和本机静态配置校验，**没有宣称 Linux 镜像构建、容器启动、购物流程、Linux 备份恢复或主机开机恢复已经通过**。

来源：[Microsoft WSL 安装说明](https://learn.microsoft.com/en-us/windows/wsl/install)、[WSL 3.0.5 官方发布](https://github.com/microsoft/WSL/releases/tag/3.0.5)、[Ubuntu WSL 安装说明](https://ubuntu.com/wsl/docs/stable/howto/install-ubuntu-wsl2/)、[Docker Engine 官方 Ubuntu 安装](https://docs.docker.com/engine/install/ubuntu/)。
