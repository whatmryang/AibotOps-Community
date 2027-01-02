# AibotOps Community Setup & Operations Guide (R50 / V1.4.0)

[Back to README](../README.en.md) · [简体中文](GUIDE.md) · [Edition Matrix](../VERSIONS.en.md) · [Live Demo](https://ops.jyops.cn/)

## 1. Docker Quick Start

Prerequisites: Git, Docker, and Docker Compose **v2.20+** on Linux, macOS, or Windows WSL.

```sh
git clone --depth 1 https://github.com/whatmryang/AibotOps-Community.git
cd AibotOps-Community
sh scripts/start.sh
```

Options:
- `--prebuilt`: Reuse an already built `frontend/dist` instead of running `npm ci` inside Docker.
- `--rollback`: Switch back to `:previous` without modifying the data volume.

By default, the console binds to `127.0.0.1:8180` (override with `CE_PORT`). Use an SSH tunnel for remote access:

```sh
ssh -N -L 8180:127.0.0.1:8180 user@server
```

Before exposing to a team, place it behind an HTTPS/WebSocket reverse proxy (Nginx, Caddy, etc.).

## 2. First-Time Setup & 4-Role RBAC

R34 removes the legacy `CE_ADMIN_SECRET` `.env` login:

1. Open [http://127.0.0.1:8180/](http://127.0.0.1:8180/) in a controlled network.
2. Click **Create account**. The **first registered user automatically becomes the local administrator**.
3. Public registration closes immediately after the first admin is created (no default password).
4. Manage team members under **User Management** with **Administrator / Operations / Development / Read-only** permissions.

## 3. Chinese / English Switching

- **Login page**: Click **`EN` / `中文`** in the top-right corner; filled credentials stay intact.
- **Console**: Toggle language directly from the top bar without reloading.
- **Persistence**: Guest login preferences and per-user preferences are stored separately in browser `localStorage` with zero server telemetry.

## 4. Key System Settings

1. **Alert notifications**: Configure Feishu, WeCom, and DingTalk webhooks (signing supported for Feishu/DingTalk), map recipients to alert rules, inspect failed deliveries (auto-retry at 1 / 5 / 15 min), and trigger manual resends.
2. **On-call contacts**: Manage shift contact info paired with **On-call schedule**.
3. **Models & routing**: Add multiple OpenAI-compatible endpoints or local keyless **Ollama / vLLM / Xinference** endpoints, and route `planner` and `worker` tasks independently.
4. **AI services**: View options for own API, local models, or Jinyuan AI Gateway (do not make payments before official redemption opens).
5. **Expert support**: Generate redacted quote drafts across 6 maintenance categories and send manually via Feishu support on `www.jyops.cn`.
6. **Plans & license**: Review the [User agreement](../frontend/src/components/terms.txt) and [Privacy notice](../frontend/src/components/privacy.txt) and optionally claim a free offline-verified Community license.

## 5. Security & Backup

- Script and scheduled-task execution pass through the `read / change / danger` risk engine; dangerous commands are hard-blocked with HTTP `403`.
- The container runs as non-root `UID 10001` with `read_only: true`, `cap_drop: ALL`, and `no-new-privileges:true`.
- Persistent data resides in the `store` volume (`/app/backend/data`: `aibotops.db`, `master.key`, `jwt.key`). **Back up this entire volume before upgrading or migrating.**

## 6. Upgrades & Rollback

### Updating within R34

```sh
git pull --ff-only
sh scripts/start.sh
```

Rollback to the previous local image if needed:

```sh
sh scripts/start.sh --rollback
```

### Migrating from Legacy 0.4.0

R34 uses a unified database schema and RBAC auth flow incompatible with legacy `0.4.0`. **Do not mount an old `0.4.0` volume directly into R34**:

1. Export and safely back up your legacy inventory, backup archives, and `backup.key`.
2. Launch R34 with a fresh directory and Docker volume and register the first administrator.
3. Re-add hosts, webhooks, and model endpoints, verify metrics and Web SSH, and only then retire the old instance.

## 7. Smoke Test & Frontend Build

Run the isolated local smoke test:

```sh
python3 test_smoke.py
```

Build the frontend locally (keep `build.target: 'es2022'` in `vite.config.ts` for xterm.js 6.0.0 compatibility):

```sh
cd frontend
npm ci
npm run build
```
