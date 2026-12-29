<p align="center">
  <img src="assets/bridge-logo.png" alt="Zalo Personal → ChatGPT Dot Bridge" width="144" height="144">
</p>

<h1 align="center">Zalo Personal → ChatGPT Dot Bridge</h1>

<p align="center">
  <strong>Turn your personal Zalo inbox into a proactive AI workspace inside ChatGPT Dot — 100% local-first on your own machine.</strong>
</p>

<p align="center">
  <a href="README.md">Tiếng Việt</a> · <strong>English</strong>
</p>

<p align="center">
  <a href="https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest"><img src="https://img.shields.io/badge/Release-v3.5.2%20%7C%20Desktop%20v1.3.0-0066FF?style=for-the-badge" alt="Release v3.5.2 | Desktop v1.3.0"></a>
  <a href="https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest"><img src="https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-2ea44f?style=for-the-badge" alt="Platforms"></a>
  <a href="#41-mcp-tools-reference"><img src="https://img.shields.io/badge/MCP%20Tools-41%20(24%20Read%20%2B%2017%20Send)-7c3aed?style=for-the-badge" alt="41 MCP Tools"></a>
  <a href="SECURITY.md"><img src="https://img.shields.io/badge/Privacy-Local--First%20%26%20Kill%20Switch-111827?style=for-the-badge" alt="Local-First Privacy"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#download-desktop-app-macos--windows"><strong>Download Mac & Windows App</strong></a> ·
  <a href="#option-2-247-always-on-linux--vps-software-package-zalo-dot"><strong>VPS Linux Package (zalo-dot)</strong></a> ·
  <a href="#live-workflow-demo">Demo</a> ·
  <a href="#key-capabilities">Features</a> ·
  <a href="#41-mcp-tools-reference">41 MCP Tools</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="SECURITY.md">Security</a>
</p>

---

## Download Desktop App (macOS & Windows)

No VPS required. No Python or Node.js installation. No terminal commands. **Install, scan your Zalo QR code, and connect ChatGPT Dot in 3 clicks.**

| Platform | Recommended Package | Direct Download (`Desktop v1.3.0`) | Notes |
| --- | --- | --- | --- |
| **macOS (Apple Silicon M1/M2/M3/M4)** | `.dmg` Installer | [**Download Zalo-Dot-1.3.0-macOS-arm64.dmg**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-1.3.0-macOS-arm64.dmg) | Drag to **Applications** ([`.zip` archive](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-1.3.0-macOS-arm64.zip)) |
| **Windows 10 / 11 (64-bit)** | 1-Click Installer | [**Download Zalo-Dot-Setup-1.3.0-Windows-x64.exe**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-Setup-1.3.0-Windows-x64.exe) | Creates Desktop shortcut & auto-starts |
| **Windows 10 / 11 (Portable)** | Zero-Install Executable | [**Download Zalo-Dot-Portable-1.3.0-Windows-x64.exe**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-Portable-1.3.0-Windows-x64.exe) | Run directly without installing |
| **File Integrity** | SHA-256 Checksums | [**SHA256SUMS.txt**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/SHA256SUMS.txt) | View all assets on [GitHub Releases](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest) |

> Step-by-step desktop guide (Vietnamese): [desktop/HUONG_DAN_SU_DUNG.md](desktop/HUONG_DAN_SU_DUNG.md).

---

## Live Workflow Demo

<p align="center">
  <img src="assets/dot-workflow-demo.gif" alt="DOT finds messages needing a reply, tracks who you are waiting on, and prepares an approval-gated draft">
</p>

*Synthetic local demo: DOT surfaces messages awaiting your reply, highlights who you are waiting on, pulls context, and saves a reply draft in **Pending Approval** — nothing is sent without your confirmation.*

---

## Why Zalo Personal → ChatGPT Dot Bridge?

Work on Zalo is scattered across direct chats, noisy project groups, and Zalo Official Accounts. Commitments get buried, follow-ups slip through the cracks, and finding an older PDF or photo wastes time every day.

**Zalo Personal → ChatGPT Dot Bridge** connects your personal Zalo account to **ChatGPT Dot** via the open **Model Context Protocol (MCP)**:

- **Never miss a follow-up:** Ask Dot *"What Zalo messages need my reply today, and who am I waiting on?"* — group chatter is filtered out automatically using `@mention` awareness, and replies you send from your phone update the queue automatically (`selfListen`).
- **Drafts that sound like you:** Dot learns exclusively from your own messages (`origin='human_self'`, never AI-sent or forwarded text), reads attached images/PDFs/DOCX files, and prepares versioned drafts for your one-tap approval.
- **Works from mobile & desktop anywhere:** Keep the Desktop app running in the tray (or run 24/7 on a Linux VPS) and talk to ChatGPT Dot on iOS, Android, or Web wherever you are.
- **Strictly Local-First & Guarded:** Your SQLite message store and media files stay **100% on your own machine/server**, never on a third-party SaaS database. Sending is protected by an instant **Kill Switch** (OFF by default).

---

## Key Capabilities

| Area | What You Get |
| --- | --- |
| **Standalone Desktop App (`v1.3.0`)** | Bundles Node 22 + Python 3.12 + `cloudflared` + full 41 MCP tools (`Bridge v3.5.2`) inside macOS & Windows installers. 3-step Simple Mode UI, 1-click `Zalo-Dot-ChatGPT-Plugin.zip` exporter, and free permanent HTTPS URL via **Tailscale Funnel**. |
| **Linux / VPS Software Package (`zalo-dot` CLI + `.deb` / `.tar.gz`)** | One-command Ubuntu/Debian installer (auto-installs Node 22, Python Pillow, JXL/Poppler/FFmpeg, all 4 256-bit tokens, 8 systemd services + maintenance timer, and `PORTAL_PUBLIC_URL`). Full lifecycle CLI via `/usr/local/bin/zalo-dot` (`doctor`, `mode`, `kill-switch`, `tunnel`, `doorbell`, `export-plugin`, `backup`, `upgrade`). |
| **Action Queue & Smart Group Triage** | Separates live events from synced history; splits `waiting_for_me` vs `waiting_for_them`; ignores group messages tagging other people; auto-updates when you reply from your phone (`selfListen`). |
| **Zalo Official Account (OA) & Unread** | Automatically resolves and tags Zalo OAs (`getMiniProfiles`, `oa_hook`), exposes `zalo_list_oas` and live Zalo unread marks (`zalo_list_unread`), and supports direct OA replies. |
| **Full-Text Search & Media Reader** | SQLite FTS5 search across keywords, contacts, groups, and OAs; JXL → JPG decoding; text extraction from PDF, DOCX, TXT, CSV, JSON, Markdown; **automatic JPEG page rendering for scanned PDFs**; full original PDF/Excel CDN fetch (`.dlfl.vn`, `.zalo.cloud`); private `/m/<id>` HTTP Range media viewer & anti-bloat `maintenance.py`. |
| **Voice-Matched Drafting, Safe Sending & Recall** | Pure `human_self` style samples, versioned drafts, `idempotency_key` deduplication + send receipt state machine, stale-context protection (`409 context_changed`), **two-way message recall (`zalo_recall_message`) for Dot mistakes or explicit user requests**, and an instant Kill Switch. |
| **Instant Email Signal Wake (Doorbell)** | Sends fixed-text **zero-PII** email signals via Gmail/SMTP when new Zalo messages arrive to wake Dot immediately, with 3s coalescing, 8 exponential retries, and shared cursor ack (`zalo_ack_live_page`). |
| **Resilient Sync Engine v2** | Per-thread watermarks, delta sync, adaptive batching against WebSocket `1006` drops, pause/resume, and live ETA. |

---

## Choose Your Setup

### Option 1 (Recommended): Zalo Dot Desktop App (macOS & Windows)

Best for **everyone** who wants a 2-minute setup with zero command line or VPS:

1. **Install the app:** Download the [macOS `.dmg` or Windows `Setup.exe` / `Portable.exe`](#download-desktop-app-macos--windows) and launch **Zalo Dot**.
2. **Sign in to Zalo:** Click **Show Zalo QR Code** and scan with the Zalo mobile app (QR stays in RAM for 90 seconds only).
3. **Connect ChatGPT Dot (3 clicks):**
   - Click **`1. Export ChatGPT Plugin`** → generates `Zalo-Dot-ChatGPT-Plugin.zip` with your private encrypted tunnel embedded.
   - Click **`2. Open ChatGPT Plugin Settings`** → upload the `.zip`.
   - Click **`3. Copy Activation Prompt`** → paste into your ChatGPT Dot chat.
4. *(Optional & Free)* Enable **Tailscale Funnel** right from the Home screen for a **permanent HTTPS URL** that survives reboots with zero domain or VPS costs.

### Option 2 (24/7 Always-On): Linux / VPS Software Package (`zalo-dot`)

Best for running 24/7 on Ubuntu/Debian VPS behind **Tailscale Serve** (tailnet-only), **OpenAI Secure MCP Tunnel**, and the unified `zalo-dot` CLI:

- **One-Command Install (supports both interactive wizard and non-interactive flags):**
  ```bash
  # Interactive wizard (prompts for Tailscale email, mode, and optional Tailscale install)
  curl -fsSL https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/deploy/install.sh | sudo bash

  # Or fully automated one-liner (enables live mode with all 41 MCP tools; Kill Switch stays OFF by default)
  curl -fsSL https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/deploy/install.sh | sudo bash -s -- --tailscale-login you@example.com --mode live
  ```
- **Or install from packaged `.deb` / `.tar.gz` bundles:**
  ```bash
  # Install on Ubuntu/Debian via .deb
  sudo apt install ./zalo-dot-bridge_3.5.2_all.deb
  sudo zalo-dot setup --tailscale-login you@example.com --mode live

  # Or install from .tar.gz on any systemd Linux host
  tar -xzf zalo-dot-vps-3.5.2-linux.tar.gz && cd zalo-dot-vps-3.5.2-linux
  sudo ./install.sh --tailscale-login you@example.com --mode live
  ```

<details>
<summary><strong><code>zalo-dot</code> VPS Management CLI Reference (expand)</strong></summary>

| Command | Purpose |
| --- | --- |
| `sudo zalo-dot status` | Overview of all 8 services + timer, Zalo session phase, Portal URL, Kill Switch & Doorbell |
| `sudo zalo-dot doctor` | Full diagnostic: deps, `600`/`700` permissions, loopback-only ports, Tailscale Funnel OFF, and verifies all **41 MCP tools** (`24 RO + 17 Send`) |
| `sudo zalo-dot mode <live\|eval\|status>` | Toggle live personal mode vs safe evaluation mode via systemd drop-ins |
| `sudo zalo-dot kill-switch <on\|off\|status>` | Instant live toggle of outbound Kill Switch via authenticated API (0 ms downtime) |
| `sudo zalo-dot tunnel setup-openai` | Configure & enable both OpenAI Secure MCP Tunnels (`readonly` + `send`, `chmod 600`) |
| `sudo zalo-dot doorbell setup\|on\|off\|status` | Configure Gmail/Dotmail SMTP wake signals and toggle live |
| `zalo-dot export-plugin --ro-url ... --send-url ...` | Export `Zalo-Dot-ChatGPT-Plugin.zip` (combined or `--mode split`) directly on the VPS |
| `sudo zalo-dot rotate-tokens` | Rotate all 4 256-bit tokens atomically and restart core services |
| `sudo zalo-dot backup [file.tar.gz]` | Online-safe SQLite + config + session backup (`chmod 600`) |
| `sudo zalo-dot upgrade [url\|tar.gz\|dir]` | Upgrade code cleanly while preserving 100% of DB, session, tokens, and overrides |
| `sudo zalo-dot logs [api\|bridge\|portal\|ro\|send\|tunnels\|all]` | Follow journalctl logs by service |
| `sudo zalo-dot uninstall [--purge]` | Cleanly remove services and binaries (preserves user data unless `--purge`) |

</details>

- **AI Agent A → Z Setup:** Hand [AI_AGENT_SETUP_PROMPT.md](AI_AGENT_SETUP_PROMPT.md) to your AI coding agent and verify connectivity end-to-end with [AI_AGENT_DOT_TEST_CASES.md](AI_AGENT_DOT_TEST_CASES.md).
- **Instant Gmail/Dotmail Wake (Optional):** Configure Doorbell via [docs/doorbell.md](docs/doorbell.md).

---

## Architecture & Security by Design

```mermaid
flowchart LR
    Zalo["Zalo Direct / Groups / OAs"]
    Bridge["Zalo Bridge (Node.js 22 · zca-js)"]
    API["Inbox API (Python 3.12 · SQLite WAL)"]
    Portal["Apple HIG Portal (Loopback / Tailscale Serve)"]
    MCPRO["MCP Read-Only (24 tools)"]
    MCPSend["MCP Manage & Send (17 tools · Kill Switch)"]
    Tunnel["HTTPS Tunnel (Cloudflare / Tailscale / OpenAI)"]
    Dot["ChatGPT Dot (iOS / Android / Web)"]

    Zalo -.-> Bridge
    Bridge --> API
    Portal --> API
    API --> MCPRO
    API --> MCPSend
    MCPRO --> Tunnel
    MCPSend --> Tunnel
    Tunnel --> Dot
```

- **Strict Privilege Separation (41 MCP Tools):** The read-only server (`24 tools`) has zero write/send surface, completely isolated from the write/manage/recall server (`17 tools`) governed by a default-OFF **Kill Switch** and 3-layer safety guardrails.
- **Zero Public Ports:** All core services listen strictly on `127.0.0.1` or `0600` Unix domain sockets.
- **Hardened Tunnel & Portal Proxy:** Proxied `/health` returns `404`; unauthenticated proxied `/mcp` returns `401`; 256-bit path tokens use constant-time comparison; local desktop portal rejects DNS-rebinding `Host` headers (`403`).
- **Secret & Media Hygiene:** 90s RAM-only QR codes, 20 MB official-Zalo-CDN-only media fetches, 1-click token rotation, and automatic secret redaction in logs.

Read the full threat model and hardening checklist in [SECURITY.md](SECURITY.md).

---

### Real group mentions

Resolve member IDs with `zalo_group_inspect(action="members_info", group_id=...)`. In `zalo_save_draft`, supply `mentions=[{"uid":"UID","name":"Display name"}]` with a matching visible `@Display name`. To tag the exact quoted sender, pass `quote_event_id` and `auto_mention_quoted_sender=true`. Review the returned body, UID/name list and version, approve that draft, then send with the same mention plan and the usual draft/version/context/idempotency guards. Check `mentioned_uids` in the receipt. No @All or unverified members; no silent degradation. Upgrade API, bridge and MCP together and refresh the connector schema.

## 41 MCP Tools Reference (Full `zca-js 2.4.0`: 172/174 APIs)

> Technical end-to-end verification test cases for the MCP bridge: [AI_AGENT_DOT_TEST_CASES.md](AI_AGENT_DOT_TEST_CASES.md).

<details>
<summary><strong>zalo-personal-readonly — 24 Read-Only Tools (expand)</strong></summary>

1. `zalo_inbox_status` — Connection status, verified UID, sync progress, inbox counts, and read canary.
2. `zalo_list_threads` — Threads by contact/group/OA name and stored message counts.
3. `zalo_list_inbox` — `live` (default), `unprocessed`, or `all` streams with stable cursor pagination and `compact=true`.
4. `zalo_list_action_queue` — Action items split into `waiting_for_me` (with `triage_reason`) and `waiting_for_them`.
5. `zalo_get_message_context` — Full context around a message: quoted original, surrounding messages, and direct replies.
6. `zalo_get_style_samples` — Pure owner-authored writing samples (`origin='human_self'`, excluding AI-sent and forwarded messages).
7. `zalo_sync_coverage` — Per-thread sync coverage (`live`, `sync`, `human_self`, earliest/latest timestamps).
8. `zalo_get_send_receipt` — Receipt state lookup by `idempotency_key` (`NOT_FOUND`/`PENDING`/`SENT`/`FAILED`/`UNKNOWN`).
9. `zalo_get_send_receipts_batch` — Batch lookup of up to 50 send receipts.
10. `zalo_resolve_contact` — Contact/alias lookup returning candidate lists when names collide.
11. `zalo_list_thread_profiles` — Saved relationship profiles (`category`, `notes`, ID-locked `auto_reply_allowed`).
12. `zalo_read_thread` — Thread history with `since_ts`/`until_ts` date filters and `before_id`/`after_id` pagination.
13. `zalo_get_media` — Image viewer & text extractor for PDF, DOCX, TXT, CSV, JSON, Markdown (distinguishes originals vs previews).
14. `zalo_list_friends` — Search allowed friend contacts by name.
15. `zalo_list_groups` — Search allowed group chats by name.
16. `zalo_search_messages` — SQLite FTS5 full-text search across message body, contacts, groups, and OAs.
17. `zalo_list_oas` — List and filter Zalo Official Account (OA) conversations.
18. `zalo_list_unread` — Live unread marks directly from Zalo (direct, group, and OA).
19. `zalo_get_reply_brief` — **1-call pre-reply context brief (<20ms):** returns relationship profile (`category`, `notes`/alias, `auto_reply_allowed`), 15 latest compact messages, 8 `human_self` style samples (with category/global fallback), pending drafts, `context_last_live_id`, and `suggested_idempotency_key`; flags `ambiguous=true` on multi-match queries.
20. `zalo_get_media_batch` — Inspect up to 4 images/files in one MCP turn (auto-downscales large photos to `<=1024px` JPEG when Pillow is installed).
21. `zalo_user_lookup` — 19 read-only user & account lookups: phone/username search, `user_info`, `last_online`, `alias_list`, `close_friends`, `account_info`, `biz_account`, `devices`, `qr`, `related_groups`, avatars.
22. `zalo_group_inspect` — 11 group & cloud-history lookups: `group_info`, `members_info` (auto-resolves from `group_id`), `pending_members`, `blocked_members`, `link_info`/`link_detail`, `invite_boxes`, `chat_history`, `cloud_messages`.
23. `zalo_board_and_reminders` — 6 board, reminder, and poll reads: `list_board`, `friend_board`, `list_reminders`, `get_reminder`, `reminder_responses`, `get_poll`.
24. `zalo_chat_org_read` — 30 chat organization & utility reads: `labels`, `pinned`, `muted`, `archived`, `hidden` (PIN always redacted), `auto_delete`, friend requests, `quick_messages`, `auto_replies`, Biz catalogs/products, banks, `parse_link`, `scan_url`, stickers & Giphy, `settings`.

</details>

<details>
<summary><strong>zalo-personal-send — 17 Internal Management, Guarded Send & Full zca-js Action Tools (expand)</strong></summary>

- **5 Internal State Tools (no outbound Zalo message):**
  1. `zalo_ack_live_page` — Acknowledge a processed live inbox page on the shared Bridge cursor (used with Doorbell).
  2. `zalo_update_triage` — Update message triage state (`waiting_for_me`, `waiting_for_them`, `done`, `ignored`) with audit log.
  3. `zalo_undo_triage` — Undo the latest triage state change.
  4. `zalo_save_draft` — Create/update a versioned draft bound to `context_last_live_id`.
  5. `zalo_set_thread_profile` — Set relationship category/notes and ID-locked `auto_reply_allowed`.
- **4 Outbound Zalo Tools (Kill Switch protected):**
  6. `zalo_send_message` — Send approved text with strict quote and real group mentions, draft version, stale-context, and `idempotency_key` checks.
  7. `zalo_send_media` — Send up to 20 MiB media bound to approved filename, SHA-256 hash, and caption.
  8. `zalo_react_message` — React to a message when the separate reaction switch is enabled.
  9. `zalo_recall_message` — Recall (unsend) a sent message for both sides immediately if Dot sent a mistake (`origin='dot_sent'`), or when explicitly requested by the user (`confirm_human_message=true` required for `human_self`), audited in `recall_log` with receipt status `RECALLED`.
- **8 Extended `zca-js 2.4.0` Action Tools (Kill Switch + `confirm=true` + `danger_confirm` on irreversible actions):**
  10. `zalo_send_rich` — `forward`, `send_link`, `send_card`, `send_sticker`, `send_voice`, `send_video`, `send_bank_card`, `upload_attachment`, `typing`, `mark_seen`, `mark_delivered`, `mark_unread`/`unmark_unread`, `delete_message` (`confirm=true`), `send_report` (`confirm=true`).
  11. `zalo_manage_reminders` — Create, edit, and remove 1-on-1 & group reminders (daily/weekly/monthly repeat).
  12. `zalo_manage_polls_notes` — Create/add options/vote/lock/share polls and create/edit/pin group notes.
  13. `zalo_manage_chat_org` — Friend aliases, mute, pin, archive, auto-delete, hidden chats, labels, quick messages, auto-replies, `delete_chat` (`DELETE_CHAT`).
  14. `zalo_manage_friends` — Friend requests (send/accept/reject/undo), block/unblock, remove friend, block feed view.
  15. `zalo_manage_groups` — Create/rename/avatar, add/remove members, deputies, group settings, invite links, pending approvals, community upgrade, `change_owner` (`CHANGE_OWNER`), `disperse` (`DISPERSE_GROUP`).
  16. `zalo_manage_business` — Zalo Business catalogs, products, and bank accounts.
  17. `zalo_manage_account` — Bio/profile/avatar/settings/language/presence, hidden-chat PIN (`UPDATE_PIN`/`RESET_PIN`), `logout` (`LOGOUT_ZALO`).

</details>

---

## Try Locally & Build from Source

### Run Automated Synthetic Tests (No Zalo Account Needed)
```bash
python3 tests/smoke_test.py
python3 tests/doorbell_test.py
python3 tests/security_desktop_test.py
python3 tests/vps_package_test.py
```
All four suites run on local synthetic data and print a line starting with `PASS:`.

### Build Linux VPS Packages (`.deb` & `.tar.gz`) from Source
```bash
bash deploy/build-vps-package.sh
# Outputs in dist-vps/: zalo-dot-bridge_3.5.2_all.deb, zalo-dot-vps-3.5.2-linux.tar.gz, SHA256SUMS.txt
```

### Build Desktop Installers from Source
```bash
cd desktop
npm install
npm run sync:backend
npm run icons
npm run bundle:runtimes
npm run build:mac   # or: npm run build:win
```

---

## Transparency & Legal Notice

- **Safe by default:** When running the server from source, live Zalo access, history sync, MCP data access, and outbound sending are **disabled by default** so you can evaluate safely with synthetic data.
- **Zalo Terms & Community Library:** This project uses the community library [`zca-js`](https://github.com/RFS-ADRENO/zca-js). [Clause 4.7 of Zalo's Terms of Service](https://zalo.vn/dieukhoan/) prohibits access via unapproved third-party software. Users are solely responsible for compliance with applicable terms and data protection laws.
- **Credits:** Project concept co-developed with **ChienhoangHKC**.

---

## Contributing & License

If this project helps your workflow, please **Star** the repo! Issues, documentation improvements, and Pull Requests are welcome (never include real messages, tokens, or personal information in public issues or PRs).

Released under the [MIT License](LICENSE).
