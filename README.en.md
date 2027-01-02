# AibotOps · IT Infrastructure Operations & Security Platform

**Unified console, instant Chinese/English switching, and 18 production-ready modules.**

Built by [JYOps (Jinyuan Network)](https://www.jyops.cn/en/) from over a decade of infrastructure operations and security practice, **AibotOps** moved to a unified console architecture in **V1.0.7 (R34)** and is now synced to **V1.9.0 (R65)**—one UI, strict open-core separation (all closed-source commercial modules physically stripped from this repository), **18 enabled modules across 7 navigation groups**, **4-role RBAC**, **Chinese/English bilingual UI**, and **30 free assets forever**.

[简体中文](README.md) · [Live Demo](https://ops.jyops.cn/) · [Docker Quick Start](#docker-quick-start) · [18 Community Modules](#community-edition-modules) · [Screenshots](#r34-community-screenshots) · [Edition Matrix](VERSIONS.en.md) · [Setup Guide](docs/GUIDE.en.md) · [Website](https://www.jyops.cn/en/products.html#aibotops)

---

## What's New in V1.9.0 (R65)

- **Unified Console Architecture**: Shares the same navigation, design system, and safety pipeline as Professional and Enterprise. Commercial-only backend and frontend source files (including the 27 R39–R65 commercial workbenches) are excluded at export time.
- **Refined Console UI & User Management**: Unified secondary workbench layouts and right-side tertiary drawers. Renamed **Users & roles** to **User Management** and reorganized **System settings** into clear tabbed categories (AI & Models, Notifications & Collaboration, Licensing & Governance).
- **Bilingual UI (`中文` / `EN`)**: Switch between Simplified Chinese and English from the login page or top bar without reloading or losing form drafts. Uses an offline compile-time dictionary with zero runtime translation requests.
- **Team Collaboration (4-Role RBAC)**: Multi-user accounts with **Administrator / Operations / Development / Read-only** roles, optimistic concurrency checks, and self-disable protection. The first registered account becomes the local admin and automatically closes public registration.
- **18 Enabled Community Modules**: **Live dashboard, On-call schedule, Log monitoring, File manager, Script library, Scheduled tasks, Knowledge base, Config backups (unlimited self-provided storage), 8-tab WAF management, and multi-endpoint / local keyless AI routing**.
- **Offline Ready, Zero Heartbeats**: Works fully offline with no mandatory activation, periodic pings, or inventory uploads. Voluntary free registration is available in **Plans & license**.

> **Upgrading from 0.4.0**: R34 uses a new unified schema and first-admin registration flow. Back up existing data first and initialize R34 with a **fresh Docker volume**. See [Upgrade Notes](docs/GUIDE.en.md#upgrades-and-rollback).

---

## Community Edition Modules

This repository ships the full open-source code for these **18 modules across 7 groups** (free forever, up to **30 separately registered assets**):

| Group | Module | Community Capabilities |
| --- | --- | --- |
| **Overview** | Overview | Fleet health, active alerts, quick shortcuts, and platform summary |
| **Assets & access** | Hosts | Linux (SSH key) metrics & live checks; TCP availability & latency checks for Windows, databases, and network devices |
| | Web terminal | Interactive xterm.js SSH terminal in browser (ES2022 build guard; keystrokes and outputs are not recorded) |
| | File manager | Browse, preview, edit, upload, and download remote files |
| | Config backups | Archive and back up console/configuration data on self-provided storage with no software quota |
| **Monitoring & on-call** | Monitoring | CPU, memory, disk, network, and GPU charts, threshold rules, alert queue, and recipient mapping |
| | Log monitoring | Log path watching with keyword/regex rules and hit history |
| | On-call schedule | Rotations, overrides, contacts, and shift reminders |
| | Live dashboard | Fleet status wallboard optimized for desktop and mobile viewports |
| **Jobs & releases** | Script library | Reusable scripts, categories, and risk-level pre-check (paired with scheduled-task approvals) |
| | Scheduled tasks | Cron scheduling routed through the `read / change / danger` risk engine and hard-block rules |
| **Security & audit** | Security center | Event search, host correlation, resolution notes, and offline `ip2region` IPv4 geolocation |
| | Web firewall | 8 tabs: Overview & sites, CC limiting, DDoS limiting, basic rules, advanced rules, IP denylist, IP allowlist, attack events |
| | Audit log | Searchable history of logins, asset changes, terminal connects, policy edits, and AI calls |
| **AI operations** | AI console | Bring your own OpenAI-compatible API, local keyless Ollama/vLLM endpoint, or Jinyuan AI Gateway with planner/worker routing |
| | Knowledge base | Built-in and custom runbooks with offline TF-IDF search (no vector DB required) |
| **Administration** | User Management | Admin, Ops, Dev, and Read-only RBAC with revision locking and self-protection |
| | System settings | Alert notifications (Feishu, WeCom, DingTalk with signing, auto-retry & manual resend), on-call contacts, models & routing, AI services, Expert support (6 quote categories), Plans & license |

---

## Editions & Pricing

| Edition | Registered Assets | Software | Expert Support |
| --- | --- | --- | --- |
| **Community · this repo** | Up to 30 | **Free forever** | Quoted per request |
| **Professional** | 100 | CNY 1,980 / year | Quoted per request |
| **Enterprise** | 500 | CNY 4,980 / year | Priority response, quoted per request |
| **Custom** | Unlimited (by contract) | Contact sales | By agreement |

Each separately registered server, database instance, or network device counts as one asset. Restore points do not count toward asset limits. Models, SMS, and storage are billed separately. Commercial editions ship as separate signed packages—**their source code is not included in this repository**.

[Full 80-item edition matrix](VERSIONS.en.md)

---

## Docker Quick Start

Prerequisites: Linux, macOS, or Windows WSL with Git, Docker, and Docker Compose **v2.20+**.

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh
```

1. Open [http://127.0.0.1:8180/](http://127.0.0.1:8180/) on the deployment machine.
2. Click **Create account**. The **first registered user becomes the local administrator**, and public registration closes automatically (no default password).
3. For remote access, use an SSH tunnel or an HTTPS/WebSocket reverse proxy:
   ```sh
   ssh -N -L 8180:127.0.0.1:8180 user@server
   ```
   > **Security note**: Never expose the management port directly to the public internet over plain HTTP, and never commit keys, tokens, webhooks, or database files.

Flags: `--prebuilt` uses an existing local `frontend/dist`, and `--rollback` restores `:previous` without touching the data volume.

---

## R34 Community Screenshots

Captured from the R34 Community Edition UI using isolated demo fixtures.

### Overview (`中文` / `EN`)

![AibotOps Community R34 Overview (Chinese)](docs/images/r34-dashboard-zh.png)

![AibotOps Community R34 Overview (English)](docs/images/r34-dashboard-en.png)

### Hosts, Monitoring & Live Dashboard

![Hosts](docs/images/r34-hosts.png)

![Monitoring](docs/images/r34-monitor.png)

![Live dashboard](docs/images/r34-screen.png)

### Web Firewall, Script Library & Knowledge Base

![Web firewall](docs/images/r34-waf.png)

![Script library](docs/images/r34-scripts.png)

![Knowledge base](docs/images/r34-kb.png)

### User Management, Model Routing & Expert Support

![User Management](docs/images/r34-users.png)

![Models and routing](docs/images/r34-settings-models.png)

![Expert support](docs/images/r34-expert.png)

### License Preview & AI Gateway Billing (English UI)

![Community license preview (English)](docs/images/r34-license-en.png)

![AI gateway sample billing and CNY pricing (English)](docs/images/r34-gateway-en.png)

---

## Commercial Edition Extensions (Pro / Enterprise)

Available in the separate commercial packages ([compare all 80 items](VERSIONS.en.md)):

- **Cross-network jobs (JyRelay)**: Managed Linux/Windows hosts connect outbound to a relay to receive approved jobs—no public IP or inbound management port required.
- **Native protocol checks**: Windows (RDP / WinRM / PowerShell), databases (MySQL / MariaDB / PostgreSQL / Oracle / SQL Server / Redis), network devices (SNMP v2c / SSH CLI), and CSV import/export.
- **Team workflows & automation**: Batch job approvals, canary/staged rollouts with pause-on-failure, controlled change orders & freeze-window governance, automated remediation with re-verification, vulnerability scans & advice, service checks, business metrics, terminal replay, and PDF reports.
- **R39–R65 Commercial Workbenches (27 modules)**: Network config snapshots & drift detection, on-call incident lifecycle & redacted handoff, SSL/TLS certificate inventory & SLO error budgets, controlled change orders & freeze windows, capacity forecasting & warranty lifecycle, multi-host site/proxy orchestration (Baota / 1Panel / OpenResty / Nginx), 5-engine database hot backups & sandbox restore drills, Docker/systemd & K8s/K3s workload checks, MLPS 2.0 / CIS / TLS compliance baselines with submission-ready reply export, parameterized SOP runbooks, slow SQL fingerprinting & lock trees, middleware/MQ/JVM diagnostics, privileged SSH key fingerprint & port baselines, log template clustering & PII leak audit, customer SLA reconciliation reports, batch dead-man switches & crontab jitter governance, blameless postmortems (COE) & CAPA closure, SBOM supply-chain & zero-day exposure triage, FinOps cost & idle governance, DR failover drills (RTO/RPO), web file integrity monitoring (FIM) & hijack triage, alert storm noise reduction & escalation routing, zero-standing-privilege (JIT) access & post-use audits, golden config templates & parameter drift governance, tamper-evident SHA-256 log hash chains & stream continuity, and credential lifecycle & rotation governance.
- **Escalation & extra channels**: Adds SMTP email, generic JSON webhooks, Alibaba/Tencent Cloud SMS, and unacknowledged-alert escalation alongside Feishu, WeCom, and DingTalk.
- **Enterprise governance & HA**: Multi-tenant isolation, per-tenant AI token quotas, authorized subnet discovery, white-labeling, dual-instance HA failover, and PostgreSQL 16 offsite DR drills.

![Enterprise overview demo](docs/images/enterprise-overview.png)

---

## Registration & Expert Support

- **Optional Community License**: In **System settings → Plans & license**, review the [User agreement](frontend/src/components/terms.txt) and [Privacy notice](frontend/src/components/privacy.txt), then optionally click **Get Community license** for offline verification. Skipping, offline use, or withdrawing never disables features.
- **Expert Support**: Built into **System settings → Platform & services → Expert support** with 6 redacted quote templates (troubleshooting, hardening, backup & recovery, deployment & migration, database tuning, network & system maintenance). Copy and send manually via Feishu support on `www.jyops.cn`—no auto-orders, auto-billing, or remote access.

---

## Development & Verification

### Automated Smoke Test

Runs in an isolated temporary directory without live SSH or external databases—verifying commercial module exclusion, first-admin registration & lockout, the 18-module matrix, 4-role RBAC, notification redaction, approval scoping, and the 29+2 concurrent 30-asset cap:

```sh
python3 test_smoke.py
```

### Frontend Build

```sh
cd frontend
npm ci
npm run build
```

> Keep `build.target: 'es2022'` in `vite.config.ts` to preserve xterm.js 6.0.0 closures.

### Maintenance & Rollback

- Persistent data lives in the Docker volume `store` (mounted at `/app/backend/data`). Always back up the database and encryption key before upgrading.
- Upgrade with `git pull --ff-only && sh scripts/start.sh`. Roll back with `sh scripts/start.sh --rollback`.

[Setup Guide](docs/GUIDE.en.md) · [Docker Smoke Workflow](.github/workflows/docker-smoke.yml) · [Issues](https://github.com/whatmryang/AibotOps-Community/issues)

---

## License

Code in this repository is licensed under [Apache-2.0](LICENSE). Third-party notices (`ip2region`, `lucide-icons`, `vue`, `@xterm/xterm`, etc.) are listed in [NOTICE](NOTICE). Professional and Enterprise are licensed separately under commercial terms. [Pricing & support](VERSIONS.en.md) · [Contact JYOps](https://www.jyops.cn/en/products.html#aibotops)
