"""Offline integration test. The only SMTP listener is a fake on loopback."""
import concurrent.futures
import email
import json
import math
import os
import secrets
import socketserver
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from email.policy import default
from pathlib import Path

from smoke_test import ROOT, free_port, http_json, wait_up


class SMTP(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 local test\r\n")
        for line in self.rfile:
            command = line.split()[0].upper()
            if command == b"DATA":
                self.wfile.write(b"354 go\r\n")
                parts = []
                while True:
                    part = self.rfile.readline()
                    if not part:
                        return
                    if part == b".\r\n":
                        break
                    parts.append(part)
                raw = b"".join(parts)
                if self.server.fail:
                    self.wfile.write(b"451 temporary failure\r\n")
                    continue
                self.server.mail.append(email.message_from_bytes(raw, policy=default))
            if command == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                break
            self.wfile.write(b"250 OK\r\n")


def wait_until(condition, seconds=6):
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            raise AssertionError("Timed out waiting for " + str(condition))
        time.sleep(.01)


def run(tmp, smtp):
    api, ro, state = free_port(), free_port(), free_port()
    ingress, review, mcp = [secrets.token_hex(24) for _ in range(3)]
    env = dict(os.environ, INBOX_PORT=str(api), INBOX_INGRESS_TOKEN=ingress, INBOX_REVIEW_TOKEN=review,
               BRIDGE_CONTROL_TOKEN=secrets.token_hex(24), ZALO_MCP_ACCESS_TOKEN=mcp,
               DOORBELL_CONFIG_PATH=str(tmp / "doorbell.json"), ZALO_MCP_ALLOW_PERSONAL_DATA="1",
               ZALO_ALLOW_ALL_THREADS="0", INBOX_MEDIA_DIR="", INBOX_RETENTION_DAYS="0")
    (tmp / "allow").write_text(json.dumps([["direct", "pilot"], ["group", "other"]]))
    (tmp / "policy").write_text("{}")
    (tmp / "doorbell.env").write_text(
        f"SMTP_HOST=127.0.0.1\nSMTP_PORT={smtp.server_address[1]}\nSMTP_TLS_MODE=plain\n"
        "SMTP_USER=from@example.invalid\nWAKE_TO=to@example.invalid\n")
    cfg = {"enabled": False, "pilot_threads": [["direct", "pilot"]], "cooldown_seconds": 0,
           "ref_message_id": "<fixed@example.invalid>", "max_attempts": 3}
    procs = {}
    def start(port, file, *args):
        procs[port] = subprocess.Popen([sys.executable, str(ROOT / "src" / file), *args, "--port", str(port)],
                                       env=env, stdout=subprocess.DEVNULL)
        wait_up(port)

    def restart():
        if api in procs:
            procs[api].terminate()
            procs[api].wait(4)
        (tmp / "doorbell.json").write_text(json.dumps(cfg))
        start(api, "api.py", "--allow", str(tmp / "allow"), "--db", str(tmp / "db"), "--policy", str(tmp / "policy"))

    def call(path, payload=None, token=review, expected=200):
        st, res = http_json(api, "GET" if payload is None else "POST", path, {"Authorization": "Bearer " + token}, payload)
        assert st == expected, (st, res)
        return res

    def tool(port, name, args, error=False):
        st, res = http_json(port, "POST", "/mcp", {"Authorization": "Bearer " + mcp},
                            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
        assert st == 200 and res["result"]["isError"] == error, res
        if not error:
            return json.loads(res["result"]["content"][0]["text"])

    def read(limit=10):
        return tool(ro, "zalo_list_inbox", {"source": "unprocessed", "limit": limit})

    def receipt(page, source="gmail_wake"):
        return dict(source=source, **{k: page[k] for k in ("inbox_ids", "page_token", "has_more", "page_complete")})

    def ack(page, source="gmail_wake"):
        return tool(state, "zalo_ack_live_page", receipt(page, source))

    def event(i, **kw):
        return dict({"kind": "direct", "thread": "pilot", "event": str(i), "sender": "private-sender",
                     "format": "text", "body": "private-body", "ingest_source": "live"}, **kw)

    def insert(i, **kw):
        return call("/events", event(i, **kw), ingress, 201)["id"]

    def counts():
        return call("/doorbell/status")["queue_counts"]

    try:
        restart()
        start(ro, "mcp_server.py", "--mode", "zalo-readonly")
        start(state, "mcp_server.py", "--mode", "zalo-send")
        call("/doorbell/status", token=ingress, expected=401)
        call("/doorbell/config", {"enabled": "false"}, expected=400)
        call("/doorbell/config", {"env_path": "bad"}, expected=400)
        off_id = insert("disabled")
        assert read()["inbox_ids"] == [off_id] and sum(counts().values()) == 0
        ack(read(), "scheduled")
        call("/doorbell/config", {"enabled": True})
        cfg["enabled"] = True
        insert("own", direction="outbound")
        insert("dot", origin="dot_sent")
        insert("history", ingest_source="sync")
        insert("history-meta", attachment_meta={"synced": True})
        group_id = insert("group", kind="group", thread="other")
        assert read()["inbox_ids"] == [group_id] and sum(counts().values()) == 0
        ack(read(), "scheduled")

        # A failure in the outbox insert must roll the inbox insert back as well.
        with sqlite3.connect(tmp / "db") as db:
            db.execute("""CREATE TRIGGER test_rollback BEFORE INSERT ON wake_queue
                          BEGIN SELECT RAISE(ABORT, 'test'); END""")
            call("/events", event("rollback"), ingress, 503)
            assert not db.execute("SELECT 1 FROM inbox WHERE event='rollback'").fetchone()
            db.execute("DROP TRIGGER test_rollback")

        elapsed = []
        for i in range(20):
            t = time.monotonic()
            iid = insert(i, quote_event_id="original" if i == 0 else "")
            wait_until(lambda: len(smtp.mail) == i+1)
            page = read()
            elapsed.append(1000*(time.monotonic()-t))
            assert page["inbox_ids"] == [iid] and page["shared_cursor_id"] < iid
            binding = page["items"][0]["reply_binding"]
            if i == 0:
                assert binding["quote_event_id"] == "original"
                tool(ro, "zalo_ack_live_page", receipt(page), True)
                call("/dot/cursor/ack", dict(receipt(page), inbox_ids=[iid+10]), expected=400)
                call("/dot/cursor/ack", dict(receipt(page), page_complete=False), expected=400)
                assert read()["inbox_ids"] == [iid]
            else:
                assert binding["do_not_auto_bind_to_other_task"]
            assert ack(page)["newly_acked"] == [iid]
        assert counts()["signal_sent"] == 20
        assert not call("/events", event(19), ingress)["new"]
        assert read()["count"] == 0

        cfg.update(all_threads=True, cooldown_seconds=.25, ref_message_id="")
        restart()
        batch = [event(i, kind="group", thread="other") for i in range(20,30)]
        call("/events/bulk", {"events": batch + batch}, ingress)
        wait_until(lambda: counts()["coalesced"] == 9)
        assert len(smtp.mail) == 21
        first = read(4)
        assert first["count"] == 4 and first["has_more"]
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda src: ack(first, src), ["gmail_wake", "scheduled"]))
        assert sorted(len(r["newly_acked"]) for r in results) == [0,4]
        assert all(not r["cursor_advanced"] for r in results)
        restart()
        rest = read()
        assert rest["count"] == 6 and not rest["has_more"]
        assert not set(first["inbox_ids"]).intersection(rest["inbox_ids"])
        assert ack(rest)["shared_cursor_id"] == rest["inbox_ids"][-1]
        assert not ack(first)["newly_acked"]

        smtp.fail = True
        lost = insert("lost")
        with sqlite3.connect(tmp / "db") as db:
            wait_until(lambda: db.execute("SELECT attempts FROM wake_queue WHERE inbox_id=?", (lost,)).fetchone()[0] == 1)
            assert ack(read(), "scheduled")["newly_acked"] == [lost]
            retry = insert("retry")
            wait_until(lambda: db.execute("SELECT attempts FROM wake_queue WHERE inbox_id=?", (retry,)).fetchone()[0] == 1)
            assert counts()["pending"] == 2
            procs[api].terminate()
            procs[api].wait(4)
            db.execute("UPDATE wake_queue SET status='sending' WHERE inbox_id=?", (retry,))
            db.commit()
        smtp.fail = False
        restart()
        wait_until(lambda: counts()["signal_sent"] == 22)
        assert counts()["skipped"] == 1 and len(smtp.mail) == 22
        assert ack(read())["newly_acked"] == [retry]
        assert read()["count"] == 0
        call("/doorbell/config", {"enabled": False})
        denied_id = insert("revoked", kind="group", thread="other")
        before = read()
        assert before["inbox_ids"] == [denied_id]
        call("/allowlist", {"allowlist": [["direct", "pilot"]]})
        assert not read()["count"]
        call("/dot/cursor/ack", receipt(before), expected=400)
        assert len(smtp.mail) == 22
        for index, msg in enumerate(smtp.mail):
            assert msg["Subject"] == "Zalo Dot Bridge - New message notification"
            assert msg["Date"].datetime.tzinfo is not None
            assert msg.get_content_type() == "text/plain" and not msg.is_multipart()
            assert msg.get_content().replace("\r\n", "\n") == (
                "Hello Dot,\n\n"
                "Zalo Dot Bridge has a new message available. Please check the connected Zalo inbox.\n\n"
                "This is an automated notification from Zalo Dot Bridge.\n"
            )
            expected_ref = "<fixed@example.invalid>" if index < 20 else None
            assert msg["In-Reply-To"] == msg["References"] == expected_ref
            assert "private-" not in str(msg) and "pilot" not in str(msg)
        assert len({msg["Message-ID"] for msg in smtp.mail}) == len(smtp.mail)
        print("PASS offline loopback SMTP → MCP, 20 single, 10 burst, concurrent ACK, retry, restart, scheduled catch-up")
        for q in (.5, .95):
            print(f"p{int(q*100)} = {sorted(elapsed)[math.ceil(len(elapsed)*q)-1]:.1f} ms (local simulation only)")
    finally:
        for p in procs.values():
            p.terminate()
            p.wait(5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, socketserver.ThreadingTCPServer(("127.0.0.1", 0), SMTP) as smtp:
        smtp.mail, smtp.fail = [], False
        threading.Thread(target=smtp.serve_forever, daemon=True).start()
        try:
            run(Path(tmp), smtp)
        finally:
            smtp.shutdown()
