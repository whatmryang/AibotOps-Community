<h1 align="center">AibotOps Community</h1>

<p align="center"><strong>Self-hosted Linux operations · One admin · Up to three hosts</strong><br>Host monitoring · On-demand AI insights · Browser SSH · Feishu alerts · Single-site WAF</p>

<p align="center">
  <a href="README.md">简体中文</a> ·
  <a href="#docker-quick-start">Quick start</a> ·
  <a href="#connect-your-first-host">Connect a host</a> ·
  <a href="#security-center-and-waf">Try the WAF</a> ·
  <a href="VERSIONS.md">Editions (中文)</a> ·
  <a href="https://www.jyops.cn/en/products.html#aibotops">Product page</a>
</p>

<p align="center">
  <a href="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml"><img alt="Docker smoke test" src="https://github.com/whatmryang/AibotOps-Community/actions/workflows/docker-smoke.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache 2.0" src="https://img.shields.io/badge/License-Apache%202.0-155CD5"></a>
</p>

**Your backup server’s root filesystem is 92% full. What do you check first?** Compare disk usage with CPU and memory on the host card. Ask for an optional AI explanation, open an SSH terminal on that host, then take a fresh sample to confirm recovery.

![Two healthy hosts and a backup server at 92% disk usage. The example suggests checking free space and backup retention.](docs/images/explain.png)

*Screenshots show the Community UI in Chinese. Hosts, metrics and events are examples. A local mock service supplied the AI response.*

[Jinyuan Network](https://www.jyops.cn/en/) built Community for setups ranging from a single VPS to a web server, database host and backup node. The console collects metrics over SSH, so there is no agent to install on the hosts. Monitoring, terminals and security events work without a model account or a Feishu webhook.

## Docker quick start

Use a Linux, macOS or Windows WSL shell with Git, OpenSSL, a running Docker daemon, BuildKit and Docker Compose **v2.20 or newer**.

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh --waf
```

1. Wait for the [startup script](scripts/start.sh) to print the addresses. If there is no `.env` file and `CE_ADMIN_SECRET` is unset, the script writes a random password to `.env` in the project directory. Open that file locally and copy the value after `CE_ADMIN_SECRET=`.
2. On the deployment machine, sign in to the [console](http://127.0.0.1:8180/). The host list starts empty.
3. **No spare Linux server?** Open the [demo site](http://127.0.0.1:8188/) and [compare monitor and block modes](#security-center-and-waf) without connecting a host. For a console-only installation, omit `--waf` from the first run.

> Both ports bind to loopback by default. For remote access, use a controlled tunnel or a protected HTTPS reverse proxy. Never expose the console directly to the internet. Keep `.env`, private keys and webhooks out of public repositories and support requests.

## From alert to recovery

| Where to look | What to check | Next action |
| --- | --- | --- |
| Host overview | CPU, memory, root filesystem usage and sample time | Click **采集** to sample now. The background collector runs roughly once a minute. |
| AI insights | Which resource deserves attention | Click **AI 解读** for manual checks, not an automated diagnosis. |
| Browser SSH | Which filesystem is actually filling up | Click **终端** on the affected host to investigate as the configured user. |
| Activity log | When the status changed | Compare entries before and after your intervention. |
| Security Center | Pending login, terminal, monitoring and WAF events | Filter by category and click **确认处理** after review. |

### Why the host status and the incident status can differ

In this example the backup host was healthy at 20:42. At 20:43 its root filesystem reached **92%** against a **90%** threshold, changing the state to **磁盘超限** (disk threshold reached). Repeated samples in the same state do not trigger repeated notifications. Once all three values fall below the threshold, a successful sample records **正常** (normal).

![Activity log, newest first: normal at 20:42, high disk usage at 20:43 and normal again at 20:48.](docs/images/recovery.png)

**A sample establishes recovery. A person acknowledges an incident.** Acknowledging the event does not change a reading. A healthy sample does not clear the pending event. When collection fails, a dash means missing data, not 0% usage.

<details>
<summary>See the dashboard without AI and check when Feishu sends a notification</summary>

![Three hosts in a test environment with AI disabled. The backup host is over its disk threshold.](docs/images/hosts.png)

Each host has one shared threshold for CPU, memory and disk. A metric at or above that threshold triggers its corresponding state. With Feishu enabled, the first healthy reading is silent. An initial problem, a change in the type of problem or a recovery triggers a message containing the host name and new state.

</details>

### Browser SSH terminal

Open **终端** directly from the host card. In the example above, compare `df -h /` with `df -h /path/to/backups`, replacing the second path with your actual backup directory. If the backups are on a separate filesystem, removing them will not free space on the root filesystem.

![An isolated web-demo terminal showing the OS, Python version and working directory.](docs/images/terminal.png)

The terminal has the privileges of the configured SSH user. The audit log records connection and disconnection, not commands or terminal output.

## Connect your first host

Your private key proves who you are to the server. The `known_hosts` file verifies which server you reached. Both stay on the deployment machine.

1. Make sure the container can reach the host’s SSH address and port. Authorize a dedicated public key for a low-privilege account. Put the matching non-interactive private key in `keys/`, for example `keys/ops_demo`. Use a regular file, not a symlink.
2. Verify the host public key through a trusted channel and add the matching entry to `keys/known_hosts`. Use `[host]:port` for nonstandard ports. Container UID `10001` needs read access to both files. Do not make a private key world-readable.
3. Click **添加主机**. Enter the host name, address, port, SSH user, key filename and alert threshold. Enter only a filename such as `ops_demo`, never the key contents. Use ASCII letters, digits, underscores or hyphens; do not start with a hyphen. Click **保存主机**, then **采集**.

![Example form: job-demo, port 22, user ops, key filename ops_demo and a 90% threshold.](docs/images/connect.png)

Verify that all three metrics and a sample time appear. Open **终端**, check the target host and click **断开** to disconnect. If the fingerprint differs, verify the host identity rather than disabling checks.

## Security Center and WAF

After starting with `--waf`, open **安全中心与 WAF**. Wait for **策略服务在线** (policy service online). Enter `/example-private` as the only restricted path. Click **保存策略** after each change.

| Mode | Test request | Expected result |
| --- | --- | --- |
| 观察并记录 (monitor) | [Restricted path](http://127.0.0.1:8188/example-private) | HTTP 200 and a **仅记录** event |
| 拦截并记录 (block) | [Same path](http://127.0.0.1:8188/example-private) | HTTP 403 and an **已拦截** event |
| Still blocking | [Unrestricted homepage](http://127.0.0.1:8188/) | HTTP 200 |

![Security Center showing a host incident, recorded and blocked requests, and the Nginx gateway policy.](docs/images/security.png)

Filter by **WAF** and refresh. Unacknowledged events with the same category, source, reason and action are grouped if the previous hit was less than 60 seconds ago. Switch back to monitor mode, remove the test path and save.

<details>
<summary>Before connecting a real site: scope, proxy behavior and availability</summary>

By default, the gateway covers only the demo site. It does not protect the admin console or other sites automatically. Nginx `auth_request` checks sensitive paths, path prefixes, IP addresses or CIDRs and request rates. It does not inspect full request bodies.

Test [waf/site.conf](waf/site.conf) in isolation. Retain the internal authorization check, replace the static site with a fixed trusted upstream and observe traffic before enforcing rules. The gateway counts requests per direct peer per calendar minute, so clients behind a proxy or NAT can share a limit. Restarting the policy service resets counters. If that service is unavailable, requests through the gateway fail.

</details>

## Operations

Edit `.env` and rerun the original startup command. Feishu and AI are off by default.

| Setting | Purpose |
| --- | --- |
| `CE_ADMIN_SECRET` | Admin password. Use at least 24 random ASCII characters for a custom value. |
| `CE_PORT` / `CE_ORIGIN` | Change both together, e.g. `8280` and `http://127.0.0.1:8280`. For HTTPS, use the browser origin without a path and preserve Host and WebSocket upgrade headers. |
| `CE_WAF_PORT` | Demo site port. Defaults to `8188`. |
| `CE_FEISHU` | Custom Feishu bot webhook. Check the recipients first. |
| `CE_MODEL_URL` / `CE_MODEL` / `CE_MODEL_KEY` | Full Chat Completions-compatible HTTPS endpoint, model name and API key. Provider charges may apply. |

**What goes to the model?** Only clicking **AI 解读** after a successful sample triggers a request. The only host data sent are the three usage percentages. No host names, addresses, SSH keys, logs or terminal output are included. The model cannot run commands, delete files or install patches.

<details>
<summary>Service commands, persistence and troubleshooting</summary>

| Task | Run in the repository |
| --- | --- |
| Check the stack, including the gateway | `docker compose -f compose.yaml -f compose.waf.yaml ps` |
| Read console logs | `docker compose logs --tail 100 community` |
| Stop the stack and keep data volumes | `docker compose -f compose.yaml -f compose.waf.yaml down` |
| Rebuild and start | `sh scripts/start.sh --waf` |

- **Origin mismatch:** check the scheme, host and port. `localhost` and `127.0.0.1` are different origins.
- **Collection failure:** check container networking, credentials, key permissions and host fingerprints. Verify the SSH user can read `/proc/stat` and `/proc/meminfo` and run `awk` and `df`.
- **Session expired:** sessions live in page memory for one hour. Reloading requires signing in again. A new login invalidates the previous session.
- **Persistence:** the `store` volume contains hosts, latest samples and the audit log. The `security` volume contains policies and incidents. The audit log retains 5,000 entries and displays the latest 80. Back up `.env` and `keys/` separately and securely before migrating.

</details>

<details>
<summary>For contributors: architecture, prebuilt frontend and tests</summary>

- [The UI](frontend/src/App.vue) uses Vue 3 and xterm.js. [Security Center](frontend/src/Security.vue) handles incident filtering and policy editing.
- [The backend](backend/main.py) uses FastAPI, Paramiko and SQLite for sampling, sessions and the WebSocket terminal. [The policy service](backend/guard.py) groups events and evaluates gateway requests.
- If the Node image cannot be pulled, use Node.js 22 and npm locally. On Linux x86_64, trusted wheels for Python 3.11 can go in `backend/wheels/` for offline dependency installation.

```sh
(cd frontend && npm ci && npm run build) && sh scripts/start.sh --waf --prebuilt
```

Install the [backend dependencies](backend/requirements.txt) in a Python 3.11 environment and run `python test_smoke.py`. The [smoke test](test_smoke.py) uses a temporary SSH server, temporary keys and a mock model to test alert deduplication, recovery and terminals. The [Compose integration test](test_compose.py) changes policies. Use a fresh, isolated demo only. See the [CI workflow](.github/workflows/docker-smoke.yml).

</details>

## Editions and license

Community is the single-admin, open-source edition, licensed under [Apache 2.0](LICENSE). See [NOTICE](NOTICE). Professional and Enterprise are separate commercial products for teams that need approvals, vulnerability checks and remediation guidance, cross-network tasks or terminal replay. Enterprise also supports organization-level isolation and AI quotas. JyRelay can carry tasks across networks, but web terminals still need a reachable SSH endpoint. Community data does not migrate automatically to commercial editions.

[Feature comparison (中文)](VERSIONS.md) · [Product details](https://www.jyops.cn/en/products.html#aibotops) · [Report an issue](https://github.com/whatmryang/AibotOps-Community/issues)

Include your deployment method, steps to reproduce, expected behavior and actual results. Redact addresses, keys, tokens and customer details first.
