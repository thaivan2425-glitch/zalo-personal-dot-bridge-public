"""Separated Zalo Personal MCP Servers for ChatGPT Dot (via OpenAI Secure MCP Tunnel).

Modes:
- zalo-readonly: 14 strictly read-only tools (status, threads, thread profiles,
  live cursor inbox, action queue, message context, style samples, sync coverage,
  send receipt lookup, read thread, view images/files via zalo_get_media, friends,
  groups, full-history search).
  Server-enforced READ-ONLY: zero send tools, zero shell, zero QR/cookie/token tools.
- zalo-send: 9 tools — 5 internal triage/draft/profile/ack tools + opt-in guarded send tools
  (zalo_send_message, zalo_send_media, zalo_react_message, zalo_recall_message)
  with idempotency_key, stale-context 409 guard, and portal Kill Switch (send_enabled).
"""
import argparse
import http.client
import base64
import io
import json
import os
import re
import secrets
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
try:
    from zalo_extended_tools import (
        ZALO_EXTENDED_RO_TOOLS,
        ZALO_EXTENDED_SEND_TOOLS,
        is_extended_ro_tool,
        is_extended_send_tool,
        handle_zalo_extended_ro,
        handle_zalo_extended_send,
    )
except ImportError:
    ZALO_EXTENDED_RO_TOOLS = []
    ZALO_EXTENDED_SEND_TOOLS = []
    is_extended_ro_tool = lambda _n: False
    is_extended_send_tool = lambda _n: False
    handle_zalo_extended_ro = None
    handle_zalo_extended_send = None

INBOX_PORT = int(os.getenv("INBOX_PORT", "18765"))
BRIDGE_PORT = int(os.getenv("BRIDGE_PORT", "18764"))
INBOX_REVIEW_TOKEN = os.getenv("INBOX_REVIEW_TOKEN", "")
BRIDGE_CONTROL_TOKEN = os.getenv("BRIDGE_CONTROL_TOKEN", "")
ALLOW_MCP_DATA = os.getenv("ZALO_MCP_ALLOW_PERSONAL_DATA") == "1"
MCP_ACCESS_TOKEN = os.getenv("ZALO_MCP_ACCESS_TOKEN", "")

RO_ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
STATE_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
SEND_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True}

ZALO_RO_TOOLS = [
    {
        "name": "zalo_inbox_status",
        "description": "Check Zalo Personal bridge connection status, verified UID, inbox counts, and sync status.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "zalo_list_threads",
        "description": "List active Zalo conversations (direct chats & groups) with human-readable names and message counts.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50}},
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_list_inbox",
        "description": "List Zalo messages (defaults to live stream separated from sync history, with stable cursor pagination and compact previews).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "triage_status": {"type": "string", "enum": ["waiting_for_me", "waiting_for_them", "done", "ignored", "needs_reply", "handled", "fyi", "all"], "default": "all"},
                "source": {"type": "string", "enum": ["live", "all", "unprocessed"], "default": "live", "description": "unprocessed returns the oldest unacknowledged inbound live page, without filters. Read fully, acknowledge with zalo_ack_live_page, repeat while has_more."},
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
                "cursor": {"type": "integer", "minimum": 0, "default": 0},
                "since_id": {"type": "integer", "minimum": 0, "default": 0},
                "compact": {"type": "boolean", "default": True},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_list_action_queue",
        "description": "List per-item action queue separated into waiting_for_me (with triage_reason & profile_notes) and waiting_for_them. Defaults to compact=true (~70% smaller payload for faster LLM reasoning).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["all", "waiting_for_me", "waiting_for_them"], "default": "all"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
                "compact": {"type": "boolean", "default": True, "description": "Default true strips empty/verbose metadata fields. Pass false for full raw metadata."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_get_message_context",
        "description": "Fetch full context around a message: target, quoted_message, surrounding before/after messages, and direct replies.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "integer", "minimum": 1},
                "before": {"type": "integer", "minimum": 0, "maximum": 20, "default": 5},
                "after": {"type": "integer", "minimum": 0, "maximum": 30, "default": 10},
            },
            "required": ["message_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_get_style_samples",
        "description": "Fetch outbound text samples strictly written by the account owner (origin=human_self; excludes bot replies and forwards). Prefer passing stable thread ID.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string"},
                "thread_name": {"type": "string"},
                "category": {"type": "string", "enum": ["customer", "colleague", "friend", "family", "group_work", "group_social"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_sync_coverage",
        "description": "Inspect sync coverage across conversations (supports kind/thread/thread_name filters, media state breakdown, and earliest/latest timestamps).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string"},
                "thread_name": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_get_send_receipt",
        "description": "Look up a server-side send receipt by idempotency_key (returns NOT_FOUND/PENDING/SENT/FAILED/UNKNOWN + retry_allowed).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {"idempotency_key": {"type": "string", "minLength": 4, "maxLength": 128}},
            "required": ["idempotency_key"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_get_send_receipts_batch",
        "description": "Look up status for up to 50 send receipts in one call.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {"idempotency_keys": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 50}},
            "required": ["idempotency_keys"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_resolve_contact",
        "description": "Resolve a contact name or alias into candidate thread IDs with an explicit ambiguous flag.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 128}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_list_thread_profiles",
        "description": "List saved relationship profiles (category, notes, ID-locked auto_reply_allowed) for Zalo conversations.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": ["unknown", "customer", "colleague", "friend", "family", "group_work", "group_social", "oa"]},
                "auto_reply_only": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 100},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_read_thread",
        "description": "Read messages of a Zalo direct chat or group (supports since_ts/until_ts date range, before_id/after_id cursors, and sync_state).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 40},
                "since_ts": {"type": "string"},
                "until_ts": {"type": "string"},
                "before_id": {"type": "integer", "minimum": 0},
                "after_id": {"type": "integer", "minimum": 0},
            },
            "required": ["kind", "thread"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_get_media",
        "description": "Inspect an image or extract text from a file attachment (TXT/CSV/JSON/MD/DOCX/PDF). Distinguishes original file vs cover thumbnail via allow_preview.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "integer", "minimum": 1},
                "allow_preview": {"type": "boolean", "default": False},
            },
            "required": ["message_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_list_friends",
        "description": "Search or list Zalo friends (display name and UID, read-only).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_list_groups",
        "description": "Search or list Zalo groups (group name and group_id, read-only).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_search_messages",
        "description": "Search across all synced Zalo message history by keyword, person name, Zalo Official Account (OA) name, or group name (read-only).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "thread_name": {"type": "string"},
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_list_oas",
        "description": "List Zalo Official Account (OA) conversations (with optional name filter). Use the returned thread ID with kind='direct' to read (zalo_read_thread) or reply (zalo_send_message).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_list_unread",
        "description": "Fetch live Zalo unread marks (direct chats, groups, and Official Accounts with is_oa=true) plus OA threads currently waiting for reply (read-only).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "zalo_get_reply_brief",
        "description": "Single-call pre-reply context brief (<20ms): returns thread_info, relationship profile (category, notes/alias, auto_reply_allowed), latest 15 compact messages, 8 human_self style samples (same thread with category/global fallback), pending drafts, context_last_live_id, and suggested_idempotency_key. Accepts query (supports accent-insensitive Vietnamese), message_id, or kind+thread; returns ambiguous=true when query matches multiple threads.",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Contact, group, or alias search query."},
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "message_id": {"type": "integer", "minimum": 1},
                "messages_limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 15},
                "style_limit": {"type": "integer", "minimum": 0, "maximum": 20, "default": 8},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_get_media_batch",
        "description": "Inspect up to 4 image/file attachments in a single MCP call (automatically downscales large images to <=max_dim px JPEG when Pillow is installed to save context and latency).",
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {
                    "type": "array",
                    "items": {"type": "integer", "minimum": 1},
                    "minItems": 1,
                    "maxItems": 4,
                },
                "allow_preview": {"type": "boolean", "default": False},
                "max_dim": {"type": "integer", "minimum": 256, "maximum": 1600, "default": 1024},
            },
            "required": ["message_ids"],
            "additionalProperties": False,
        },
    },
]

ZALO_SEND_TOOLS = [
    {
        "name": "zalo_ack_live_page",
        "description": "Acknowledge one fully read unprocessed page in the bridge only. Never sends to Zalo or changes Zalo read status. Report only newly_acked IDs. Repeat the read if has_more.",
        "annotations": STATE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "enum": ["gmail_wake", "scheduled"]},
                "page_token": {"type": "string"},
                "page_complete": {"type": "boolean", "enum": [True]},
                "has_more": {"type": "boolean"},
                "inbox_ids": {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 100},
            },
            "required": ["source", "page_token", "page_complete", "has_more", "inbox_ids"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_update_triage",
        "description": "Update per-message triage status (waiting_for_me, waiting_for_them, done, ignored) with audit trail. Internal only; never sends to Zalo.",
        "annotations": STATE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "integer", "minimum": 1},
                "status": {"type": "string", "enum": ["waiting_for_me", "waiting_for_them", "done", "ignored"]},
                "reason": {"type": "string", "maxLength": 128},
            },
            "required": ["message_id", "status"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_undo_triage",
        "description": "Undo the most recent triage status update for a message. Internal only; never sends to Zalo.",
        "annotations": STATE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {"message_id": {"type": "integer", "minimum": 1}},
            "required": ["message_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_save_draft",
        "description": "Create or update a versioned reply draft bound to context_last_live_id for approval before sending. Internal only; never sends to Zalo.",
        "annotations": STATE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "body": {"type": "string", "minLength": 1, "maxLength": 8000},
                "quote_event_id": {"type": "string", "maxLength": 128},
                "auto_mention_quoted_sender": {"type": "boolean", "default": False, "description": "Group-only: bind the sender of an exact inbound quote to this approved draft."},
                "mentions": {"type": "array", "maxItems": 20, "items": {
                    "type": "object", "properties": {
                        "uid": {"type": "string", "pattern": "^[0-9]{1,32}$"},
                        "name": {"type": "string", "minLength": 1, "maxLength": 128},
                    }, "required": ["uid", "name"], "additionalProperties": False,
                }, "description": "Verified group member UIDs and visible @names; the exact list must be approved in the draft."},
                "draft_id": {"type": "integer", "minimum": 1},
            },
            "required": ["kind", "thread", "body"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_set_thread_profile",
        "description": "Set relationship category and optional ID-locked auto-reply flag for a (kind, thread) conversation. Omitting auto_reply_allowed preserves its existing value.",
        "annotations": STATE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "category": {"type": "string", "enum": ["unknown", "customer", "colleague", "friend", "family", "group_work", "group_social", "oa"]},
                "notes": {"type": "string", "maxLength": 1000},
                "auto_reply_allowed": {"type": "boolean"},
            },
            "required": ["kind", "thread", "category"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_send_message",
        "description": "Send an approved text draft with strict quote resolution, optional group @mentions bound to the approved draft, styled AI signature, idempotency, and stale-context guard. Save the draft with the same mention plan and review its returned body first.",
        "annotations": SEND_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "text": {"type": "string", "minLength": 1, "maxLength": 8000},
                "quote_event_id": {"type": "string"},
                "auto_mention_quoted_sender": {"type": "boolean", "default": False, "description": "Group-only: bind the sender of an exact inbound quote to this approved draft."},
                "mentions": {"type": "array", "maxItems": 20, "items": {
                    "type": "object", "properties": {
                        "uid": {"type": "string", "pattern": "^[0-9]{1,32}$"},
                        "name": {"type": "string", "minLength": 1, "maxLength": 128},
                    }, "required": ["uid", "name"], "additionalProperties": False,
                }, "description": "Verified group member UIDs and visible @names; the exact list must be approved in the draft."},
                "signature": {"type": "string", "maxLength": 120},
                "signature_style": {"type": "string", "enum": ["black_bold", "plain", "small_red_italic"], "default": "black_bold"},
                "idempotency_key": {"type": "string", "minLength": 4, "maxLength": 128},
                "draft_id": {"type": "integer", "minimum": 1},
                "expected_version": {"type": "integer", "minimum": 1},
                "context_last_live_id": {"type": "integer", "minimum": 0},
                "require_auto_reply_allowed": {"type": "boolean", "default": False},
            },
            "required": ["kind", "thread", "text", "draft_id", "expected_version", "idempotency_key"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_send_media",
        "description": "Send an image or file attachment (with optional caption, idempotency_key, and stale-context guard).",
        "annotations": SEND_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "filename": {"type": "string", "minLength": 1, "maxLength": 200},
                "data_base64": {"type": "string"},
                "caption": {"type": "string", "maxLength": 4000},
                "idempotency_key": {"type": "string", "minLength": 4, "maxLength": 128},
                "draft_id": {"type": "integer", "minimum": 1},
                "expected_version": {"type": "integer", "minimum": 1},
                "context_last_live_id": {"type": "integer", "minimum": 0},
                "require_auto_reply_allowed": {"type": "boolean", "default": False},
            },
            "required": ["kind", "thread", "filename", "data_base64", "draft_id", "expected_version", "idempotency_key"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_react_message",
        "description": "Add a reaction (heart, like, haha, wow, cry, angry) to a recent Zalo message.",
        "annotations": SEND_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "event_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "reaction": {"type": "string", "enum": ["heart", "like", "haha", "wow", "cry", "angry"], "default": "like"},
            },
            "required": ["kind", "thread", "event_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_recall_message",
        "description": "Recall (unsend) a sent Zalo message for both sides (requires Kill Switch enabled). Use immediately if Dot sent a wrong message (origin='dot_sent'), or when the user explicitly requests recalling a message. Identify the message by message_id, event_id (zalo_msg_id), or idempotency_key. Only your own outbound messages can be recalled (within Zalo's ~24h recall window). For messages originally sent by the account owner (origin='human_self'), you MUST pass confirm_human_message=true only after explicit user instruction.",
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "integer", "minimum": 1},
                "event_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "idempotency_key": {"type": "string", "minLength": 4, "maxLength": 128},
                "kind": {"type": "string", "enum": ["direct", "group"]},
                "thread": {"type": "string", "minLength": 1, "maxLength": 128},
                "reason": {"type": "string", "maxLength": 200},
                "confirm_human_message": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
    },
]


def _layer_name(port):
    return "bridge" if port == BRIDGE_PORT else "api"


def local_get_json(port, path, token, timeout=15):
    corr_id = secrets.token_hex(6)
    layer = _layer_name(port)
    last_err = None
    for attempt, delay in enumerate((0.0, 0.25, 0.6)):
        if delay:
            time.sleep(delay)
        t0 = time.monotonic()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request("GET", path, headers={"Authorization": f"Bearer {token}", "X-Correlation-Id": corr_id})
            resp = conn.getresponse()
            raw = resp.read()
            data = json.loads(raw.decode("utf-8")) if raw else {}
            if resp.status >= 500 and attempt < 2:
                last_err = f"HTTP {resp.status}"
                continue
            if resp.status >= 400:
                if len(data) > 1:
                    raise RuntimeError(f"Local {layer} HTTP {resp.status} [cid={corr_id}]: {json.dumps(data, ensure_ascii=False)}")
                raise RuntimeError(f"Local {layer} HTTP {resp.status} [cid={corr_id}]: {data.get('error', 'error')}")
            return data
        except (TimeoutError, OSError, http.client.HTTPException) as err:
            ms = round((time.monotonic() - t0) * 1000)
            last_err = f"{err} ({ms}ms)"
            if attempt >= 2:
                raise RuntimeError(f"Local {layer} read failed after 3 attempts [cid={corr_id}]: {last_err}") from None
        finally:
            conn.close()
    raise RuntimeError(f"Local {layer} read failed [cid={corr_id}]: {last_err}")


def local_post_json(port, path, token, payload, timeout=30):
    corr_id = secrets.token_hex(6)
    layer = _layer_name(port)
    t0 = time.monotonic()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        body = json.dumps(payload).encode("utf-8")
        conn.request(
            "POST",
            path,
            body=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Content-Length": str(len(body)),
                "X-Correlation-Id": corr_id,
            },
        )
        resp = conn.getresponse()
        raw = resp.read()
        data = json.loads(raw.decode("utf-8")) if raw else {}
        if resp.status >= 400:
            if len(data) > 1:
                raise RuntimeError(f"Local {layer} HTTP {resp.status} [cid={corr_id}]: {json.dumps(data, ensure_ascii=False)}")
            raise RuntimeError(f"Local {layer} HTTP {resp.status} [cid={corr_id}]: {data.get('error', 'error')}")
        return data
    except (TimeoutError, OSError, http.client.HTTPException) as err:
        ms = round((time.monotonic() - t0) * 1000)
        raise RuntimeError(f"Local {layer} timeout/network error after {ms}ms [cid={corr_id}]: {err}") from None
    finally:
        conn.close()


def _maybe_resize_image_b64(img_b64, mime_type, max_dim=1024):
    """Downscale large images to <=max_dim px JPEG when Pillow is installed; safe no-op fallback."""
    if not img_b64 or mime_type not in {"image/jpeg", "image/jpg", "image/png", "image/webp"}:
        return img_b64, ("image/jpeg" if mime_type == "image/jpg" else (mime_type or "image/jpeg")), False
    try:
        from PIL import Image
        raw = base64.b64decode(img_b64)
        with Image.open(io.BytesIO(raw)) as im:
            w, h = im.size
            if max(w, h) <= max_dim and len(raw) <= 350_000:
                norm_mime = "image/jpeg" if mime_type == "image/jpg" else mime_type
                return img_b64, norm_mime, False
            if max(w, h) > max_dim:
                im.thumbnail((max_dim, max_dim))
            if im.mode not in ("RGB", "L"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                if im.mode == "RGBA":
                    bg.paste(im, mask=im.split()[-1])
                else:
                    bg.paste(im.convert("RGB"))
                im = bg
            elif im.mode == "L":
                im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=82, optimize=True)
            out_bytes = buf.getvalue()
            if len(out_bytes) < len(raw) or max(w, h) > max_dim:
                return base64.b64encode(out_bytes).decode("ascii"), "image/jpeg", True
            norm_mime = "image/jpeg" if mime_type == "image/jpg" else mime_type
            return img_b64, norm_mime, False
    except Exception:
        norm_mime = "image/jpeg" if mime_type == "image/jpg" else (mime_type or "image/jpeg")
        return img_b64, norm_mime, False


def call_tool_content(mode, name, args):
    args = args or {}
    if mode == "zalo-readonly":
        if name == "zalo_inbox_status":
            inbox = local_get_json(INBOX_PORT, "/status", INBOX_REVIEW_TOKEN)
            try:
                canary = local_get_json(INBOX_PORT, "/canary", INBOX_REVIEW_TOKEN, timeout=8)
            except Exception as err:
                canary = {"status": "degraded", "read_canary_ok": False, "error": str(err)}
            try:
                bridge = local_get_json(BRIDGE_PORT, "/status", BRIDGE_CONTROL_TOKEN)
            except Exception:
                bridge = {"phase": "unavailable"}
            res = {
                "server_mode": "read_only",
                "read_only": True,
                "send_tools_exposed": False,
                "portal_kill_switch_send_enabled": inbox.get("send_enabled"),
                "allow_all_threads": inbox.get("allow_all_threads"),
                "canary": canary,
                "bridge": {
                    "phase": bridge.get("phase"),
                    "listener_active": bridge.get("listener_active"),
                    "conflict_detected": bridge.get("conflict_detected"),
                    "last_event_at": bridge.get("last_event_at"),
                },
                "inbox": inbox,
            }
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_list_threads":
            limit = min(max(int(args.get("limit", 50)), 1), 200)
            threads = local_get_json(INBOX_PORT, f"/threads?limit={limit}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps({"count": len(threads), "threads": threads}, ensure_ascii=False, indent=2)}]

        if name == "zalo_list_oas":
            limit = min(max(int(args.get("limit", 50)), 1), 200)
            q_str = str(args.get("query") or "").strip()
            params = {"limit": str(limit)}
            if q_str:
                params["query"] = q_str
            oas = local_get_json(INBOX_PORT, f"/threads/oas?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps({"count": len(oas), "oas": oas}, ensure_ascii=False, indent=2)}]

        if name == "zalo_list_unread":
            unread = local_get_json(BRIDGE_PORT, "/unread", BRIDGE_CONTROL_TOKEN, timeout=15)
            oas = local_get_json(INBOX_PORT, "/threads/oas?limit=100", INBOX_REVIEW_TOKEN)
            oa_waiting = [o for o in (oas if isinstance(oas, list) else []) if int(o.get("needs_reply_count") or 0) > 0]
            res = {
                "zalo_unread_marks": unread,
                "oa_waiting_for_me_count": len(oa_waiting),
                "oa_waiting_for_me": oa_waiting,
            }
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_list_inbox":
            source = args.get("source", "live")
            ts = args.get("triage_status", "all")
            limit = min(max(int(args.get("limit", 30)), 1), 100)
            compact = bool(args.get("compact", True))
            if source == "unprocessed":
                if ts != "all" or args.get("kind") or args.get("cursor") or args.get("since_id"):
                    raise ValueError("Shared pages cannot be filtered")
                res = local_post_json(INBOX_PORT, "/dot/cursor/claim", INBOX_REVIEW_TOKEN, {"limit": limit})
                res.update({"read_only": True, "source": source})
                return [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}]
            if source == "live":
                params = {"limit": str(limit), "preview": "1" if compact else "0"}
                if ts and ts != "all":
                    params["status"] = ts
                if args.get("kind") in ("direct", "group"):
                    params["kind"] = args["kind"]
                if int(args.get("cursor", 0)) > 0:
                    params["cursor"] = str(int(args["cursor"]))
                elif int(args.get("since_id", 0)) > 0:
                    params["after_id"] = str(int(args["since_id"]))
                res = local_get_json(INBOX_PORT, f"/live-inbox?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
                res["read_only"] = True
                res["source"] = "live"
                res["count"] = len(res.get("items", []))
                res["read_state"] = "DEGRADED" if res.get("gap_detected") else ("OK" if res["count"] else "OK_EMPTY")
                res["correlation_id"] = secrets.token_hex(6)
                return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, separators=(",", ":"))}]
            params = {"limit": str(limit), "preview": "1" if compact else "0"}
            if ts and ts != "all":
                params["triage_status"] = ts
            if args.get("kind") in ("direct", "group"):
                params["kind"] = args["kind"]
            if int(args.get("since_id", 0)) > 0:
                params["since_id"] = str(int(args["since_id"]))
            items = local_get_json(INBOX_PORT, f"/inbox?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps({"count": len(items), "read_only": True, "source": "all", "items": items}, ensure_ascii=False, separators=(",", ":"))}]

        if name == "zalo_list_action_queue":
            compact = bool(args.get("compact", True))
            params = {
                "status": args.get("status", "all"),
                "limit": str(min(max(int(args.get("limit", 30)), 1), 100)),
                "compact": "1" if compact else "0",
            }
            res = local_get_json(INBOX_PORT, f"/action-queue?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, separators=(",", ":"))}]

        if name == "zalo_get_reply_brief":
            params = {
                "messages_limit": str(min(max(int(args.get("messages_limit") or 15), 1), 30)),
                "style_limit": str(min(max(int(args.get("style_limit") if args.get("style_limit") is not None else 8), 0), 20)),
            }
            if args.get("query"):
                params["query"] = str(args["query"]).strip()
            if args.get("kind") in ("direct", "group"):
                params["kind"] = args["kind"]
            if args.get("thread"):
                params["thread"] = str(args["thread"]).strip()
            if int(args.get("message_id") or 0) > 0:
                params["message_id"] = str(int(args["message_id"]))
            res = local_get_json(INBOX_PORT, f"/reply-brief?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN, timeout=15)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, separators=(",", ":"))}]

        if name == "zalo_get_message_context":
            mid = int(args.get("message_id", 0))
            if mid < 1:
                raise ValueError("Invalid message_id")
            before = min(max(int(args.get("before", 5)), 0), 20)
            after = min(max(int(args.get("after", 10)), 0), 30)
            res = local_get_json(INBOX_PORT, f"/message/{mid}/context?before={before}&after={after}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_get_style_samples":
            params = {"limit": str(min(max(int(args.get("limit") or 30), 1), 100))}
            if args.get("kind") in ("direct", "group"):
                params["kind"] = args["kind"]
            if args.get("thread"):
                params["thread"] = str(args["thread"]).strip()
            if args.get("thread_name"):
                params["thread_name"] = str(args["thread_name"]).strip()
            if args.get("category"):
                params["category"] = str(args["category"]).strip()
            res = local_get_json(INBOX_PORT, f"/style-samples?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_sync_coverage":
            params = {"limit": str(min(max(int(args.get("limit") or 30), 1), 100))}
            if args.get("kind") in ("direct", "group"):
                params["kind"] = args["kind"]
            if args.get("thread"):
                params["thread"] = str(args["thread"]).strip()
            if args.get("thread_name"):
                params["thread_name"] = str(args["thread_name"]).strip()
            res = local_get_json(INBOX_PORT, f"/sync-coverage?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_get_send_receipt":
            idem = str(args.get("idempotency_key") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9._:-]{4,128}", idem):
                raise ValueError("Invalid idempotency_key")
            res = local_get_json(INBOX_PORT, f"/receipts/{urllib.parse.quote(idem, safe='')}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_get_send_receipts_batch":
            keys = args.get("idempotency_keys") or []
            if not isinstance(keys, list) or not keys:
                raise ValueError("idempotency_keys must be a non-empty list")
            res = local_post_json(INBOX_PORT, "/receipts/batch-status", INBOX_REVIEW_TOKEN, {"idempotency_keys": keys[:50]}, timeout=15)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_resolve_contact":
            q = str(args.get("query") or "").strip()
            if not q:
                raise ValueError("query is required")
            res = local_get_json(INBOX_PORT, f"/contacts/resolve?{urllib.parse.urlencode({'q': q})}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_list_thread_profiles":
            rows = local_get_json(INBOX_PORT, "/thread-profiles", INBOX_REVIEW_TOKEN)
            cat_f = str(args.get("category") or "").strip()
            auto_only = bool(args.get("auto_reply_only", False))
            limit = min(max(int(args.get("limit") or 100), 1), 200)
            items = []
            for r in rows if isinstance(rows, list) else []:
                item = dict(r)
                item["auto_reply_allowed"] = bool(item.get("auto_reply_allowed"))
                if cat_f and item.get("category") != cat_f:
                    continue
                if auto_only and not item["auto_reply_allowed"]:
                    continue
                items.append(item)
            items = items[:limit]
            return [{"type": "text", "text": json.dumps({"count": len(items), "profiles": items}, ensure_ascii=False, indent=2)}]

        if name == "zalo_read_thread":
            kind = args.get("kind", "")
            thread = str(args.get("thread", "")).strip()
            if kind not in ("direct", "group") or not thread or "/" in thread:
                raise ValueError("Invalid kind or thread")
            params = {"limit": str(min(max(int(args.get("limit") or 40), 1), 200))}
            if args.get("since_ts"):
                params["since_ts"] = str(args["since_ts"]).strip()
            if args.get("until_ts"):
                params["until_ts"] = str(args["until_ts"]).strip()
            if int(args.get("before_id") or 0) > 0:
                params["before_id"] = str(int(args["before_id"]))
            if int(args.get("after_id") or 0) > 0:
                params["after_id"] = str(int(args["after_id"]))
            res = local_get_json(INBOX_PORT, f"/thread/{kind}/{urllib.parse.quote(thread, safe='')}?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]

        if name == "zalo_get_media":
            mid = int(args.get("message_id") or 0)
            if mid < 1:
                raise ValueError("Invalid message_id")
            q_parts = ["no_file_base64=1"]
            if args.get("allow_preview"):
                q_parts.append("allow_preview=1")
            q_str = "?" + "&".join(q_parts)
            data = local_get_json(INBOX_PORT, f"/media/{mid}{q_str}", INBOX_REVIEW_TOKEN, timeout=30)
            content = []
            data.pop("media_path", None)
            img_b64 = data.pop("image_base64", None)
            pdf_pages = data.pop("pdf_page_images", None) or []
            data.pop("file_base64", None)
            data.pop("attachment_meta", None)
            content.append({"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)})
            if img_b64 and data.get("mime_type") in {"image/jpeg", "image/png", "image/gif", "image/webp"}:
                content.append({"type": "image", "data": img_b64, "mimeType": data.get("mime_type", "image/jpeg")})
            for pg_b64 in pdf_pages:
                content.append({"type": "image", "data": pg_b64, "mimeType": "image/jpeg"})
            return content

        if name == "zalo_get_media_batch":
            raw_ids = args.get("message_ids") or []
            if not isinstance(raw_ids, list) or not raw_ids:
                raise ValueError("message_ids must be a non-empty list of 1..4 integers")
            ids = []
            for x in raw_ids:
                mid = int(x)
                if mid >= 1 and mid not in ids:
                    ids.append(mid)
                if len(ids) >= 4:
                    break
            if not ids:
                raise ValueError("No valid message_ids provided")
            allow_preview = bool(args.get("allow_preview", False))
            max_dim = min(max(int(args.get("max_dim") or 1024), 256), 1600)
            q_parts = ["no_file_base64=1"]
            if allow_preview:
                q_parts.append("allow_preview=1")
            q_str = "?" + "&".join(q_parts)
            manifest = []
            image_blocks = []
            for mid in ids:
                try:
                    data = local_get_json(INBOX_PORT, f"/media/{mid}{q_str}", INBOX_REVIEW_TOKEN, timeout=30)
                    data.pop("media_path", None)
                    data.pop("file_base64", None)
                    data.pop("attachment_meta", None)
                    img_b64 = data.pop("image_base64", None)
                    pdf_pages = data.pop("pdf_page_images", None) or []
                    entry = {
                        "message_id": mid,
                        "ok": True,
                        "mime_type": data.get("mime_type") or "",
                        "filename": data.get("filename") or "",
                        "media_status": data.get("media_status") or "",
                    }
                    if data.get("extracted_text"):
                        entry["extracted_text"] = str(data["extracted_text"])[:3000]
                    if data.get("warning"):
                        entry["warning"] = data["warning"]
                    if img_b64 and data.get("mime_type") in {"image/jpeg", "image/jpg", "image/png", "image/gif", "image/webp"}:
                        out_b64, out_mime, resized = _maybe_resize_image_b64(img_b64, data.get("mime_type", "image/jpeg"), max_dim=max_dim)
                        entry["image_index"] = len(image_blocks)
                        entry["resized"] = resized
                        entry["size_kb"] = round(len(out_b64) * 3 / 4 / 1024, 1)
                        image_blocks.append({"type": "image", "data": out_b64, "mimeType": out_mime})
                    elif pdf_pages:
                        entry["pdf_image_indices"] = []
                        for pg_b64 in pdf_pages[:2]:
                            out_b64, out_mime, _ = _maybe_resize_image_b64(pg_b64, "image/jpeg", max_dim=max_dim)
                            entry["pdf_image_indices"].append(len(image_blocks))
                            image_blocks.append({"type": "image", "data": out_b64, "mimeType": out_mime})
                    manifest.append(entry)
                except Exception as err:
                    manifest.append({"message_id": mid, "ok": False, "error": str(err)})
            content = [{"type": "text", "text": json.dumps({"count": len(manifest), "images_attached": len(image_blocks), "items": manifest}, ensure_ascii=False, separators=(",", ":"))}]
            content.extend(image_blocks)
            return content

        if name == "zalo_list_friends":
            allowed = local_get_json(INBOX_PORT, "/allowlist?effective=1", INBOX_REVIEW_TOKEN)
            ids = {thread for kind, thread in allowed["allowlist"] if kind == "direct"}
            if not ids:
                return [{"type": "text", "text": '{"total_matched":0,"friends":[]}'}]
            data = local_get_json(BRIDGE_PORT, "/contacts/friends", BRIDGE_CONTROL_TOKEN, timeout=20)
            q = str(args.get("query") or "").strip().lower()
            limit = min(max(int(args.get("limit", 50)), 1), 200)
            friends = [f for f in data.get("friends", []) if f.get("uid") in ids]
            if q:
                friends = [f for f in friends if q in (f.get("display_name", "").lower() + " " + f.get("uid", ""))]
            return [{"type": "text", "text": json.dumps({"total_matched": len(friends), "friends": friends[:limit]}, ensure_ascii=False, indent=2)}]

        if name == "zalo_list_groups":
            allowed = local_get_json(INBOX_PORT, "/allowlist?effective=1", INBOX_REVIEW_TOKEN)
            ids = {thread for kind, thread in allowed["allowlist"] if kind == "group"}
            if not ids:
                return [{"type": "text", "text": '{"total_matched":0,"groups":[]}'}]
            data = local_get_json(BRIDGE_PORT, "/contacts/groups", BRIDGE_CONTROL_TOKEN, timeout=20)
            q = str(args.get("query") or "").strip().lower()
            limit = min(max(int(args.get("limit", 50)), 1), 100)
            groups = [g for g in data.get("groups", []) if g.get("group_id") in ids]
            if q:
                groups = [g for g in groups if q in (g.get("name", "").lower() + " " + g.get("group_id", ""))]
            return [{"type": "text", "text": json.dumps({"total_matched": len(groups), "groups": groups[:limit]}, ensure_ascii=False, indent=2)}]

        if name == "zalo_search_messages":
            params = {}
            if args.get("query"):
                params["q"] = str(args["query"]).strip()
            if args.get("thread_name"):
                params["thread_name"] = str(args["thread_name"]).strip()
            if args.get("kind") in ("direct", "group"):
                params["kind"] = args["kind"]
            params["limit"] = str(min(max(int(args.get("limit", 30)), 1), 100))
            items = local_get_json(INBOX_PORT, f"/search?{urllib.parse.urlencode(params)}", INBOX_REVIEW_TOKEN)
            return [{"type": "text", "text": json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=2)}]

        if is_extended_ro_tool(name) and handle_zalo_extended_ro is not None:
            return handle_zalo_extended_ro(
                name,
                args,
                lambda p, payload, to: local_post_json(BRIDGE_PORT, p, BRIDGE_CONTROL_TOKEN, payload, timeout=to),
            )
        raise ValueError(f"Tool not available on zalo-readonly server: {name}")

    if mode == "zalo-send":
        if name == "zalo_ack_live_page":
            res = local_post_json(INBOX_PORT, "/dot/cursor/ack", INBOX_REVIEW_TOKEN, args)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}]
        if name == "zalo_update_triage":
            res = local_post_json(
                INBOX_PORT, "/triage/update", INBOX_REVIEW_TOKEN,
                {
                    "message_id": int(args.get("message_id", 0)),
                    "status": args.get("status"),
                    "reason": args.get("reason", "dot_triage"),
                    "actor": "dot",
                },
                timeout=15,
            )
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if name == "zalo_undo_triage":
            res = local_post_json(
                INBOX_PORT, "/triage/undo", INBOX_REVIEW_TOKEN,
                {"message_id": int(args.get("message_id", 0)), "actor": "dot"},
                timeout=15,
            )
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if name == "zalo_save_draft":
            payload = {
                "kind": args.get("kind"),
                "thread": args.get("thread"),
                "body": args.get("body"),
                "quote_event_id": args.get("quote_event_id", ""),
            }
            if args.get("draft_id") is not None:
                payload["draft_id"] = int(args["draft_id"])
            for k in ("auto_mention_quoted_sender", "mentions"):
                if k in args:
                    payload[k] = args[k]
            res = local_post_json(INBOX_PORT, "/drafts", INBOX_REVIEW_TOKEN, payload, timeout=15)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if name == "zalo_set_thread_profile":
            payload = {
                "kind": args.get("kind"),
                "thread": args.get("thread"),
                "category": args.get("category"),
                "notes": args.get("notes", ""),
            }
            if "auto_reply_allowed" in args and args.get("auto_reply_allowed") is not None:
                payload["auto_reply_allowed"] = bool(args.get("auto_reply_allowed"))
            res = local_post_json(INBOX_PORT, "/thread-profiles", INBOX_REVIEW_TOKEN, payload, timeout=15)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if name == "zalo_send_message":
            payload = {
                "kind": args.get("kind"),
                "thread": args.get("thread"),
                "text": args.get("text"),
                "quote_event_id": args.get("quote_event_id", ""),
            }
            for k in (
                "idempotency_key", "draft_id", "expected_version", "context_last_live_id",
                "signature", "signature_style", "require_auto_reply_allowed",
                "auto_mention_quoted_sender", "mentions",
            ):
                if args.get(k) is not None:
                    payload[k] = args[k]
            res = local_post_json(BRIDGE_PORT, "/send/text", BRIDGE_CONTROL_TOKEN, payload, timeout=25)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if name == "zalo_send_media":
            payload = {
                "kind": args.get("kind"),
                "thread": args.get("thread"),
                "filename": args.get("filename"),
                "data_base64": args.get("data_base64"),
                "caption": args.get("caption", ""),
            }
            for k in ("idempotency_key", "draft_id", "expected_version", "context_last_live_id", "require_auto_reply_allowed"):
                if args.get(k) is not None:
                    payload[k] = args[k]
            res = local_post_json(BRIDGE_PORT, "/send/media", BRIDGE_CONTROL_TOKEN, payload, timeout=35)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if name == "zalo_react_message":
            res = local_post_json(
                BRIDGE_PORT, "/send/reaction", BRIDGE_CONTROL_TOKEN,
                {
                    "kind": args.get("kind"),
                    "thread": args.get("thread"),
                    "event_id": args.get("event_id"),
                    "reaction": args.get("reaction", "like"),
                },
                timeout=20,
            )
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if name == "zalo_recall_message":
            payload = {}
            for k in ("message_id", "event_id", "idempotency_key", "kind", "thread", "reason", "confirm_human_message"):
                if args.get(k) is not None:
                    payload[k] = args[k]
            res = local_post_json(BRIDGE_PORT, "/send/recall", BRIDGE_CONTROL_TOKEN, payload, timeout=20)
            return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]
        if is_extended_send_tool(name) and handle_zalo_extended_send is not None:
            return handle_zalo_extended_send(
                name,
                args,
                lambda p, payload, to: local_post_json(BRIDGE_PORT, p, BRIDGE_CONTROL_TOKEN, payload, timeout=to),
            )
        raise ValueError(f"Tool not available on zalo-send server: {name}")

    raise ValueError(f"Invalid mode: {mode}")


def make_handler(mode, server_name, tools):
    class MCPHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8", errors="replace")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _is_proxied_request(self):
            """True when the request arrives via an external reverse tunnel/proxy (e.g. Cloudflare)."""
            for h in ("CF-Connecting-IP", "Cf-Ray", "X-Forwarded-For", "X-Forwarded-Host"):
                if self.headers.get(h):
                    return True
            return False

        def _parse_mcp_route(self):
            """Returns (is_mcp_route, path_token_valid).
            Supports both:
              - /mcp (with Authorization: Bearer <MCP_ACCESS_TOKEN>)
              - /t/<MCP_ACCESS_TOKEN>/mcp (URL path-token auth for ChatGPT Custom MCP / Plugin ZIP)
            """
            raw_path = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
            if raw_path == "/mcp":
                return True, False
            m = re.fullmatch(r"/t/([A-Za-z0-9._~-]{32,256})/mcp", raw_path)
            if m:
                tok = m.group(1)
                valid = len(MCP_ACCESS_TOKEN) >= 32 and secrets.compare_digest(tok.encode("latin1"), MCP_ACCESS_TOKEN.encode("latin1"))
                return True, valid
            return False, None

        def _is_authorized(self, path_token_valid):
            if path_token_valid is True:
                return True
            auth = self.headers.get("Authorization", "").encode("latin1", errors="ignore")
            return len(MCP_ACCESS_TOKEN) >= 32 and secrets.compare_digest(auth, f"Bearer {MCP_ACCESS_TOKEN}".encode("latin1"))

        def do_OPTIONS(self):
            self.send_response(405)
            self.send_header("Allow", "POST")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            raw_path = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
            if raw_path == "/health":
                if self._is_proxied_request():
                    self.send_json(404, {"error": "Not found"})
                    return
                self.send_json(200, {"status": "ok", "server": server_name, "read_only": mode == "zalo-readonly", "tools": [t["name"] for t in tools]})
                return
            is_mcp, path_token_valid = self._parse_mcp_route()
            if is_mcp:
                if (raw_path.startswith("/t/") or self._is_proxied_request()) and not self._is_authorized(path_token_valid):
                    self.send_json(401, {"error": "MCP authorization required"})
                    return
                self.send_response(405)
                self.send_header("Allow", "POST")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_json(404, {"error": "Not found"})

        def do_POST(self):
            is_mcp, path_token_valid = self._parse_mcp_route()
            if not is_mcp:
                self.send_json(404, {"error": "Not found"})
                return
            raw_path = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
            if (raw_path.startswith("/t/") or self._is_proxied_request()) and not self._is_authorized(path_token_valid):
                self.send_json(401, {"error": "MCP authorization required"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self.send_json(400, {"error": "Invalid body size"})
                return
            if size <= 0 or size > 30 * 1024 * 1024:
                self.send_json(413, {"error": "Invalid body size"})
                return
            try:
                msg = json.loads(self.rfile.read(size).decode("utf-8"))
            except (ValueError, RecursionError):
                self.send_json(400, {"error": "Invalid JSON"})
                return
            if not isinstance(msg, dict) or not isinstance(msg.get("params", {}), dict):
                self.send_json(400, {"error": "Invalid MCP request"})
                return
            req_id = msg.get("id")
            method = msg.get("method", "")
            params = msg.get("params") or {}
            if method == "notifications/initialized":
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if method == "ping":
                self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {}})
                return
            if method == "initialize":
                proto = params.get("protocolVersion", "2025-03-26")
                self.send_json(200, {
                    "jsonrpc": "2.0", "id": req_id,
                    "result": {"protocolVersion": proto, "serverInfo": {"name": server_name, "version": "1.0.0"}, "capabilities": {"tools": {}}},
                })
                return
            if method == "tools/list":
                self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}})
                return
            if method == "tools/call":
                if not ALLOW_MCP_DATA:
                    self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": "MCP access to personal data is disabled."}],
                    }})
                    return
                if not self._is_authorized(path_token_valid):
                    self.send_json(401, {"error": "MCP authorization required"})
                    return
                tname = params.get("name", "")
                targs = params.get("arguments") or {}
                try:
                    content = call_tool_content(mode, tname, targs)
                    self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {"content": content, "isError": False}})
                except Exception as err:
                    self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": f"Error: {err}"}], "isError": True}})
                return
            self.send_json(200, {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})

    return MCPHandler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["zalo-readonly", "zalo-send"], required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if os.name != "nt":
        os.umask(0o077)
    if args.mode == "zalo-readonly":
        server_name, tools = "zalo-personal-readonly", [*ZALO_RO_TOOLS, *ZALO_EXTENDED_RO_TOOLS]
    else:
        server_name, tools = "zalo-personal-send", [*ZALO_SEND_TOOLS, *ZALO_EXTENDED_SEND_TOOLS]
    handler = make_handler(args.mode, server_name, tools)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"{server_name} listening on http://127.0.0.1:{args.port}/mcp", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
