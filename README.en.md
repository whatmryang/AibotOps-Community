# AibotOps · IT infrastructure operations and security

**Run jobs across networks, pause a rollout when a canary fails, and prove that a backup can be restored.**

[JYOps](https://www.jyops.cn/en/) built AibotOps on more than a decade of infrastructure operations and security work. Engineers can inspect servers, databases and network devices, investigate incidents, plan changes and show customers what passed the final checks.

[简体中文](README.md) · [Docker quick start](#docker-quick-start) · [Community screenshots](#community-in-action) · [Cross-network jobs](#cross-network-operations) · [Alerts](#alert-channels) · [Capabilities](#capabilities) · [Editions](VERSIONS.en.md) · [Website](https://www.jyops.cn/en/products.html#aibotops)

## Three field scenarios

**A branch reports slow transactions.** CPU looks normal and the database port responds. In Professional, compare switch counters, Windows resource use and SQL Server instance status. Ask the AI assistant to organize evidence from logs and recent changes. Check an actual transaction before closing the incident.

**A configuration change affects dozens of servers.** In Professional, clients on private networks receive jobs over JyRelay. Start with one machine and approve the next batch after checking its output. A failed batch pauses pending work. Review individual results before retrying or running a previously approved rollback script. [See the rollout workflow](#rolling-out-a-change-in-batches).

**A backup finished. Can you restore it?** Community can encrypt console data or stable files exported on Linux, then restore and verify them in a separate directory. This screenshot shows a completed drill in a Docker instance using test data. The temporary copy has been removed.

![Community recovery drill with the source, schedule, archive size, test result and isolated restore action](docs/images/community-recovery.png)

![Community asset monitoring and incident support with demo data](docs/images/community-assets.png)

## Choose an edition

| Edition | Environment | Capabilities |
| --- | --- | --- |
| **Community · this repository** | One administrator, up to 30 assets | Linux SSH terminals and metrics, TCP checks for other assets, security events, a single-site WAF, Feishu / WeCom / DingTalk alerts, AI metric analysis, audit history, encrypted backups and isolated restores. |
| **Professional** | Teams managing branch offices, data centers and cloud workloads | Windows, database and network inspections, cross-network jobs, approvals, staged changes, security response, notification escalation, session replay and reports. |
| **Enterprise** | Service providers or organizations with multiple departments | Professional capabilities plus tenant isolation, discovery on authorized networks, organization-level AI quotas and custom branding. |
| **Custom** | Unlimited assets | Integrations, delivery and support agreed per project. |

| Edition | Registered assets | Software | Expert services |
| --- | --- | --- | --- |
| Community | 30 | Free forever | Per request |
| Professional | 100 | CNY 1,980/year | Per request |
| Enterprise | 500 | CNY 4,980/year | Priority response, quoted per request |
| Custom | Unlimited | Contact sales | By agreement |

One server, one separately registered database on it and one switch count as three assets. Restore points are excluded. Community has no software quota on self-provided backup storage. Commercial subscriptions, renewals and custom work follow the signed agreement. Existing contracts stand. Models, SMS and storage may incur separate charges.

[Full edition matrix](VERSIONS.en.md)

## Docker quick start

Use Git, OpenSSL, Docker, BuildKit and Docker Compose v2.20+ in a Linux, macOS or Windows WSL shell.

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh --waf
```

On a fresh installation, the script creates `CE_ADMIN_SECRET` in the project’s `.env` file by default. Use it to sign in to the [console](http://127.0.0.1:8180/) on the deployment machine. Omit `--waf` for a console-only setup. **Keep management ports private. Never share passwords, keys or webhooks.**

**No spare host?** Start with `--waf`, open the [local demo](http://127.0.0.1:8188/) and [test logging, blocking and a permitted request](docs/GUIDE.en.md#security-center-and-waf).

## Registration and expert assistance

Under **版本与授权**, choose **获取社区版授权** to request a free certificate. Read the [terms and privacy notice](docs/TERMS.en.md) before confirming. The website signs the certificate and the console saves and verifies it locally. Skipping registration, working offline or withdrawing leaves all Community features available. No automatic installation reports, periodic pings or inventory uploads.

![Editions, asset limits, subscription prices and support links](docs/images/community-versions.png)

**专家运维服务** offers per-request quotes for server incidents, OS maintenance, database tuning, data recovery, hardening, incident response and networking. Disaster recovery projects and ongoing support are quoted separately. An incident shortcut only selects a service. Review your own redacted text locally, then confirm to submit the quote to JYOps and notify support via Feishu. This grants no remote access and places no order. Set `CE_EXPERT_ENABLED=0` in `.env` and redeploy to disable in-app requests. Commercial links open a chat on the website. Messages are sent only when you choose to send them.

![Support catalog and quote preview workflow](docs/images/community-expert.png)

## Assets and connections

Community uses SSH for Linux. Windows servers, database instances and network devices support TCP reachability and connection latency checks. The table includes the deeper checks available in Professional and Enterprise.

| Asset | Connection and availability | What operators can do |
| --- | --- | --- |
| **Linux servers** | SSH in all editions | Track CPU, memory and disk readings. Open a browser terminal to investigate. Professional and Enterprise add batch scripts, remote files, configuration backups and terminal replay. |
| **Windows servers** | RDP or WinRM in Professional and Enterprise | Download an `.rdp` file and sign in with a local Remote Desktop client. Use WinRM for OS details, uptime, CPU, memory, free space by drive and PowerShell jobs with per-host results. |
| **Databases and caches** | Native clients in Professional and Enterprise | Register MySQL, MariaDB, PostgreSQL, Oracle, SQL Server and Redis separately from their hosts. Check connectivity, version and uptime to distinguish an instance failure from a host resource problem. |
| **Switches and routers** | SNMP v2c or SSH in Professional and Enterprise | Read device information, interface status and byte counters over SNMP. Use a browser terminal for authorized vendor CLI commands over SSH. Available data and commands depend on the device and account. |

Teams can organize assets by group, tag and location, then import or export CSV inventories. Enterprise adds discovery on authorized networks before enrollment.

## Cross-network operations

**How can headquarters run a check on a branch server with only a private address?** In Professional and Enterprise, a JyRelay client on the managed host makes an outbound connection to the designated relay. The host needs no public IP or public inbound management port for these tasks.

1. **Connect.** Install the client on the Linux or Windows host. Check registration, group membership and heartbeats in the console.
2. **Dispatch.** Select hosts and submit an inspection or change script. The clients collect approved tasks and run them locally.
3. **Review.** Compare host status, output and exit codes. If a branch disconnects, check whether the task ran before retrying.

Interactive access uses separate routes. Browser SSH needs a path from the platform to the registered SSH address and port, such as a private link or a tunnel. RDP needs a route from the operator’s computer to the desktop. SNMP and direct database checks need their own network paths. [Choose a connection method](VERSIONS.en.md#cross-network-access).

## Alert channels

**Community** sends host alerts and recoveries to Feishu, WeCom and DingTalk group bots. Configure one group per channel and enable any combination of the three. [Set up group bots](docs/GUIDE.en.md#group-bot-setup).

**Professional and Enterprise** support every channel below and allow separate destinations for the initial alert and escalation.

| Channel | Setup and use |
| --- | --- |
| **Feishu, WeCom and DingTalk** | Send messages to a group bot webhook. All editions support optional signing for Feishu and DingTalk. |
| **SMS** | Connect Alibaba Cloud or Tencent Cloud SMS with a sender signature, template and recipient numbers. Useful for overnight incidents and urgent escalations. Provider fees apply. |
| **Email** | Configure SMTP and a recipient mailbox for handovers and archiving. |
| **Generic webhook** | Send JSON messages with `title` and `text` fields to an internal notification service. |

**Escalation** and **delivery retries** address two different situations.

- **Nobody acknowledges an alert (Professional and Enterprise).** For example, set a ten-minute escalation interval. If the problem persists without acknowledgement, the configured escalation channel receives reminders up to the rule’s limit. Acknowledgement or recovery stops escalation.
- **A channel rejects a message (all editions).** The delivery log shows the error and next retry time. Automatic retries use successive delays of 1, 5 and 15 minutes. An operator can resend after retries end. Channel acceptance alone does not confirm that an operator saw the alert.

## Capabilities

These team workflows apply to Professional and Enterprise. [See the open-source Community UI](#community-in-action) for what ships here.

| Work | How it works |
| --- | --- |
| [Monitoring and alerts](VERSIONS.en.md#monitoring-and-alerts) | Review fleet health, trends, dynamic baselines, custom signals, log keywords and service probes. Use maintenance windows, temporary silences and on-call schedules to limit noise and [route notifications](#alert-channels). |
| [AI diagnostics](VERSIONS.en.md#ai-and-operations) | Connect a hosted or local model. Review incident timelines, inspection findings, logs and internal runbooks. Approve a proposed action, run it with authorization and check the service again. |
| [Security Center and WAF](VERSIONS.en.md#security-center-and-waf) | Review host sensor and web events together. Manage OpenResty rules, allowlists, denylists and request flood controls by site. Track findings through remediation review and verification. |
| [Jobs and approvals](#team-operations-in-professional-and-enterprise) | Save scripts, schedule routine jobs or run commands on selected hosts. Apply risk-based approvals, inspect per-host output and pause or revert a failed rollout. |
| [Inspections and reporting](VERSIONS.en.md#ai-and-operations) | Run OS, database, middleware or security baseline templates. Summarize inventory, alerts, findings and shifts in PDF reports for handover and customer review. |
| [Access and audit](VERSIONS.en.md#audit-collaboration-and-delivery) | Separate viewing, execution and approval permissions. Trace jobs to audit events and replay recorded sessions with permission. Enterprise also separates assets and data by organization. |

> **Community alerts** since v0.3.0 include WeCom and DingTalk group bots, optional Feishu and DingTalk signing, per-channel delivery tracking, automatic retries and manual resend. Existing Feishu settings still work. [Upgrade and rollback guide](docs/GUIDE.en.md#upgrades-and-rollback).

## Community in action

The examples below use earlier Community demo screens. Navigation and asset limits have since changed.

These screenshots use the Chinese Community UI with local demonstration data for hosts, events and AI responses.

### Connect your first host

Prepare a dedicated private key and a verified host key on the deployment machine. Enter only the key filename. Save the host, then click **采集** to check the readings and timestamp.

![Host form with SSH endpoint, account, key filename and alert threshold](docs/images/community-connect.png)

Click **编辑** to rotate keys or adjust the account or threshold while keeping samples. Changing the address or port clears the old samples and detaches earlier incidents after confirmation. [Set up SSH keys](docs/GUIDE.en.md#connect-your-first-host)

### Monitoring, notifications and AI insights

The three cards show CPU, memory and root filesystem trends respectively. The backup node has reached **92%** against a **90%** threshold. Expand **采样明细** to review readings, collection methods and failure hints. Manual samples count toward the 60 entries, so the chart does not represent a fixed hour.

![Three metric trends and a sample AI response for a backup host over its disk threshold](docs/images/community-observe.png)

- **Notifications**　Collection runs about once a minute. Configured bots can notify you on the first abnormal reading, a change in the problem or recovery. An unchanged state generates no repeat messages.
- **AI insights**　Click **AI 解读** to share only the three utilization percentages with your configured model. Failed or stale samples are excluded. The model cannot execute commands.
- **Verification**　Open the [browser terminal](docs/GUIDE.en.md#browser-ssh-terminal), check the root filesystem with `df -h /` and verify the mount for your backup directory. Sample again after taking action.

### Review security events

Filter by category or search by source, reason or note. Click **查看主机** on a new monitoring or SSH failure event to find the host. The internal ID distinguishes hosts with identical names.

![Incident counts, host links, latest status and a resolution note](docs/images/community-events.png)

**确认处理** records a human decision. Recovery requires a healthy sample. A new hit on the same pending incident requires a fresh review before acknowledgement. [Follow a recovery example](docs/GUIDE.en.md#from-alert-to-recovery)

### Security Center and WAF

Start with **观察并记录** to inspect matches before switching to **拦截并记录**. If a rule blocks valid traffic, expand **查看上一版策略** to check the previous mode, sources, paths and limits before restoring them. Stale edits cannot overwrite a newer policy.

![WAF revision, heartbeat, monitor mode and a preview of the previous policy](docs/images/community-policy.png)

Only the local demo site is covered by default. [Compare HTTP 200 and 403 on the same path](docs/GUIDE.en.md#security-center-and-waf) without touching production traffic.

### Runtime and audit history

Open **运行与审计** and search for the backup node (备份节点). Read the timeline to see when disk use crossed the threshold, when a terminal session opened and closed and when AI insights were requested. Terminal logs omit commands and output.

![Runtime summary and audit records for the backup node](docs/images/community-audit.png)

### Notification delivery

Open **告警通知** and filter by channel or delivery status. The example shows simulated receipts for a single disk alert. Feishu accepted the message, WeCom returned HTTP 403 and DingTalk is waiting to retry. Fix the issue and resend to WeCom without repeating the alert in the other groups.

![Three bot configurations and independent delivery records with simulated receipts](docs/images/community-delivery.png)

**发送测试** sends a real message to the selected group after confirmation. Check the group before resending if a receipt may have been lost. Earlier messages cannot be resent after the host state or destination changes.

## Team operations in Professional and Enterprise

> The commercial edition shown here is **not included** in the Community repository.

![Enterprise demo with assets, unresolved alerts, pending approvals, service probes, inspection health and on-call coverage.](docs/images/enterprise-overview.png)

<details>
<summary>View the Enterprise AI assistant</summary>

![The Enterprise AI console offers host health, disk usage, process and audit queries.](docs/images/enterprise-assistant.png)

An operator can start by asking which hosts are running out of space, then review processes and recent changes. Permissions govern access and execution. A model response is not evidence that a service has recovered.

</details>

### Rolling out a change in batches

To update Windows application servers in several branches, select eligible hosts in one organization and submit a change script. Include a tested rollback script if needed. After approval, run the first change on a representative host.

- **Pilot succeeds.** Verify the output and service health before releasing batches of 1–20 hosts. Each batch waits for approval by default. Operators can opt into automatic continuation after success.
- **A host fails.** A failed pilot stops the rollout. In later batches, a failure or missing exit code pauses undispatched work. Jobs already sent may still finish. Review each result in task details.
- **Revert a change.** Run the rollback script supplied with the job and check the service again. Script rollback is unavailable if the job was submitted without one.

### Platform releases and recovery

With the required executor and license enabled, platform administrators can preflight, back up, rehearse recovery, deploy and roll back **the AibotOps console itself**. These controls are separate from batch jobs on managed hosts.

| Stage | Checks and actions |
| --- | --- |
| Before release | Check the candidate image, configuration, volumes, resources, running jobs and terminals. Rehearse startup and read-only database connectivity on a standby instance. |
| During release | Shift designated read-only traffic in steps of 5%, 25%, 50% and 100%, or use a blue-green handoff. Monitor health and errors. Failed acceptance checks trigger an attempt to restore the original version. |
| After release | Monitor both instances, database connectivity, scheduler ownership and HTTP 5xx changes. With a same-host standby, new requests can switch automatically when the primary stays unhealthy and the standby is ready. |

Both instances share the host and database. A host or database outage needs separate recovery. Existing SSH and WebSocket sessions may require reconnection. Rolling back the application preserves database writes.

**Platform database recovery.** An authorized deployment with the recovery worker can combine a PostgreSQL 16 base backup with archived WAL, select a covered point in time and test recovery in isolation. Remote replication and backup require separate infrastructure and authorization. This workflow covers the AibotOps database only.

## Operations

For an existing Git installation, back up your data and run `git pull --ff-only && sh scripts/start.sh --waf`. Omit `--waf` for console-only installations. Expect a brief interruption. See [upgrade checks and image rollback](docs/GUIDE.en.md#upgrades-and-rollback).

Keep a separate copy of the recovery key. The `backups` volume holds archives, `store` holds hosts and audit records, and `security` holds incidents and policies. Back up `keys/` and `.env` separately and keep them private.

[Setup and troubleshooting](docs/GUIDE.en.md) · [AI and notifications](docs/GUIDE.en.md#operations) · [Local tests](test_smoke.py) · [Docker integration tests](.github/workflows/docker-smoke.yml) · [Report an issue](https://github.com/whatmryang/AibotOps-Community/issues)

## Editions and license

Community code is licensed under [Apache-2.0](LICENSE). See [NOTICE](NOTICE) for third-party notices. Professional and Enterprise require separate licenses. Community data does not migrate automatically. [Licensing and support](VERSIONS.en.md#licensing-and-migration) · [Contact JYOps](https://www.jyops.cn/en/)
