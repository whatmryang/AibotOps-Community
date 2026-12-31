<h1 align="center">AibotOps Community</h1>

<p align="center">
  <a href="README.md">简体中文</a> · <a href="README.en.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml"><img alt="Docker smoke test" src="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache 2.0" src="https://img.shields.io/badge/License-Apache%202.0-155CD5"></a>
</p>

**用一个网页管理最多 3 台 Linux 主机。** 查看资源占用、打开 SSH 终端，在安全中心处理主机告警和网站访问事件。社区版由[晋元网络](https://www.jyops.cn/)开发，单管理员自托管，无需商业授权或 AI 账号。

[一键部署](#docker-一键部署) · [接入主机](#接入第一台主机) · [体验 WAF](#体验安全中心与-waf) · [版本对比](VERSIONS.md) · [反馈问题](https://github.com/whatmryang/AibotOps-Community/issues)

## Docker 一键部署

在 Linux、macOS 或 Windows 的 WSL 终端运行。需要 Git、OpenSSL、已启动的 Docker、BuildKit 和 Docker Compose v2.20 或更高版本。

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git && cd AibotOps-Community && sh scripts/start.sh --waf
```

1. 等终端打印控制台地址。在本机用编辑器打开项目目录下的 `.env`，复制 `CE_ADMIN_SECRET=` 后的随机口令。
2. 打开 [管理控制台](http://127.0.0.1:8180)，使用口令登录。首次启动时主机列表为空，可先访问 [WAF 演示站](http://127.0.0.1:8188/)。
3. 以后在仓库目录运行 `sh scripts/start.sh --waf` 即可重新构建和启动。只需要控制台时，首次安装可省略 `--waf`。

> [启动脚本](scripts/start.sh)仅在没有现成的 `.env` 且未设置环境变量 `CE_ADMIN_SECRET` 时生成口令。不要分享或提交该文件。两个端口默认只监听本机回环地址，远程部署请通过受控通道访问，勿将管理端口直接开放到公网。

## 接入第一台主机

![主机概览，三台 Linux 示例主机中备份节点的磁盘使用率达到 92%](docs/images/hosts.png)

*本文截图来自实际运行的社区版。主机和采样数据由隔离的 SSH 测试服务提供，WAF 事件来自本地演示站。图中备份节点的磁盘使用率为 92%，超过了 90% 的告警阈值。*

1. 确认部署容器能连到主机的 SSH 地址与端口。在目标主机给低权限运维账号配置专用公钥。把对应的非交互式私钥放到部署目录，如 `keys/ops_demo`。文件名仅用英文字母、数字、下划线和短横线，首字符不能是短横线。
2. 通过可信渠道核对主机公钥，写入 `keys/known_hosts`。非标准端口使用 `[主机]:端口` 格式。确保容器用户 UID 10001 能读取这两个文件，避免向其他用户开放私钥读取权限。
3. 点击 **添加主机**，填写名称、地址、端口、用户名和密钥文件名（如 `ops_demo`）。保存后点 **采集**，检查 CPU、内存、根分区占用率。之后约每分钟自动采集，三项指标共用一个阈值，默认 90%。状态变化会记录告警或恢复。

### 网页 SSH 终端

点击主机卡片的 **终端**，可用所填账号的权限排查问题。服务端校验主机公钥，拒绝未知指纹。私钥留在部署端，浏览器只提交文件名。基础审计记录连接起止，不保存终端输入输出。

![在浏览器终端中查看演示容器的系统版本、Python 版本和目录](docs/images/terminal.png)

## 体验安全中心与 WAF

安全中心集中展示登录失败、SSH 连接异常、主机告警和 WAF 事件。短时间内重复命中会按来源和规则合并。可按类型筛选，只查看待处理事件，核对后点击 **确认处理**。

![安全中心合并同类访问事件，展示观察和拦截结果以及单站点 WAF 策略](docs/images/security.png)

**用一条路径验证两种模式**

1. 打开 **安全中心与 WAF**，确认策略服务在线。在「限制路径」填入 `/example-private`，保持默认的「观察并记录」，保存策略。
2. 访问[演示路径](http://127.0.0.1:8188/example-private)。页面正常打开，刷新事件可看到「仅记录」。
3. 切换到「拦截并记录」并保存。再次访问同一路径会返回 HTTP 403，[演示首页](http://127.0.0.1:8188/)仍可访问。体验后可切回观察模式。

<details>
<summary>接入自己的站点前请阅读</summary>

单站点 WAF 默认只作用于演示站。它通过 Nginx `auth_request` 检查敏感文件、路径前缀、IP / CIDR 和访问频率。请在独立测试环境调整 [waf/site.conf](waf/site.conf)，保留内部校验，将示例静态站替换为固定可信的上游，先观察再启用拦截。

网关按直接对端地址、自然分钟计数，重启清空计数。经过代理或 NAT 时，多人可能共用同一地址。策略服务不可用时网关请求会失败。社区版不检查完整请求体，也不提供全量主机入侵检测。

</details>

## 日常维护

| 操作 | 在仓库目录运行 |
| --- | --- |
| 查看服务状态 | `docker compose -f compose.yaml -f compose.waf.yaml ps` |
| 查看控制台日志 | `docker compose logs --tail 100 community` |
| 停止含演示站的服务，保留数据卷 | `docker compose -f compose.yaml -f compose.waf.yaml down` |
| 重新构建并启动 | `sh scripts/start.sh --waf` |

<details>
<summary>端口、登录、飞书与 AI 配置</summary>

修改 `.env` 后重新运行启动脚本。飞书与 AI 默认关闭。

- **端口**　修改 `CE_PORT` 时同步调整 `CE_ORIGIN`，例如 `http://127.0.0.1:8280`。演示站端口由 `CE_WAF_PORT` 指定。反向代理需保留 Host 和 WebSocket 升级头，`CE_ORIGIN` 应为浏览器使用的 HTTPS 源，不带路径。
- **账号与审计**　自定义口令至少用 24 位随机 ASCII 字符。会话保存在页面内存中，有效期一小时。新登录会使旧会话失效。审计保留最近 5000 项，页面展示最近 80 项。移除主机前先断开终端。
- **飞书**　`CE_FEISHU` 填自定义机器人 Webhook。通知包含主机名及变化后的状态，启用前请核对接收范围。
- **AI 解读**　填写兼容 Chat Completions 的完整 HTTPS 地址 `CE_MODEL_URL`、模型名 `CE_MODEL` 和密钥 `CE_MODEL_KEY`。点击解读时才发送三项资源占用率，可能产生第三方费用。模型没有主机操作权限。

</details>

<details>
<summary>预构建前端与本地测试</summary>

Docker 无法拉取 Node 镜像时，可在本机用 Node.js 22 和 npm 构建前端。Linux x86_64 可将匹配 Python 3.11 的可信依赖 wheel 放入 `backend/wheels/` 供离线安装。

```sh
(cd frontend && npm ci && npm run build) && sh scripts/start.sh --waf --prebuilt
```

使用 Python 3.11 安装 [后端依赖](backend/requirements.txt) 后执行 `python test_smoke.py`。测试使用临时 SSH 服务、临时密钥和模拟模型。[容器集成测试](test_compose.py)会修改策略，仅在独立演示实例上运行。提交问题前请移除主机地址、密钥、令牌和客户信息。

</details>

## 版本与许可

社区版按 [Apache 2.0](LICENSE) 发布，参见 [NOTICE](NOTICE)。专业版和企业版为独立商业软件，均支持通过 JyRelay 跨网络执行运维任务。服务器需主动连通指定中转服务，无需独立公网 IP。网页终端仍需平台能够连接登记的 SSH 地址和端口。社区版数据不提供向商业版自动迁移。

[三版功能对比](VERSIONS.md) · [官网产品页](https://www.jyops.cn/products/aibotops.html#pricing)
