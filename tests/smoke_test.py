"""Automated smoke tests for zalo-personal-dot-bridge (no live Zalo account required)."""
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http_json(port, method, path, headers=None, payload=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    hdrs = dict(headers or {})
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        hdrs["Content-Length"] = str(len(body))
    c.request(method, path, body=body, headers=hdrs)
    r = c.getresponse()
    raw = r.read()
    c.close()
    if not raw:
        return r.status, {}
    try:
        return r.status, json.loads(raw.decode("utf-8"))
    except ValueError:
        return r.status, {"raw": raw.decode("utf-8", errors="replace")}


def wait_up(port, path="/health"):
    for _ in range(40):
        try:
            st, _ = http_json(port, "GET", path)
            if st == 200:
                return
        except Exception:
            time.sleep(0.1)
    raise RuntimeError(f"Service on port {port} did not start")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        allow_f = tmp_p / "allow.json"
        policy_f = tmp_p / "policy.json"
        db_f = tmp_p / "inbox.sqlite"
        allow_f.write_text(json.dumps([["direct", "u1"], ["direct", "u2"], ["direct", "oa_demo_1"], ["group", "g1"], ["group", "g2"]]))
        policy_f.write_text(json.dumps({"allow_all_threads": True, "send_enabled": False, "blocklist": []}))

        ingress = secrets.token_hex(24)
        review = secrets.token_hex(24)
        bridge_tok = secrets.token_hex(24)
        mcp_tok = secrets.token_hex(24)
        mcp_headers = {"Authorization": f"Bearer {mcp_tok}"}
        api_port = free_port()
        ro_port = free_port()
        send_port = free_port()

        env = {
            **os.environ,
            "INBOX_INGRESS_TOKEN": ingress,
            "INBOX_REVIEW_TOKEN": review,
            "BRIDGE_CONTROL_TOKEN": bridge_tok,
            "INBOX_PORT": str(api_port),
            "BRIDGE_PORT": str(free_port()),
            "ZALO_ALLOW_ALL_THREADS": "0",
            "ZALO_MCP_ALLOW_PERSONAL_DATA": "1",
            "ZALO_MCP_ACCESS_TOKEN": mcp_tok,
        }

        p_api = subprocess.Popen(
            [sys.executable, str(ROOT / "src/api.py"), "--db", str(db_f), "--allow", str(allow_f), "--policy", str(policy_f), "--port", str(api_port)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        p_ro = subprocess.Popen(
            [sys.executable, str(ROOT / "src/mcp_server.py"), "--mode", "zalo-readonly", "--port", str(ro_port)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        p_send = subprocess.Popen(
            [sys.executable, str(ROOT / "src/mcp_server.py"), "--mode", "zalo-send", "--port", str(send_port)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        try:
            wait_up(api_port)
            wait_up(ro_port)
            wait_up(send_port)

            # 1. Test bulk ingest + unknown->text caption promotion + deduplication
            st, res = http_json(
                api_port, "POST", "/events/bulk",
                {"Authorization": f"Bearer {ingress}"},
                {"events": [
                    {"kind": "direct", "thread": "u1", "event": "e1", "sender": "u1", "sender_name": "Alice", "thread_name": "Alice", "format": "text", "body": "Hello synced màn hình world", "attachment_meta": {"synced": True}},
                    {"kind": "direct", "thread": "u1", "event": "e1", "sender": "u1", "sender_name": "Alice", "thread_name": "Alice", "format": "text", "body": "Hello synced màn hình world", "attachment_meta": {"synced": True}},
                ]},
            )
            assert st == 200, res
            st_s, status_d = http_json(api_port, "GET", "/status", {"Authorization": f"Bearer {review}"})
            assert st_s == 200 and status_d["counts"]["total"] == 1, status_d

            # 2. Test MCP zalo-readonly: 24 strictly read-only tools (incl. reply_brief, media_batch, OA, unread & 4 extended zca-js groups), zero send-action tools, search works
            st, tl = http_json(ro_port, "POST", "/mcp", payload={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            names = [t["name"] for t in tl["result"]["tools"]]
            assert len(names) == 24 and "zalo_search_messages" in names and "zalo_list_action_queue" in names and "zalo_list_thread_profiles" in names and "zalo_resolve_contact" in names and "zalo_get_send_receipts_batch" in names and "zalo_list_oas" in names and "zalo_list_unread" in names and "zalo_get_reply_brief" in names and "zalo_get_media_batch" in names and "zalo_user_lookup" in names and "zalo_group_inspect" in names and "zalo_board_and_reminders" in names and "zalo_chat_org_read" in names, names
            assert all(t["annotations"]["readOnlyHint"] is True for t in tl["result"]["tools"])
            assert "zalo_send_message" not in names and "zalo_send_media" not in names and "zalo_manage_account" not in names
            st_sl, stl = http_json(send_port, "POST", "/mcp", payload={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            send_names = [t["name"] for t in stl["result"]["tools"]]
            assert st_sl == 200 and len(send_names) == 17 and "zalo_send_rich" in send_names and "zalo_manage_reminders" in send_names and "zalo_manage_account" in send_names, send_names
            status_request = {"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "zalo_inbox_status"}}
            st, _ = http_json(ro_port, "POST", "/mcp", payload=status_request)
            assert st == 401
            disabled_port = free_port()
            disabled_mcp = subprocess.Popen(
                [sys.executable, str(ROOT / "src/mcp_server.py"), "--mode", "zalo-readonly", "--port", str(disabled_port)],
                env={**env, "ZALO_MCP_ALLOW_PERSONAL_DATA": "0"}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            try:
                wait_up(disabled_port)
                st, denied = http_json(disabled_port, "POST", "/mcp", mcp_headers, status_request)
                assert st == 200 and denied["result"]["isError"] is True, denied
            finally:
                disabled_mcp.terminate()
                disabled_mcp.wait(timeout=5)
            st_c, canary_d = http_json(api_port, "GET", "/canary", {"Authorization": f"Bearer {review}"})
            assert st_c == 200 and canary_d["read_canary_ok"] is True, canary_d
            st_nf, rec_nf = http_json(api_port, "GET", "/receipts/nonexistent_key_1", {"Authorization": f"Bearer {review}"})
            assert st_nf == 200 and rec_nf["status"] == "NOT_FOUND" and rec_nf["retry_allowed"] is True, rec_nf

            st, sr = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                payload={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "zalo_search_messages", "arguments": {"query": "man hinh", "thread_name": "Alice"}}},
            )
            sdata = json.loads(sr["result"]["content"][0]["text"])
            assert not sr["result"]["isError"] and sdata["count"] == 1 and "màn hình" in sdata["items"][0]["body"]

            # 3. Test MCP zalo-send: 17 tools (5 internal triage/draft/profile/ack + 4 core send/react/recall + 8 extended zca-js action groups)
            st, sl = http_json(send_port, "POST", "/mcp", payload={"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
            snames = [t["name"] for t in sl["result"]["tools"]]
            assert snames == [
                "zalo_ack_live_page",
                "zalo_update_triage", "zalo_undo_triage", "zalo_save_draft", "zalo_set_thread_profile",
                "zalo_send_message", "zalo_send_media", "zalo_react_message", "zalo_recall_message",
                "zalo_send_rich", "zalo_manage_reminders", "zalo_manage_polls_notes", "zalo_manage_chat_org",
                "zalo_manage_friends", "zalo_manage_groups", "zalo_manage_business", "zalo_manage_account",
            ], snames
            assert "zalo_recall_message" not in names

            # 3b. Test v3 live vs sync separation, human_self auto-triage, style isolation, idempotency & stale-context 409
            st, ev1 = http_json(api_port, "POST", "/events", {"Authorization": f"Bearer {ingress}"}, {
                "kind": "direct", "thread": "u2", "event": "live_1", "sender": "u2", "sender_name": "Bob",
                "thread_name": "Bob", "format": "text", "body": "Are we meeting at 2pm?",
                "direction": "inbound", "origin": "other", "ingest_source": "live", "triage_status": "waiting_for_me"
            })
            assert st == 201, ev1
            st, aq1 = http_json(api_port, "GET", "/action-queue?status=all", {"Authorization": f"Bearer {review}"})
            assert len(aq1["waiting_for_me"]) == 1 and aq1["waiting_for_me"][0]["id"] == ev1["id"], aq1

            # Owner replies from phone -> auto-transitions waiting_for_me -> waiting_for_them
            st, ev2 = http_json(api_port, "POST", "/events", {"Authorization": f"Bearer {ingress}"}, {
                "kind": "direct", "thread": "u2", "event": "live_2", "sender": "owner", "sender_name": "Me",
                "thread_name": "Bob", "format": "text", "body": "Yes, 2pm works",
                "direction": "outbound", "origin": "human_self", "ingest_source": "live"
            })
            assert st == 201, ev2
            st, aq2 = http_json(api_port, "GET", "/action-queue?status=all", {"Authorization": f"Bearer {review}"})
            assert len(aq2["waiting_for_me"]) == 0 and len(aq2["waiting_for_them"]) == 1, aq2

            # Style samples exclude dot_sent and forward
            http_json(api_port, "POST", "/events", {"Authorization": f"Bearer {ingress}"}, {
                "kind": "direct", "thread": "u2", "event": "live_dot", "sender": "owner",
                "format": "text", "body": "Bot text", "direction": "outbound", "origin": "dot_sent", "ingest_source": "live"
            })
            st, sty = http_json(api_port, "GET", "/style-samples?limit=10", {"Authorization": f"Bearer {review}"})
            assert sty["count"] == 1 and sty["samples"][0]["body"] == "Yes, 2pm works", sty

            # Cursor ordering follows message time even with out-of-order imports.
            ingest_headers = {"Authorization": f"Bearer {ingress}"}
            review_headers = {"Authorization": f"Bearer {review}"}
            assert status_d["allow_all_threads"] is False
            historical_messages = [
                {"kind": "direct", "thread": "u1", "event": f"history-{day}", "sender": "u1",
                 "format": "text", "body": "History pagination", "received": f"2025-01-0{day} 12:00:00"}
                for day in (3, 1, 2)
            ]
            st, _ = http_json(api_port, "POST", "/events/bulk", ingest_headers, {"events": historical_messages})
            assert st == 200
            history_url = "/thread/direct/u1?since_ts=2025-01-01&until_ts=2025-01-03"
            _, first = http_json(api_port, "GET", history_url + "&limit=1", review_headers)
            assert first["has_more"] and first["messages"][0]["event"] == "history-3", first
            _, rest = http_json(api_port, "GET", history_url + f"&before_id={first['next_before_id']}", review_headers)
            assert [item["event"] for item in rest["messages"]] == ["history-1", "history-2"], rest

            # Draft approval, content binding, idempotency and stale context.
            body = {"kind": "direct", "thread": "u2", "body": "See you then"}
            claim = {"kind": "direct", "thread": "u2", "draft_body": body["body"], "expected_version": 1,
                     "idempotency_key": "smoke_k1", "payload_hash": "test_payload"}
            st, draft = http_json(api_port, "POST", "/drafts", review_headers, body)
            assert st == 200 and draft["version"] == 1
            claim["draft_id"] = draft["id"]
            approval_url = f"/drafts/{draft['id']}/approve"
            st, _ = http_json(api_port, "POST", "/receipts/claim", ingest_headers, claim)
            assert st == 403
            st, _ = http_json(api_port, "POST", "/policy", review_headers, {"send_enabled": True})
            assert st == 200
            st, denied = http_json(api_port, "POST", "/receipts/claim", ingest_headers, claim)
            assert st == 409 and denied.get("code") == "draft_not_approved", denied
            st, _ = http_json(api_port, "POST", approval_url, review_headers, {"expected_version": 1})
            assert st == 200
            st, denied = http_json(api_port, "POST", "/receipts/claim", ingest_headers, {**claim, "draft_body": "Changed"})
            assert st == 409 and denied.get("code") == "draft_content_mismatch", denied
            st, result = http_json(api_port, "POST", "/receipts/claim", ingest_headers, claim)
            assert st == 200 and result["action"] == "send", result
            st, _ = http_json(api_port, "POST", "/receipts/complete", ingest_headers, {
                "idempotency_key": "smoke_k1", "status": "sent", "zalo_msg_id": "z_1"
            })
            assert st == 200
            st, result = http_json(api_port, "POST", "/receipts/claim", ingest_headers, claim)
            assert st == 200 and result["action"] == "already_sent", result
            st, next_draft = http_json(api_port, "POST", "/drafts", review_headers, body)
            assert st == 200
            st, _ = http_json(api_port, "POST", f"/drafts/{next_draft['id']}/approve", review_headers, {"expected_version": 1})
            assert st == 200
            http_json(api_port, "POST", "/events", ingest_headers, {
                "kind": "direct", "thread": "u2", "event": "live_3", "sender": "u2",
                "format": "text", "body": "Actually 3pm?", "direction": "inbound", "origin": "other", "ingest_source": "live"
            })
            st, denied = http_json(api_port, "POST", "/receipts/claim", ingest_headers, {
                **claim, "idempotency_key": "smoke_k2", "draft_id": next_draft["id"],
            })
            assert st == 409 and denied.get("code") == "context_changed", (st, denied)

            # Structured mention approval: exact group quote, visible names,
            # immutable UID plan, stale context, kill switch, receipt and dedupe.
            send_tools = {t["name"]: t for t in sl["result"]["tools"]}
            for name in ("zalo_save_draft", "zalo_send_message"):
                props = send_tools[name]["inputSchema"]["properties"]
                assert "auto_mention_quoted_sender" in props and "mentions" in props
            group_event = {"kind": "group", "thread": "g1", "event": "quote-1",
                           "sender": "101", "sender_name": "Quỳnh", "thread_name": "Demo",
                           "body": "Hello", "format": "text", "direction": "inbound",
                           "ingest_source": "live"}
            st, group_res = http_json(api_port, "POST", "/events", ingest_headers, group_event)
            assert st == 201, group_res
            st, md = http_json(api_port, "POST", "/drafts", review_headers, {
                "kind": "group", "thread": "g1", "body": "Chào @Thạch!",
                "quote_event_id": "quote-1", "auto_mention_quoted_sender": True,
                "mentions": [{"uid":"202","name":"Thạch"}],
            })
            assert st == 200 and md["body"] == "@Quỳnh Chào @Thạch!", md
            assert md["mentions"] == [{"uid":"101","name":"Quỳnh"},{"uid":"202","name":"Thạch"}], md
            st, _ = http_json(api_port, "POST", "/drafts", review_headers, {
                "kind": "group", "thread": "g2", "body": "Chào", "quote_event_id": "quote-1",
                "auto_mention_quoted_sender": True,
            })
            assert st == 400
            st, _ = http_json(api_port, "POST", "/drafts", review_headers, {
                "kind": "group", "thread": "g1", "body": "@All", "mentions":[{"uid":"-1","name":"All"}],
            })
            assert st == 400
            st, _ = http_json(api_port, "POST", "/drafts", review_headers, {
                "kind":"direct","thread":"u1","body":"@Thạch","mentions":[{"uid":"202","name":"Thạch"}]
            })
            assert st == 400
            mc = {"kind":"group","thread":"g1","draft_id":md["id"],"expected_version":md["version"],
                  "quote_event_id": "quote-1", "draft_body":md["body"], "auto_mention_quoted_sender":True,
                  "mentions":md["mentions"], "payload_hash":"mention-payload", "idempotency_key":"mention_key1"}
            st, bad = http_json(api_port, "POST", "/receipts/claim", ingest_headers, mc)
            assert st == 409 and bad["code"] == "draft_not_approved", bad
            st, _ = http_json(api_port, "POST", f"/drafts/{md['id']}/approve", review_headers, {"expected_version":1})
            assert st == 200
            st, bad = http_json(api_port, "POST", "/receipts/claim", ingest_headers, {
                **mc, "mentions":[{"uid":"101","name":"Quỳnh"},{"uid":"303","name":"Thạch"}]})
            assert st == 409 and bad["code"] == "draft_mentions_mismatch", bad
            st, bad = http_json(api_port, "POST", "/receipts/claim", ingest_headers, {
                **mc, "mentions":[], "auto_mention_quoted_sender":False})
            assert st == 409 and bad["code"] == "draft_mentions_mismatch", bad
            st, ok = http_json(api_port, "POST", "/receipts/claim", ingest_headers, mc)
            assert st == 200 and ok["action"] == "send", ok
            st, rec = http_json(api_port, "POST", "/receipts/complete", ingest_headers, {
                "idempotency_key":"mention_key1", "status":"SENT", "zalo_msg_id":"mock_mention",
                "quoted_event_id":"quote-1","mentioned_uids":["101","202"]})
            assert st == 200 and rec["mentioned_uids"] == ["101","202"], rec
            st, ok = http_json(api_port, "POST", "/receipts/claim", ingest_headers, mc)
            assert st == 200 and ok["action"] == "already_sent" and ok["receipt"]["mentioned_uids"] == ["101","202"], ok
            st, _ = http_json(api_port, "POST", "/receipts/claim", ingest_headers, {**mc,"payload_hash":"other-uid"})
            assert st == 409
            # Draft edit invalidates approval and binds updated mention details.
            st, md2 = http_json(api_port,"POST","/drafts",review_headers, {
                "kind":"group","thread":"g1","body":"@Thạch tiếp tục","mentions":[{"uid":"202","name":"Thạch"}]})
            assert st==200
            st, _ = http_json(api_port,"POST",f"/drafts/{md2['id']}/approve",review_headers,{"expected_version":1})
            assert st==200
            st, md3 = http_json(api_port,"POST","/drafts",review_headers,{
                "kind":"group","thread":"g1","body":"@Quỳnh tiếp tục","mentions":[{"uid":"101","name":"Quỳnh"}],
                "draft_id":md2["id"]})
            assert st==200 and md3["version"]==2 and md3["status"]=="draft", md3
            st, bad = http_json(api_port,"POST","/receipts/claim",ingest_headers,{
                "kind":"group","thread":"g1","draft_id":md3["id"],"expected_version":2,"draft_body":md3["body"],
                "mentions":md3["mentions"],"payload_hash":"m2","idempotency_key":"mention_key2"})
            assert st==409 and bad["code"]=="draft_not_approved",bad

            # Thread profile set (manage/send) + list/filter (readonly)
            st, sp = http_json(
                send_port, "POST", "/mcp", mcp_headers,
                payload={"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
                    "name": "zalo_set_thread_profile",
                    "arguments": {"kind": "direct", "thread": "u2", "category": "colleague", "notes": "Fast replies", "auto_reply_allowed": True},
                }},
            )
            assert st == 200 and not sp["result"]["isError"], sp
            st, lp = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                payload={"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
                    "name": "zalo_list_thread_profiles",
                    "arguments": {"category": "colleague", "auto_reply_only": True},
                }},
            )
            lp_data = json.loads(lp["result"]["content"][0]["text"])
            assert st == 200 and not lp["result"]["isError"] and lp_data["count"] == 1 and lp_data["profiles"][0]["thread"] == "u2" and lp_data["profiles"][0]["auto_reply_allowed"] is True, lp_data
            # Also verify null limit defaults cleanly
            st, lp_null = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                payload={"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {
                    "name": "zalo_list_thread_profiles",
                    "arguments": {"limit": None},
                }},
            )
            assert st == 200 and not lp_null["result"]["isError"], lp_null

            # Node adapter.mjs mention triage check
            node_res = subprocess.run(
                ["node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import {projectRich} from './src/adapter.mjs';
const ev = projectRich({
  type: 1, threadId: 'g1', isSelf: false,
  data: {msgId: 'm1', uidFrom: 'u9', msgType: 'webchat', content: '@Alice handle this urgent task?', mentions: [{uid: 'u2', pos: 0, len: 6, type: 0}]}
}, {ownId: 'u_me', captureSelf: true});
assert.equal(ev.triage_status, 'ignored');
assert.equal(ev.triage_reason, 'group_mentions_other:Alice');
"""],
                cwd=str(ROOT), capture_output=True, text=True,
            )
            assert node_res.returncode == 0, node_res.stderr

            # 4. Test portal fails closed without OWNER_TAILSCALE_LOGIN & verify v3 portal backend routes + CSRF
            bad_portal = subprocess.run(
                [sys.executable, str(ROOT / "src/portal_server.py"), "--socket", str(tmp_p / "p.sock")],
                env={**env, "OWNER_TAILSCALE_LOGIN": ""},
                capture_output=True, text=True, timeout=5,
            )
            assert bad_portal.returncode != 0 and "fail-closed" in bad_portal.stderr

            # Verify Portal v3 backend routes (internal secret + owner login + CSRF)
            import threading
            from http.server import ThreadingHTTPServer
            sys.path.insert(0, str(ROOT / "src"))
            import portal_server
            portal_server.OWNER_LOGIN = "owner@example.com"
            portal_server.INBOX_PORT = api_port
            portal_server.INBOX_REVIEW_TOKEN = review
            portal_port = free_port()
            psrv = ThreadingHTTPServer(("127.0.0.1", portal_port), portal_server.BackendHandler)
            threading.Thread(target=psrv.serve_forever, daemon=True).start()
            try:
                auth_h = {
                    "X-Internal-Secret": portal_server.INTERNAL_SECRET,
                    "Tailscale-User-Login": portal_server.OWNER_LOGIN,
                }
                # Unauthenticated rejected
                st, _ = http_json(portal_port, "GET", "/api/action-queue")
                assert st == 403, st
                # Authorized GET /api/action-queue and /api/thread-profiles
                st, paq = http_json(portal_port, "GET", "/api/action-queue?status=all", auth_h)
                assert st == 200 and "waiting_for_me" in paq and "waiting_for_them" in paq, (st, paq)
                st, ptp = http_json(portal_port, "GET", "/api/thread-profiles", auth_h)
                assert st == 200 and isinstance(ptp, list) and len(ptp) == 1, (st, ptp)
                # POST without CSRF rejected
                st, _ = http_json(portal_port, "POST", "/api/thread-profiles", auth_h, {"kind": "direct", "thread": "u2", "category": "friend"})
                assert st == 403, st
                # POST with CSRF succeeds
                csrf_h = {**auth_h, "X-CSRF-Token": portal_server.CSRF_TOKEN}
                st, pup = http_json(portal_port, "POST", "/api/thread-profiles", csrf_h, {"kind": "direct", "thread": "u2", "category": "friend", "auto_reply_allowed": False})
                assert st == 200 and pup["category"] == "friend" and pup["auto_reply_allowed"] is False, (st, pup)
                st, pt1 = http_json(portal_port, "POST", "/api/triage/update", csrf_h, {"message_id": ev1["id"], "status": "done", "reason": "portal_done", "actor": "portal"})
                assert st == 200 and pt1["new_status"] == "done", (st, pt1)
                st, pt2 = http_json(portal_port, "POST", "/api/triage/undo", csrf_h, {"message_id": ev1["id"], "actor": "portal"})
                assert st == 200 and pt2["restored_status"] == "waiting_for_them", (st, pt2)
                # HTML/JS syntax check for chat, queue, control + regression guards
                import re as _re
                for v in ("chat", "queue", "control"):
                    html = portal_server.render_apple_pwa(v)
                    assert "Hàng chờ" in html and "profThreadSelect" in html
                    assert "isEditingControlForm()" in html
                    assert "querySelectorAll('.sidebar .seg-btn')" in html
                    m_sc = _re.search(r"<script>([\s\S]*?)</script>", html)
                    assert m_sc, f"Missing script in {v}"
                    js_chk = subprocess.run(["node", "--check"], input=m_sc.group(1), text=True, capture_output=True)
                    assert js_chk.returncode == 0, js_chk.stderr
            finally:
                psrv.shutdown()
                psrv.server_close()

            # Verify OA auto-tagging, /threads/oas endpoint & zalo_list_oas MCP tool
            st_oa, _ = http_json(
                api_port, "POST", "/events", {"Authorization": f"Bearer {ingress}"},
                {"kind": "direct", "thread": "oa_demo_1", "event": "oa_ev_1", "sender": "oa_demo_1", "sender_name": "Demo Support OA", "thread_name": "Demo Support OA", "is_oa": True, "format": "text", "body": "Welcome to Demo Support OA"},
            )
            assert st_oa == 201, st_oa
            st_oas, oas_list = http_json(api_port, "GET", "/threads/oas?query=demo", {"Authorization": f"Bearer {review}"})
            assert st_oas == 200 and len(oas_list) == 1 and oas_list[0]["thread"] == "oa_demo_1", (st_oas, oas_list)
            st_mcp_oas, mcp_oas = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                {"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {"name": "zalo_list_oas", "arguments": {"query": "demo"}}},
            )
            assert st_mcp_oas == 200 and "Demo Support OA" in mcp_oas["result"]["content"][0]["text"], mcp_oas

            # Verify message recall lifecycle: cliMsgId backfill, lookup-recall (id/event/idempotency_key),
            # /events/recalled marking + send_receipt RECALLED + idempotent repeat, and disabled/unauth MCP denial
            ingress_headers = {"Authorization": f"Bearer {ingress}"}
            st_d_rec, draft_rec = http_json(
                api_port, "POST", "/drafts", review_headers,
                {"kind": "direct", "thread": "u1", "body": "Oops wrong message"},
            )
            assert st_d_rec == 200, draft_rec
            st_ap_rec, _ = http_json(
                api_port, "POST", f"/drafts/{draft_rec['id']}/approve", review_headers,
                {"expected_version": draft_rec["version"]},
            )
            assert st_ap_rec == 200
            st_cl_rec, cl_rec = http_json(
                api_port, "POST", "/receipts/claim", ingress_headers,
                {
                    "idempotency_key": "recall_test_idem_1",
                    "draft_id": draft_rec["id"],
                    "expected_version": draft_rec["version"],
                    "kind": "direct",
                    "thread": "u1",
                    "draft_body": "Oops wrong message",
                    "payload_hash": "hash_recall_1",
                },
            )
            assert st_cl_rec == 200, cl_rec
            st_cp_rec, _ = http_json(
                api_port, "POST", "/receipts/complete", ingress_headers,
                {"idempotency_key": "recall_test_idem_1", "status": "SENT", "zalo_msg_id": "dot_recall_ev_1"},
            )
            assert st_cp_rec == 200
            st_rc1, rc1 = http_json(
                api_port, "POST", "/events", ingress_headers,
                {
                    "kind": "direct", "thread": "u1", "event": "dot_recall_ev_1",
                    "sender": "owner", "sender_name": "Dot", "thread_name": "Alice",
                    "format": "text", "body": "Oops wrong message",
                    "direction": "outbound", "origin": "dot_sent", "ingest_source": "live",
                    "attachment_meta": {"sent_by": "dot", "idempotency_key": "recall_test_idem_1"},
                },
            )
            assert st_rc1 == 201, rc1
            # Duplicate selfListen echo backfills cliMsgId without 409 conflict
            st_rc2, rc2 = http_json(
                api_port, "POST", "/events", ingress_headers,
                {
                    "kind": "direct", "thread": "u1", "event": "dot_recall_ev_1",
                    "sender": "owner", "sender_name": "Me", "thread_name": "Alice",
                    "format": "text", "body": "Oops wrong message",
                    "direction": "outbound", "origin": "human_self", "ingest_source": "live",
                    "attachment_meta": {"cliMsgId": "1735000000123"},
                },
            )
            assert st_rc2 == 200 and rc2["id"] == rc1["id"], rc2
            # Lookup works by message_id, event_id, and idempotency_key
            for lp in (
                {"message_id": rc1["id"]},
                {"event_id": "dot_recall_ev_1", "kind": "direct", "thread": "u1"},
                {"idempotency_key": "recall_test_idem_1"},
            ):
                st_lk, lk = http_json(api_port, "POST", "/events/lookup-recall", ingress_headers, lp)
                assert st_lk == 200 and lk["cli_msg_id"] == "1735000000123" and lk["origin"] == "dot_sent" and lk["from_send_receipt"] is True, (lp, st_lk, lk)
            # Mark recalled -> inbox recalled=True, receipt status=RECALLED, repeat is idempotent
            st_mk1, mk1 = http_json(
                api_port, "POST", "/events/recalled", ingress_headers,
                {"kind": "direct", "thread": "u1", "event_id": "dot_recall_ev_1", "cli_msg_id": "1735000000123", "actor": "dot", "reason": "dot_wrong_content", "idempotency_key": "recall_test_idem_1"},
            )
            assert st_mk1 == 200 and mk1["marked"] is True and mk1["already_recalled"] is False, mk1
            st_mk2, mk2 = http_json(
                api_port, "POST", "/events/recalled", ingress_headers,
                {"kind": "direct", "thread": "u1", "event_id": "dot_recall_ev_1", "cli_msg_id": "1735000000123", "actor": "dot", "reason": "dot_wrong_content"},
            )
            assert st_mk2 == 200 and mk2["marked"] is True and mk2["already_recalled"] is True, mk2
            st_th, th_res = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                {"jsonrpc": "2.0", "id": 101, "method": "tools/call", "params": {"name": "zalo_read_thread", "arguments": {"kind": "direct", "thread": "u1"}}},
            )
            assert st_th == 200, th_res
            th_data = json.loads(th_res["result"]["content"][0]["text"])
            recalled_items = [m for m in th_data["messages"] if m["event"] == "dot_recall_ev_1"]
            assert len(recalled_items) == 1 and recalled_items[0]["recalled"] is True and recalled_items[0]["recall_reason"] == "dot_wrong_content", recalled_items
            st_rc_rec, rc_rec = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                {"jsonrpc": "2.0", "id": 102, "method": "tools/call", "params": {"name": "zalo_get_send_receipt", "arguments": {"idempotency_key": "recall_test_idem_1"}}},
            )
            assert st_rc_rec == 200 and json.loads(rc_rec["result"]["content"][0]["text"])["status"] == "RECALLED", rc_rec
            # Verify zalo_recall_message refused when unauthenticated or personal data disabled
            recall_req = {"jsonrpc": "2.0", "id": 103, "method": "tools/call", "params": {"name": "zalo_recall_message", "arguments": {"event_id": "dot_recall_ev_1"}}}
            st_ru, _ = http_json(send_port, "POST", "/mcp", payload=recall_req)
            assert st_ru == 401, st_ru
            disabled_send_port = free_port()
            disabled_send_mcp = subprocess.Popen(
                [sys.executable, str(ROOT / "src/mcp_server.py"), "--mode", "zalo-send", "--port", str(disabled_send_port)],
                env={**env, "ZALO_MCP_ALLOW_PERSONAL_DATA": "0"}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            )
            try:
                wait_up(disabled_send_port)
                st_rd, denied_rd = http_json(disabled_send_port, "POST", "/mcp", mcp_headers, recall_req)
                assert st_rd == 200 and denied_rd["result"]["isError"] is True, denied_rd
            finally:
                disabled_send_mcp.terminate()
                disabled_send_mcp.wait(timeout=5)

            st, _ = http_json(api_port, "POST", "/allowlist", review_headers, {"allowlist": [["direct", "u1"]]})
            assert st == 200
            _, live = http_json(api_port, "GET", "/live-inbox", review_headers)
            assert all(msg["thread"] != "u2" for msg in live["items"]), live
            _, listed_receipt = http_json(api_port, "GET", "/receipts/smoke_k1", review_headers)
            assert listed_receipt["status"] == "NOT_FOUND", listed_receipt

            # 12. Test zca_action_log audit + instant thread_summary rename sync
            st_aud, res_aud = http_json(
                api_port, "POST", "/zca/audit",
                {"Authorization": f"Bearer {ingress}"},
                {"action": "set_alias", "kind": "direct", "thread": "u1", "status": "ok", "summary": "renamed", "new_name": "Alice Renamed"},
            )
            assert st_aud == 200 and res_aud["ok"] and res_aud["thread_summary_updated"] is True, (st_aud, res_aud)
            st_al, res_al = http_json(api_port, "GET", "/zca/audit?limit=5", {"Authorization": f"Bearer {review}"})
            assert st_al == 200 and res_al["count"] >= 1 and res_al["items"][0]["action"] == "set_alias", (st_al, res_al)
            st_rc, res_rc = http_json(api_port, "GET", "/contacts/resolve?q=alice%20renamed", {"Authorization": f"Bearer {review}"})
            assert st_rc == 200 and res_rc["count"] >= 1 and res_rc["candidates"][0]["display_name"] == "Alice Renamed", (st_rc, res_rc)

            # 13. Test v3.5.2 speed/context tools: sync-aliases (non-overwriting), zalo_get_reply_brief, compact action_queue, zalo_get_media_batch
            st_sa, res_sa = http_json(
                api_port, "POST", "/thread-profiles/sync-aliases", review_headers,
                {"aliases": [{"userId": "u1", "alias": "Alice VIP"}], "groups": []},
            )
            assert st_sa == 200 and res_sa["ok"] and res_sa["inserted"] == 1 and res_sa["skipped_existing"] == 0, (st_sa, res_sa)
            # Re-syncing u1 with a different alias MUST NOT overwrite existing non-empty notes
            st_sa2, res_sa2 = http_json(
                api_port, "POST", "/thread-profiles/sync-aliases", review_headers,
                {"aliases": [{"userId": "u1", "alias": "Should Not Overwrite"}], "groups": []},
            )
            assert st_sa2 == 200 and res_sa2["ok"] and res_sa2["inserted"] == 0 and res_sa2["skipped_existing"] == 1, (st_sa2, res_sa2)
            st_rb, rb_mcp = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                {"jsonrpc": "2.0", "id": 110, "method": "tools/call", "params": {"name": "zalo_get_reply_brief", "arguments": {"query": "Alice VIP"}}},
            )
            rb_data = json.loads(rb_mcp["result"]["content"][0]["text"])
            assert st_rb == 200 and not rb_mcp["result"].get("isError") and rb_data["found"] is True and rb_data["thread_info"]["thread"] == "u1" and "Alice VIP" in rb_data["profile"]["notes"] and rb_data["suggested_idempotency_key"].startswith("dot-d-"), rb_data
            # Permission enforcement: u2 was removed from allowlist above -> /reply-brief must reject u2
            st_rb_deny, _ = http_json(api_port, "GET", "/reply-brief?kind=direct&thread=u2", review_headers)
            assert st_rb_deny == 403, st_rb_deny
            # Compact action_queue via MCP
            st_aqc, aqc_mcp = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                {"jsonrpc": "2.0", "id": 111, "method": "tools/call", "params": {"name": "zalo_list_action_queue", "arguments": {"limit": 10}}},
            )
            assert st_aqc == 200 and not aqc_mcp["result"].get("isError"), aqc_mcp
            # zalo_get_media_batch gracefully reports missing media per item without crashing batch
            st_mb, mb_mcp = http_json(
                ro_port, "POST", "/mcp", mcp_headers,
                {"jsonrpc": "2.0", "id": 112, "method": "tools/call", "params": {"name": "zalo_get_media_batch", "arguments": {"message_ids": [999999]}}},
            )
            mb_data = json.loads(mb_mcp["result"]["content"][0]["text"])
            assert st_mb == 200 and not mb_mcp["result"].get("isError") and mb_data["count"] == 1 and mb_data["items"][0]["ok"] is False, mb_data

            print("PASS: smoke tests including default-denied MCP, approval binding, history cursors, permission revocation and portal CSRF")
        finally:
            for p in (p_api, p_ro, p_send):
                p.terminate()
                p.wait(timeout=5)


if __name__ == "__main__":
    main()
