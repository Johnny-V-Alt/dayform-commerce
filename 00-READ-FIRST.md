# DAYFORM Windows 源码交付包

交付版本：2026-11-26。此包交付完整商城应用源码和一套全新本地演示数据，面向 Windows 10/11 x64、Python 3.11 x64。实际验证环境为交付方的 Windows 11，未在甲方电脑上验证。

## 收到后怎么打开

1. 把 ZIP **完整解压**到一个有写入权限的短路径目录，例如桌面下的 DAYFORM 文件夹；解压后的包根目录完整路径最多 100 个字符，避免 Windows 长路径错误。保留 outputs 和 work 等目录层级，不要在 ZIP 内直接启动，不要只拿出商城子文件夹。
2. 电脑先安装 Python 3.11 x64。可以先运行 `py -3.11 --version` 检查；安装程序来自 Python 官网 https://www.python.org/downloads/windows/ 。此包不包含 Python 本体，已包含本地运行所需的锁定 Python 依赖安装包。
3. 双击根目录 `01-setup.cmd`。首次会校验交付文件、创建 work/.venv、从包内 wheelhouse 安装依赖、迁移数据库、导入示例商品，并在甲方电脑上生成独立管理员密码。完成后会显示 Setup complete。
4. 双击 `02-start.cmd`，保持服务窗口打开，再双击 `04-open-store.cmd`。商城 http://127.0.0.1:8001/ ，后台 http://127.0.0.1:8001/dashboard/ ，测试收件箱 http://127.0.0.1:8025/ 。8001、1025、8025 需要未被其他应用占用；启动器不会停止其他项目。
5. 管理员用户名 localadmin；密码在本包安装后生成的 `outputs/local-oscar-shop/data/local-admin.json` 中。交付压缩包里没有现成管理员密码，也不包含交付方账号。密码请勿随整个运行目录再次转发。
6. 按 `outputs/local-oscar-shop/docs/DAYFORM商城使用与验收指南.pdf` 体验商品、规格、购物车、地址、配送、测试订单和后台。浏览器版在同一目录，图已内嵌。
7. 停止时双击 `03-stop.cmd`，或在启动窗口按 Ctrl+C。下次双击 02-start.cmd 即可，不必重新安装。停止和重启保留数据库；Windows 重启后仍需手动启动。

安装和本地演示在已有 Python 3.11 x64 的情况下可使用包内依赖，无需访问 PyPI 或 GitHub。若系统策略、杀毒软件或账号权限阻止执行，请把准确提示反馈交付方，不要自行降低系统安全设置。

## 内容清单与保存位置

- `outputs/local-oscar-shop/shop`、`store`、`templates`、`static`：完整后端、前端、迁移和业务测试源码。
- `outputs/local-oscar-shop/deploy`：生产、支付联调和 Linux 部署源码及配置模板；本包默认只启动 8001 日常演示，其他环境需要另行准备，不会因为收到源码就自动运行。
- `sample-data/catalogue.json` 与 `sample-data/media`：当前示例商品、颜色、分类、配送和测试税费配置，以及引用的商品图片。无顾客、订单、账号、支付和邮件数据；库存占用已清零。
- `wheelhouse`：锁定版本的本地 Python 依赖安装包，包含需要的原生 Windows x64 wheel。`work/tools/mailpit`：原版测试邮件服务及许可。
- `outputs/local-oscar-shop/docs`：甲方使用和验收指南。应用目录中的专题文档记录开发过程和复用来源。
- 运行后生成的 `outputs/local-oscar-shop/data/db.sqlite3`：甲方本机新建的商品、订单、库存等数据库；同目录 media 为图片，local-admin.json 为本机初始化账号信息。
- `SHA256SUMS.txt`：交付文件校验清单；双击 05-verify-package.cmd 可在改动源码前核验。正常修改源码后校验不一致属于预期。

## 演示数据与截图如何对应

当前交付以全新数据库初始化，保留当前商品和规格入口，但不附带交付方电脑上的历史订单 100006、100009、100010，以及 8003/8004 联调/QA 数据库。指南里的历史编号和截图用于说明页面位置；请先创建自己的测试订单，再用实际新编号核对。

需要演示发货、物流和退货时，请先创建并发出本机测试订单，再按指南操作。闭环功能源码已包含，历史模拟交易不应当作真实 PayPal 付款/退款记录。

## 当前验收范围

本包默认启动器使用独立 settings_handover 配置，固定为演示结算、PayPal sandbox 和本机邮件捕获，并在该进程中清空外部服务凭据。测试订单连接真实本地数据库，但不收款、不真正配送、不外发邮件。正式服务接入应由技术人员使用独立配置和凭据继续部署与验收。

当前未交付真实域名、服务器、正式支付凭据、正式 SMTP、真实物流服务和适用税费方案，也没有承诺本地包等于已上线商店。Linux 容器仍待实际运行验收。Linux 专用 Gunicorn 服务及生产基础设施不包含在本地运行环境中，Windows 可用的部署和告警 Python 依赖已包含在 wheelhouse 中；源码及 requirements-production.txt 保留供后续实施。

重复运行 01-setup.cmd 不会重新导入样本或重置已有订单、商品和管理员密码。不要删除 data 来修复启动问题；请先备份。安装完成后若要移动项目目录，应先停止服务，再在新位置重建 Python 虚拟环境；不要复制 .venv 到另一台电脑。

## 给交付方的发送方法

发送外层 DAYFORM-Windows-20261126.zip 和对应 .sha256 校验文件，可通过双方约定的企业文件平台或网盘私密链接。只发本交付 ZIP，不发原工作目录、原 data、deploy/.runtime、deploy/.staging、证书、备份、日志或 .env。

给甲方的附言：这是 Windows 本地源码与演示交付包。请先完整解压，按根目录 00-READ-FIRST.md 安装与启动，再依据 PDF 指南验收。本版本支持真实本地数据库操作，真实收款和公网运营仍待双方另行配置与验收。

## 第三方代码和权利说明

依赖源码/二进制原有许可证随 wheel 或 licenses 保留。项目复用明细见 THIRD_PARTY_NOTICES.md 及各阶段 REUSE 文档。此交付说明不改变开源许可证，也不额外约定双方的所有权、维护期限或合同验收结论。
