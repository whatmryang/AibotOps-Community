<h1 align="center">AibotOps Community</h1>

<p align="center"><strong>自托管 Linux 运维工作台 · 单管理员 · 最多 3 台主机</strong><br>主机监控 · AI 指标解读 · 网页 SSH · 飞书告警 · 单站点 WAF</p>

<p align="center">
  <a href="README.en.md">English</a> ·
  <a href="#docker-一键部署">快速部署</a> ·
  <a href="#接入第一台主机">接入主机</a> ·
  <a href="#体验安全中心与-waf">试用 WAF</a> ·
  <a href="VERSIONS.md">版本对比</a> ·
  <a href="https://www.jyops.cn/products/aibotops.html">产品主页</a>
</p>

<p align="center">
  <a href="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml"><img alt="Docker 集成测试" src="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache 2.0" src="https://img.shields.io/badge/License-Apache%202.0-155CD5"></a>
</p>

**备份节点的根分区已用 92%，先查什么？** 在主机卡片上对照 CPU 和内存占用率，点 **AI 解读** 看排查建议，再点 **终端** 连到这台机器。处理后重新采集，确认磁盘占用是否降回阈值以下。

![三台 Linux 主机并排显示，备份节点根分区使用率 92%，下方给出先核对剩余空间和备份周期的示例解读](docs/images/explain.png)

*以下均为社区版界面截图。主机、指标和告警记录为演示数据，AI 回复由本地模拟接口提供。*

AibotOps Community 由[晋元网络](https://www.jyops.cn/)开源。无论你管理的是一台个人 VPS，还是网站、数据库和备份各一台的环境，只要控制台能通过 SSH 访问这些主机，就不必在每台机器上另装探针。**AI 和飞书均可选**，不配置也能使用监控、终端和安全中心。

## Docker 一键部署

在 Linux、macOS 或 Windows 的 WSL 终端中准备 Git、OpenSSL、已启动的 Docker、BuildKit 和 Docker Compose **v2.20+**。

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh --waf
```

1. 等[启动脚本](scripts/start.sh)打印地址。首次启动时，如果没有 `.env` 且环境中未设置 `CE_ADMIN_SECRET`，脚本会在项目目录生成随机口令。用本地编辑器打开 `.env`，复制 `CE_ADMIN_SECRET=` 后的值。
2. 在部署机上打开 [管理控制台](http://127.0.0.1:8180/)，用管理员口令登录。第一次看到空列表是正常的。
3. **手边没有 Linux 服务器？** 直接打开 [WAF 演示站](http://127.0.0.1:8188/)，按下文做一次[观察与拦截对照](#体验安全中心与-waf)。如果只想管理主机，首次部署可省略 `--waf`。

> 两个端口默认只监听部署机的回环地址。远程部署时，请通过受控隧道或受保护的 HTTPS 反向代理访问，不要直接把管理端口暴露到公网。请勿分享或提交 `.env`、私钥和 Webhook。

## 从发现告警到确认恢复

| 在哪里看 | 能判断什么 | 下一步 |
| --- | --- | --- |
| 主机概览 | CPU、内存、根分区 `/` 的占用率和采集时间 | 点 **采集** 即时复核；后台约每分钟采集一轮 |
| AI 解读（可选） | 哪项指标值得先查，建议人工核查什么 | 结合业务时间和主机实际情况判断原因 |
| 网页 SSH 终端 | 哪个挂载点空间不足，是否与备份任务有关 | 用登记账号的权限排查，操作由管理员决定 |
| 操作与告警记录 | 状态何时变化、是否恢复正常 | 对照变更前后的记录，必要时查飞书通知 |
| 安全中心 | 哪些登录、终端、监控或 WAF 事件仍待处理 | 按类型筛选，核实后点 **确认处理** |

### 一次磁盘告警，为什么要看两处记录？

示例中，备份节点在 20:42 状态正常。20:43 根分区使用率达到 **92%**，超过设定的 **90%**，于是出现“磁盘超限”。只要状态不变，飞书就不会每分钟重复提醒。20:48 再次采集时，三项指标都低于阈值，记录变为“正常”。

![操作与告警记录按时间倒序显示：20:42 正常，20:43 磁盘超限，20:48 恢复正常](docs/images/recovery.png)

**“正常”是采集结果，“已处理”是人工标记。** 在安全中心确认一条事件，不会把磁盘使用率改成正常。反过来，主机恢复后，原来的待处理事件仍可供人核对。如果出现“采集失败”，卡片上的横线表示缺少数据，不是使用率为零。

<details>
<summary>查看未接入 AI 的主机概览，以及飞书通知条件</summary>

![未配置 AI 时的三台示例主机，备份节点磁盘超限，AI 解读按钮不可用](docs/images/hosts.png)

每台主机设置一个阈值，CPU、内存、根分区三项共用。任一项**达到或超过**阈值就触发相应状态。启用飞书后，首次采集正常不发消息，首次异常、异常类型变化和恢复正常会通知。内容包括主机名与新状态。

</details>

### 网页 SSH 终端

在对应卡片上点 **终端**，无需再次输入地址。比如上面的磁盘告警，可以先用 `df -h /` 核实根分区，再用 `df -h /path/to/backups` 查看备份目录的挂载点（换成实际路径）。如果备份落在另一个文件系统，清理它并不会释放根分区的空间。

![网页 SSH 终端连接隔离的 web-demo，展示系统版本、Python 版本和当前目录](docs/images/terminal.png)

*图中连接的是隔离的演示主机。终端使用登记的 SSH 账号权限，审计记录连接和断开，不保存命令及终端输出。*

## 接入第一台主机

**先准备两种凭据。** 登录私钥用来向主机证明“我是谁”；`known_hosts` 用来确认“我连的是谁”。两者都放在部署机上，不要把私钥内容粘贴到网页里。

1. 确认控制台容器能访问目标 SSH 地址和端口。为低权限运维账号配置专用公钥，对应的非交互式私钥放在 `keys/` 下，例如 `keys/ops_demo`。使用普通文件，不要使用符号链接。
2. 通过可信渠道核验主机公钥，再将匹配的记录写入 `keys/known_hosts`。非默认端口用 `[主机]:端口`。容器以 UID `10001` 运行，需能读取两份文件；不要向所有用户开放私钥读取权限。
3. 点击 **添加主机**，按实际环境填写。密钥栏只填文件名，例如 `ops_demo`；可用英文字母、数字、下划线和短横线，首字符不能是短横线。保存后点 **采集**。

![添加主机表单示例：备份节点、job-demo、端口 22、用户 ops、密钥文件名 ops_demo、阈值 90%](docs/images/connect.png)

**验证接入：** 三项指标与采集时间都应出现。点击 **终端**，确认连接的是预期主机，完成后点 **断开**。如果 SSH 指纹不匹配，先核对目标身份，不要关闭校验。

## 体验安全中心与 WAF

无需连接真实业务站点。使用 `--waf` 启动后，进入 **安全中心与 WAF**，确认“策略服务在线”。在“限制路径”只填入 `/example-private`，每次切换模式都要点 **保存策略**。

| 操作 | 访问演示站 | 预期结果 |
| --- | --- | --- |
| 选择“观察并记录” | [受限路径](http://127.0.0.1:8188/example-private) | HTTP 200，事件显示“仅记录” |
| 改为“拦截并记录” | [同一路径](http://127.0.0.1:8188/example-private) | HTTP 403，事件显示“已拦截” |
| 保持拦截，检查未命中的页面 | [站点首页](http://127.0.0.1:8188/) | HTTP 200，首页仍可访问 |

![安全中心同时显示主机告警、路径限制和敏感文件事件，下方为单站点 Nginx 网关策略](docs/images/security.png)

选择 **WAF**，点 **刷新事件**。如果两次命中相隔不到 60 秒，且类型、来源、原因、动作均相同，系统会把它们合并到同一条待处理事件中。试完切回观察模式，移除测试路径并保存。

<details>
<summary>接入自己的站点前：保护范围、代理和故障影响</summary>

默认只保护演示站，不会自动接管其他站点或保护管理端口。网关通过 Nginx `auth_request` 检查敏感文件、路径前缀、来源 IP/CIDR 和访问频率，不做完整请求体检查。

在独立测试环境修改 [waf/site.conf](waf/site.conf)，保留内部校验，将静态演示站替换为固定可信的上游。先观察，再启用拦截。来源按网关直接看到的对端地址计算，代理或 NAT 后的多个用户可能共享额度。按自然分钟计数，重启后计数清空。策略服务不可用时，经过网关的请求会失败。

</details>

## 日常维护

修改 `.env` 后，在项目目录重新运行原启动命令。AI 和飞书默认关闭。

| 配置项 | 用途 |
| --- | --- |
| `CE_ADMIN_SECRET` | 管理员口令。自定义时使用至少 24 位随机 ASCII 字符 |
| `CE_PORT` / `CE_ORIGIN` | 改端口时同步修改浏览器访问源，例如 `8280` 和 `http://127.0.0.1:8280`。HTTPS 反代必须保留 Host 和 WebSocket 升级头，访问源不带路径 |
| `CE_WAF_PORT` | 演示站端口，默认 `8188` |
| `CE_FEISHU` | 飞书自定义机器人 Webhook，启用前核对群成员和通知范围 |
| `CE_MODEL_URL` / `CE_MODEL` / `CE_MODEL_KEY` | 兼容 Chat Completions 的完整 HTTPS 接口地址、模型名、密钥。服务商可能收费 |

**AI 能看到什么？** 先成功采集，再由管理员点击 **AI 解读**。模型请求里的主机数据只有 CPU、内存和根分区三个百分比，不含主机名、地址、SSH 私钥、日志或终端内容。模型没有终端权限，不能替你执行命令、清理文件或安装补丁。

<details>
<summary>服务状态、数据保存与常见问题</summary>

| 操作 | 在仓库目录运行 |
| --- | --- |
| 查看含演示站的服务状态 | `docker compose -f compose.yaml -f compose.waf.yaml ps` |
| 查看控制台日志 | `docker compose logs --tail 100 community` |
| 停止含演示站的服务，保留数据卷 | `docker compose -f compose.yaml -f compose.waf.yaml down` |
| 重新构建并启动 | `sh scripts/start.sh --waf` |

- **提示“站点来源不符”**：核对浏览器实际使用的协议、主机名和端口。`localhost` 与 `127.0.0.1` 不是同一个来源。
- **采集失败**：先查容器到主机的网络、账号、公钥、私钥读取权限和主机指纹，再确认目标能读取 `/proc/stat`、`/proc/meminfo` 并使用 `awk` 和 `df`。
- **重新登录**：会话存在页面内存中，有效期一小时；刷新页面需要重新登录，新登录使旧会话失效。
- **保存与备份**：`store` 卷保存主机清单、最新指标及审计，`security` 卷保存安全事件与策略。审计保留最近 5,000 条，页面展示最近 80 条。迁移前另行安全备份 `.env` 和 `keys/`，不要把这些文件放入公开仓库。

</details>

<details>
<summary>开发者：项目结构、预构建和测试</summary>

- [前端](frontend/src/App.vue)：Vue 3、xterm.js；[安全中心](frontend/src/Security.vue)负责事件筛选和策略编辑。
- [后端](backend/main.py)：FastAPI、Paramiko、SQLite，处理采集、会话和 WebSocket 终端。[策略服务](backend/guard.py)负责事件合并和网关判断。
- Docker 无法拉取 Node 镜像时，可用本机 Node.js 22 和 npm 预构建。Linux x86_64 可在 `backend/wheels/` 中放置适配 Python 3.11 的可信依赖包。

```sh
(cd frontend && npm ci && npm run build) && sh scripts/start.sh --waf --prebuilt
```

在 Python 3.11 环境安装[后端依赖](backend/requirements.txt)后运行 `python test_smoke.py`。该[测试](test_smoke.py)使用临时 SSH 服务、临时密钥和模拟模型，覆盖告警去重、恢复通知及终端连接。[容器集成测试](test_compose.py)会修改策略，仅限全新隔离演示实例，参见 [GitHub Actions](.github/workflows/docker-smoke.yml)。

</details>

## 版本与许可

本仓库为单管理员开源社区版，采用 [Apache 2.0](LICENSE)，另见 [NOTICE](NOTICE)。**需要团队权限、操作审批、漏洞检查与修复建议、跨网络任务或终端回放？** 这些属于独立的专业版和企业版。企业版另提供组织隔离和组织级 AI 配额。商业版跨网络任务可用 JyRelay，网页终端仍需要可达的 SSH 通道。社区版数据不能自动迁移至商业版。

[完整功能对比](VERSIONS.md) · [产品与部署咨询](https://www.jyops.cn/products/aibotops.html#pricing) · [提交问题](https://github.com/whatmryang/AibotOps-Community/issues)

反馈时请写明部署方式、复现步骤、预期结果和实际结果。请先遮去地址、密钥、令牌及客户信息。
