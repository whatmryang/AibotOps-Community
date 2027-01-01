# AibotOps Community 部署与使用手册（R34 / V1.0.7）

[产品首页](../README.md) · [English](GUIDE.en.md) · [版本对比](../VERSIONS.md) · [在线体验站](https://ops.jyops.cn/)

## 一、Docker 快速启动

需要 Git、Docker 与 Docker Compose **v2.20+**（Linux、macOS 或 Windows WSL）：

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh
```

常用参数：
- `--prebuilt`：跳过镜像内 `npm ci`，直接打包本地已编译的 `frontend/dist`。
- `--rollback`：将当前镜像回退到 `:previous`（不回滚数据卷）。

默认监听 `127.0.0.1:8180`（可通过环境变量 `CE_PORT` 修改）。远程访问建议使用 SSH 隧道：

```sh
ssh -N -L 8180:127.0.0.1:8180 user@server
```

如需对团队开放，请置于 Nginx / Caddy 等反向代理之后并启用 HTTPS 与 WebSocket 转发。

## 二、首次初始化与多用户权限

R34 **不再使用旧版 `.env` 中的 `CE_ADMIN_SECRET` 口令**：

1. 在受控环境下打开 [http://127.0.0.1:8180/](http://127.0.0.1:8180/)。
2. 点击 **注册账号**，填写用户名、邮箱与密码。**第一位注册用户自动成为本地管理员**。
3. 首位管理员创建后，**公开注册立即自动关闭**，无预设默认口令。
4. 登录控制台后，进入 **系统设置 → 用户与权限** 创建团队账号，分配 **管理员 / 运维 / 开发 / 只读** 4 种角色。

## 三、中英文双语切换

- **登录页**：点击右上角 **`EN` / `中文`** 按钮切换，已输入的账号/邮箱内容会自动保留。
- **控制台**：点击顶栏语言切换按钮即时生效，无需刷新页面。
- **偏好持久化**：访客登录页与已登录用户各自独立记住语言选择（存储在浏览器 `localStorage` 中，不向服务器上传）。

## 四、系统设置核心配置

1. **告警通知**：配置飞书、企业微信、钉钉群机器人 Webhook（支持飞书、钉钉加签），可绑定通知人与告警规则。投递失败自动按 1、5、15 分钟重试，并支持在日志中手动补发。
2. **值班联系**：联动「值班排班」查看当班人员联系信息。
3. **模型与路由**：支持添加多个 OpenAI 兼容端点，或接入内网 **Ollama / vLLM / Xinference**（内网地址自动识别免 API Key），并可分别为 `planner`（规划/对话）与 `worker`（告警初诊等轻量任务）指定端点与模型。
4. **AI 服务**：支持使用自备 API、本地模型或晋元网络 AI 网关（正式兑换未开放前请勿付款）。
5. **专业运维**：提供故障排查、安全加固、备份与恢复、部署与迁移、数据库优化、网络与系统维护 6 类咨询草稿；填写脱敏信息后自行联系官网飞书客服，平台不会自动发单或授权远程访问。
6. **版本与授权**：阅读[用户协议](../frontend/src/components/terms.txt)和[隐私说明](../frontend/src/components/privacy.txt)后，可自愿免费领取社区授权码并离线验签。跳过、断网或撤回均不影响使用。

## 五、安全与数据备份

- 社区版定时任务与脚本库执行统一经过三级风险引擎（`read` 只读 / `change` 变更审批 / `danger` 高危二次确认），高危命令正则硬拦截直接返回 `403`。
- 社区版容器以非特权用户 `UID 10001`、只读根文件系统（`read_only: true`）、`cap_drop: ALL`、`no-new-privileges:true` 运行。
- 持久化数据位于 Docker 卷 `store`（容器内 `/app/backend/data`），包含 SQLite 数据库 `aibotops.db`、凭据加密主密钥 `master.key` 与 JWT 密钥 `jwt.key`。**迁移或升级前务必完整备份该数据卷**。

## 六、升级与回退

### 从 R34 旧提交升级

```sh
git pull --ff-only
sh scripts/start.sh
```

若新版异常，可执行：

```sh
sh scripts/start.sh --rollback
```

### 从旧版 0.4.0 独立精简版迁移

R34 采用与商业版同源的统一架构，数据库 Schema 与认证体系均与 `0.4.0` 不同。**切勿将旧 `0.4.0` 数据卷直接挂载到 R34**：

1. 完整备份旧版主机清单、备份归档与 `backup.key`。
2. 使用全新目录与新数据卷启动 R34 并完成首位管理员初始化。
3. 重新登记资产、告警机器人与模型端点，验证监控采样与终端连接正常后再下线旧实例。

## 七、本地验证与排障

运行纯本地隔离冒烟测试（不连接真实主机或外部服务）：

```sh
python3 test_smoke.py
```

前端构建说明：修改词典 `frontend/src/locales/en.json` 或 Vue 组件后，在 `frontend/` 执行 `npm ci && npm run build`。保持 `vite.config.ts` 中 `build.target: 'es2022'` 不变，以确保 xterm.js 6.0.0 正常运行。
