# AibotOps Editions & Feature Matrix (R65 / V1.9.0)

[Back to Community](README.en.md) · [简体中文](VERSIONS.md) · [Setup Guide](docs/GUIDE.en.md) · [Live Demo](https://ops.jyops.cn/) · [Website](https://www.jyops.cn/en/products.html#aibotops)

## How to Choose

- **Community (this repo)**: Free forever, up to **30 assets**, **18 modules across 7 groups** including bilingual UI (`中文` / `EN`), 4-role RBAC, live dashboard, on-call schedule, log monitoring, remote file manager, script library, scheduled tasks, knowledge base, config backups (no software quota on self-provided storage), 8-tab WAF management, multi-endpoint/local keyless AI routing, and expert support quotes.
- **Professional**: Up to **100 assets** (CNY 1,980/year). Adds JyRelay cross-network jobs, native Windows/database/network inspections, service checks, business metrics, fleet inspections, anomaly analysis, vulnerability remediation, staged deployments, full batch job approvals, PDF reports, self-check, terminal replay, and the **27 R39–R65 commercial workbenches** (network config drift detection, on-call incident lifecycle & redacted handoff, SSL/TLS cert inventory & SLO error budgets, change orders & freeze governance, capacity forecasting & warranty ledger, and multi-host site/proxy orchestration with Baota/1Panel adoption).
- **Enterprise**: Up to **500 assets** (CNY 4,980/year). Adds multi-tenant isolation, per-organization AI token quotas, authorized subnet discovery, custom branding, and priority expert support response.
- **Custom**: Unlimited assets; scope, integrations, and support defined by contract.

These 80 entries match `plans.json` in R65 (V1.9.0). A dash (`—`) means the feature is not included. This repository contains only Community Edition source code.

| Edition | Registered Assets | Software | Expert Support |
| --- | --- | --- | --- |
| Community | 30 | Free forever | Quoted per request |
| Professional | 100 | CNY 1,980 / year | Quoted per request |
| Enterprise | 500 | CNY 4,980 / year | Priority response, quoted per request |
| Custom | Unlimited | Contact sales | By agreement |

Each separately registered server, database instance, or network device counts as one asset. Restore points are excluded. Community backups use self-provided storage with no application quota (excludes OS/bare-metal images). Models, SMS, and storage may incur separate charges.

---

## Hosts & Cross-Network Operations

| Capability | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Asset limit** | Up to 30 assets | 100 assets | 500 assets |
| **Cross-network tasks** | Direct network required | Outbound JyRelay | Outbound JyRelay |
| **Private-only hosts** | Existing reachable route | Relay for tasks | Relay for tasks |
| **Multi-site management** | Existing reachable route | Direct or relay | Direct or relay |
| **Browser SSH terminal** | Direct SSH | SSH route or tunnel | SSH route or tunnel |
| **Linux authentication** | SSH key | SSH key or password | SSH key or password |
| **Windows hosts** | TCP availability & latency | RDP, WinRM | RDP, WinRM |
| **Database assets** | TCP availability & latency | Instance checks | Instance checks |
| **Network devices** | TCP availability & latency | SNMP v2c, SSH | SNMP v2c, SSH |
| **Bulk import/export** | — | CSV | CSV |
| **Asset discovery** | — | — | Authorized subnet scan |
| **Asset capacity forecasting & warranty ledger** | — | Capacity trends, idle detection & warranty expiry alerts | Capacity trends, idle detection & warranty expiry alerts |
| **Docker container & systemd orchestration** | — | OOM/CrashLoop detection, exposed port audit & safe image pruning | OOM/CrashLoop detection, exposed port audit & safe image pruning |
| **K8s / K3s cluster & cloud-native workload inspection** | — | Node pressure, CrashLoop/OOM diagnostics, resource limits audit & governed scaling/restart | Node pressure, CrashLoop/OOM diagnostics, resource limits audit & governed scaling/restart |

## Security Center & WAF

| Capability | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Security center** | Search, host link, resolution notes | Host probes & workbench | Host probes & workbench |
| **Event management** | Group, filter, acknowledge | Triage & action logs | Triage & action logs |
| **Host IDS & response** | — | Probe & policies | Probe & policies |
| **WAF protection** | Single-site gateway, 8 tabs | Centralized OpenResty | Centralized OpenResty |
| **IP restrictions** | IP or CIDR | Allow & deny lists | Allow & deny lists |
| **Enforcement mode** | Observe or block | Per site & policy | Per site & policy |
| **Sensitive path rules** | Built-ins & prefixes | Built-ins & custom | Built-ins & custom |
| **Rate limiting** | Per peer, per minute | CC / DDoS policies | CC / DDoS policies |
| **WAF events** | Rule, source, action, count | Query & statistics | Query & statistics |
| **Vulnerability checks & advice** | — | Scans & reviewed advice | Scans & reviewed advice |
| **Multi-host site & proxy orchestration (Baota/1Panel adoption)** | — | Nginx/OpenResty orchestration, read-only Baota/1Panel discovery & ACME renewal | Nginx/OpenResty orchestration, read-only Baota/1Panel discovery & ACME renewal |
| **MLPS 2.0 / CIS compliance baselines & audit replies** | — | 16-control evaluation, compensating waivers & submission-ready reply export | 16-control evaluation, compensating waivers & submission-ready reply export |
| **Privileged accounts, SSH key fingerprints & port baseline governance** | — | authorized_keys fingerprint ledger, cross-host shared-key detection & public port drift governance | authorized_keys fingerprint ledger, cross-host shared-key detection & public port drift governance |
| **Software supply-chain SBOM & zero-day exposure triage** | — | Cross-host package ledger, active vs dormant exposure triage & submission-ready reply export | Cross-host package ledger, active vs dormant exposure triage & submission-ready reply export |
| **Web file integrity monitoring (FIM) & hijack triage** | — | Baseline hash diffing, hidden-link/obfuscated JS detection & defanged reply export | Baseline hash diffing, hidden-link/obfuscated JS detection & defanged reply export |
| **Credential lifecycle & rotation governance** | — | Zero-plaintext fingerprint ledger, offboarded/overdue blast-radius checks & freeze-gated dual-active rotation | Zero-plaintext fingerprint ledger, offboarded/overdue blast-radius checks & freeze-gated dual-active rotation |

## Monitoring & Alerts

| Capability | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **CPU, memory, root disk** | ~1 min interval, 60 samples | Multi-host history | Multi-host history |
| **Alert thresholds** | One % threshold per host | Per-metric rules | Per-metric rules |
| **Duplicate suppression** | State changes only | Silences & maintenance | Silences & maintenance |
| **Feishu, WeCom, DingTalk** | 1 group per bot (sign/retry/resend) | Rule-based routing | Rule-based routing |
| **Email & generic webhook** | — | Yes | Yes |
| **SMS alerts** | — | Provider required | Provider required |
| **Escalation & on-call** | Schedules, overrides, reminders | Yes (with escalation) | Yes (with escalation) |
| **Log keyword monitoring** | Yes | Yes | Yes |
| **Baselines & custom metrics** | — | Yes | Yes |
| **Service availability checks** | — | Yes | Yes |
| **Live dashboard** | Yes | Yes | Yes |
| **On-call incident lifecycle & redacted handoff** | — | Alert correlation, topology blast radius & shift handoff sheets | Alert correlation, topology blast radius & shift handoff sheets |
| **SSL/TLS certificate inventory & SLO error budgets** | — | Remote handshake probing, expiry alerts & burn-rate monitoring | Remote handshake probing, expiry alerts & burn-rate monitoring |
| **Middleware, message queue & JVM deep inspection** | — | RabbitMQ/Kafka backlog & disk alarms, JVM FullGC & ES shard diagnostics | RabbitMQ/Kafka backlog & disk alarms, JVM FullGC & ES shard diagnostics |
| **Log anomaly clustering & PII/secret leak inspection** | — | Drain-lite template clustering, AK/JWT/phone leak masking & publish to KB | Drain-lite template clustering, AK/JWT/phone leak masking & publish to KB |
| **Alert storm noise reduction & escalation routing** | — | Cascade root-cause suppression, dedup windows, flap dampening & multi-channel escalation | Cascade root-cause suppression, dedup windows, flap dampening & multi-channel escalation |

## AI & Daily Operations

| Capability | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Model connection** | Own API, local model, or gateway | Own API or local model | Own API or local model |
| **AI metric analysis** | Single-host utilization | Checks, logs & incidents | Checks, logs & incidents |
| **AI tool calling** | — | Permission & risk gated | Permission & risk gated |
| **Fleet inspections & reports** | — | Yes | Yes |
| **AI-assisted remediation** | — | Review, execute, verify | Review, execute, verify |
| **Knowledge base** | Yes | Yes | Yes |
| **Batch jobs & approvals** | Script library & cron approvals only | Yes | Yes |
| **Scheduled tasks & scripts** | Yes | Yes | Yes |
| **Remote file manager** | Yes | Yes | Yes |
| **Config backups & audit** | Self-provided storage, unlimited | Yes | Yes |
| **App deployment & rollback** | — | Yes | Yes |
| **Operations reports** | — | PDF | PDF |
| **Network device config snapshots & drift detection** | — | Switch/router config collection, credential redaction & baseline diffing | Switch/router config collection, credential redaction & baseline diffing |
| **Controlled change orders & freeze-window governance** | — | Freeze calendar enforcement, risk-rated change orders & rollback plans | Freeze calendar enforcement, risk-rated change orders & rollback plans |
| **Database backup validation & sandbox restore drills** | — | 5-engine backups, RPO alerts, size-drop anomaly detection & sandbox drills | 5-engine backups, RPO alerts, size-drop anomaly detection & sandbox drills |
| **Parameterized SOP runbook orchestration** | — | Multi-step precheck/execute playbooks, injection guards & freeze-window integration | Multi-step precheck/execute playbooks, injection guards & freeze-window integration |
| **Database slow SQL fingerprinting & row-lock diagnostics** | — | Connection watermarks, PII-masked slow query fingerprints & lock-blocker trees | Connection watermarks, PII-masked slow query fingerprints & lock-blocker trees |
| **Batch dead-man switches & host crontab jitter governance** | — | Heartbeat SLA alerts, redacted crontab adoption & top-of-hour burst staggering | Heartbeat SLA alerts, redacted crontab adoption & top-of-hour burst staggering |
| **Business continuity & DR failover drills (RTO/RPO)** | — | Multi-scenario DR runplans, freeze-gated failovers, RTO/RPO checks & redacted certificates | Multi-scenario DR runplans, freeze-gated failovers, RTO/RPO checks & redacted certificates |
| **Zero-standing-privilege (JIT) access & post-use audit** | — | Time-limited one-time tokens (SHA-256 hashed), SoD approval guard, auto-expiry & review vouchers | Time-limited one-time tokens (SHA-256 hashed), SoD approval guard, auto-expiry & review vouchers |
| **Golden config templates & parameter drift governance** | — | sysctl/SSH/Nginx baseline checks, secret masking & pre-approval remediation previews | sysctl/SSH/Nginx baseline checks, secret masking & pre-approval remediation previews |

## Audit, Collaboration & Delivery

| Capability | Community | Professional | Enterprise |
| --- | --- | --- | --- |
| **Audit log** | Latest 5,000 searchable records | User & job audit | User & job audit |
| **Terminal replay** | — | Yes | Yes |
| **Users & roles** | Admin, Ops, Dev, Read-only | Team roles & perms | Org & role perms |
| **Multi-tenant isolation** | — | — | Yes |
| **Per-org AI token quota** | — | — | Yes |
| **Custom branding** | — | — | By license |
| **Software license** | Apache-2.0 (free forever) | Commercial license | Commercial license |
| **Deployment** | Self-hosted | Private deployment | Private deployment |
| **Expert support** | Quoted per request | Quoted per request | Priority response |
| **Customer SLA reconciliation & acceptance reports** | — | 6-clause SLA contract scoring, workload ledger & redacted sign-off export | 6-clause SLA contract scoring, workload ledger & redacted sign-off export |
| **Blameless postmortems (COE) & CAPA closure** | — | TTD/TTR timelines, 5-Whys analysis, P1 closure gates & publish to KB | TTD/TTR timelines, 5-Whys analysis, P1 closure gates & publish to KB |
| **Cloud & hybrid FinOps cost & idle governance** | — | Infra + AI token spend, zombie/oversized rightsizing & annualized ROI report | Infra + AI token spend, zombie/oversized rightsizing & annualized ROI report |
| **Tamper-evident audit hash chain & log stream continuity** | — | Silent-drop & 180-day retention monitoring, SHA-256 seal verification & MLPS reply export | Silent-drop & 180-day retention monitoring, SHA-256 seal verification & MLPS reply export |

## Licensing & Migration

Community Edition is open-sourced under [Apache-2.0](LICENSE). Optional free registration is available in **System settings → Plans & license**. Automatic migration from legacy `0.4.0` or Community to commercial editions is not provided—always back up before switching.

[Setup Guide](docs/GUIDE.en.md) · [Contact JYOps](https://www.jyops.cn/en/products.html#aibotops)
