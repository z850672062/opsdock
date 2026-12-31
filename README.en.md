# OpsDock

**English** | [简体中文](README.md)

> Dock all your scattered ops platforms, tools and devices into one workbench.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Status](https://img.shields.io/badge/v1.3.5-brightgreen)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-42b883?logo=vue.js&logoColor=white)

Repository: <https://github.com/z850672062/opsdock>

![OpsDock — dock all your scattered ops platforms, tools and devices into one workbench](docs/assets/readme-hero.png)

OpsDock ("运维码头") is an **open-source, self-hosted, all-in-one operations workbench** for individuals and small teams. One interface for platform link navigation, handy tools, network topology maps, network device command generation, one-click inspection, network device config backup, an AI assistant that operates the system through tool calls, and a local-tool launcher with Ctrl+K quick launch.

- Chinese UI (V1) · one-command Docker deployment · all data stays on your own machine · MIT licensed
- Docs: [`docs/PRD.md`](docs/PRD.md) (PRD, Chinese), [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) (deployment / backup & restore / reverse proxy / FAQ, Chinese), [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md) (V1 acceptance checklist, Chinese)

## Screenshots

Real app interface: Toolbox (`/tools`) · Subnet / CIDR calculator, computed locally in the browser.

![OpsDock real app interface: Toolbox · Subnet / CIDR calculator](docs/assets/readme-frontend-toolbox.png)

## Roadmap

| Milestone | Scope | Status |
| --- | --- | --- |
| M1 Foundation & Navigation | Auth / settings / audit, link navigation, bookmark import & export, toolbox (built-in tools + custom links) | ✅ Done (v0.1.0) |
| M2 Command Generator | Template library, parameter forms, commented configs, AI fallback | ✅ Done (v0.2.0; AI fallback arrives with M5) |
| M3 Network Topology | Drag-and-drop canvas, inspection status overlay, topology → config generation | ✅ Done (v0.3.0) |
| M4 One-click Inspection | URL / port / SSH / SNMP inspection, scheduled tasks, HTML & Excel reports | ✅ Done (v0.4.0; Webhook notifications and other P1 items later) |
| M5 AI Assistant | OpenAI-compatible models, tool calling, write-operation confirmation + audit | ✅ Done (v0.5.0; MCP, AI inspection summary and other P1 items later) |
| M6 Release Polish | Backup, acceptance checklist, deployment docs, v1.0.0 | ✅ Done (v1.0.0) |
| Local tools / Quick launch | Local app cards, tool management, Windows launcher agent, Ctrl+K quick launch | ✅ Done (v1.3.0) |
| Config Backup | Read-only SSH config pull for Huawei / H3C / Cisco / Ruijie, manual upload for Sangfor AC, groups & version retention, topology import | ✅ Done |

## Quick Start (Docker)

```bash
git clone https://github.com/z850672062/opsdock.git
cd opsdock

# 1. Prepare the data directory (the first launch walks you through setting an admin passcode)
cp .env.example .env        # optional: timezone, port, master secret, etc.

# 2. Build and start (the first build takes a few minutes)
docker compose up -d --build

# 3. Open in your browser
#    http://localhost:8080
#    Port 8080 in use? Add OPSDOCK_HOST_PORT=18080 to .env, run `docker compose up -d`,
#    then open http://localhost:18080
```

- The first visit asks you to **initialize an administrator passcode** (at least 6 characters).
- Data lives in `./data` (SQLite database, uploaded icons, cache and backups).
- On Windows Docker Desktop, if `database is locked` keeps appearing, migrate `./data` to a Docker named volume as described in the [deployment FAQ](docs/DEPLOYMENT.md#9-常见问题).
- To change configuration, edit `.env` and run `docker compose up -d`; see [`.env.example`](.env.example) for all variables.

### Slow networks / registry mirrors (common in mainland China)

- Check Docker Desktop → Settings → Resources → Proxies: disable an unusable proxy or point it to a working local one; or add `registry-mirrors` under Docker Engine settings.
- Or switch base images and package registries to local mirrors: copy `.env.example` to `.env`, uncomment the last "build network options" lines, then run `docker compose up -d --build`.
- If `docker pull hello-world` works but `docker compose up --build` fails with `failed to fetch anonymous token ... auth.docker.io` (BuildKit is not using the proxy): pre-pull the base images `docker pull node:22-alpine` and `docker pull python:3.12-slim`, configure npm / pip mirrors in `.env`, then rebuild.

> For production use, set a long random `OPSDOCK_SECRET_KEY` explicitly and back it up separately; when empty, the app generates `data/secret.key`. Losing the master key makes encrypted credentials unrecoverable.
> OpsDock is designed for intranet / self-hosted use. For access beyond your LAN, put it behind Nginx / Caddy with HTTPS.

### Development mode (without Docker)

```bash
# Backend (Python 3.10+, 3.12 recommended)
cd backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8080

# Frontend (another terminal, Node 20+)
cd frontend
npm install
npm run dev        # http://localhost:5173 , /api proxied to :8080
```

## M1 — Navigation & Foundation

### Link navigation (`/`)
- Two-level categories: create / rename / reorder / delete (links fall back to "Uncategorized")
- Link CRUD: name, URL, separate internal / external URLs, description, tags, category, pin, icon (auto favicon / custom URL / upload / letter fallback)
- Search (name / URL / description / tags; press `/` to focus), filter by category / tag
- Recent visits and click statistics, pinned section
- Status dot showing the latest inspection result (wired in M4)
- Drag-and-drop ordering and moving links across categories
- Browser bookmark HTML import (preview, de-duplicate, create categories from folders), JSON import / export
- Top-bar "Internal / External" mode switch (remembered in the browser)

### Toolbox (`/tools`)
17+ built-in tools (local calculations never leave the browser):

- Network math: subnet / CIDR calculator, VLSM split, base conversion, mask / prefix conversion
- Network queries (server-side): DNS lookup, TCP port check, SSL certificate viewer, HTTP headers check
- Encoding / formatting: JSON format & validate, text diff, Base64 / URL codec, timestamp conversion, regex tester, hashes (MD5 / SHA-1 / SHA-256), JWT decoder, UUID / password generator
- Ops cheat sheets: Cron expression parser & next runs, common ports reference
- Custom external tool links: add / edit / delete / open

### System
- Initial admin passcode, login / logout / change passcode, login rate limiting (5 failures / 5 minutes)
- Settings: site name, timezone, theme (light / dark / system); data backup download (zip)
- Audit log: logins, link / category writes, imports, settings changes, backups; filterable and paginated
- Health endpoint: `GET /api/v1/health`

> All six core modules (link navigation, toolbox, command generator, network topology, inspection, AI assistant) are available, plus the new config backup module; MCP Server, Webhook notifications, AI inspection summaries and other P1 items will follow.

## M2 — Command Generator (`/commands`)

- 36 built-in templates: Huawei VRP, H3C Comware V7, Cisco IOS/IOS-XE, Ruijie RGOS × 9 common scenarios (create / delete VLAN, access, trunk, interface description & shutdown, VLANIF / SVI gateway, LACP aggregation, static / default route, show & save commands)
- Library: keyword search (e.g. `vlan`, `trunk`, `聚合`, `静态路由`, `save`), vendor / category filters
- Schema-driven forms: text / number / select / switch / port list / VLAN list / IPv4 with server-side validation (VLAN 1–4094, IP format, regex, ranges)
- Port / VLAN helpers: `GE0/0/1-4,6` ranges expand automatically; VLAN lists are compacted per vendor (`10 20 30 to 32` / `10,20,30-32`)
- Output: switch between annotated (with explanations) and clean command-only versions (comment lines stripped), one-click copy
- Risk hints: medium / high risk banners; high-risk templates require a "I have verified" checkbox before copying
- History: template / params / output recorded; refill parameters and regenerate; clear history
- Template management: custom template CRUD, disable / clone built-in templates, JSON / YAML import & export
- Generates text only — never connects to or pushes to devices; AI fallback entry is reserved for M5
- Template sources live in `templates/commands/*.yaml`; contributions welcome (include `examples` — tests render every one)

## M3 — Network Topology (`/topology`)

- Multiple topologies: list with SVG thumbnails, node / edge counts, version and updated time; create blank / campus sample / data center sample; duplicate, delete, JSON import & export
- Canvas editor (self-drawn SVG, no extra graph library dependency):
  - Add nodes of 13 types (router / switch / firewall / server / storage NAS / terminal / wireless AP / IP phone / camera / printer / UPS / cloud / custom — outline icons plus a legend at the bottom-left), drag to move (multi-select supported)
  - Drag from the four handles on a node edge to create links; multiple links between the same pair are offset automatically
  - Mouse-wheel zoom, drag empty space to pan, fit to view
  - Shift + drag to box-select, Shift + click to multi-select, Ctrl+C / Ctrl+V copy-paste, Delete to remove, Ctrl+Z / Ctrl+Y undo-redo (40 steps)
- Node properties: name, type, vendor, model, management IP, linked platform link, tags, notes; quick actions: open linked page, copy IP, generate config
- **Double-click a node** to rename the device inline (Enter / blur saves, Esc cancels; the input stays aligned with the node after zooming and does not shift the layout)
- Edge properties: local / peer interface, bandwidth, aggregation group, label, description, color, thickness, dashed
- Auto-save (1.2 s debounce) + explicit save + status hint; optimistic locking on version with conflict prompt ("reload / overwrite remote")
- Status overlay: node status dot colored by the inspection result of its linked platform link
- Topology → config generation: select a node → choose a template filtered by vendor → management IP, interfaces collected from links and node name are prefilled on the generate page
- Topology → config backup: the "备份配置" button in the editor toolbar imports routers / switches / firewalls and Sangfor AC devices from the current topology into Config Backup (wireless APs, unsupported vendors and existing devices are skipped automatically)
- Export: topology JSON, SVG image

## M4 — One-click Inspection (`/inspection`)

- 5 target types: URL, TCP port, server (SSH), network device (SNMP), network device (SSH); tags, linked platform link (writes status back to the link status dot), enable / disable, advanced JSON config (thresholds / keywords / services / sampling interval per target)
- Credentials: SSH username + password / private key, SNMP v1 / v2c, SNMPv3 (SHA / MD5 + AES / DES); AES-256-GCM encrypted at rest, never shown in plaintext, cannot be deleted while referenced; "format check"
- One-click runs: all nav links / all enabled targets / by tag / selected targets; background thread pool (10 concurrent), result page polls progress; each target can be tested individually
- Inspect all nav links: the "Inspect all platforms" button on the home page checks every platform link and writes back status dots; linking a platform link when creating / editing a target auto-fills name and host / IP (extracted from the link URL for SNMP / SSH / port targets)
- Checks:
  - URL: HTTP status (2xx/3xx OK, 4xx WARN, 5xx FAIL), latency, redirects, SSL certificate days remaining, keyword assertion (contains / not contains)
  - TCP port: reachability and latency
  - Server (SSH): login, system info, CPU (/proc/stat sampling), memory, per-mount disk usage, key services, NTP sync
  - Network device (SNMP v1/v2c/v3): reachability, interface up/down, bandwidth utilization and error / discard delta sampling, CPU / memory / temperature for Huawei / H3C / Cisco (vendor MIBs)
  - Network device (SSH): version / uptime, interface brief, CPU / memory (vendor command parsing, auto vendor detection)
- Results: grouped by target with status badges, messages and durations; "abnormal only" filter; auto-refresh while running
- Expandable results: click any check row to see the full error / explanation and metrics JSON; target headers show the address with an "Open link" button to verify in a new tab
- Host services: when a URL / port target uses `localhost` / `127.0.0.1` and fails inside the container, OpsDock retries via `host.docker.internal` (Docker Desktop); the browser "Open link" button still uses the original URL
- Self-signed HTTPS friendly: on certificate verification failure the check retries without verification and reports a separate "SSL trust" warning; certificate expiry days also work for self-signed certs
- Reports: self-contained HTML (printable to PDF from the browser) and Excel (Summary / Details / Abnormal sheets); no credentials in reports
- Schedules: 5-field Cron, scope, enable / disable, last / next run time; in-process APScheduler; enabled jobs are restored on startup
- Status write-back: linked targets update the link status dot (OK / WARN / FAIL) and checked time, reflected on the home page and topology status overlay

> Known limitations: Webhook notifications, trend charts, optical power / asset serials, config-baseline diff and AI inspection summaries are planned (P1+ in the PRD). SSH / SNMP parsing targets common vendor outputs and has not been verified on real hardware yet — feedback welcome.

## Config Backup (`/config-backups`)

- New "配置备份" page in the top navigation, plus a shortcut from the topology editor; v1 focuses on three things: **pull configs, show which device failed and why, and keep downloadable historical versions**
- Two backup modes:
  - **SSH automatic backup**: Huawei, H3C, Cisco and Ruijie routers / switches / firewalls; disables paging and runs read-only commands such as `display current-configuration` / `show running-config`; never pushes or changes device configuration
  - **Manual upload**: for devices such as Sangfor AC where config is exported from the web UI; export the file, then click "上传配置" on that device row and choose the file
- Credentials: a read-only password or an SSH key pair generated in the UI (Ed25519 / RSA 4096; copy public key and fingerprint, or download the private key); secrets reuse the existing credential store with AES-256-GCM encryption at rest and are never displayed in plaintext; configure the public key or account as a read-only admin on the device
- Devices & groups: name, group, protocol, vendor, type, model, management address, SSH port, read-only credential, notes, enabled; filter by group, search, batch-backup selected devices or back up all bound SSH devices
- Topology import: "备份配置" in the topology editor detects Huawei / H3C / Cisco / Ruijie routers, switches and firewalls as SSH devices (management IP prefilled) and Sangfor AC as upload devices; optional group selection; idempotent (existing devices skipped) with per-node skip reasons; wireless APs, custom nodes and unsupported vendors are reported as skipped
- Runs & version retention:
  - Device list shows each device's latest status, failure reason and version count; the runs tab shows every device's status and error message (unreachable SSH, unbound credential, auth failure, command timeout, ...)
  - Each snapshot records time, size, SHA-256 and source; download a single version or export all backups as one ZIP with `manifest.json` for offline archiving
  - Identical content is not stored as a new version; each device keeps the latest **30 changed versions within 90 days**, and the **latest version is always kept**; manual uploads are deduplicated by content too
- Security & scope:
  - **Config files are stored in plaintext under the data volume's `config-backups/` directory** (no at-rest encryption in v1; the page also shows this notice); exported ZIPs contain plaintext configs too — protect the server and archive ZIPs offline regularly
  - Thin wireless APs / unreachable management AC are not covered in v1; Sangfor AC uses manual upload
  - SSH backups run inside the container, so the OpsDock host must be able to reach device management IPs; vendor commands follow common firmware outputs and were tested against a mock SSH server — feedback from real devices is welcome

## M5 — AI Assistant (`/ai`)

- Model services (OpenAI-compatible): add multiple services (base_url / API key / model / timeout / default), with an "OpenCode subscription" preset entry; API keys are stored encrypted and only shown as "set"; "Test connection" calls `/models` and lists available models; model can be switched per conversation
- Chat UI: multiple conversations (new / rename / delete), streaming output, Markdown with code blocks (one-click copy), stop generation, local persistence
- Tool calling (18 tools: 10 read-only + 8 write operations):
  - Read-only (executed directly): search / get links, external tool links, search command templates and render a template, list topologies and nodes, list inspection targets / runs / abnormal results
  - Write operations (always confirmed): create / update / delete links, create / rename / delete categories, trigger inspection, save command template
- Write confirmation: the AI proposes an action → confirmation card (tool name, arguments, backend-generated summary, risk level) → user clicks Confirm / Cancel → executes and continues the conversation; cancelling returns "cancelled_by_user" to the model; pending confirmations expire after 10 minutes; an action cannot be executed twice; multiple write calls in one reply are confirmed one by one
- Audit: every confirm / cancel is written to the audit log (`ai.tool_call`: tool, arguments, confirmer, time, result)
- Safety: credentials and API keys never enter the model context; tool results are truncated to 8 KB and treated as data, not instructions (prompt-injection mitigation); the system prompt requires tool-backed facts, confirmation for writes, and never claims commands were pushed to devices
- Command fallback generation: an "AI fallback" entry on the command generator / template page — choose a vendor and describe the requirement → annotated config with a prominent "AI generated, verify before use" notice → copy code-block commands or "Save as template" (creates a custom template editable in template management); recorded in command history (`source=ai`)
- If a model does not support tool calling (Function Calling), a clear message is shown
- v1.2.0 conversation workspace enhancements (inspired by [pi-web](https://github.com/agegr/pi-web)):
  - Conversation search (title / message content), rename, export as Markdown / JSON
  - Branching: "Branch" from an assistant message creates a standalone conversation; "Edit & branch" on a user message creates a branch and re-asks with the edited content
  - Regenerate the last assistant reply
  - `#` references: type `#` to pick other conversations (up to 3) as background context (truncated and marked as reference data)
  - Context compaction: older messages are summarised by the model into a summary card, recent messages are kept
  - Token usage: per-reply token usage (provider `usage` when available, otherwise estimated); header shows context usage and message count

## Local Tools & Quick Launch (`/launchpad`, `Ctrl+K`)

- **Local tool card wall `/launchpad`**: tools grouped by category (seeded examples: CrystalDiskInfo, CrystalDiskMark, AIDA64 Extreme, Wireshark); one click launches the tool **on the computer you are using**; search, category filter, pin, disable, launch count and last-launched time
- **Managed in the web UI**: name / category / emoji icon / type (executable, folder, URL) / path (supports `%ProgramFiles%` env vars) / arguments / working directory / run as administrator (UAC prompt) / description; "add presets" button
- **Local launcher agent (Windows PowerShell, green script, no dependencies)**: browsers cannot run exe directly — the agent listens only on `127.0.0.1:18765`, validates a token on every request and launches only configured paths; tray icon, auto-start at logon, one-command uninstall; the UI provides a zip download, token copy, install command copy and token rotation
- **One agent per teammate**: each person installs the agent on their own PC; clicking a card in the shared OpsDock opens the software on the clicker's own machine
- **Ctrl+K quick launch**: press `Ctrl+K` on any page (or click "搜索" in the top bar) to search local tools and navigation links together — ↑↓ to select, Enter to launch/open, Esc to close
- **URL-type tools need no agent**: they open directly in a new browser tab
- **Audit**: every launch / failure is logged (`launchpad.launch` with tool, path, result)

## Tech Stack

- Frontend: Vue 3 + TypeScript + Vite + Pinia + Vue Router + Naive UI
- Backend: Python 3.12 + FastAPI + SQLAlchemy 2 + Pydantic v2 + SQLite (WAL, default); `DATABASE_URL` switches to MySQL / PostgreSQL (MySQL recommended on Docker Desktop / Windows — see deployment docs)
- Deployment: Docker multi-stage build, a single container serves the SPA and `/api`

## Project Structure

```
opsdock/
├── backend/                 # FastAPI backend
│   ├── app/
│   │   ├── routers/         # auth / links / tools / commands / topology / inspection / config_backup / settings / audit / system
│   │   ├── services/        # bookmarks, command rendering, inspection engine, config backup engine, scheduler, reports, crypto
│   │   ├── models.py        # SQLAlchemy models
│   │   ├── schemas.py       # Pydantic schemas
│   │   ├── security.py      # password hashing, session tokens
│   │   └── main.py          # app entry + static hosting
│   └── tests/               # pytest
├── frontend/                # Vue 3 SPA
│   └── src/{views,tools,components,layouts,stores,api,utils}
├── templates/commands/      # built-in command templates (YAML, one file per vendor)
├── launcher/                # Windows local launcher agent (PowerShell scripts: install / tray agent / uninstall)
├── docs/PRD.md              # product requirements document (Chinese)
├── Dockerfile / docker-compose.yml
├── LICENSE (MIT) · THIRD_PARTY_NOTICES.md · CONTRIBUTING.md · SECURITY.md · CHANGELOG.md
```

## Documentation

- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): deployment, environment variables, backup & restore, MySQL usage, upgrades, Nginx / Caddy reverse proxy (SSE-ready), FAQ (Chinese)
- [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md): V1.0 acceptance checklist and known limitations (Chinese)
- [`docs/PRD.md`](docs/PRD.md): product requirements document (Chinese)
- [`templates/commands/README.md`](templates/commands/README.md): command template schema and contribution guide (Chinese)
- [`CHANGELOG.md`](CHANGELOG.md): release notes

## Contributing

Issues and PRs are welcome! Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md) first.
Check that any new dependency's license is compatible with MIT and update [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE) © 2026 z850672062

**English** | [简体中文](README.md)
