<p align="center">
  <img src="assets/bridge-logo.png" alt="Logo with two chat bubbles connected by a bridge" width="144" height="144">
</p>

# Zalo Personal → ChatGPT Dot Bridge

[Tiếng Việt](README.md) · **English**

**Stay on top of Zalo messages and follow-ups with DOT.**

**[Watch the demo](#demo-gif)** · [AI Agent Setup](AI_AGENT_SETUP_PROMPT.md) · [DOT Test Cases](AI_AGENT_DOT_TEST_CASES.md) · [Quick start](#quick-start) · [Explore features](#features) · [Find an MCP tool](#find-an-mcp-tool) · [Hosting and security](#hosting-and-security) · [Contributing](#contributing)

## Overview

**Zalo Personal → ChatGPT Dot Bridge** is an open-source, self-hosted Linux project designed for your own personal workflow — connecting your **personal Zalo account** (direct chats, groups, and **Zalo Official Accounts**) directly to **ChatGPT Dot**.

A promise in a direct message, a question in a group chat, or a reply from a Zalo Official Account can all be tracked in one place: **DOT summarizes what needs a reply, who you're waiting on, and suggests responses in your own tone.** When you approve or give a command, DOT sends the reply directly on Zalo with draft verification, idempotency, and an instant Kill Switch.

Because it exposes standard **MCP** servers, you can combine Zalo seamlessly with whatever other tools you already connect to your own DOT (calendar, email, notes, spreadsheets, or your personal task manager).

Project concept co-developed with **ChienhoangHKC**.

**First public release.** Start with synthetic data. Zalo account access, history sync, MCP data access, and sending are disabled by default. The bridge uses the community library `zca-js`. Clause 4.7 of Zalo's terms prohibits access through unapproved third-party software. [Zalo terms](https://zalo.vn/dieukhoan/) · [zca-js source](https://github.com/RFS-ADRENO/zca-js)

## Demo GIF

![DOT summarizes action items and unanswered Zalo messages (direct, group, and Official Account), suggests replies, and sends approved replies directly on Zalo.](assets/dot-workflow-demo.gif)

The animation illustrates the full synthetic workflow: asking DOT to summarize action items and unanswered Zalo messages → reviewing suggested replies → commanding DOT to send → automatic delivery on Zalo with instant queue updates.

> High-resolution video: [Watch HD MP4 Demo (720p, with Vietnamese voiceover)](assets/dot-workflow-demo.mp4)

**[Watch the 37-second vertical video](https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/assets/facebook/Dot-Bridge-Facebook.mp4)** · [Vietnamese subtitles](assets/facebook/Dot-Bridge-Facebook.vi_VN.srt) · [Cover image](assets/facebook/Dot-Bridge-Cover.jpg) · [Sample Facebook post](assets/facebook/Bai-dang-Facebook.txt)

The Facebook Reel uses fictional conversations and an AI-generated Vietnamese voiceover.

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
| Track Zalo Official Accounts & unread marks | Automatically resolve and tag Zalo Official Accounts (`getMiniProfiles`, `category='oa'`), capture 2-way OA/self messages (`selfListen` + `oa_hook`), extract Rich Bot Card text, list OAs (`zalo_list_oas`), check live Zalo unread marks (`zalo_list_unread`), and reply directly to OAs. |
| Prepare a reply | Save a versioned draft tied to its conversation context. Use relationship categories, notes, optional `black_bold` AI signatures, and samples from the owner's messages for reference. |
| Send an approved reply | When sending is enabled, the owner approves a draft through the portal API. The server matches its recipient, content, and context before sending. An attachment draft also binds the filename, SHA-256 hash, and caption. A send receipt helps confirm delivery and avoid duplicates. |

### Example

A project group asks you to confirm a meeting time, and someone else has yet to confirm they received a file. Ask DOT **“Which messages need my reply, and who am I waiting on?”** DOT can read both sides of the action queue, find the message about the meeting, and draft a confirmation for you to approve. If a new message arrives after the draft is saved, the server requires another review before sending.

## Find an MCP tool

| Task | Tools |
| --- | --- |
| Show new messages, action queue, and unread marks | `zalo_list_inbox`, `zalo_list_action_queue`, `zalo_list_unread` |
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

The read-only server provides 18 tools (including OA listing and live Zalo unread marks). The management and send server provides seven tools for triage, drafts, thread profiles, sending (direct, group, and OA), and reactions. The supported tools and their input schemas are available in [the MCP server source](src/mcp_server.py).

## Hosting and security

> **Want your AI Agent to install and test everything A → Z?** Copy the prompt in [AI_AGENT_SETUP_PROMPT.md](AI_AGENT_SETUP_PROMPT.md) for your AI coding agent, then verify your connected ChatGPT Dot using the 12-case suite in [AI_AGENT_DOT_TEST_CASES.md](AI_AGENT_DOT_TEST_CASES.md).

The Node.js bridge forwards authorized message data to a Python API backed by SQLite. The owner portal runs behind Tailscale Serve. The Linux services bind to loopback or a Unix socket. Optional access from ChatGPT Dot uses OpenAI Secure MCP Tunnel and a separate bearer token. Outbound sending and reactions have independent switches.

For an Ubuntu 24.04 LTS host with Python, Node.js, and Tailscale already configured, run the installer from the source directory. Replace the example address with the portal owner's Tailscale login. Keep Tailscale Funnel disabled. [Installer source](deploy/install.sh)

```bash
sudo OWNER_TAILSCALE_LOGIN=you@example.com bash deploy/install.sh
```

The installer starts the API, bridge, and private portal with Zalo account access and MCP disabled. For manual setup or live account requirements, see the [portal setup](README.md#cài-portal-nội-bộ) and [security guide](SECURITY.md).

## Contributing

Use the **Issues** tab for bugs, unclear instructions, or ideas for workflows that would help other users. Include the expected result, what happened, and steps using synthetic data. Keep real conversations, credentials, and deployment addresses out of public reports.

Examples, documentation improvements, and regression tests are good first contributions. If you find the project useful, give it a **Star** so you can find it again.

Donation: <img width="331" height="197" alt="image" src="https://github.com/user-attachments/assets/a8943adf-593a-4c6a-9c09-48ce248d78cc" />


Released under the [MIT license](LICENSE).
