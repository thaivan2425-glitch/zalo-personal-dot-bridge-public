# Zalo Personal → ChatGPT Dot Bridge

[Tiếng Việt](README.md) · **English**

## Overview

An open-source, self-hosted Linux bridge between **Zalo Personal** and **ChatGPT Dot**. It helps you see which conversations need a reply, find the context behind a message, and review a draft before sending. Use the private web portal or connect Dot to the project's Model Context Protocol (MCP) tools when you have permission to do so.

**First public release.** Start with synthetic data. Zalo account access, history sync, MCP data access, and sending are disabled by default. The bridge uses the community library `zca-js`. Clause 4.7 of Zalo's terms prohibits access through unapproved third-party software. [Zalo terms](https://zalo.vn/dieukhoan/) · [zca-js source](https://github.com/RFS-ADRENO/zca-js)

[Quick start](#quick-start) · [Features](#features) · [Find an MCP tool](#find-an-mcp-tool) · [Hosting and security](#hosting-and-security) · [Contributing](#contributing)

## Quick start

Install **Python 3.10+** and **Node.js 22+**. Choose **Code → Download ZIP** on GitHub, extract the archive, and run the command from the source directory.

```bash
python3 tests/smoke_test.py
```

A successful run prints a line beginning with `PASS:`. The test suite uses synthetic conversations and temporary local services to exercise message search, pagination, access controls, draft approval, and send receipts. It runs without a Zalo account, real tokens, Tailscale, or ChatGPT.

## Features

| What you want to do | How the bridge helps |
| --- | --- |
| Keep track of replies | Separate live events from synced history. See messages waiting for you or for the other person, then mark an item done, ignore it, or undo an update. The queue can update when the bridge observes a reply from the account owner on another device. |
| Follow a conversation | Search indexed message text by keyword or conversation name. Filter history by date, read surrounding messages, and inspect quoted messages and direct replies. Group mentions and replies help classify incoming messages. |
| View attachments | Preview images and extract text from supported formats such as PDF, DOCX, TXT, CSV, JSON, and Markdown. Attachment metadata distinguishes previews from originals. |
| Prepare a reply | Save a versioned draft tied to its conversation context. Use relationship categories, notes, and samples from the owner's messages for reference. |
| Send an approved reply | When sending is enabled, the owner approves a draft through the portal API. The server matches its recipient, content, and context before sending. An attachment draft also binds the filename, SHA-256 hash, and caption. A send receipt helps confirm delivery and avoid duplicates. |

### Example

A project group asks you to confirm a meeting time. Open the action queue, find the original request, and read the surrounding messages. If you already replied from your phone, you can mark the item as handled. With sending enabled, save a draft for review. If another message arrives before it is sent, the server requires you to review the conversation again.

## Find an MCP tool

| Task | Tools |
| --- | --- |
| Show new messages and items waiting for a reply | `zalo_list_inbox`, `zalo_list_action_queue` |
| Search messages, threads, or contacts | `zalo_search_messages`, `zalo_list_threads`, `zalo_resolve_contact` |
| Read a thread or inspect a message in context | `zalo_read_thread`, `zalo_get_message_context` |
| Preview an attachment | `zalo_get_media` |
| Save a draft or update the queue | `zalo_save_draft`, `zalo_update_triage`, `zalo_undo_triage` |
| Check whether a send succeeded | `zalo_get_send_receipt`, `zalo_get_send_receipts_batch` |

Example `tools/call` parameters to search synthetic conversations for up to 10 messages about a meeting.

```json
{"name": "zalo_search_messages", "arguments": {"query": "meeting", "limit": 10}}
```

The read-only server provides 16 tools. The management and send server provides seven tools for triage, drafts, thread profiles, sending, and reactions. The supported tools and their input schemas are available in [the MCP server source](src/mcp_server.py).

## Hosting and security

The Node.js bridge forwards authorized message data to a Python API backed by SQLite. The owner portal runs behind Tailscale Serve. The Linux services bind to loopback or a Unix socket. Optional access from ChatGPT Dot uses OpenAI Secure MCP Tunnel and a separate bearer token. Outbound sending and reactions have independent switches.

For an Ubuntu 24.04 LTS host with Python, Node.js, and Tailscale already configured, run the installer from the source directory. Replace the example address with the portal owner's Tailscale login. Keep Tailscale Funnel disabled. [Installer source](deploy/install.sh)

```bash
sudo OWNER_TAILSCALE_LOGIN=you@example.com bash deploy/install.sh
```

The installer starts the API, bridge, and private portal with Zalo account access and MCP disabled. For manual setup or live account requirements, see the [portal setup](README.md#cài-portal-nội-bộ) and [security guide](SECURITY.md).

## Contributing

Use the **Issues** tab for bugs, unclear instructions, or ideas for workflows that would help other users. Include the expected result, what happened, and steps using synthetic data. Keep real conversations, credentials, and deployment addresses out of public reports.

Examples, documentation improvements, and regression tests are good first contributions. If you find the project useful, give it a **Star** so you can find it again.

Released under the [MIT license](LICENSE).
