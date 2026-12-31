![AibotOps Community Edition • AI-assisted operations and security](docs/images/aibotops-community.png)

[简体中文](README.md) · [Capabilities](#capabilities) · [Screenshots](#community-in-action) · [Compare 53 items](VERSIONS.en.md) · [Quick start](#docker-quick-start) · [Product site](https://www.jyops.cn/en/products.html#aibotops)

**AibotOps Community** is an open-source platform for Linux operations and security, built by [JYOps](https://www.jyops.cn/en/). Check host health, receive alerts, ask for a second look at a reading, open a terminal and review web traffic events from one console. Commercial editions add fleet inspections, change approvals, remediation workflows and reporting.

**This repository contains Community**, the open-source edition for one administrator and **up to three Linux hosts**. Run the console with Docker Compose and reach your servers over SSH. No agent is required on the hosts. Monitoring, terminals, security events and a single-site WAF all work without an AI account or a Feishu integration.

## Capabilities

| Work | Community · this repository | Professional and Enterprise · separate licenses |
| --- | --- | --- |
| [Assets and connectivity](VERSIONS.en.md#hosts-and-connectivity) | Linux inventory, key-based authentication, host verification and browser SSH | Windows, databases, network devices, CSV import/export and cross-network tasks through JyRelay |
| [Monitoring and on-call](VERSIONS.en.md#monitoring-and-alerts) | CPU, memory and root filesystem readings, thresholds and Feishu notifications on state changes | Metric history, custom signals, dynamic baselines, service checks, log monitoring, on-call schedules, escalation and wallboards |
| [AI and automation](VERSIONS.en.md#ai-and-operations) | An on-demand explanation of one host’s latest sample | Conversational tools, runbook retrieval, scheduled inspections, scripts, file management, configuration backups, releases, rollback and PDF reports |
| [Security](VERSIONS.en.md#security-center-and-waf) | Sign-in, SSH, monitoring and WAF incidents; one Nginx gateway | Host detection and response, centralized OpenResty policies, vulnerability checks, approval and verification |
| [Audit and collaboration](VERSIONS.en.md#audit-collaboration-and-delivery) | One administrator; sign-in, inventory, connection and policy records | Roles, command approvals, task history and terminal replay |

**Enterprise** adds asset discovery on authorized networks, isolation by organization, separate AI quotas and custom branding. See the [full comparison](VERSIONS.en.md) for licensing, deployment and support.

## Community in action

The four screenshots below show the Community frontend in Chinese. A local mock service provided the metrics, event descriptions and AI response. Open an image for a closer look.

### Connect your first host

Provision a dedicated SSH key and verify the server identity on the deployment machine. Enter only the key filename in the form. Save the host, then select **采集** for a test reading.

![The connection form includes host name, address, SSH port, user, key filename and alert threshold](docs/images/community-connect.png)

Click **终端** to connect as the configured user. The key stays on the deployment machine. Community records when sessions begin and end, not the commands or output. [See the SSH terminal](docs/GUIDE.en.md#browser-ssh-terminal).

### Monitoring, notifications and AI insights

Each card shows a host, its address, the sample time, three readings and a threshold. The background collector runs roughly once a minute. Click **采集** to take a fresh sample. If collection fails, the card shows missing values rather than zero load.

![CPU, memory and root filesystem usage for three hosts, with a simulated AI recommendation for the backup node](docs/images/community-observe.png)

- **Alerts:** one threshold per host applies to all three metrics. Reaching it changes the state. With Feishu enabled, the group receives the host name and new state without repeated messages for unchanged readings.
- **AI insights:** click **AI 解读** to share just the CPU, memory and root filesystem percentages. No host addresses, keys, logs or terminal contents are sent to the model. It cannot execute commands.

[See the alert and recovery example](docs/GUIDE.en.md#from-alert-to-recovery)

### Review security events

Failed sign-ins, failed SSH connections, monitoring alerts and gateway matches appear in Security Center. Filter by category or pending status. Repeated hits with the same source, category, reason and action are grouped while pending if successive hits are less than 60 seconds apart.

![Example gateway, login, monitoring and SSH events with pending and acknowledged states](docs/images/community-events.png)

**Acknowledgement** records a human decision. **Recovery** requires a healthy sample. Acknowledging an event does not change a reading, and a healthy reading does not erase a pending event.

### Security Center and WAF

The WAF supports IP and CIDR rules, sensitive file protection, directory prefixes and request limits per direct peer per minute. Start with **观察并记录** (monitor), review the matches and only then enable **拦截并记录** (block).

![Monitoring mode with sensitive file protection, rate limit, peer address and restricted path](docs/images/community-policy.png)

The default gateway covers only the demo site. It does not protect the console or other sites automatically. [Compare HTTP 200 and 403 on the same path](docs/GUIDE.en.md#security-center-and-waf) without touching production traffic.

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

The `store` volume holds hosts and audit records; the `security` volume holds incidents and policies. Back up `keys/` and `.env` separately and keep them private.

[Setup and troubleshooting](docs/GUIDE.en.md) · [AI and Feishu](docs/GUIDE.en.md#operations) · [Local tests](test_smoke.py) · [Docker integration tests](.github/workflows/docker-smoke.yml) · [Report an issue](https://github.com/whatmryang/AibotOps-Community/issues)

## Editions and license

Community code is licensed under [Apache-2.0](LICENSE). See [NOTICE](NOTICE) for third-party notices. Professional and Enterprise require separate licenses. Community data does not migrate automatically. [Licensing and support](VERSIONS.en.md#licensing-and-migration) · [Contact JYOps](https://www.jyops.cn/en/)
