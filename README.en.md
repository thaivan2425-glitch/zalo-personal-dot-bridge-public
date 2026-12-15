<p align="center">
  <img src="assets/bridge-logo.png" width="104" height="104" alt="Two chat bubbles linked by a bridge">
</p>

<h1 align="center">Zalo Personal → ChatGPT Dot Bridge</h1>

<p align="center">
  <strong>You’ve read every Zalo message. Who’s still waiting for a reply?</strong>
</p>

<p align="center">
  <a href="https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/assets/facebook/Dot-Bridge-Facebook.mp4"><strong>▶ Watch the 37-second demo</strong></a> ·
  <a href="#try-it-with-sample-data"><strong>Try it with sample data</strong></a> ·
  <a href="#host-your-own-portal">Self-host</a> ·
  <a href="README.md">Tiếng Việt</a>
</p>

**Dot Bridge** connects your personal Zalo account to ChatGPT Dot. Across direct messages, groups, and Zalo Official Accounts, Dot finds who needs a reply, tracks whose answer you’re waiting for, and drafts responses in your own style. **You decide what gets sent.**

Open source under the [MIT license](LICENSE). Run the bridge on your own Linux server.

![Dot reviews messages from Minh Anh, the Alpha group, and a Zalo Official Account, sends approved replies and saves a draft](assets/dot-workflow-demo.gif)

*The videos use fictional conversations and AI-generated Vietnamese narration.* [Landscape video](assets/dot-workflow-demo.mp4) · [Vietnamese subtitles for the vertical video](assets/facebook/Dot-Bridge-Facebook.vi_VN.srt)

## Start the morning with one question

> **You** · “Dot, who needs a reply on Zalo this morning? List the people I’m waiting on separately.”

> **Dot** · “Two chats need a reply. You’re still waiting for the print shop to confirm a delivery date.”

| Status | Chat | Next step |
| --- | --- | --- |
| **Your turn** | Minh Anh | Confirm you can finalize the design at **3 pm today**. |
| **Your turn** | Project Alpha | The team tagged you for feedback on the **new quote**. |
| **Waiting** | Print shop | You sent the file. The printer still needs to confirm a delivery date. |

> **You** · “Draft a confirmation for Minh Anh. Tell the Alpha team I’ll review the quote tonight. Save both as drafts.”

Approve “See you at 3 to finalize the design!” for Minh Anh and keep the group reply in drafts until you’ve checked the quote. If a new message changes the conversation context, Bridge requires another review before sending.

## What else can you ask?

| Try asking | What Dot can do |
| --- | --- |
| “Who tagged me in the project group?” | Find mentions and direct replies with the surrounding conversation. |
| “What changed since last week’s quote?” | Find the attachments and compare text extracted from supported PDF, DOCX, or CSV files. |
| “Did support get back to me?” | Find a Zalo Official Account (OA) conversation and read the latest response. |
| “Make this sound like my usual texts to Minh Anh.” | Use examples you wrote yourself, excluding forwarded messages and replies sent by Dot. |
| “Am I free for that 3 pm meeting?” | Cross-check the proposed time against a calendar you’ve already connected to Dot and allowed it to read. |

Want Dot to know when a message arrives? [Configure an optional Dotmail or Gmail notification](docs/doorbell.md). The email carries a fixed signal without the sender’s name or chat content. Dot retrieves authorized messages through MCP. Notifications are off by default.

## All features

| Area | Key capabilities |
| --- | --- |
| **Zalo sync & storage** | Supports **direct chats, groups, and Zalo Official Accounts (OA)**; resumable batch history sync with checkpoints; live message stream separated from backfilled history; SQLite FTS5 full-text search. |
| **Near-realtime doorbell** | Optional **Dotmail / SMTP** wake signal when new messages arrive (zero Zalo content in email); burst coalescing and retry backoff; shared cursor (`source="unprocessed"` + `zalo_ack_live_page`) with scheduled fallback for **zero misses and zero duplicates**, independent of Zalo app read state. |
| **Direct VPS media viewer (`/m/<id>`)** | Private Tailscale media viewer with **HTTP `206 Partial Content` (`Accept-Ranges: bytes`)** chunked streaming: zoomable images, inline video/audio playback (including `.mp4`/`.mov`/`.mp3`/`.m4a` files), inline PDF viewer, and extracted text reader for DOCX/TXT/CSV/JSON/MD/XLSX; exposes `media_view_url` so Dot attaches compact clickable hyperlinks. |
| **Action queue & personal tone** | Separate `waiting_for_me` and `waiting_for_them` queues with audit log and undo; full context around quoted messages; style samples restricted to messages you wrote yourself (`origin='human_self'`, excluding forwards and Dot-sent replies); per-thread relationship profiles. |
| **Human-in-the-loop sending** | Strictly split **two MCP servers** (`zalo-personal-readonly` with 18 read-only tools and `zalo-personal-send` with 8 management/send tools); versioned draft approval bound to recipient, content, attachment SHA-256, and fresh context; idempotency keys, send receipts, and an instant **Kill Switch**. |
| **Private portal & security** | Apple HIG PWA (Dark/Light, mobile-ready) served exclusively over **Tailscale Serve** (tailnet-only, `SO_PEERCRED` + owner login + CSRF); all internal services bound strictly to `127.0.0.1` or Unix sockets. |
| **Anti-bloat storage & maintenance** | No binary blobs in SQLite; [`src/maintenance.py`](src/maintenance.py) + daily systemd timer enforces **LRU + 30-day TTL + 500 MB cap** on cached media (preserving metadata & CDN links for lazy re-fetch), prunes old queues/empty junk rows, and runs `wal_checkpoint(TRUNCATE)` & `PRAGMA optimize`. |
| **Automated testing & agent setup** | Offline synthetic test suites (`smoke_test.py`, `doorbell_test.py`), [12 Dot test scenarios](AI_AGENT_DOT_TEST_CASES.md), and an [AI agent A → Z setup prompt](AI_AGENT_SETUP_PROMPT.md). |

## Try it with sample data

You’ll need **Python 3.10+**, **Node.js 22+**, and Git. The local tests run without Zalo, ChatGPT, Tailscale, or live credentials.

```bash
git clone https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public.git
cd zalo-personal-dot-bridge-public
python3 tests/smoke_test.py
python3 tests/doorbell_test.py
```

If you downloaded the ZIP, run the last two commands from the extracted directory. Look for **`PASS` from both tests**. They exercise message processing, draft approval, access controls, and offline email notifications, then exit.

[Explore 12 test scenarios for Dot](AI_AGENT_DOT_TEST_CASES.md) · [Get the AI agent setup prompt](AI_AGENT_SETUP_PROMPT.md). For evaluation, select the synthetic data option and deselect live account access.

## What stays under your control?

- **Conversation scope.** Choose which chats the bridge can process. SQLite stores data on your server. When you enable MCP, requested content can travel to the connected AI platform.
- **Access.** Read-only tools run separately from management and sending tools. You can start with read access alone. Zalo login, history sync, MCP data access, and outbound sending are off by default.
- **Delivery.** The owner approves a specific draft version through the portal API. Bridge checks the recipient, content, and context before sending text or files. Disable sending with the Kill Switch and check receipts before retrying an uncertain delivery.

> [!IMPORTANT]
> This community project uses [zca-js](https://github.com/RFS-ADRENO/zca-js). [Clause 4.7 of Zalo’s terms](https://zalo.vn/dieukhoan/) prohibits access through unapproved third-party software. Use synthetic data until you have Zalo’s authorization and a lawful basis for processing personal data. Read the [security guide](SECURITY.md) before connecting a real account.

## Host your own portal

On **Ubuntu 24.04 LTS** with systemd, Python 3.10+, Node.js 22+, and npm, sign in to Tailscale on the server and your device. Enable HTTPS Certificates for Tailscale Serve and leave Funnel off.

Review the [installer](deploy/install.sh), replace the example email with your Tailscale login, and run this command from the repository root.

```bash
sudo OWNER_TAILSCALE_LOGIN=you@example.com bash deploy/install.sh
```

The installer starts the API and bridge and serves the private portal over HTTPS on port `8452`. A fresh installation leaves Zalo and ChatGPT Dot disconnected. Dot requires an MCP-compatible account, OpenAI Secure MCP Tunnel, and a separate access token. See the [manual setup in Vietnamese](README.md#cài-portal-nội-bộ) and [security guide](SECURITY.md).

<details>
<summary><strong>Find an MCP tool</strong></summary>

| Task | Tools |
| --- | --- |
| Show new messages, action queue, and unread marks | `zalo_list_inbox`, `zalo_list_action_queue`, `zalo_list_unread` |
| Acknowledge a fully read page on Bridge without changing Zalo read status | `zalo_ack_live_page` |
| List and reply to Zalo Official Accounts (OA) | `zalo_list_oas`, `zalo_read_thread`, `zalo_send_message` |
| Search messages, threads, or contacts | `zalo_search_messages`, `zalo_list_threads`, `zalo_resolve_contact` |
| Read a thread or inspect a message in context | `zalo_read_thread`, `zalo_get_message_context` |
| Preview an attachment | `zalo_get_media` |
| Save a draft or update the queue | `zalo_save_draft`, `zalo_update_triage`, `zalo_undo_triage` |
| Check whether a send succeeded | `zalo_get_send_receipt`, `zalo_get_send_receipts_batch` |

Example `tools/call` parameters to search synthetic conversations for up to 10 messages about a meeting.

```json
{"name": "zalo_search_messages", "arguments": {"query": "meeting", "limit": 10}}
```

The read-only server exposes 18 tools. The separate management and sending server exposes five tools for local state and three for outbound messages, files, and reactions. [Browse all 26 tools and input schemas](src/mcp_server.py).

</details>

## Direct VPS media viewer (`/m/<id>`) & anti-bloat maintenance

- **Compact media links**: Set `PORTAL_PUBLIC_URL` (e.g. `https://your-vps.your-tailnet.ts.net:8452`) in `zalo-inbox-api.service` so messages with images, videos, voice notes, or files include `media_view_url`. Opening `/m/<id>` over your private Tailscale network streams videos/audio with HTTP `206` Range support, previews PDFs inline, renders extracted document text, and displays zoomable images.
- **Anti-bloat maintenance**: Enable `deploy/systemd/zalo-inbox-maintenance.{service,timer}.example` to run [`src/maintenance.py`](src/maintenance.py) daily—keeping cached media under 500 MB / 30-day LRU TTL without breaking links, pruning expired queue/audit/junk rows, and truncating the SQLite WAL.

## Contribute to Dot Bridge

If Dot puts a conversation in the wrong queue, [open an issue](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/issues) with a **fictional** exchange, the expected result, and what you saw. Keep private messages, credentials, and server addresses out of public reports.

To share the project, use the [vertical video](assets/facebook/Dot-Bridge-Facebook.mp4), [cover image](assets/facebook/Dot-Bridge-Cover.jpg), and [sample post in Vietnamese](assets/facebook/Bai-dang-Facebook.txt). **Star** the repository to find it again.

Project concept co-developed with **ChienhoangHKC** · [MIT license](LICENSE)

<details>
<summary>Support the project</summary>

<img width="331" height="197" alt="Donation QR code" src="https://github.com/user-attachments/assets/a8943adf-593a-4c6a-9c09-48ce248d78cc" />

</details>
