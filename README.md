# AibotOps Community

[晋元网络](https://www.jyops.cn/) 开发的轻量 Linux 主机管理工具。面向个人和小团队，单管理员，可管理 3 台 Linux 主机。无需商业授权或 AI 账号即可使用主机管理、安全中心和 WAF。

[三版功能对比](VERSIONS.md) · [官网介绍](https://www.jyops.cn/products/aibotops.html#pricing) · [问题反馈](https://github.com/whatmryang/AibotOps-Community/issues)

## 社区版功能

- SSH 密钥登录、网页交互终端与连接审计。严格校验已登记的主机公钥。
- 每分钟采集 CPU、内存、根分区占用率，支持阈值告警、状态变化通知和恢复提醒。
- 安全中心汇总登录失败、SSH 连接异常、主机告警和 WAF 事件。按来源和规则合并短时间内的重复事件，可筛选、确认处理。
- 可选单站点 WAF。通过 Nginx auth_request 检查敏感路径、限制目录、IP 或 CIDR 和每分钟请求数，支持观察和拦截模式。
- 可选飞书机器人和 AI 指标解读，默认均关闭。模型没有操作主机的工具权限。

跨网络运维由专业版和企业版提供。服务器安装 JyRelay 客户端并能主动连接指定的中转服务后，可以接收运维任务，无需每台主机拥有公网 IP。网页 SSH 终端仍需平台能够连到登记的 SSH 地址与端口。社区版适合已有 SSH 可达网络的环境。

## Docker Compose 启动

需要 Docker Engine、BuildKit 和 Docker Compose v2 或更高版本。以下示例用于本机 Linux 或 WSL。初次启动时为这个实例创建独立口令，妥善保管 .env 文件，不要提交到仓库。

```sh
git clone https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
mkdir -p keys
umask 077
test -e .env || printf 'CE_ADMIN_SECRET=%s\n' "$(openssl rand -hex 32)" > .env
docker compose up -d --build
```

用本机编辑器查看 .env 中的随机口令，在 [本机控制台](http://127.0.0.1:8180) 登录。默认只在回环地址提供服务。请勿把管理端口直接暴露到公网。

### 启用 WAF 示例站点

先按上文完成社区版构建，再执行以下命令。

```sh
docker compose -f compose.yaml -f compose.waf.yaml up -d
```

1. 打开 [本机演示站](http://127.0.0.1:8188/)，等待策略服务上线。默认观察模式只记录命中，不阻断访问。
2. 在「安全中心与 WAF」的限制路径中填入 `/example-private`，保存并访问演示站该路径。观察模式应正常显示页面并记录事件。
3. 切换到拦截模式并保存，再访问该路径应返回 HTTP 403。普通路径仍可访问。验证后可切回观察模式。
4. 默认只保护示例站。要接入自己的站点，在独立测试环境中编辑 `waf/site.conf`，保留内部校验与 auth_request，将示例站的 root 和 try_files 替换为固定可信的上游地址。先观察日志、核对来源地址及业务路径，再决定是否拦截。

网关仅按其直接看到的对端地址计数。经过 NAT 或前置代理时，多个用户可能共用同一地址。频率限制按自然分钟计数，重启会清空计数。策略服务不可用会导致网关请求失败。社区版不检查完整请求体，不提供全量主机入侵检测。不要在生产网络直接套用演示配置。

### 其他构建方式

如 Docker 无法下载 Node 镜像，可在本机使用 Node 22 和 npm 预先编译前端。Linux x86_64 环境也可将匹配 Python 3.11 的可信依赖 wheel 放在 backend/wheels 中离线安装。

```sh
(cd frontend && npm ci && npm run build)
docker compose build --build-arg FRONTEND=prebuilt community
docker compose up -d --no-build
```

停止含示例站的服务可执行 `docker compose -f compose.yaml -f compose.waf.yaml down`，默认保留数据卷。容器使用 UID 10001。口令至少 24 位随机 ASCII 字符，管理会话有效期一小时，保存在页面内存中。新登录会使旧会话失效。



## SSH 与数据


1. 在 keys 目录放置专用 SSH 密钥文件，文件名只用英文、数字、短横线和下划线。给专用账户最小必要权限。社区版只支持无需交互输入的密钥。
2. 将带外核验的 SSH 服务端公钥写入 keys/known_hosts，非标准端口使用 [主机]:端口 格式。未知指纹会被拒绝。不要上传密钥，也不要把整个用户 SSH 目录挂入容器。
3. 添加主机时填写密钥文件名，浏览器不接收私钥。SSH 网页终端具有所填账户的实际操作权限。基础审计记录连接起止，不记录终端输入输出。审计保留最近 5000 项，界面展示最近 80 项。
4. 每轮等待一分钟后依次采集 CPU、内存和根分区占用率。主机的三项指标共用一个阈值，默认 90%。状态变化记录告警或恢复。默认不向外部发送。

## 可选配置

- CE_FEISHU 支持自定义机器人 Webhook。启用后仅推送主机名与变化后的状态，部署前确认接收范围。
- CE_MODEL_URL 为兼容 Chat Completions 的完整 HTTPS 地址，另配 CE_MODEL、CE_MODEL_KEY。主动点击解读会提交三项资源占用率并可能产生模型费用。模型无执行通道。
- 反向代理需保留 Host 和 WebSocket 升级头，并将 CE_ORIGIN 设为浏览器所用 HTTPS 源，末尾不加路径。仅在受控网络使用。
- 修改或删除主机需先断开终端。测试库与商业库之间不提供自动迁移。

## 验证与许可

本地 Python 3.11 环境可安装 backend/requirements.txt 并运行 `python test_smoke.py`。测试使用临时 SSH 服务、临时密钥和模拟模型。容器集成测试 test_compose.py 会改变策略，只能在单独的演示实例运行。报告问题时请删除主机地址、密钥、令牌和客户信息。

本社区版按 [Apache License 2.0](LICENSE) 发布，参见 [NOTICE](NOTICE)。专业版与企业版为独立商业软件。
