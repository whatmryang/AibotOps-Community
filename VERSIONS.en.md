# AibotOps editions and capabilities

[Back to Community](README.en.md) · [简体中文](VERSIONS.md) · [Setup guide](docs/GUIDE.en.md) · [Product page](https://www.jyops.cn/en/products.html#aibotops)

## Choose an edition

- **Community:** one administrator, up to three reachable Linux hosts, key-based SSH, monitoring, incidents and a single-site Nginx gateway.
- **Professional:** an operations team managing several kinds of assets across networks, with on-call rotations, inspections, approvals, remediation checks and client reports.
- **Enterprise:** all Professional capabilities, plus organizational data boundaries, per-organization AI quotas, authorized asset discovery and custom branding.

These 53 entries cover features, licensing and support across the product line. Only Community ships in this repository. A dash means that the edition does not include the capability.

[Hosts · 11](#hosts-and-connectivity) · [Security · 10](#security-center-and-waf) · [Monitoring · 11](#monitoring-and-alerts) · [AI and operations · 12](#ai-and-operations) · [Collaboration · 9](#audit-collaboration-and-delivery)

## Cross-network access

Choose a route based on the task and which endpoint initiates the connection. A host can receive jobs through a relay and offer interactive access over a private link. Verify each path independently.

| Goal | Connection initiator | How to verify |
| --- | --- | --- |
| Cross-network Linux and Windows tasks | The JyRelay client connects outbound from the target to the designated relay in Professional and Enterprise. | Check the heartbeat, send an authorized read-only task and verify the returned result and exit code. |
| Browser terminal | The platform reaches a Linux host or an SSH-enabled network device directly, over a private link or through an existing tunnel. | Check the registered host and port, sign in and confirm the identity and interactive response. |
| Windows desktop | The operator’s local Remote Desktop client connects to the Windows host. | Download the `.rdp` file and sign in using the local client. Port reachability alone does not verify a login. |
| Direct Windows inspection | The platform connects to Windows over WinRM. | Check OS version, uptime, disk space by drive and PowerShell job output and exit codes. |
| Device and database inspections | The platform reaches the SNMP, SSH or database endpoint. | Check interface status and counters or database version and uptime. A host heartbeat does not verify those services. |

Community manages Linux hosts reachable over SSH. Professional and Enterprise add the other asset types and JyRelay.

## Hosts and connectivity

| Capability and use | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Managed hosts**<br>Count the machines to manage. Monitoring a Linux host does not add a separate database asset. | Up to 3 Linux hosts | Per license | Per license |
| **Cross-network tasks**<br>Community connects from the console. With JyRelay, the managed host connects out to a designated relay to receive tasks. | Direct connection | Outbound JyRelay | Outbound JyRelay |
| **Private-only hosts**<br>Use a private address on a reachable network. Adding a host does not establish a route to it. | Existing route | Relay for tasks | Relay for tasks |
| **Multiple sites**<br>Choose a route per site. Test background tasks and interactive terminals separately. | Existing route | Direct or relay | Direct or relay |
| **Browser SSH**<br>Open a shell as the configured user. Every edition needs a reachable SSH endpoint. | Direct SSH | SSH route or tunnel | SSH route or tunnel |
| **Linux authentication**<br>Community reads a local key file and verifies the server identity. Enter only the filename in the form. | SSH key | Key or password | Key or password |
| **Windows hosts**<br>RDP provides a desktop connection file and a port check. WinRM collects OS and resource details and runs PowerShell jobs in batches. | — | RDP and WinRM | RDP and WinRM |
| **Database assets**<br>Register MySQL, MariaDB, PostgreSQL, Oracle, SQL Server and Redis. Check connectivity, version and uptime separately from the host. | — | Instance checks | Instance checks |
| **Network devices**<br>Read system details, interface status and byte counters on switches and routers over SNMP v2c. Use SSH for browser terminals and CLI checks. | — | SNMP v2c, SSH | SNMP v2c, SSH |
| **Inventory import/export**<br>Bring in an existing inventory or export records for reconciliation. | — | CSV | CSV |
| **Asset discovery**<br>Identify devices on authorized networks and verify ownership before enrollment. | — | — | Authorized networks |

## Security Center and WAF

| Capability and use | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Security Center**<br>Review failed sign-ins, SSH connection failures, host alerts and gateway events together. | Search by source or reason, linked hosts and resolution notes | Host probes and events | Host probes and events |
| **Incident handling**<br>Group repeat events, filter the queue and acknowledge a review. Acknowledgement does not change host health. | Group, filter, acknowledge | Triage and record actions | Triage and record actions |
| **Host detection and response**<br>Collect host security events and respond according to configured policies. | — | Probe and policies | Probe and policies |
| **Web application firewall**<br>Community checks requests at the configured gateway, not every site on the host. | One Nginx site with policy preview and rollback | Centralized OpenResty | Centralized OpenResty |
| **IP rules**<br>Check the address the gateway sees before applying a rule behind a proxy or NAT. | IP or CIDR | Allow and deny lists | Allow and deny lists |
| **Enforcement**<br>Review matches in monitor mode before enforcing a rule. | Observe or block | Per site and policy | Per site and policy |
| **Sensitive paths**<br>Match sensitive files or a directory and its descendants. | Built-ins and prefixes | Built-ins and custom rules | Built-ins and custom rules |
| **Rate limits**<br>Community counts requests per direct peer and calendar minute, then logs or blocks over-limit traffic. | Per peer, per minute | CC protection policies | CC protection policies |
| **WAF events**<br>Distinguish logged requests from blocked requests using the rule, source, time, action and count. | Rule and count details | Query and statistics | Query and statistics |
| **Vulnerability remediation**<br>Assess findings, review the proposed fix, authorize any change and verify the result. | — | Checks and reviewed advice | Checks and reviewed advice |

## Monitoring and alerts

| Capability and use | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **CPU, memory, root filesystem**<br>Check the sample time. Community reports the root filesystem, not every mount. | About once a minute, with 60 samples and failure hints per host | History across hosts | History across hosts |
| **Thresholds**<br>On Community, a reading at or above the shared threshold triggers an alert. | One per host | Per metric | Per metric |
| **Notification noise**<br>Community does not repeat a notification for an unchanged state. | State changes | Silences and maintenance windows | Silences and maintenance windows |
| **Feishu, WeCom and DingTalk**<br>Per-channel receipts, retries and manual resend. Feishu and DingTalk support signing. | [One group per bot type](docs/GUIDE.en.md#group-bot-setup) | Rule-based routing | Rule-based routing |
| **Email and generic webhooks**<br>Connect SMTP or a JSON endpoint. Check [delivery status and retries](README.en.md#alert-channels). | — | Yes | Yes |
| **SMS**<br>Use Alibaba Cloud or Tencent Cloud with a sender signature, template and recipient numbers. Route initial alerts or escalations to SMS. Provider fees apply. | — | Provider required | Provider required |
| **Escalation and rotations**<br>Route alerts to the current shift and define when to escalate. | — | Yes | Yes |
| **Log keywords**<br>Watch service logs for recurring errors or timeouts. | — | Yes | Yes |
| **Baselines and custom metrics**<br>Account for workload patterns and service-specific metrics alongside fixed thresholds. | — | Yes | Yes |
| **Availability checks**<br>Test whether a service responds independently of host health. | — | Yes | Yes |
| **Monitoring wallboard**<br>Show fleet health and key alerts on a shared display. | — | Yes | Yes |

## AI and operations

| Capability and use | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Model connection**<br>Configure a compatible endpoint, model and API key. Model requests are off by default. | Your HTTPS endpoint | API or local model | API or local model |
| **AI analysis**<br>Community explains one sample on request. Other editions can use evidence from inspections and logs. | Three utilization values | Checks, logs and incidents | Checks, logs and incidents |
| **AI tools**<br>Determine which tools are available to each role. Connecting a model does not grant execution rights. | — | Permission and risk controls | Permission and risk controls |
| **Fleet inspections**<br>Run operating system, database, middleware or security baseline checks and summarize exceptions. | — | Templates and reports | Templates and reports |
| **AI-assisted response**<br>Separate suggestions, authorization, changes and verification. People retain control of high-risk actions. | — | Review, execute, verify | Review, execute, verify |
| **Knowledge base**<br>Retrieve relevant runbooks and prior incident notes during an investigation. | — | Yes | Yes |
| **Batch operations**<br>Approve targets and review per-host results. Eligible Linux and Windows jobs support a pilot, staged execution, automatic pauses on failure and a supplied rollback script. | — | Approval workflow | Approval workflow |
| **Schedules and scripts**<br>Reuse scripts and schedule routine work for a maintenance window. | — | Yes | Yes |
| **Remote files**<br>Manage authorized remote files for maintenance and release preparation. | — | Yes | Yes |
| **Configuration history**<br>Keep a pre-change copy and review differences for accountability and rollback. | — | Backups and audits | Backups and audits |
| **Releases and rollback**<br>Track builds, backups, deployment, health checks and recovery. [Canary releases, blue-green deployments and recovery rehearsals for the console](README.en.md#platform-releases-and-recovery) require the relevant license and executor. | — | Yes | Yes |
| **Report export**<br>Summarize assets, alerts, inspections and shifts for an internal or client report. | — | PDF | PDF |

## Audit, collaboration and delivery

| Capability and use | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Audit log**<br>Community logs logins, inventory changes, terminal sessions, AI requests and policy edits, not shell contents. | Search the last 5,000 records by event or target | User and task audits | User and task audits |
| **Terminal recording**<br>Use session recording where policy permits and control who may replay a session. | — | Recording and replay | Recording and replay |
| **Users and roles**<br>Separate viewing, execution and approval responsibilities. | One admin | Team roles | Organization roles |
| **Tenant isolation**<br>Separate data and access by customer or department. | — | — | By organization |
| **AI quotas**<br>Allocate a separate model allowance to each organization. | — | — | By organization |
| **Branding**<br>Use organization or service-provider branding where licensed. | — | — | Per agreement |
| **Software license**<br>Only Community source code is included here. Commercial editions are licensed separately. | Apache-2.0 | Commercial | Commercial |
| **Deployment**<br>Run Community with Docker Compose or arrange a private commercial deployment. | Self-hosted | Private deployment | Private deployment |
| **Support**<br>Use public issues for redacted questions. Commercial support follows the agreement. | GitHub Issues | Standard maintenance | Dedicated support and implementation |

## Licensing and migration

Community is [Apache-2.0](LICENSE). Professional is listed at CNY 4,800 per license and Enterprise at CNY 9,800. Both commercial licenses are perpetual and include maintenance for the first year. Annual maintenance can be renewed at 20% of the license price after that. Model and SMS providers can charge separately. The signed agreement determines the scope of delivery.

Community data does not migrate automatically into a commercial edition. Plan the inventory, permissions, alert recipients, data retention and acceptance tests before switching.

[Community setup](docs/GUIDE.en.md) · [Pricing in Chinese](https://www.jyops.cn/products/aibotops.html#pricing)
