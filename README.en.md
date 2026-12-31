![AibotOps Community Edition • AI-assisted operations and security](docs/images/aibotops-community.png)

[简体中文](README.md) · [Capabilities](#capabilities) · [Screenshots](#community-in-action) · [Compare 53 items](VERSIONS.en.md) · [Quick start](#docker-quick-start) · [Product site](https://www.jyops.cn/en/products.html#aibotops)

# AibotOps Community · Self-hosted Linux operations

**One administrator, up to three Linux hosts, one browser.** Built by [JYOps](https://www.jyops.cn/en/), AibotOps Community is designed for personal servers and small deployments such as a web server, a database and a backup node. Run the console with Docker Compose and connect over SSH with a key. The managed servers need no monitoring agent.

When a disk alert arrives, use the last 60 samples to tell a sudden spike from a steady climb. Open a browser terminal on the affected host, check where the backups are mounted, then sample again and record what you found. If it happens again, search the host name to review the timeline.

> **New in v0.2.0**　Host editing, metric trends, links from incidents to hosts, resolution notes, searchable audit history, WAF policy rollback and Docker upgrade checks. See [upgrades and rollback](docs/GUIDE.en.md#upgrades-and-rollback).

## Capabilities

| Question | What Community provides |
| --- | --- |
| [How do I connect?](#connect-your-first-host) | Edit the SSH endpoint, account, key filename and threshold. Verify the host key and open a terminal with the configured account. |
| [Is the load persistent?](#monitoring-notifications-and-ai-insights) | Switch between CPU, memory and root filesystem trends. Review 60 samples per host, read failure hints and spot readings older than three minutes. |
| [Which incidents need attention?](#review-security-events) | Receive Feishu notifications on state changes, filter pending incidents, revisit the host and record a resolution note. |
| [Will a rule block legitimate traffic?](#security-center-and-waf) | Observe before enforcing IP, path, sensitive file and rate controls at one Nginx gateway. Preview and restore the previous policy. |
| [What changed yesterday?](#runtime-and-audit-history) | Check the version, start time and host counts. Search the latest 5,000 audit entries by event or target. |
| [What if an upgrade fails?](docs/GUIDE.en.md#upgrades-and-rollback) | The launch script checks readiness and keeps the previously running image for recovery. |

**AI and Feishu are optional.** Monitoring, terminals, security events, WAF and audit history work without them. For approvals, cross-network tasks and tenant isolation, [compare all 53 items](VERSIONS.en.md).

## Community in action

These screenshots use the Chinese Community UI with local demonstration data for hosts, events and AI responses.

### Connect your first host

Prepare a dedicated private key and a verified host key on the deployment machine. Enter only the key filename. Save the host, then click **采集** to check the readings and timestamp.

![Host form with SSH endpoint, account, key filename and alert threshold](docs/images/community-connect.png)

Click **编辑** to rotate keys or adjust the account or threshold while keeping samples. Changing the address or port clears the old samples and detaches earlier incidents after confirmation. [Set up SSH keys](docs/GUIDE.en.md#connect-your-first-host)

### Monitoring, notifications and AI insights

The three cards show CPU, memory and root filesystem trends respectively. The backup node has reached **92%** against a **90%** threshold. Expand **采样明细** to review readings, collection methods and failure hints. Manual samples count toward the 60 entries, so the chart does not represent a fixed hour.

![Three metric trends and a sample AI response for a backup host over its disk threshold](docs/images/community-observe.png)

- **Notifications**　Collection runs about once a minute. Feishu can notify you on the first abnormal reading, a change in the problem or recovery. An unchanged state generates no repeat messages.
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

## Team operations in Professional and Enterprise

> The commercial edition shown here is **not included** in the Community repository.

![Enterprise demo with assets, unresolved alerts, pending approvals, service probes, inspection health and on-call coverage.](docs/images/enterprise-overview.png)

<details>
<summary>View the Enterprise AI assistant</summary>

![The Enterprise AI console offers host health, disk usage, process and audit queries.](docs/images/enterprise-assistant.png)

An operator can start by asking which hosts are running out of space, then review processes and recent changes. Permissions govern access and execution. A model response is not evidence that a service has recovered.

</details>

| Task | How the team works |
| --- | --- |
| On-call response | Check service health and logs for the affected asset group, notify the current shift and escalate if needed. |
| AI-assisted inspections | Run system, database, middleware or baseline checks across hosts. Review the timeline, logs and relevant runbooks before deciding on a cause. |
| Vulnerability remediation | Prioritize findings, assess scope, propose changes and obtain authorization. Verify the result after execution and retain the record. |
| Releases | Back up configurations, build, deploy and verify health. Roll back on failure and review what changed. |
| Client reports | Combine inventory, alerts, inspection results and shift activity in a PDF. Enterprise separates customer data and usage by organization. |

For private networks, **JyRelay** connects outbound to receive tasks without a public IP on each managed host. Interactive SSH still needs an accessible endpoint via a route or tunnel.

## Docker quick start

Use Git, OpenSSL, Docker, BuildKit and Docker Compose v2.20+ in a Linux, macOS or Windows WSL shell.

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh --waf
```

On a fresh installation, the script creates `CE_ADMIN_SECRET` in the project’s `.env` file by default. Use it to sign in to the [console](http://127.0.0.1:8180/) on the deployment machine. Omit `--waf` for a console-only setup. **Keep management ports private. Never share passwords, keys or webhooks.**

**No spare host?** Start with `--waf`, open the [local demo](http://127.0.0.1:8188/) and [test logging, blocking and a permitted request](docs/GUIDE.en.md#security-center-and-waf).

## Operations

For an existing Git installation, back up your data and run `git pull --ff-only && sh scripts/start.sh --waf`. Omit `--waf` for console-only installations. Expect a brief interruption. See [upgrade checks and image rollback](docs/GUIDE.en.md#upgrades-and-rollback).

The `store` volume holds hosts and audit records; the `security` volume holds incidents and policies. Back up `keys/` and `.env` separately and keep them private.

[Setup and troubleshooting](docs/GUIDE.en.md) · [AI and Feishu](docs/GUIDE.en.md#operations) · [Local tests](test_smoke.py) · [Docker integration tests](.github/workflows/docker-smoke.yml) · [Report an issue](https://github.com/whatmryang/AibotOps-Community/issues)

## Editions and license

Community code is licensed under [Apache-2.0](LICENSE). See [NOTICE](NOTICE) for third-party notices. Professional and Enterprise require separate licenses. Community data does not migrate automatically. [Licensing and support](VERSIONS.en.md#licensing-and-migration) · [Contact JYOps](https://www.jyops.cn/en/)
