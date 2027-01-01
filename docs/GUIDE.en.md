# AibotOps Community setup and operations

[Product overview](../README.en.md) · [简体中文](GUIDE.md) · [Compare editions](../VERSIONS.en.md)

**First run:** start the console and test the WAF with Docker alone. Add a dedicated low-privilege account when you are ready to connect a Linux host.

[Start the console](#docker-quick-start) · [Connect a host](#connect-your-first-host) · [Alerts and SSH](#from-alert-to-recovery) · [Test the WAF](#security-center-and-waf) · [Configuration](#operations)

Screenshots show the Chinese Community UI in isolation or with mock services. Host names, metrics and times are illustrative.

## Docker quick start

Use a Linux, macOS or Windows WSL shell with Git, OpenSSL, a running Docker daemon, BuildKit and Docker Compose **v2.20 or newer**.

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh --waf
```

1. Wait for the [startup script](../scripts/start.sh) to print the addresses. If there is no `.env` file and `CE_ADMIN_SECRET` is unset, the script writes a random password to `.env` in the project directory. Open that file locally and copy the value after `CE_ADMIN_SECRET=`.
2. On the deployment machine, sign in to the [console](http://127.0.0.1:8180/). The host list starts empty.
3. **No spare Linux server?** Open the [demo site](http://127.0.0.1:8188/) and [compare monitor and block modes](#security-center-and-waf) without connecting a host. For a console-only installation, omit `--waf` from the first run.

> Both ports bind to loopback by default. For remote access, use a controlled tunnel or a protected HTTPS reverse proxy. Never expose the console directly to the internet. Keep `.env`, private keys and webhooks out of public repositories and support requests.

## Connect your first host

Your private key proves who you are to the server. The `known_hosts` file verifies which server you reached. Both stay on the deployment machine.

1. Make sure the container can reach the host’s SSH address and port. Authorize a dedicated public key for a low-privilege account. Put the matching non-interactive private key in `keys/`, for example `keys/ops_demo`. Use a regular file, not a symlink.
2. Verify the host public key through a trusted channel and add the matching entry to `keys/known_hosts`. Use `[host]:port` for nonstandard ports. Container UID `10001` needs read access to both files. Do not make a private key world-readable.
3. Click **添加主机**. Enter the host name, address, port, SSH user, key filename and alert threshold. Enter only a filename such as `ops_demo`, never the key contents. Use ASCII letters, digits, underscores or hyphens; do not start with a hyphen. Click **保存主机**, then **采集**.

![Example form: job-demo, port 22, user ops, key filename ops_demo and a 90% threshold.](images/connect.png)

Verify that all three metrics and a sample time appear. Open **终端**, check the target host and click **断开** to disconnect. If the fingerprint differs, verify the host identity rather than disabling checks.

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

![Activity log, newest first: normal at 20:42, high disk usage at 20:43 and normal again at 20:48.](images/recovery.png)

**A sample establishes recovery. A person acknowledges an incident.** Acknowledging the event does not change a reading. A healthy sample does not clear the pending event. When collection fails, a dash means missing data, not 0% usage.

<details>
<summary>See the dashboard without AI and check when bots send notifications</summary>

![Three hosts in a test environment with AI disabled. The backup host is over its disk threshold.](images/hosts.png)

Each host has one shared threshold for CPU, memory and disk. A metric at or above that threshold triggers its corresponding state. With bots enabled, the first healthy reading is silent. An initial problem, a change in the type of problem or a recovery triggers a message containing the host name and new state.

</details>

### Browser SSH terminal

Open **终端** directly from the host card. In the example above, compare `df -h /` with `df -h /path/to/backups`, replacing the second path with your actual backup directory. If the backups are on a separate filesystem, removing them will not free space on the root filesystem.

![An isolated web-demo terminal showing the OS, Python version and working directory.](images/terminal.png)

The terminal has the privileges of the configured SSH user. The audit log records connection and disconnection, not commands or terminal output.

## Security Center and WAF

After starting with `--waf`, open **安全中心与 WAF**. Wait for **策略服务在线** (policy service online). Enter `/example-private` as the only restricted path. Click **保存策略** after each change.

| Mode | Test request | Expected result |
| --- | --- | --- |
| 观察并记录 (monitor) | [Restricted path](http://127.0.0.1:8188/example-private) | HTTP 200 and a **仅记录** event |
| 拦截并记录 (block) | [Same path](http://127.0.0.1:8188/example-private) | HTTP 403 and an **已拦截** event |
| Still blocking | [Unrestricted homepage](http://127.0.0.1:8188/) | HTTP 200 |

![Security Center showing a host incident, recorded and blocked requests, and the Nginx gateway policy.](images/security.png)

Filter by **WAF** and refresh. Unacknowledged events with the same category, source, reason and action are grouped if the previous hit was less than 60 seconds ago. Switch back to monitor mode, remove the test path and save.

<details>
<summary>Before connecting a real site: scope, proxy behavior and availability</summary>

By default, the gateway covers only the demo site. It does not protect the admin console or other sites automatically. Nginx `auth_request` checks sensitive paths, path prefixes, IP addresses or CIDRs and request rates. It does not inspect full request bodies.

Test [waf/site.conf](../waf/site.conf) in isolation. Retain the internal authorization check, replace the static site with a fixed trusted upstream and observe traffic before enforcing rules. The gateway counts requests per direct peer per calendar minute, so clients behind a proxy or NAT can share a limit. Restarting the policy service resets counters. If that service is unavailable, requests through the gateway fail.

</details>

## Backup and recovery

1. **Choose a source.** Each separately registered asset counts toward the 30-asset limit. Windows, database and network entries check TCP reachability and latency. Linux uses SSH. Console backups cover inventory, history, incidents, WAF policies and audit records. Store credentials, bot settings, SSH keys and backup keys separately.
2. **Provide independent storage.** The default Docker volume is `backups` on the deployment host. To use a mounted disk, verify its mount and capacity, grant container UID 10001 write access to the dedicated directory, set `CE_VAULT_PATH=/mnt/ops-vault` in `.env`, then redeploy. Verify the actual mount before each run. Move and check existing archives before switching paths. There is no application storage quota. Monitor free space for backups and restores and manage retention.
3. **Keep the key separate.** Save an independent, protected copy of `/opt/community/data/backup.key` after initialization. Keep it out of the repository and away from the archives. Losing the key makes the original backups unusable. Preserve data and archive volumes during migrations.
4. **Optional Linux exports.** Set `CE_EXPORT_DIR=/srv/export` in `.env` and redeploy. Use a least-privilege SFTP account to read completed, authorized regular files from that same dedicated path on each selected Linux host. Export databases with their native tools first. Avoid live data files.
5. **Verify and restore.** In **容灾备份** choose a source and run **立即备份**. Use **校验** for a read-back check and **恢复演练** for a temporary restore that cleans up after verification. **隔离恢复** keeps the new directory in the data volume for inspection without overwriting originals. Import database exports into a test instance and run application checks separately. System images and bare-metal recovery are outside this workflow.
6. **Schedule.** Set a daily hour in Beijing time per source and optionally run a restore drill after each scheduled backup. Scheduling is off by default. If interrupted, check history and space before retrying.

For offline recovery, install the dependencies in `backend/requirements.txt` in an isolated environment. Use the original archive name, a secure key path and a new directory under a writable parent. Adjust the example paths, then verify the restored files before use.

```sh
python3 backend/recovery.py "/vault/REPLACE_WITH_ARCHIVE_ID.abv" /secure/backup.key /restore/new-copy
```

## Connection and data paths

| Component | Connection | Check |
| --- | --- | --- |
| Browser | Console HTTP(S) and terminal WebSocket | The browser origin must match `CE_ORIGIN`. |
| Console | Outbound SSH to Linux hosts | Check DNS, routing, key permissions and host identity. |
| Nginx demo gateway | Internal authorization service | Console and gateway use separate ports. The policy service must be healthy. |
| Optional services | Configured bots receive a host name and new state. The model receives three usage percentages. | Review recipients, data boundaries and fees before enabling either. |

## Upgrades and rollback

Use the existing checkout, project name, ports, volumes and settings. Back up the `store` and `security` volumes, `.env` and `keys/`. Plan for a brief outage and end browser SSH sessions. Leave the old container running so the script can retain its image.

```sh
git pull --ff-only
sh scripts/start.sh --waf
docker compose -f compose.yaml -f compose.waf.yaml ps
```

For console-only installations, omit `--waf` and check `docker compose ps`. Rebuild the frontend before using `--prebuilt`. If you run several installations on one Docker host, use distinct Compose projects, ports, origins and exported `CE_IMAGE_REPO` names to avoid sharing image tags.

1. The default [readiness endpoint](http://127.0.0.1:8180/api/health) returns `ok` and the version after checking the frontend entry point and database reads. Check SSH sampling, the policy heartbeat and the demo separately.
2. Sign in and check the version and existing records under **运行与审计**. History starts accumulating after upgrade. Earlier incidents remain visible without automatic links based on host names.
3. If startup or readiness fails, the script attempts to restore the previously running image and exits with a nonzero status. Review the logs and check availability. For manual recovery with a local `:previous` image, run `sh scripts/start.sh --waf --rollback`. Omit `--waf` without the gateway.

**Scope**　Restoring an image leaves volumes, configuration, source and managed hosts unchanged. The next build uses the current checkout. To undo a WAF change, select **查看上一版策略 → 回退策略**. One previous policy is retained.

### API changes in 0.2.0

Custom clients should read `GET /api/security` using an administrator session. Send the current `revision` and a complete `policy` object to `POST /api/security/policy`. Send `revision` to `POST /api/security/rollback`. To acknowledge an incident, send the displayed `total` and an optional `note` (up to 240 characters) to `POST /api/security/events/{id}/resolve`. On HTTP 409, reload and review before resubmitting. Keep credentials out of notes.

## Group bot setup

Keep the administrator secret in the deployment directory’s `.env` file. Add only the settings you need. Use one full HTTPS URL per provider. Leave unused variables blank. Existing `CE_FEISHU` settings remain valid.

```dotenv
CE_FEISHU=
CE_FEISHU_SECRET=
CE_WECOM=
CE_DINGTALK=
CE_DINGTALK_SECRET=
```

| Provider | Webhook prefix | Configuration |
| --- | --- | --- |
| [Feishu](https://open.feishu.cn/document/client-docs/bot-v3/add-custom-bot?lang=en-US) | `https://open.feishu.cn/open-apis/bot/v2/hook/` | If signing is enabled, set `CE_FEISHU_SECRET`. |
| [WeCom](https://developer.work.weixin.qq.com/document/path/91770) | `https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=` | Put the entire URL including the key in `CE_WECOM`. |
| [DingTalk](https://open.dingtalk.com/document/robots/customize-robot-security-settings) | `https://oapi.dingtalk.com/robot/send?access_token=` | For signing, set `CE_DINGTALK_SECRET`. Leave the timestamp and signature out of the URL. |

1. Check group membership. Messages contain `AibotOps`, the host name and current state. Allow the keyword `AibotOps` if the bot uses keyword checks. Keep URLs and secrets private.
2. Rerun the original startup command. Under **告警通知**, configured means that the URL format passed validation. Confirming **发送测试** sends a real message. Each channel allows one new test per minute and only one outstanding test.
3. Check the group and **投递记录**. Network errors, timeouts, rate limits and unexpected receipts can trigger up to three retries after successive delays of 1, 5 and 15 minutes. Fix configuration problems such as malformed URLs or HTTP 403 first. A lost receipt may cause duplicate messages.
4. Resend applies only to a failed record. Changes to host configuration, state or webhook address invalidate older notifications. Queued tasks survive a restart. An interrupted send with an unknown outcome requires checking the group before resending. The `store` volume retains the latest 1,000 records and any outstanding work.

## Operations

Edit `.env` and rerun the original startup command. Group notifications and AI are off by default.

| Setting | Purpose |
| --- | --- |
| `CE_ADMIN_SECRET` | Admin password. Use at least 24 random ASCII characters for a custom value. |
| `CE_PORT` / `CE_ORIGIN` | Change both together, e.g. `8280` and `http://127.0.0.1:8280`. For HTTPS, use the browser origin without a path and preserve Host and WebSocket upgrade headers. |
| `CE_WAF_PORT` | Demo site port. Defaults to `8188`. |
| `CE_FEISHU` / `CE_WECOM` / `CE_DINGTALK` | [Group bots and optional signing](#group-bot-setup) |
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
- **Persistence:** the `store` volume contains hosts, up to 60 samples per host and the audit log. The `security` volume contains policies and incidents. The audit log retains 5,000 entries with an eight-entry host preview and 40 entries per page in the audit view. Back up `.env` and `keys/` separately and securely before migrating.

</details>

<details>
<summary>For contributors: architecture, prebuilt frontend and tests</summary>

- [The UI](../frontend/src/App.vue) uses Vue 3 and xterm.js. [Security Center](../frontend/src/Security.vue) handles incident filtering and policy editing.
- [The backend](../backend/main.py) uses FastAPI, Paramiko and SQLite for sampling, sessions and the WebSocket terminal. [The policy service](../backend/guard.py) groups events and evaluates gateway requests.
- If the Node image cannot be pulled, use Node.js 22 and npm locally. On Linux x86_64, trusted wheels for Python 3.11 can go in `backend/wheels/` for offline dependency installation.

```sh
(cd frontend && npm ci && npm run build) && sh scripts/start.sh --waf --prebuilt
```

Install the [backend dependencies](../backend/requirements.txt) in a Python 3.11 environment and run `python test_smoke.py`. The [smoke test](../test_smoke.py) uses a temporary SSH server, temporary keys and a mock model to test alert deduplication, recovery and terminals. The [Compose integration test](../test_compose.py) changes policies. Use a fresh, isolated demo only. See the [CI workflow](../.github/workflows/docker-smoke.yml).

</details>

### Verify AI insights

Set the three model settings in the configuration table above in `.env` and rerun the startup command. Sign in, choose a host with a successful sample and click **AI 解读**. Adding credentials does not start a stream of model requests.

![The host view showing an example AI response below the three cards](images/explain.png)

*The example uses a local mock response. Utilization alone cannot identify the directory or process responsible.*

## Registration and expert assistance

Under **版本与授权**, choose **获取社区版授权** to request a free certificate. Read the [terms and privacy notice ](TERMS.en.md) before confirming. The website signs the certificate and the console saves and verifies it locally. Skipping registration, working offline or withdrawing leaves all Community features available. No automatic installation reports, periodic pings or inventory uploads.

![Editions, asset limits, subscription prices and support links ](images/community-versions.png)

**专家运维服务** offers per-request quotes for server incidents, OS maintenance, database tuning, data recovery, hardening, incident response and networking. Disaster recovery projects and ongoing support are quoted separately. An incident shortcut only selects a service. Review your own redacted text locally, then confirm to submit the quote to JYOps and notify support via Feishu. This grants no remote access and places no order. Set `CE_EXPERT_ENABLED=0` in `.env` and redeploy to disable in-app requests. Commercial links open a chat on the website. Messages are sent only when you choose to send them.

![Support catalog and quote preview workflow ](images/community-expert.png)

Registration needs outbound HTTPS to www.jyops.cn only when requested. Protect community-registration.seed and community-registration.code in the data volume. Withdraw before removing the volume if needed. Never clone these files into another installation. The console database archive excludes both files.

## Editions and license

Community is the single-admin, open-source edition, licensed under [Apache 2.0](../LICENSE). See [NOTICE](../NOTICE). Professional and Enterprise are separate commercial products for teams that need approvals, vulnerability checks and remediation guidance, cross-network tasks or terminal replay. Enterprise also supports organization-level isolation and AI quotas. JyRelay can carry tasks across networks, but web terminals still need a reachable SSH endpoint. Community data does not migrate automatically to commercial editions.

[Feature comparison](../VERSIONS.en.md) · [Product details](https://www.jyops.cn/en/products.html#aibotops) · [Report an issue](https://github.com/whatmryang/AibotOps-Community/issues)

Include your deployment method, steps to reproduce, expected behavior and actual results. Redact addresses, keys, tokens and customer details first.
