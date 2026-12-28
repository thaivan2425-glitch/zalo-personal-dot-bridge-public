# Security Model & Hardening

## Safe defaults and deployment status

Use synthetic data for evaluation. [Zalo's Terms of Service, clause 4.7](https://zalo.vn/dieukhoan/) prohibit access through unapproved third-party software. Obtain authorization from Zalo and establish a lawful basis for storing other people's data before enabling a real account. Using an overseas service to process personal data collected in Vietnam can trigger cross-border obligations under [Law 91/2025/QH15](https://vanban.chinhphu.vn/?classid=1&docid=214590&pageid=27160&typegroup=) and [Decree 356/2025/NĐ-CP](https://vanban.chinhphu.vn/?docid=216387&pageid=27160). Deployment and retention settings must be reviewed for the actual use case.

Each of the following operations requires separate configuration. Leave these switches unset for local evaluation.

| Operation | Required switch |
| --- | --- |
| Connect to a Zalo account or restore a session | `ZALO_ENABLE_ZALO_ACCESS=1` on the bridge |
| Request bulk history or record IDs of unapproved conversations | `ZALO_ENABLE_HISTORY_SYNC=1` or `ZALO_ENABLE_THREAD_DISCOVERY=1` on the bridge, respectively |
| Store data across all conversations | `ZALO_ALLOW_ALL_THREADS=1` on the API and the explicit full-account policy. Prefer an individual conversation allowlist. |
| Call MCP tools | `ZALO_MCP_ALLOW_PERSONAL_DATA=1` and an independent `ZALO_MCP_ACCESS_TOKEN` of at least 32 characters. The client must send it as a Bearer credential. |
| Send to Zalo | `ZALO_ENABLE_OUTBOUND=1` on the bridge and the Portal Kill Switch. Text and media require a human-approved draft version. |
| React to a message | All outbound switches plus `ZALO_ENABLE_REACTIONS=1`. |

MCP requests can transmit personal data to the connected platform. Review data scope, processor access, retention, and location before authorizing this integration. Keep both MCP tunnels off for local-only operation. The application does not upload voice recordings for transcription. For existing deployments, updating GitHub does not stop any running session or tunnel. Review the active units, environment, Tailscale ACLs and Funnel state on the VPS.

An authorized owner can approve or reject a draft version via the authenticated Portal API `/api/drafts/{id}/approve` or `/api/drafts/{id}/reject`, with CSRF protection and the expected version. Review the final text, recipient, quote, or file hash before approval. Structured outbound mentions are disabled. Check the receipt before retrying an uncertain delivery.

Before making a repository public, inspect both tracked files and all Git references and author/committer metadata. Use a GitHub noreply address for new commits. Keep account configuration, sessions, tokens, databases, attachment caches, exports, and backups outside the checkout. Host storage and backup encryption must be configured separately. Removing data from the working tree does not remove historical commits or copies already held by others.

## 1. Zero Public Ports
- Every HTTP service (`api.py`, `zalo-bridge.mjs`, `portal_server.py` backend, `mcp_server.py`) binds **strictly to `127.0.0.1`**.
- The private web portal is exposed ONLY over **Tailscale Serve** (tailnet-only HTTPS, Funnel MUST remain disabled).
- ChatGPT Dot connects exclusively via **OpenAI Secure MCP Tunnel** (`tunnel-client` outbound connection).

## 2. Fail-Closed Owner Authentication on Portal
- `portal_server.py` listens on a Unix domain socket and verifies via `SO_PEERCRED` that the connecting peer is `tailscaled` (`uid == 0` and PID matches `systemctl show tailscaled -p MainPID --value`).
- Every request must carry `Tailscale-User-Login` matching `OWNER_TAILSCALE_LOGIN` (fails closed at startup if unset).
- The loopback backend re-verifies both `X-Internal-Secret` and `Tailscale-User-Login`.
- All state-changing POST endpoints require a CSRF token; all responses include `Cache-Control: no-store`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and strict `Content-Security-Policy`.

## 3. Separated Read-Only vs. Send MCP Servers
- `zalo-personal-readonly` (`--mode zalo-readonly`) exposes **24 strictly read-only** tools at the server layer (no send tools, no shell, no QR/cookie/token endpoints).
- `zalo-personal-send` (`--mode zalo-send`) exposes **17 management/send/recall/action** tools (5 internal state/draft/triage/profile/ack tools + 4 outbound send/react/recall tools + 8 extended `zca-js 2.4.0` action tools with 3-layer guardrails) as a separate opt-in server and tunnel, additionally gated by the portal **Kill Switch** (`send_enabled` in `policy.json`). `zalo_recall_message` permits recalling only your own outbound messages (`dot_sent` or `human_self`), requires `confirm_human_message=true` for owner-authored (`human_self`) messages, and records every recall in `recall_log`.

## 4. Desktop App Security Hardening (macOS & Windows)
- **Loopback-only Portal Proxy (`--local-port`):** Authenticates via a 256-bit `PORTAL_LOCAL_KEY` (injected natively by Electron's `webRequest` handler or via `HttpOnly; SameSite=Lax` cookie) and rejects non-localhost `Host` headers (`403`) to prevent DNS-rebinding attacks.
- **Proxied MCP Endpoint Hardening:** When requests arrive through a reverse tunnel (`CF-Connecting-IP`, `Cf-Ray`, `X-Forwarded-For`, `X-Forwarded-Host`), `GET /health` returns `404`, unauthenticated `/mcp` requests return `401`, no wildcard CORS headers are emitted, and path-token authentication (`/t/<256-bit-token>/mcp`) uses constant-time comparison (`secrets.compare_digest`).
- **Token Rotation & Log Redaction:** Desktop users can rotate 256-bit MCP tokens in one click; the supervisor automatically redacts all secret tokens from in-app logs.
- **Automated Security Verification:** Covered by `tests/security_desktop_test.py` in CI.

## 5. QR, Session & Media Hygiene
- QR codes are generated only on explicit button click, kept in RAM with a 90-second TTL, served with `Cache-Control: no-store`, and wiped immediately upon scan/cancel/expiry.
- First-time login requires numeric Zalo UID confirmation (never display-name matching).
- Inbound/on-demand media downloads are strictly restricted to HTTPS official Zalo CDN host suffixes (`.zdn.vn`, `.zadn.vn`, `.zalo.me`, `.zaloapp.com`, `.vngcloud.vn`, `.zing.vn`) with a 20 MB cap to prevent SSRF.
- All config, tokens, SQLite DB, and session files are created with `umask 077` (`0600` files, `0700` directories) under a dedicated non-root user.
