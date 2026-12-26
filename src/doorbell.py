"""Durable, Gmail notifications without Zalo message data and shared Dot read receipts."""
import hmac
import json
import os
import smtplib
import sqlite3
import ssl
import tempfile
import threading
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

DOORBELL_SCHEMA = """
CREATE TABLE IF NOT EXISTS wake_queue (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 inbox_id INTEGER NOT NULL UNIQUE,
 kind TEXT NOT NULL,
 thread TEXT NOT NULL,
 event TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending',
 attempts INTEGER NOT NULL DEFAULT 0,
 next_attempt_at REAL NOT NULL DEFAULT 0,
 created_at REAL NOT NULL,
 sent_at REAL,
 last_error TEXT NOT NULL DEFAULT '',
 smtp_message_id TEXT NOT NULL DEFAULT '',
 coalesced_into_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_wake_queue_status_next ON wake_queue(status, next_attempt_at);
CREATE TABLE IF NOT EXISTS dot_read_state (
 key TEXT PRIMARY KEY,
 cursor_id INTEGER NOT NULL DEFAULT 0,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_by TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS dot_processed_ids (
 inbox_id INTEGER PRIMARY KEY,
 source TEXT NOT NULL,
 processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

BACKOFF_SCHEDULE = (2.0, 5.0, 15.0, 30.0, 60.0, 120.0, 300.0, 600.0)

DEFAULT_DOORBELL_CONFIG = {
    "enabled": False,
    "all_threads": False,
    "pilot_threads": [],
    "cooldown_seconds": 3.0,
    "group_coalesce_seconds": 0.0,
    "skip_ignored_noise": True,
    "skip_categories": ["oa", "fyi", "news", "muted"],
    "ref_message_id": "",
    "max_attempts": 8,
}


def load_doorbell_config(config_path):
    try:
        raw = json.loads(Path(config_path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError()
        cfg = {**DEFAULT_DOORBELL_CONFIG, **raw}
        for key in ("enabled", "all_threads", "skip_ignored_noise"):
            if type(cfg[key]) is not bool:
                raise ValueError()
        if not isinstance(cfg["pilot_threads"], list) or not all(
            isinstance(p, list) and len(p) == 2 and p[0] in ("direct", "group")
            and isinstance(p[1], str) and p[1] for p in cfg["pilot_threads"]
        ):
            raise ValueError()
        if (type(cfg["cooldown_seconds"]) not in (int, float) or not 0 <= cfg["cooldown_seconds"] <= 300
                or type(cfg["group_coalesce_seconds"]) not in (int, float) or not 0 <= cfg["group_coalesce_seconds"] <= 3600
                or type(cfg["max_attempts"]) is not int or not 1 <= cfg["max_attempts"] <= 20):
            raise ValueError()
        if not isinstance(cfg["skip_categories"], list) or not all(isinstance(c, str) for c in cfg["skip_categories"]):
            raise ValueError()
        cfg["skip_categories"] = [c.strip().lower() for c in cfg["skip_categories"] if c.strip()]
        if "env_path" in cfg and not isinstance(cfg["env_path"], str):
            raise ValueError()
        if not isinstance(cfg["ref_message_id"], str):
            raise ValueError()
        return cfg
    except (ValueError, OSError, TypeError):
        return dict(DEFAULT_DOORBELL_CONFIG)


def load_smtp_env(env_path):
    out = {}
    p = Path(env_path)
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def annotate_reply_binding(item):
    q_id = (item.get("quote_event_id") or "").strip()
    if q_id:
        item["reply_binding"] = {
            "mode": "quoted_target",
            "quote_event_id": q_id,
            "quote_preview": item.get("quote_preview") or "",
        }
    else:
        item["reply_binding"] = {
            "mode": "unquoted_thread_message",
            "do_not_auto_bind_to_other_task": True,
        }
    return item


def initialize(db):
    """Set the baseline once, preserving unacknowledged notifications on upgrade."""
    db.executescript(DOORBELL_SCHEMA)
    with db:
        db.execute("DELETE FROM wake_queue WHERE NOT EXISTS (SELECT 1 FROM inbox WHERE id=wake_queue.inbox_id)")
        db.execute("DELETE FROM dot_processed_ids WHERE NOT EXISTS (SELECT 1 FROM inbox WHERE id=dot_processed_ids.inbox_id)")
        db.execute("""INSERT OR IGNORE INTO dot_read_state(key,cursor_id,updated_by)
            SELECT 'live_shared', COALESCE(
                (SELECT MIN(inbox_id)-1 FROM wake_queue),
                (SELECT MAX(id) FROM inbox WHERE ingest_source='live'), 0), 'bootstrap'""")
        # inbox.id is an INTEGER PRIMARY KEY. Retention can remove the last row.
        db.execute("""UPDATE dot_read_state SET cursor_id=0, updated_by='retention'
            WHERE key='live_shared' AND cursor_id > (SELECT COALESCE(MAX(id),0) FROM inbox)""")


def get_shared_cursor(db):
    row = db.execute("SELECT cursor_id,updated_at,updated_by FROM dot_read_state WHERE key='live_shared'").fetchone()
    return tuple(row)


INBOUND = "ingest_source='live' AND direction='inbound' AND origin NOT IN ('human_self','dot_sent')"
UNREAD = INBOUND + " AND thread_permitted(kind,thread) AND NOT EXISTS (SELECT 1 FROM dot_processed_ids WHERE inbox_id=inbox.id)"


def page_signature(secret, ids, more):
    payload = json.dumps(["live-v1", ids, more], separators=(",", ":")).encode()
    return hmac.digest(secret.encode(), payload, "sha256").hex()


def read_page(db, server, limit, serialize):
    """Reading a page never marks it processed. Re-read after ACK to drain the queue."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Invalid page size")
    cursor = get_shared_cursor(db)[0]
    rows = db.execute(f"SELECT * FROM inbox WHERE id>? AND {UNREAD} ORDER BY id LIMIT ?",
                      (cursor, limit + 1)).fetchall()
    more = len(rows) > limit
    items = [annotate_reply_binding(serialize(row)) for row in rows[:limit]]
    ids = [item["id"] for item in items]
    return {"shared_cursor_id": cursor, "items": items, "count": len(ids),
            "inbox_ids": ids, "page_complete": True, "has_more": more,
            "page_token": page_signature(server.review, ids, more) if ids else None}


def ack_page(db, server, data):
    ids = data.get("inbox_ids")
    more = data.get("has_more")
    source = data.get("source")
    token = data.get("page_token")
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 100
            or any(type(i) is not int or i <= 0 for i in ids)
            or type(more) is not bool or data.get("page_complete") is not True
            or source not in ("gmail_wake", "scheduled")
            or not isinstance(token, str) or not token.isascii()
            or not hmac.compare_digest(token, page_signature(server.review, ids, more))):
        raise ValueError("Invalid read receipt")

    with server.write_lock, db:
        db.execute("BEGIN IMMEDIATE")
        cursor = get_shared_cursor(db)[0]
        new, seen = [], []
        for iid in ids:
            if not db.execute(f"SELECT 1 FROM inbox WHERE id=? AND {INBOUND} AND thread_permitted(kind,thread)", (iid,)).fetchone():
                raise ValueError("Page expired")
            result = db.execute("INSERT OR IGNORE INTO dot_processed_ids(inbox_id,source) VALUES(?,?)",
                                (iid, source))
            (new if result.rowcount else seen).append(iid)
        # Do not leap over an unacknowledged row, even if the policy changed mid-read.
        advance = not more and ids[-1] > cursor and not db.execute(
            f"SELECT 1 FROM inbox WHERE id>? AND id<=? AND {UNREAD} LIMIT 1",
            (cursor, ids[-1])).fetchone()
        if advance:
            cursor = ids[-1]
            db.execute("""UPDATE dot_read_state SET cursor_id=?,updated_at=CURRENT_TIMESTAMP,
                          updated_by=? WHERE key='live_shared'""", (cursor, source))
        return {"source": source, "newly_acked": new, "already_processed": seen,
                "shared_cursor_id": cursor, "cursor_advanced": advance}


def enqueue_new(db, worker, after_id):
    # Called after INSERT, before COMMIT. Only new rowids, never UPSERT updates.
    if not worker.enabled:
        return False
    now = time.time()
    skip_ignored = bool(worker.cfg.get("skip_ignored_noise", True))
    skip_cats = set(worker.cfg.get("skip_categories") or [])
    group_delay = float(worker.cfg.get("group_coalesce_seconds") or 0.0)
    rows = db.execute(f"SELECT id,kind,thread,event,triage_status,attention_reason FROM inbox WHERE id>? AND {INBOUND}", (after_id,))
    queued = False
    for iid, kind, thread, event, triage_status, attention_reason in rows:
        if skip_ignored:
            if attention_reason == "sticker_ignored":
                continue
            if kind == "group" and triage_status == "ignored":
                continue
        prof = db.execute("SELECT category FROM thread_profiles WHERE kind=? AND thread=?", (kind, thread)).fetchone()
        cat = (prof[0] if prof and prof[0] else "").strip().lower()
        if cat in skip_cats and (kind, thread) not in worker.pilots:
            continue
        if worker.eligible(kind, thread):
            immediate = (
                kind == "direct"
                or (kind, thread) in worker.pilots
                or cat in ("vip", "urgent")
                or attention_reason in ("group_mention", "group_names_me", "group_replies_to_me")
            )
            due_at = now if immediate else (now + group_delay)
            result = db.execute("""INSERT OR IGNORE INTO wake_queue
                (inbox_id,kind,thread,event,next_attempt_at,created_at) VALUES(?,?,?,?,?,?)""",
                (iid, kind, thread, event, due_at, now))
            queued |= bool(result.rowcount)
    return queued


def send_doorbell_email(smtp_cfg, ref_message_id=""):
    """Send a plain-text notification with no Zalo message data."""
    host = smtp_cfg.get("SMTP_HOST", "smtp.gmail.com")
    port = int(smtp_cfg.get("SMTP_PORT", "465"))
    user = smtp_cfg.get("SMTP_USER", "")
    pwd = smtp_cfg.get("SMTP_PASS", "")
    to_addr = smtp_cfg.get("WAKE_TO", "")
    subject = smtp_cfg.get("WAKE_SUBJECT", "Zalo Dot Bridge - New message notification")
    tls_mode = smtp_cfg.get("SMTP_TLS_MODE", "ssl").lower()
    if not user or not to_addr:
        raise RuntimeError("Missing SMTP_USER or WAKE_TO in doorbell.env")

    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg["Date"] = formatdate(usegmt=True)
    msg_id = make_msgid(domain=user.rsplit("@", 1)[-1])
    msg["Message-ID"] = msg_id
    if ref_message_id:
        msg["In-Reply-To"] = ref_message_id
        msg["References"] = ref_message_id
    msg.set_content(
        "Hello Dot,\n\n"
        "Zalo Dot Bridge has a new message available. Please check the connected Zalo inbox.\n\n"
        "This is an automated notification from Zalo Dot Bridge."
    )

    if tls_mode == "plain" and host in ("127.0.0.1", "localhost"):
        with smtplib.SMTP(host, port, timeout=10) as s:
            s.send_message(msg)
    elif tls_mode == "starttls":
        with smtplib.SMTP(host, port, timeout=15) as s:
            s.starttls(context=ssl.create_default_context())
            if pwd:
                s.login(user, pwd)
            s.send_message(msg)
    else:
        with smtplib.SMTP_SSL(host, port, timeout=15, context=ssl.create_default_context()) as s:
            s.login(user, pwd)
            s.send_message(msg)
    return msg_id


class DoorbellWorker:
    def __init__(self, db_path, config_path, write_lock, permitted):
        self.db_path = db_path
        self.write_lock = write_lock
        self.permitted = permitted
        self.config_path = Path(config_path)
        self.cfg = load_doorbell_config(config_path)
        self.enabled = self.cfg["enabled"]
        self.pilots = set(map(tuple, self.cfg["pilot_threads"]))
        self.env_path = Path(self.cfg.get("env_path") or Path(config_path).with_name("doorbell.env"))
        self._stop = threading.Event()
        self.wake_event = threading.Event()
        self._last_sent_at = 0.0
        self._last_error = ""
        self._thread = None

    def eligible(self, kind, thread):
        return (self.cfg["all_threads"] or (kind, thread) in self.pilots) and self.permitted(kind, thread)

    def set_enabled(self, enabled):
        # Keep SMTP credentials, destination, thread selection and paths file-only.
        if type(enabled) is not bool:
            raise ValueError("Expected boolean")
        with self.write_lock:
            cfg = dict(self.cfg, enabled=enabled)
            with tempfile.NamedTemporaryFile("w", dir=self.config_path.parent, delete=False) as f:
                try:
                    json.dump(cfg, f, indent=2)
                    f.flush()
                    os.replace(f.name, self.config_path)
                finally:
                    Path(f.name).unlink(missing_ok=True)
            self.cfg = cfg
            self.enabled = enabled
            if enabled and not (self._thread and self._thread.is_alive()):
                self.start()
            self.notify()

    def notify(self):
        self.wake_event.set()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=15000")
        return conn

    def start(self):
        if not self.enabled:
            return
        self._thread = threading.Thread(target=self._run_loop, name="doorbell-worker", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self.notify()

    def _run_loop(self):
        while not self._stop.is_set():
            try:
                conn = self._connect()
                try:
                    with self.write_lock, conn:
                        conn.execute("UPDATE wake_queue SET status='pending' WHERE status='sending'")
                        self._last_sent_at = conn.execute("SELECT COALESCE(MAX(sent_at),0) FROM wake_queue").fetchone()[0]
                    while not self._stop.is_set():
                        if not self.enabled:
                            self.wake_event.wait()
                            self.wake_event.clear()
                            continue
                        remaining = self._last_sent_at + self.cfg["cooldown_seconds"] - time.time()
                        if remaining > 0:
                            self._stop.wait(min(remaining, 60))
                            continue
                        if not self._send_due(conn):
                            self.wake_event.wait(timeout=1)
                            self.wake_event.clear()
                finally:
                    conn.close()
            except sqlite3.Error as exc:
                self._last_error = type(exc).__name__
                self._stop.wait(2)

    def _send_due(self, conn):
        with self.write_lock, conn:
            if not self.enabled:
                return False
            rows = conn.execute("""SELECT id,inbox_id,kind,thread,attempts FROM wake_queue
                WHERE status='pending' AND next_attempt_at<=? ORDER BY id LIMIT 200""",
                (time.time(),)).fetchall()
            claimed = []
            for row in rows:
                skip = (not self.eligible(row["kind"], row["thread"]) or
                        conn.execute("SELECT 1 FROM dot_processed_ids WHERE inbox_id=?",
                                     (row["inbox_id"],)).fetchone())
                conn.execute("UPDATE wake_queue SET status=? WHERE id=?",
                             ("skipped" if skip else "sending", row["id"]))
                if not skip:
                    claimed.append(row)
        if not claimed:
            return bool(rows)
        # SMTP is outside both the SQLite transaction and the inbox write lock.
        try:
            msg_id = send_doorbell_email(load_smtp_env(self.env_path), self.cfg["ref_message_id"])
        except Exception as exc:
            self._last_error = type(exc).__name__
            with self.write_lock, conn:
                for row in claimed:
                    attempts = row["attempts"] + 1
                    delay = BACKOFF_SCHEDULE[min(attempts-1, len(BACKOFF_SCHEDULE)-1)]
                    status = "failed" if attempts >= self.cfg["max_attempts"] else "pending"
                    conn.execute("""UPDATE wake_queue SET status=?, attempts=?, next_attempt_at=?,
                                  last_error=? WHERE id=?""",
                                 (status, attempts, time.time()+delay, self._last_error, row["id"]))
        else:
            self._last_sent_at = time.time()
            self._last_error = ""
            with self.write_lock, conn:
                lead = claimed[0]["id"]
                conn.execute("""UPDATE wake_queue SET status='signal_sent', attempts=attempts+1,
                    sent_at=?, last_error='', smtp_message_id=? WHERE id=?""",
                    (self._last_sent_at, msg_id, lead))
                conn.executemany("""UPDATE wake_queue SET status='coalesced',sent_at=?,
                    last_error='',coalesced_into_id=? WHERE id=?""",
                    [(self._last_sent_at, lead, r["id"]) for r in claimed[1:]])
        return True

    def status(self, db):
        cfg = self.cfg
        counts = {"pending": 0, "sending": 0, "signal_sent": 0, "coalesced": 0, "failed": 0}
        for r in db.execute("SELECT status, COUNT(*) AS c FROM wake_queue GROUP BY status").fetchall():
            counts[r["status"]] = int(r["c"])
        cursor_id, cursor_at, cursor_by = get_shared_cursor(db)
        proc_cnt = int(db.execute("SELECT COUNT(*) FROM dot_processed_ids").fetchone()[0])
        return {
            "enabled": cfg["enabled"],
            "all_threads": cfg.get("all_threads", False),
            "pilot_count": len(self.pilots),
            "cooldown_seconds": cfg["cooldown_seconds"],
            "group_coalesce_seconds": cfg.get("group_coalesce_seconds", 0.0),
            "skip_categories": cfg.get("skip_categories", []),
            "worker_alive": bool(self._thread and self._thread.is_alive()),
            "max_attempts": cfg["max_attempts"],
            "queue_counts": counts,
            "last_sent_at": self._last_sent_at or None,
            "last_error": self._last_error,
            "shared_cursor_id": cursor_id,
            "shared_cursor_updated_at": cursor_at,
            "shared_cursor_updated_by": cursor_by,
            "processed_ids_count": proc_cnt,
        }
