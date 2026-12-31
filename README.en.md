<h1 align="center">AibotOps Community</h1>

<p align="center">
  <a href="README.md">简体中文</a> · <a href="README.en.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml"><img alt="Docker smoke test" src="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache 2.0" src="https://img.shields.io/badge/License-Apache%202.0-155CD5"></a>
</p>

**Manage up to three Linux hosts from one browser.** Check resource usage, open an SSH terminal and review host alerts alongside web traffic events. AibotOps Community is a self-hosted, single-admin console built by [Jinyuan Network](https://www.jyops.cn/). No commercial license or AI account is required.

[Quick start](#docker-quick-start) · [Connect a host](#connect-your-first-host) · [Try the WAF](#security-center-and-waf) · [Compare editions (Chinese)](VERSIONS.md) · [Report an issue](https://github.com/whatmryang/AibotOps-Community/issues)

## Docker quick start

Run this command in a Linux, macOS or Windows WSL shell. You need Git, OpenSSL, a running Docker engine, BuildKit and Docker Compose v2.20 or later.

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git && cd AibotOps-Community && sh scripts/start.sh --waf
```

1. Wait for the console URL to appear. Open `.env` in the cloned directory with a local editor and copy the random password after `CE_ADMIN_SECRET=`.
2. Sign in to the [local console](http://127.0.0.1:8180). The host list starts empty. You can try the [WAF demo site](http://127.0.0.1:8188/) without adding a host.
3. To rebuild and start again, run `sh scripts/start.sh --waf` from the repository. For a console-only installation, omit `--waf` on the first run.

> The [startup script](scripts/start.sh) generates a password only if there is no `.env` file and the `CE_ADMIN_SECRET` environment variable is unset or empty. Keep this file private and out of version control. Both ports bind to loopback by default. For remote access, use a trusted private connection and keep the admin port off the public internet.

## Connect your first host

![Three Linux hosts in the dashboard, with a disk usage alert on the backup node](docs/images/hosts.png)

*These screenshots show the running Community Edition in Chinese. Isolated SSH fixtures provide the sample hosts and metrics. WAF events come from requests to the local demo site. The backup node on the right shows 92% disk usage against a 90% threshold.*

1. Check that the container can reach the host's SSH address and port. Install a dedicated public key for a least-privileged account on the host. Put its private key in the deployment directory, for example `keys/ops_demo`. The key must work without an interactive prompt. Use letters, digits, underscores and hyphens in the filename, with no leading hyphen.
2. Verify the server's host key through a trusted channel and add it to `keys/known_hosts`. Use `[host]:port` for nonstandard ports. Grant container UID 10001 read access to both files without making the private key readable to everyone.
3. Select **添加主机** (Add host). Enter a name, address, port, username and key filename, such as `ops_demo`. Save and click **采集** (Sample) to check CPU, memory and root filesystem usage. The console repeats these checks roughly once a minute. All three metrics share a per-host threshold of 90% by default. State changes generate alert and recovery records.

### Browser SSH terminal

Select **终端** (Terminal) to open a shell with the configured account's permissions. The server rejects unknown host keys. Private keys stay on the deployment host. The browser submits only the filename. The audit log records session start and end times and omits terminal input and output.

![Browser SSH terminal showing the demo container's OS, Python version and working directory](docs/images/terminal.png)

## Security Center and WAF

**安全中心与 WAF** (Security Center and WAF) collects failed logins, SSH connection errors, host alerts and web events. Repeated events are grouped by source and rule over short intervals. Filter by category, show pending items and click **确认处理** (Mark as handled) after review.

![Security Center showing grouped events, logged and blocked requests, and the active single-site policy](docs/images/security.png)

**Test both modes with one path**

1. Check that **策略服务在线** (Policy service online) is visible. Add `/example-private` under **限制路径** (Restricted paths). Leave **观察并记录** (Monitor and log) selected and click **保存策略** (Save policy).
2. Open the [demo path](http://127.0.0.1:8188/example-private). The page loads normally. Refresh the event list to see a log-only entry.
3. Switch to **拦截并记录** (Block and log) and save. The same path now returns HTTP 403 while the [demo homepage](http://127.0.0.1:8188/) remains available. Switch back to monitoring when finished.

<details>
<summary>Before connecting your own site</summary>

The single-site WAF covers only the demo site by default. It uses Nginx `auth_request` to check sensitive files, path prefixes, IP addresses or CIDRs and request rates. In a separate test environment, adapt [waf/site.conf](waf/site.conf) to use a fixed, trusted upstream in place of the static demo. Keep the internal authorization checks and review traffic in monitor mode before enabling blocking.

The gateway counts requests by direct peer address per calendar minute. Counters reset on restart. A proxy or NAT can make multiple users appear under one IP address. Gateway requests fail when the policy service is unavailable. Full request body inspection and comprehensive host intrusion detection are outside the scope of this edition.

</details>

## Operations

| Task | Run from the repository |
| --- | --- |
| Check service status | `docker compose -f compose.yaml -f compose.waf.yaml ps` |
| Read console logs | `docker compose logs --tail 100 community` |
| Stop the stack including the demo and keep data volumes | `docker compose -f compose.yaml -f compose.waf.yaml down` |
| Rebuild and start | `sh scripts/start.sh --waf` |

<details>
<summary>Ports, sessions, Feishu notifications and AI</summary>

Run the startup script again after editing `.env`. Feishu and AI are off by default.

- **Ports** — When changing `CE_PORT`, update `CE_ORIGIN` to match, for example `http://127.0.0.1:8280`. Set `CE_WAF_PORT` for the demo site. A reverse proxy must preserve Host and WebSocket upgrade headers. Use the browser's HTTPS origin without a path for `CE_ORIGIN`.
- **Sessions and audit** — Use at least 24 random ASCII characters for a custom password. Sessions live in page memory for one hour. Signing in invalidates the previous session. The audit log retains the latest 5,000 entries and displays the latest 80. Disconnect the terminal before removing a host.
- **Feishu** — Set `CE_FEISHU` to a custom bot webhook. Check the recipients before enabling notifications, which include the host name and updated state.
- **AI insights** — Set `CE_MODEL_URL` to a full HTTPS endpoint compatible with Chat Completions, plus `CE_MODEL` and `CE_MODEL_KEY`. Clicking **AI 解读** sends the three usage percentages to the provider and may incur charges. The model cannot run commands on hosts.

</details>

<details>
<summary>Prebuilt frontend and local tests</summary>

If Docker cannot pull the Node image, build the frontend locally with Node.js 22 and npm. For Linux x86_64, you can place trusted Python 3.11 dependency wheels in `backend/wheels/` for offline dependency installation.

```sh
(cd frontend && npm ci && npm run build) && sh scripts/start.sh --waf --prebuilt
```

In Python 3.11, install the [backend dependencies](backend/requirements.txt) and run `python test_smoke.py`. The tests use a temporary SSH server, temporary keys and a mock model. The [Compose integration tests](test_compose.py) modify policies. Run them only on an isolated demo instance. Remove host addresses, keys, tokens and customer details before filing an issue.

</details>

## Editions and license

Community is released under [Apache 2.0](LICENSE). See [NOTICE](NOTICE). Professional and Enterprise are separate commercial products. Both support cross-network tasks through JyRelay. Hosts need outbound access to the designated relay and can use private IPs. Browser terminals still require a route from the platform to the registered SSH address and port. Automatic migration to commercial editions is unavailable.

[Compare editions (Chinese)](VERSIONS.md) · [Product page (Chinese)](https://www.jyops.cn/products/aibotops.html#pricing)
