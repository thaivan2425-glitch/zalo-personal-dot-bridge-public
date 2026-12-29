"""Private inbox & media store for a single Zalo account.
Supports both strict allowlist mode (default for demo.py) and full all-chats mode via policy.json.
"""
import argparse
import doorbell
import base64
import hmac
import json
import secrets
import unicodedata
import os
PORTAL_PUBLIC_URL = os.getenv("PORTAL_PUBLIC_URL", "").strip().rstrip("/")
import re
import shutil
import sqlite3
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def safe_chmod(target, mode=0o600):
    if os.name == "nt":
        return
    try:
        os.chmod(target, mode)
    except OSError:
        pass

ALLOWED_ZALO_CDN_SUFFIXES = (".zdn.vn", ".zadn.vn", ".dlfl.vn", ".zalo.me", ".zaloapp.com", ".zalo.cloud", ".vngcloud.vn", ".zing.vn")
MAX_LAZY_MEDIA_BYTES = 20 * 1024 * 1024
ALLOW_ALL_THREADS = os.getenv("ZALO_ALLOW_ALL_THREADS") == "1"


def is_allowed_zalo_cdn(url):
    try:
        u = urlparse(url)
        if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
            return False
        host = (u.hostname or "").lower()
        return any(host.endswith(s) or host == s[1:] for s in ALLOWED_ZALO_CDN_SUFFIXES)
    except Exception:
        return False


class RejectMediaRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_media_path(media_dir, value):
    if not media_dir or not value:
        return None
    try:
        resolved = Path(value).resolve()
        root = Path(media_dir).resolve()
        if resolved != root and resolved.is_relative_to(root):
            return resolved
    except (OSError, RuntimeError, ValueError):
        pass
    return None



def render_pdf_pages_jpeg(pdf_path, max_pages=5):
    """Render scanned PDF pages to compact JPEG base64 list using pdftoppm."""
    import tempfile
    if not Path("/usr/bin/pdftoppm").is_file():
        return []
    pages = []
    total_bytes = 0
    try:
        with tempfile.TemporaryDirectory() as tmpd:
            prefix = str(Path(tmpd) / "pg")
            subprocess.run(
                ["/usr/bin/pdftoppm", "-jpeg", "-jpegopt", "quality=75", "-r", "130", "-f", "1", "-l", str(max_pages), str(pdf_path), prefix],
                timeout=20, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for jf in sorted(Path(tmpd).glob("pg-*.jpg")):
                raw = jf.read_bytes()
                if not raw or len(raw) > 800 * 1024 or (total_bytes + len(raw)) > 2800 * 1024:
                    break
                total_bytes += len(raw)
                pages.append(base64.b64encode(raw).decode("ascii"))
    except Exception:
        return []
    return pages


def convert_jxl_to_jpg(jxl_path, out_jpg):
    """Convert JPEG XL to JPEG using djxl (libjxl-tools) with ffmpeg fallback."""
    candidates = []
    djxl_bin = shutil.which("djxl") or ("/usr/bin/djxl" if Path("/usr/bin/djxl").is_file() else None)
    ffmpeg_bin = shutil.which("ffmpeg") or ("/usr/bin/ffmpeg" if Path("/usr/bin/ffmpeg").is_file() else None)
    if djxl_bin:
        candidates.append([djxl_bin, str(jxl_path), str(out_jpg), "-q", "90"])
    if ffmpeg_bin:
        candidates.append([ffmpeg_bin, "-y", "-loglevel", "error", "-i", str(jxl_path), "-frames:v", "1", str(out_jpg)])
    for cmd in candidates:
        try:
            subprocess.run(cmd, timeout=15, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if out_jpg.is_file() and out_jpg.stat().st_size > 0:
                safe_chmod(out_jpg, 0o600)
                return True
        except Exception:
            out_jpg.unlink(missing_ok=True)
    return False


def lazy_fetch_zalo_media(db, row, media_dir, allow_preview=False):
    """Fetch media from allowed Zalo CDN. Distinguishes original file (href) from cover/thumbnail (thumb)."""
    if not media_dir:
        return None, None, False, "media_dir_not_configured"
    meta = json.loads(row["attachment_meta"] or "{}")
    fmt = row["format"]
    href = meta.get("href") if isinstance(meta.get("href"), str) and is_allowed_zalo_cdn(meta.get("href")) else None
    thumb = meta.get("thumb") if isinstance(meta.get("thumb"), str) and is_allowed_zalo_cdn(meta.get("thumb")) else None

    if fmt == "video":
        url = thumb or href
        is_preview = bool(thumb and url == thumb)
    elif fmt == "file":
        if href:
            url, is_preview = href, False
        elif thumb and allow_preview:
            url, is_preview = thumb, True
        else:
            return None, None, False, "original_file_unavailable_only_preview" if thumb else "no_cdn_url"
    else:
        url = href or thumb
        is_preview = bool(not href and thumb)

    if not url:
        return None, None, False, "no_cdn_url"

    def _download(target_url):
        req = urllib.request.Request(target_url, method="GET", headers={"User-Agent": "Mozilla/5.0"})
        try:
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}), RejectMediaRedirect(),
                urllib.request.HTTPSHandler(context=ssl.create_default_context()),
            )
            with opener.open(req, timeout=12) as resp:
                raw_b = resp.read(MAX_LAZY_MEDIA_BYTES + 1)
                if not raw_b or len(raw_b) > MAX_LAZY_MEDIA_BYTES:
                    return None, None, "size_exceeded"
                m = (resp.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip().lower()
                return raw_b, m, None
        except urllib.error.HTTPError as e:
            if 300 <= e.code < 400:
                return None, None, "redirect_blocked"
            return None, None, f"cdn_http_{e.code}"
        except Exception:
            return None, None, "cdn_fetch_failed"

    raw, mime, err = _download(url)
    if err:
        # For files, do NOT silently substitute a cover thumbnail as if it were the original PDF!
        if fmt == "file" and not is_preview and thumb and allow_preview:
            raw, mime, err2 = _download(thumb)
            if not err2:
                is_preview = True
                err = None
        if err:
            return None, None, False, err

    Path(media_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
    mid = row["id"]
    is_jxl = mime == "image/jxl" or url.lower().endswith(".jxl") or raw[:2] == b"\xff\x0a" or raw[:12] == b"\x00\x00\x00\x0cJXL \r\n\x87\n"
    if is_jxl:
        tmp_in = Path(media_dir) / f"lazy_{mid}.jxl"
        out_jpg = Path(media_dir) / f"lazy_{mid}.jpg"
        tmp_in.write_bytes(raw)
        if convert_jxl_to_jpg(tmp_in, out_jpg):
            tmp_in.unlink(missing_ok=True)
            with db:
                db.execute("UPDATE inbox SET media_path=?, media_mime=? WHERE id=?", (str(out_jpg), "image/jpeg", mid))
            return out_jpg, "image/jpeg", is_preview, None
        safe_chmod(tmp_in, 0o600)
        with db:
            db.execute("UPDATE inbox SET media_path=?, media_mime=? WHERE id=?", (str(tmp_in), "image/jxl", mid))
        return tmp_in, "image/jxl", is_preview, None

    ext_map = {
        "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp",
        "application/pdf": ".pdf", "audio/aac": ".aac", "audio/mpeg": ".mp3", "audio/mp4": ".m4a",
        "video/mp4": ".mp4", "text/plain": ".txt", "text/csv": ".csv",
    }
    ext = ext_map.get(mime) or (f".{meta['file_ext']}" if meta.get("file_ext") else ".bin")
    ext = re.sub(r"[^a-zA-Z0-9.]", "", ext)[:10] or ".bin"
    out_path = Path(media_dir) / f"lazy_{mid}{ext}"
    out_path.write_bytes(raw)
    safe_chmod(out_path, 0o600)
    if not is_preview:
        with db:
            db.execute("UPDATE inbox SET media_path=?, media_mime=? WHERE id=?", (str(out_path), mime, mid))
    return out_path, mime, is_preview, None

SCHEMA = """
CREATE TABLE IF NOT EXISTS inbox (
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, thread TEXT NOT NULL,
 event TEXT NOT NULL, sender TEXT NOT NULL, format TEXT NOT NULL, body TEXT NOT NULL,
 received TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 draft TEXT, approved INTEGER NOT NULL DEFAULT 0,
 attachment_meta TEXT NOT NULL DEFAULT '{}',
 triage_status TEXT NOT NULL DEFAULT 'waiting_for_me',
 attention_reason TEXT NOT NULL DEFAULT 'direct_message',
 media_path TEXT NOT NULL DEFAULT '',
 media_mime TEXT NOT NULL DEFAULT '',
 sender_name TEXT NOT NULL DEFAULT '',
 thread_name TEXT NOT NULL DEFAULT '',
 direction TEXT NOT NULL DEFAULT 'inbound',
 origin TEXT NOT NULL DEFAULT 'other',
 ingest_source TEXT NOT NULL DEFAULT 'live',
 mentions_json TEXT NOT NULL DEFAULT '[]',
 quote_event_id TEXT NOT NULL DEFAULT '',
 quote_preview TEXT NOT NULL DEFAULT '',
 media_status TEXT NOT NULL DEFAULT 'none',
 triage_reason TEXT NOT NULL DEFAULT '',
 UNIQUE(kind,thread,event)
);
CREATE TABLE IF NOT EXISTS observed_threads (
 kind TEXT NOT NULL, thread TEXT NOT NULL,
 last_seen TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 count INTEGER NOT NULL DEFAULT 1,
 PRIMARY KEY(kind, thread)
);
CREATE TABLE IF NOT EXISTS thread_profiles (
 kind TEXT NOT NULL, thread TEXT NOT NULL,
 category TEXT NOT NULL DEFAULT 'unknown',
 notes TEXT NOT NULL DEFAULT '',
 auto_reply_allowed INTEGER NOT NULL DEFAULT 0,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(kind, thread)
);
CREATE TABLE IF NOT EXISTS drafts (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 version INTEGER NOT NULL DEFAULT 1,
 kind TEXT NOT NULL, thread TEXT NOT NULL,
 quote_event_id TEXT NOT NULL DEFAULT '',
 body TEXT NOT NULL DEFAULT '',
 attachment_name TEXT NOT NULL DEFAULT '',
 attachment_hash TEXT NOT NULL DEFAULT '',
 mention_plan_json TEXT NOT NULL DEFAULT '{"auto_mention_quoted_sender":false,"mentions":[]}',
 context_last_live_id INTEGER NOT NULL DEFAULT 0,
 status TEXT NOT NULL DEFAULT 'draft',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS send_receipts (
 idempotency_key TEXT PRIMARY KEY,
 draft_id INTEGER,
 kind TEXT NOT NULL, thread TEXT NOT NULL,
 quote_event_id TEXT NOT NULL DEFAULT '',
 payload_hash TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'sending',
 zalo_msg_id TEXT NOT NULL DEFAULT '',
 error TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS triage_audit (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 message_id INTEGER NOT NULL,
 old_status TEXT NOT NULL,
 new_status TEXT NOT NULL,
 actor TEXT NOT NULL DEFAULT 'dot',
 reason TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS recall_log (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 inbox_id INTEGER,
 kind TEXT NOT NULL,
 thread TEXT NOT NULL,
 event_id TEXT NOT NULL,
 cli_msg_id TEXT NOT NULL DEFAULT '',
 origin TEXT NOT NULL DEFAULT '',
 actor TEXT NOT NULL DEFAULT 'dot',
 reason TEXT NOT NULL DEFAULT '',
 recalled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS zca_action_log (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 action TEXT NOT NULL,
 kind TEXT NOT NULL DEFAULT '',
 thread TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'ok',
 summary TEXT NOT NULL DEFAULT '',
 actor TEXT NOT NULL DEFAULT 'dot',
 cid TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_zca_action_log_created ON zca_action_log(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_recall_log_event ON recall_log(kind, thread, event_id);
"""

VALID_FORMATS = {"text", "image", "file", "video", "voice", "sticker", "unknown"}
VALID_TRIAGE = {"waiting_for_me", "waiting_for_them", "done", "ignored", "needs_reply", "handled", "fyi"}
VALID_DIRECTIONS = {"inbound", "outbound"}
VALID_ORIGINS = {"other", "human_self", "dot_sent", "forward"}
VALID_INGEST_SOURCES = {"live", "sync"}
VALID_MEDIA_STATUS = {"none", "metadata_only", "openable_cdn", "openable_cached"}
VALID_CATEGORIES = {"unknown", "customer", "colleague", "friend", "family", "group_work", "group_social", "oa"}

TRIAGE_ALIASES = {
    "needs_reply": ("waiting_for_me", "needs_reply"),
    "waiting_for_me": ("waiting_for_me", "needs_reply"),
    "waiting_for_them": ("waiting_for_them",),
    "done": ("done", "handled"),
    "handled": ("done", "handled"),
    "ignored": ("ignored", "fyi"),
    "fyi": ("ignored", "fyi"),
}


def normalize_triage_state(status):
    if status in ("waiting_for_me", "needs_reply"):
        return "waiting_for_me"
    if status == "waiting_for_them":
        return "waiting_for_them"
    if status in ("done", "handled"):
        return "done"
    if status in ("ignored", "fyi"):
        return "ignored"
    return "waiting_for_me"


class Problem(Exception):
    def __init__(self, status, message, extra=None):
        self.status = status
        self.extra = extra if isinstance(extra, dict) else None
        super().__init__(message)


def migrate_db(db):
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.execute("PRAGMA busy_timeout=15000")
    db.executescript(SCHEMA)
    cols = {row["name"] for row in db.execute("PRAGMA table_info(inbox)")}
    for col, ddl in [
        ("attachment_meta", "TEXT NOT NULL DEFAULT '{}'"),
        ("triage_status", "TEXT NOT NULL DEFAULT 'needs_reply'"),
        ("attention_reason", "TEXT NOT NULL DEFAULT 'direct_message'"),
        ("media_path", "TEXT NOT NULL DEFAULT ''"),
        ("media_mime", "TEXT NOT NULL DEFAULT ''"),
        ("sender_name", "TEXT NOT NULL DEFAULT ''"),
        ("thread_name", "TEXT NOT NULL DEFAULT ''"),
        ("direction", "TEXT NOT NULL DEFAULT 'inbound'"),
        ("origin", "TEXT NOT NULL DEFAULT 'other'"),
        ("ingest_source", "TEXT NOT NULL DEFAULT 'live'"),
        ("mentions_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("quote_event_id", "TEXT NOT NULL DEFAULT ''"),
        ("quote_preview", "TEXT NOT NULL DEFAULT ''"),
        ("media_status", "TEXT NOT NULL DEFAULT 'none'"),
        ("triage_reason", "TEXT NOT NULL DEFAULT ''"),
    ]:
        if col not in cols:
            db.execute(f"ALTER TABLE inbox ADD COLUMN {col} {ddl}")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_thread_recv ON inbox(kind, thread, received DESC, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_recv ON inbox(received DESC, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_thread_name ON inbox(thread_name)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_approved_triage ON inbox(approved, triage_status, received DESC, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_approved_recv ON inbox(approved, received DESC, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_media ON inbox(id) WHERE media_path != ''")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_live ON inbox(ingest_source, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_live_triage ON inbox(ingest_source, triage_status, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_style ON inbox(direction, origin, received DESC, id DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_inbox_quote ON inbox(kind, thread, quote_event_id) WHERE quote_event_id != ''")
    db.execute("CREATE INDEX IF NOT EXISTS idx_triage_audit_msg ON triage_audit(message_id, id DESC)")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS thread_summary (
          kind TEXT NOT NULL,
          thread TEXT NOT NULL,
          thread_name TEXT NOT NULL DEFAULT '',
          message_count INTEGER NOT NULL DEFAULT 0,
          needs_reply_count INTEGER NOT NULL DEFAULT 0,
          last_received TEXT NOT NULL DEFAULT '',
          last_id INTEGER NOT NULL DEFAULT 0,
          last_body TEXT NOT NULL DEFAULT '',
          last_format TEXT NOT NULL DEFAULT 'text',
          PRIMARY KEY(kind, thread)
        );
        CREATE INDEX IF NOT EXISTS idx_thread_summary_last ON thread_summary(last_received DESC, last_id DESC);
        CREATE INDEX IF NOT EXISTS idx_thread_summary_kind_last ON thread_summary(kind, last_received DESC, last_id DESC);

        CREATE TRIGGER IF NOT EXISTS trg_inbox_ts_insert AFTER INSERT ON inbox
        BEGIN
          INSERT INTO thread_summary(
            kind, thread, thread_name, message_count, needs_reply_count,
            last_received, last_id, last_body, last_format
          ) VALUES (
            NEW.kind,
            NEW.thread,
            COALESCE(NEW.thread_name, ''),
            1,
            CASE WHEN NEW.approved=0 AND NEW.direction='inbound' AND NEW.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END,
            COALESCE(NEW.received, ''),
            NEW.id,
            COALESCE(NEW.body, ''),
            COALESCE(NEW.format, 'text')
          )
          ON CONFLICT(kind, thread) DO UPDATE SET
            thread_name = CASE WHEN COALESCE(NEW.thread_name, '') != '' THEN NEW.thread_name ELSE thread_summary.thread_name END,
            message_count = thread_summary.message_count + 1,
            needs_reply_count = thread_summary.needs_reply_count +
              CASE WHEN NEW.approved=0 AND NEW.direction='inbound' AND NEW.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END,
            last_body = CASE
              WHEN COALESCE(NEW.received, '') > thread_summary.last_received
                OR (COALESCE(NEW.received, '') = thread_summary.last_received AND NEW.id >= thread_summary.last_id)
              THEN COALESCE(NEW.body, '') ELSE thread_summary.last_body END,
            last_format = CASE
              WHEN COALESCE(NEW.received, '') > thread_summary.last_received
                OR (COALESCE(NEW.received, '') = thread_summary.last_received AND NEW.id >= thread_summary.last_id)
              THEN COALESCE(NEW.format, 'text') ELSE thread_summary.last_format END,
            last_received = CASE
              WHEN COALESCE(NEW.received, '') > thread_summary.last_received
                OR (COALESCE(NEW.received, '') = thread_summary.last_received AND NEW.id >= thread_summary.last_id)
              THEN COALESCE(NEW.received, '') ELSE thread_summary.last_received END,
            last_id = CASE
              WHEN COALESCE(NEW.received, '') > thread_summary.last_received
                OR (COALESCE(NEW.received, '') = thread_summary.last_received AND NEW.id >= thread_summary.last_id)
              THEN NEW.id ELSE thread_summary.last_id END;
        END;

        CREATE TRIGGER IF NOT EXISTS trg_inbox_ts_update
        AFTER UPDATE OF triage_status, approved, direction, thread_name, body, format ON inbox
        BEGIN
          UPDATE thread_summary
          SET
            thread_name = CASE WHEN COALESCE(NEW.thread_name, '') != '' THEN NEW.thread_name ELSE thread_name END,
            needs_reply_count = MAX(0, needs_reply_count
              + (CASE WHEN NEW.approved=0 AND NEW.direction='inbound' AND NEW.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END)
              - (CASE WHEN OLD.approved=0 AND OLD.direction='inbound' AND OLD.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END)
            ),
            last_body = CASE WHEN last_id = NEW.id THEN COALESCE(NEW.body, '') ELSE last_body END,
            last_format = CASE WHEN last_id = NEW.id THEN COALESCE(NEW.format, 'text') ELSE last_format END
          WHERE kind = NEW.kind AND thread = NEW.thread;
        END;

        CREATE TRIGGER IF NOT EXISTS trg_inbox_ts_delete AFTER DELETE ON inbox
        BEGIN
          UPDATE thread_summary
          SET
            message_count = message_count - 1,
            needs_reply_count = MAX(0, needs_reply_count -
              CASE WHEN OLD.approved=0 AND OLD.direction='inbound' AND OLD.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END
            ),
            last_received = CASE WHEN last_id = OLD.id THEN COALESCE((SELECT b.received FROM inbox b WHERE b.kind=OLD.kind AND b.thread=OLD.thread ORDER BY b.received DESC, b.id DESC LIMIT 1), '') ELSE last_received END,
            last_body = CASE WHEN last_id = OLD.id THEN COALESCE((SELECT b.body FROM inbox b WHERE b.kind=OLD.kind AND b.thread=OLD.thread ORDER BY b.received DESC, b.id DESC LIMIT 1), '') ELSE last_body END,
            last_format = CASE WHEN last_id = OLD.id THEN COALESCE((SELECT b.format FROM inbox b WHERE b.kind=OLD.kind AND b.thread=OLD.thread ORDER BY b.received DESC, b.id DESC LIMIT 1), 'text') ELSE last_format END,
            last_id = CASE WHEN last_id = OLD.id THEN COALESCE((SELECT b.id FROM inbox b WHERE b.kind=OLD.kind AND b.thread=OLD.thread ORDER BY b.received DESC, b.id DESC LIMIT 1), 0) ELSE last_id END
          WHERE kind = OLD.kind AND thread = OLD.thread;
          DELETE FROM thread_summary WHERE kind = OLD.kind AND thread = OLD.thread AND message_count <= 0;
        END;
    """)
    ts_count = db.execute("SELECT COUNT(*) FROM thread_summary").fetchone()[0]
    if ts_count == 0 and db.execute("SELECT 1 FROM inbox LIMIT 1").fetchone():
        db.execute("""
            INSERT OR REPLACE INTO thread_summary(
              kind, thread, thread_name, message_count, needs_reply_count,
              last_received, last_id, last_body, last_format
            )
            SELECT i.kind, i.thread,
                   COALESCE(NULLIF(MAX(NULLIF(i.thread_name, '')), ''), '') AS thread_name,
                   COUNT(*) AS message_count,
                   SUM(CASE WHEN i.approved=0 AND i.direction='inbound' AND i.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END) AS needs_reply_count,
                   MAX(i.received) AS last_received,
                   MAX(i.id) AS last_id,
                   COALESCE((SELECT b.body FROM inbox b WHERE b.kind=i.kind AND b.thread=i.thread ORDER BY b.received DESC, b.id DESC LIMIT 1), '') AS last_body,
                   COALESCE((SELECT b.format FROM inbox b WHERE b.kind=i.kind AND b.thread=i.thread ORDER BY b.received DESC, b.id DESC LIMIT 1), 'text') AS last_format
            FROM inbox i
            GROUP BY i.kind, i.thread
        """)
    draft_cols = {row["name"] for row in db.execute("PRAGMA table_info(drafts)")}
    if "mention_plan_json" not in draft_cols:
        db.execute("""ALTER TABLE drafts ADD COLUMN mention_plan_json TEXT NOT NULL
                      DEFAULT '{"auto_mention_quoted_sender":false,"mentions":[]}'""")
    sr_cols = {row["name"] for row in db.execute("PRAGMA table_info(send_receipts)")}
    for col, ddl in [
        ("quoted_event_id", "TEXT NOT NULL DEFAULT ''"),
        ("mentioned_uids_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("signature_applied", "INTEGER NOT NULL DEFAULT 0"),
    ]:
        if col not in sr_cols:
            db.execute(f"ALTER TABLE send_receipts ADD COLUMN {col} {ddl}")
    # One-time backfill: mark previously synced history rows as ingest_source='sync'
    has_untagged_sync = db.execute(
        "SELECT 1 FROM inbox WHERE (attention_reason='synced_history' OR attachment_meta LIKE '%\"synced\":true%') AND ingest_source='live' LIMIT 1"
    ).fetchone()
    if has_untagged_sync:
        db.execute(
            "UPDATE inbox SET ingest_source='sync' WHERE (attention_reason='synced_history' OR attachment_meta LIKE '%\"synced\":true%') AND ingest_source='live'"
        )
    # Optional one-time backfill: tag owner's own historical messages as outbound/human_self for style learning
    # Never overwrite rows already tagged as dot_sent or present in send_receipts
    owner_uid = os.getenv("ZALO_OWNER_UID", "").strip()
    if owner_uid:
        has_untagged_self = db.execute(
            "SELECT 1 FROM inbox WHERE sender=? AND direction='inbound' LIMIT 1",
            (owner_uid,),
        ).fetchone()
        if has_untagged_self:
            db.execute(
                """UPDATE inbox
                   SET direction='outbound',
                       origin=CASE
                         WHEN origin='dot_sent' OR EXISTS (SELECT 1 FROM send_receipts sr WHERE sr.zalo_msg_id != '' AND sr.zalo_msg_id = inbox.event)
                         THEN 'dot_sent'
                         ELSE 'human_self'
                       END,
                       triage_status='done'
                   WHERE sender=? AND direction='inbound'""",
                (owner_uid,),
            )
    # FTS5 full-text search virtual table + automatic sync triggers
    fts_exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_fts'").fetchone()
    if not fts_exists:
        db.executescript("""
        CREATE VIRTUAL TABLE inbox_fts USING fts5(
            body, thread_name, sender_name,
            content='inbox', content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        );
        CREATE TRIGGER IF NOT EXISTS inbox_ai AFTER INSERT ON inbox BEGIN
            INSERT INTO inbox_fts(rowid, body, thread_name, sender_name)
            VALUES (new.id, new.body, new.thread_name, new.sender_name);
        END;
        CREATE TRIGGER IF NOT EXISTS inbox_ad AFTER DELETE ON inbox BEGIN
            INSERT INTO inbox_fts(inbox_fts, rowid, body, thread_name, sender_name)
            VALUES ('delete', old.id, old.body, old.thread_name, old.sender_name);
        END;
        CREATE TRIGGER IF NOT EXISTS inbox_au AFTER UPDATE OF body, thread_name, sender_name ON inbox BEGIN
            INSERT INTO inbox_fts(inbox_fts, rowid, body, thread_name, sender_name)
            VALUES ('delete', old.id, old.body, old.thread_name, old.sender_name);
            INSERT INTO inbox_fts(rowid, body, thread_name, sender_name)
            VALUES (new.id, new.body, new.thread_name, new.sender_name);
        END;
        INSERT INTO inbox_fts(inbox_fts) VALUES('rebuild');
        """)
    db.commit()


def load_policy(policy_path):
    default = {"allow_all_threads": False, "send_enabled": False, "blocklist": []}
    if not policy_path or not Path(policy_path).is_file():
        return default
    try:
        raw = json.loads(Path(policy_path).read_text(encoding="utf-8"))
        return {
            "allow_all_threads": ALLOW_ALL_THREADS and raw.get("allow_all_threads") is True,
            "send_enabled": raw.get("send_enabled") is True,
            "blocklist": [
                [p[0], str(p[1]).strip()]
                for p in (raw.get("blocklist") or [])
                if isinstance(p, list) and len(p) == 2 and p[0] in ("direct", "group") and str(p[1]).strip()
            ],
        }
    except Exception:
        return default


def save_policy(policy_path, policy):
    p = Path(policy_path)
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    p.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
    safe_chmod(p, 0o600)


def prune_old(db, retention_days, media_dir=None):
    if retention_days and retention_days > 0:
        rows = db.execute(
            "SELECT media_path FROM inbox WHERE received < datetime('now', ?) AND media_path != ''",
            (f"-{int(retention_days)} days",),
        ).fetchall()
        for r in rows:
            mp = resolve_media_path(media_dir, r["media_path"])
            if mp:
                try:
                    mp.unlink(missing_ok=True)
                except OSError:
                    pass
        with db:
            db.execute("DELETE FROM inbox WHERE received < datetime('now', ?)", (f"-{int(retention_days)} days",))
            db.execute("DELETE FROM observed_threads WHERE last_seen < datetime('now', ?)", (f"-{int(retention_days)} days",))


def field(data, key, limit):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise Problem(400, f"Invalid {key}")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise Problem(400, f"Invalid {key}") from None
    return value


def sanitize_meta(raw):
    if raw is None:
        return "{}"
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise Problem(400, "Invalid attachment_meta") from None
    if not isinstance(raw, dict):
        raise Problem(400, "Invalid attachment_meta")
    encoded = json.dumps(raw, ensure_ascii=True, separators=(",", ":"))
    if len(encoded) > 16384:
        raise Problem(400, "attachment_meta too large")
    return encoded


def is_thread_permitted(kind, thread, server):
    if [kind, thread] in server.policy.get("blocklist", []):
        return False
    if server.policy.get("allow_all_threads"):
        return True
    return (kind, thread) in server.allowed


def sanitize_mentions(raw):
    if raw is None:
        return "[]"
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return "[]"
    if not isinstance(raw, list):
        return "[]"
    clean = []
    for item in raw[:50]:
        if isinstance(item, dict):
            uid = str(item.get("uid") or "").strip()[:64]
            name = sanitize_str(str(item.get("name") or "").strip()[:128])
            if uid or name:
                clean.append({"uid": uid, "name": name})
    encoded = json.dumps(clean, ensure_ascii=True, separators=(",", ":"))
    return encoded if len(encoded) <= 4096 else "[]"


def _mention_positions(text, name):
    # Same visible token boundaries as the JS send planner (offset conversion
    # to UTF-16 happens only at the SDK boundary).
    token = "@" + name
    return [m.start() for m in re.finditer(re.escape(token), text)
            if (m.start() == 0 or text[m.start()-1].isspace())
            and (m.end() == len(text) or text[m.end()].isspace()
                 or text[m.end()] in ",.;:!?…，。！？、)]}”’")]


def make_mention_plan(db, kind, thread, quote_event_id, body, data, *, add_auto_prefix=False):
    auto = data.get("auto_mention_quoted_sender", False)
    raw = data.get("mentions", [])
    if type(auto) is not bool or not isinstance(raw, list) or len(raw) > 20:
        raise Problem(400, "Invalid structured mention plan")
    if not auto and not raw:
        return body, '{"auto_mention_quoted_sender":false,"mentions":[]}'
    if kind != "group":
        raise Problem(400, "Structured mentions require a group chat")
    entries = {}
    def register(item):
        if (not isinstance(item, dict) or set(item) != {"uid", "name"}
                or not isinstance(item["uid"], str) or not isinstance(item["name"], str)):
            raise Problem(400, "mentions must contain {uid,name} objects")
        uid, name = item["uid"].strip(), item["name"].strip()
        if (not re.fullmatch(r"[0-9]{1,32}", uid) or not name or len(name) > 128
                or re.search(r"[@\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", name)
                or sanitize_str(name) != name):
            raise Problem(400, "Invalid mention UID/name; @All is not supported")
        if uid in entries and entries[uid] != name:
            raise Problem(400, "Conflicting names for a mention UID")
        entries[uid] = name
    for item in raw:
        register(item)
    if auto:
        quote = db.execute(
            """SELECT sender, sender_name, direction, attachment_meta FROM inbox
               WHERE kind=? AND thread=? AND event=?""", (kind, thread, quote_event_id),
        ).fetchone() if quote_event_id else None
        if not quote or quote["direction"] != "inbound":
            raise Problem(400, "Auto-mention requires an inbound quote in this group")
        try:
            meta = json.loads(quote["attachment_meta"] or "{}")
        except ValueError:
            meta = {}
        if isinstance(meta, dict) and meta.get("recalled"):
            raise Problem(400, "Auto-mention quote was recalled")
        name = (quote["sender_name"] or "").strip()
        register({"uid": quote["sender"], "name": name})
        if add_auto_prefix and not _mention_positions(body, name):
            body = "@" + name + " " + body
    if len(entries) > 20 or len(set(entries.values())) != len(entries):
        raise Problem(400, "Mention labels must be unique")
    spans = []
    for name in entries.values():
        positions = _mention_positions(body, name)
        if len(positions) != 1:
            raise Problem(400, "Each approved @name must occur exactly once in text")
        spans.append((positions[0], positions[0] + len(name) + 1))
    spans.sort()
    if any(spans[i][0] < spans[i-1][1] for i in range(1, len(spans))):
        raise Problem(400, "Overlapping mention spans")
    plan = {"auto_mention_quoted_sender": auto,
            "mentions": [{"uid": uid, "name": entries[uid]} for uid in sorted(entries)]}
    return body, json.dumps(plan, ensure_ascii=False, separators=(",", ":"))


def format_draft(row):
    result = {k: sanitize_str(v) for k, v in dict(row).items()}
    plan = json.loads(result.pop("mention_plan_json", '{"auto_mention_quoted_sender":false,"mentions":[]}'))
    result.update(plan)
    return result


def compute_media_status(fmt, media_path, attachment_meta_obj):
    if media_path and Path(media_path).is_file():
        return "openable_cached"
    if isinstance(attachment_meta_obj, dict):
        for k in ("href", "thumb"):
            u = attachment_meta_obj.get(k)
            if isinstance(u, str) and is_allowed_zalo_cdn(u):
                return "openable_cdn"
    return "metadata_only" if fmt != "text" else "none"


def apply_outbound_triage_updates(db, kind, thread, new_id, origin, quote_event_id):
    """Automatically update waiting_for_me items when the account owner (human_self) or Dot (dot_sent) replies."""
    actor = "human" if origin == "human_self" else "dot"
    if quote_event_id:
        quoted_rows = db.execute(
            "SELECT id, triage_status FROM inbox WHERE kind=? AND thread=? AND event=?",
            (kind, thread, quote_event_id),
        ).fetchall()
        for qr in quoted_rows:
            if qr["triage_status"] not in ("done", "handled"):
                reason = f"{origin}_replied_quote"
                db.execute(
                    "UPDATE inbox SET triage_status='done', triage_reason=? WHERE id=?",
                    (reason, qr["id"]),
                )
                db.execute(
                    "INSERT INTO triage_audit(message_id, old_status, new_status, actor, reason) VALUES(?,?,?,?,?)",
                    (qr["id"], qr["triage_status"], "done", actor, reason),
                )
    if kind == "direct":
        pending = db.execute(
            """SELECT id, triage_status FROM inbox
               WHERE kind='direct' AND thread=? AND direction='inbound'
                 AND format != 'sticker'
                 AND triage_status IN ('waiting_for_me', 'needs_reply')
                 AND id < ?""",
            (thread, new_id),
        ).fetchall()
        reason = f"{origin}_replied_after"
        for pr in pending:
            db.execute(
                "UPDATE inbox SET triage_status='waiting_for_them', triage_reason=? WHERE id=?",
                (reason, pr["id"]),
            )
            db.execute(
                "INSERT INTO triage_audit(message_id, old_status, new_status, actor, reason) VALUES(?,?,?,?,?)",
                (pr["id"], pr["triage_status"], "waiting_for_them", actor, reason),
            )


def ingest(db, data, server):
    kind = field(data, "kind", 10)
    thread = field(data, "thread", 128)
    if kind not in ("direct", "group") or not is_thread_permitted(kind, thread, server):
        raise Problem(403, "Thread not approved")
    fmt = field(data, "format", 10)
    if fmt not in VALID_FORMATS:
        raise Problem(400, "Invalid format")
    if fmt != "text" and data.get("body") != "":
        raise Problem(400, "Media permits type metadata only")
    event_id = field(data, "event", 128)
    sender = field(data, "sender", 128)
    body = field(data, "body", 8000) if fmt == "text" else ""
    attachment_meta = sanitize_meta(data.get("attachment_meta"))
    direction = data.get("direction", "inbound")
    if direction not in VALID_DIRECTIONS:
        raise Problem(400, "Invalid direction")
    origin = data.get("origin", "human_self" if direction == "outbound" else "other")
    if origin not in VALID_ORIGINS:
        raise Problem(400, "Invalid origin")
    ingest_source = data.get("ingest_source", "live")
    if ingest_source not in VALID_INGEST_SOURCES:
        raise Problem(400, "Invalid ingest_source")
    default_triage = "done" if direction == "outbound" else ("waiting_for_me" if kind == "direct" else "ignored")
    triage_status = data.get("triage_status", default_triage)
    if triage_status not in VALID_TRIAGE:
        raise Problem(400, "Invalid triage_status")
    attention_reason = data.get("attention_reason", "outbound_self" if direction == "outbound" else ("direct_message" if kind == "direct" else "group_fyi"))
    if attention_reason == "synced_history" or json.loads(attachment_meta).get("synced") is True:
        ingest_source = "sync"
    if not isinstance(attention_reason, str) or len(attention_reason) > 64:
        raise Problem(400, "Invalid attention_reason")
    triage_reason = sanitize_str(str(data.get("triage_reason") or attention_reason).strip()[:128])
    mentions_json = sanitize_mentions(data.get("mentions") if "mentions" in data else data.get("mentions_json"))
    quote_event_id = str(data.get("quote_event_id") or "").strip()[:128]
    quote_preview = sanitize_str(str(data.get("quote_preview") or "").strip()[:300])
    media_path = str(data.get("media_path") or "")[:512]
    media_mime = str(data.get("media_mime") or "")[:128]
    sender_name = sanitize_str(str(data.get("sender_name") or "").strip()[:128])
    thread_name = sanitize_str(str(data.get("thread_name") or "").strip()[:160])
    media_path = str(resolve_media_path(server.media_dir, media_path) or "")
    media_status = data.get("media_status")
    if media_status not in VALID_MEDIA_STATUS:
        media_status = compute_media_status(fmt, media_path, json.loads(attachment_meta))

    values = (
        kind, thread, event_id, sender, fmt, body, attachment_meta,
        triage_status, attention_reason, media_path, media_mime, sender_name, thread_name,
        direction, origin, ingest_source, mentions_json, quote_event_id, quote_preview, media_status, triage_reason,
    )
    inserted = db.execute(
        """INSERT INTO inbox(
            kind,thread,event,sender,format,body,attachment_meta,
            triage_status,attention_reason,media_path,media_mime,sender_name,thread_name,
            direction,origin,ingest_source,mentions_json,quote_event_id,quote_preview,media_status,triage_reason
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(kind,thread,event) DO NOTHING""",
        values,
    )
    row = db.execute(
        "SELECT id,sender,format,body,origin,attachment_meta FROM inbox WHERE kind=? AND thread=? AND event=?",
        values[:3],
    ).fetchone()
    if (row["sender"], row["format"], row["body"]) != (sender, fmt, body):
        raise Problem(409, "Conflicting event")
    if not inserted.rowcount:
        try:
            existing_meta = json.loads(row["attachment_meta"] or "{}")
            if not isinstance(existing_meta, dict):
                existing_meta = {}
        except ValueError:
            existing_meta = {}
        try:
            incoming_meta = json.loads(attachment_meta or "{}")
            if not isinstance(incoming_meta, dict):
                incoming_meta = {}
        except ValueError:
            incoming_meta = {}
        in_cli = str(incoming_meta.get("cliMsgId") or "").strip()
        ex_cli = str(existing_meta.get("cliMsgId") or "").strip()
        if in_cli and in_cli != "0" and (not ex_cli or ex_cli == "0"):
            existing_meta["cliMsgId"] = in_cli
            db.execute(
                "UPDATE inbox SET attachment_meta=? WHERE id=?",
                (json.dumps(existing_meta, ensure_ascii=False, separators=(",", ":")), row["id"]),
            )
    if not inserted.rowcount and origin == "dot_sent" and row["origin"] == "human_self":
        db.execute(
            "UPDATE inbox SET origin='dot_sent', sender_name='Dot (Assistant)', attention_reason='dot_sent', triage_reason='dot_sent' WHERE id=?",
            (row["id"],),
        )
    if inserted.rowcount and direction == "outbound" and ingest_source == "live":
        apply_outbound_triage_updates(db, kind, thread, row["id"], origin, quote_event_id)
    if data.get("is_oa") and kind == "direct":
        existing_tp = db.execute(
            "SELECT category FROM thread_profiles WHERE kind='direct' AND thread=?",
            (thread,),
        ).fetchone()
        if not existing_tp:
            db.execute(
                """INSERT INTO thread_profiles(kind, thread, category, notes, auto_reply_allowed, updated_at)
                VALUES('direct', ?, 'oa', ?, 0, CURRENT_TIMESTAMP)""",
                (thread, f"Zalo Official Account ({thread_name})" if thread_name else "Zalo Official Account"),
            )
        elif not (existing_tp["category"] or "").strip():
            db.execute(
                "UPDATE thread_profiles SET category='oa', updated_at=CURRENT_TIMESTAMP WHERE kind='direct' AND thread=?",
                (thread,),
            )
    return (201 if inserted.rowcount else 200), {"id": row["id"], "new": bool(inserted.rowcount)}


def record_observed(db, data):
    kind = field(data, "kind", 10)
    thread = field(data, "thread", 128)
    if kind not in ("direct", "group"):
        raise Problem(400, "Invalid kind")
    db.execute(
        """INSERT INTO observed_threads(kind, thread, last_seen, count)
        VALUES(?, ?, CURRENT_TIMESTAMP, 1)
        ON CONFLICT(kind, thread) DO UPDATE SET
          last_seen = CURRENT_TIMESTAMP,
          count = count + 1""",
        (kind, thread),
    )
    return 200, {"recorded": True, "kind": kind, "thread": thread}


_SANITIZE_LOCK = threading.Lock()
_SANITIZED_RECORDS_COUNT = 0


def sanitize_str(value):
    global _SANITIZED_RECORDS_COUNT
    if not isinstance(value, str):
        return value
    cleaned = value.encode("utf-8", errors="replace").decode("utf-8")
    if cleaned != value:
        with _SANITIZE_LOCK:
            _SANITIZED_RECORDS_COUNT += 1
    return cleaned


def get_sanitized_count():
    with _SANITIZE_LOCK:
        return _SANITIZED_RECORDS_COUNT


def normalize_receipt_status(status, updated_at=None):
    s = str(status or "").strip().upper()
    if s in ("SENDING", "PENDING"):
        if updated_at:
            try:
                ts = time.mktime(time.strptime(updated_at[:19], "%Y-%m-%d %H:%M:%S"))
                now_utc = time.mktime(time.gmtime())
                if (now_utc - ts) > 45:
                    return "UNKNOWN"
            except Exception:
                pass
        return "PENDING"
    if s in ("SENT", "FAILED", "UNKNOWN", "NOT_FOUND", "RECALLED"):
        return s
    return "UNKNOWN"


def format_receipt(row):
    d = {k: sanitize_str(v) for k, v in dict(row).items()}
    st = normalize_receipt_status(d.get("status"), d.get("updated_at"))
    d["status"] = st
    try:
        d["mentioned_uids"] = json.loads(d.pop("mentioned_uids_json", "[]") or "[]")
    except ValueError:
        d["mentioned_uids"] = []
    d["signature_applied"] = bool(d.get("signature_applied"))
    if st == "RECALLED":
        d["retry_allowed"] = False
        d["guidance"] = "Message was recalled (unsent)."
    elif st == "SENT":
        d["retry_allowed"] = False
        d["guidance"] = "Already sent; do not resend."
    elif st in ("PENDING", "UNKNOWN"):
        d["retry_allowed"] = False
        d["guidance"] = "Send status is PENDING/UNKNOWN; verify thread history before retrying."
    elif st == "FAILED":
        d["retry_allowed"] = True
        d["guidance"] = "Previous send failed definitively; safe to retry with the same idempotency_key."
    else:
        d["retry_allowed"] = True
        d["guidance"] = "Not found; safe to send."
    return d


def row_to_dict(row, preview_chars=0):
    d = dict(row)
    for k, v in list(d.items()):
        if isinstance(v, str):
            d[k] = sanitize_str(v)
    try:
        d["attachment_meta"] = json.loads(d.get("attachment_meta") or "{}")
    except ValueError:
        d["attachment_meta"] = {}
    try:
        d["mentions"] = json.loads(d.pop("mentions_json", "[]") or "[]")
    except ValueError:
        d["mentions"] = []
    mp = d.get("media_path") or ""
    fmt = d.get("format", "text")
    has_cached = bool(mp and Path(mp).is_file())
    meta = d["attachment_meta"] if isinstance(d["attachment_meta"], dict) else {}
    has_href = isinstance(meta.get("href"), str) and is_allowed_zalo_cdn(meta.get("href"))
    has_thumb = isinstance(meta.get("thumb"), str) and is_allowed_zalo_cdn(meta.get("thumb"))
    d["attachment_meta"] = {
        key: meta[key] for key in ("caption", "description", "title", "file_name", "file_ext", "file_size", "sync_msg_type", "duration_ms")
        if key in meta and isinstance(meta[key], (str, int, float))
    }
    d["attachment_meta"].update({"has_href": has_href, "has_thumb": has_thumb})
    d["has_media_file"] = has_cached
    d["has_attachment"] = fmt != "text"
    d["can_fetch"] = bool(has_cached or has_href or has_thumb)
    if d["can_fetch"] and PORTAL_PUBLIC_URL and d.get("id"):
        d["media_view_url"] = f"{PORTAL_PUBLIC_URL}/m/{d['id']}"
    if has_cached:
        d["download_state"] = "cached"
    elif has_href or has_thumb:
        d["download_state"] = "cdn_available"
    elif fmt != "text":
        d["download_state"] = "metadata_only"
    else:
        d["download_state"] = "none"
    d["is_preview"] = bool(fmt in ("file", "video") and not has_cached and not has_href and has_thumb)
    d["mime"] = d.get("media_mime") or ""
    if not d.get("media_status") or d.get("media_status") == "none":
        d["media_status"] = compute_media_status(fmt, mp, meta)
    d["triage_state"] = normalize_triage_state(d.get("triage_status"))
    if not d.get("triage_reason"):
        d["triage_reason"] = d.get("attention_reason") or ""
    d["recalled"] = bool(meta.get("recalled"))
    if d["recalled"]:
        d["recalled_at"] = str(meta.get("recalled_at") or "")
        d["recalled_by"] = str(meta.get("recalled_by") or "")
        d["recall_reason"] = str(meta.get("recall_reason") or "")
    if preview_chars and isinstance(d.get("body"), str) and len(d["body"]) > preview_chars:
        d["body_preview"] = d["body"][:preview_chars] + "..."
        d["body_truncated"] = True
        d["body"] = d["body_preview"]
    else:
        d["body_truncated"] = False
    # Never expose raw server filesystem paths externally
    d.pop("media_path", None)
    return d


def extract_text_from_file(path_obj, mime, max_chars=20000):
    suffix = path_obj.suffix.lower()
    if suffix in (".txt", ".csv", ".json", ".md", ".log", ".xml", ".html", ".yaml", ".yml") or mime.startswith("text/"):
        with path_obj.open("rb") as stream:
            raw = stream.read(262144)
        return raw.decode("utf-8", errors="replace")[:max_chars]
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(path_obj) as zf:
                with zf.open("word/document.xml") as stream:
                    xml_bytes = stream.read(1024 * 1024).decode("utf-8", errors="replace")
                text = re.sub(r"<[^>]+>", " ", xml_bytes)
                text = re.sub(r"\s+", " ", text).strip()
                return text[:max_chars]
        except Exception:
            return ""
    if suffix == ".pdf":
        pdftotext_bin = shutil.which("pdftotext")
        if pdftotext_bin:
            try:
                out = subprocess.check_output([pdftotext_bin, str(path_obj), "-"], timeout=8, stderr=subprocess.DEVNULL)
                decoded = out.decode("utf-8", errors="replace").strip()
                if decoded:
                    return decoded[:max_chars]
            except Exception:
                pass
        # Pure-Python fallback for basic text-based PDFs (works on Windows/macOS without poppler)
        try:
            raw_pdf = path_obj.read_bytes()[:4 * 1024 * 1024]
            chunks = []
            for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_pdf, re.S):
                data = m.group(1)
                try:
                    data = zlib.decompress(data)
                except Exception:
                    pass
                for tm in re.finditer(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj", data):
                    s = tm.group(1).replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
                    t = s.decode("utf-8", errors="ignore").strip()
                    if t:
                        chunks.append(t)
            if chunks:
                return " ".join(chunks)[:max_chars]
        except Exception:
            pass
        return ""
    return ""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle_api(self):
        try:
            status, result = self.route()
        except Problem as error:
            payload = {"error": str(error)}
            if error.extra:
                payload.update(error.extra)
            status, result = error.status, payload
        except (ValueError, UnicodeError, RecursionError):
            status, result = 400, {"error": "Invalid request"}
        except sqlite3.Error:
            status, result = 503, {"error": "Storage unavailable"}
        body = json.dumps(result, ensure_ascii=True).encode("utf-8", errors="replace")
        corr_id = self.headers.get("X-Correlation-Id", "").strip()[:64]
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            if corr_id:
                self.send_header("X-Correlation-Id", corr_id)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    do_GET = do_POST = handle_api

    def read_json_body(self, max_bytes=65536):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= max_bytes:
            raise Problem(413, "Invalid body size")
        if self.headers.get_content_type() != "application/json":
            raise Problem(415, "Expected JSON")
        data = json.loads(self.rfile.read(size))
        if not isinstance(data, dict):
            raise Problem(400, "Expected object")
        return data

    def route(self):
        server = self.server
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if self.command == "GET" and path == "/health":
            server.get_db().execute("SELECT id FROM inbox LIMIT 1").fetchone()
            return 200, {
                "status": "ok",
                "send_enabled": bool(server.policy.get("send_enabled", False)),
                "allow_all_threads": bool(server.policy.get("allow_all_threads", False)),
            }

        ingress_only = self.command == "POST" and path in (
            "/events", "/events/bulk", "/events/recalled", "/observed", "/receipts/claim", "/receipts/complete", "/zca/audit",
        )
        either_token = (
            (self.command == "GET" and path.startswith("/event-meta/"))
            or (self.command == "POST" and path == "/events/lookup-recall")
        )
        auth = self.headers.get("Authorization", "").encode("latin1")
        if either_token:
            ok = hmac.compare_digest(auth, ("Bearer " + server.ingress).encode()) or hmac.compare_digest(
                auth, ("Bearer " + server.review).encode()
            )
            if not ok:
                raise Problem(401, "Unauthorized")
        else:
            secret = server.ingress if ingress_only else server.review
            if not hmac.compare_digest(auth, ("Bearer " + secret).encode()):
                raise Problem(401, "Unauthorized")
        ingress = ingress_only

        db = server.get_db()

        permission_match = re.fullmatch(r"/thread-permission/(direct|group)/([^/]{1,128})", path)
        if self.command == "GET" and permission_match:
            return 200, {"permitted": is_thread_permitted(permission_match[1], permission_match[2], server)}

        if self.command == "GET" and path == "/canary":
            t0 = time.monotonic()
            sample = db.execute("SELECT id, received FROM inbox ORDER BY id DESC LIMIT 1").fetchone()
            read_ms = round((time.monotonic() - t0) * 1000, 2)
            unknown_receipts = db.execute(
                """SELECT COUNT(*) AS c FROM send_receipts
                   WHERE UPPER(status)='UNKNOWN'
                      OR (UPPER(status) IN ('SENDING','PENDING') AND updated_at < datetime('now', '-45 seconds'))"""
            ).fetchone()["c"]
            backlog = db.execute(
                "SELECT COUNT(*) AS c FROM inbox WHERE ingest_source='live' AND direction='inbound' AND approved=0 AND format!='sticker' AND triage_status IN ('waiting_for_me','needs_reply')"
            ).fetchone()["c"]
            return 200, {
                "status": "ok",
                "layer": "api",
                "read_canary_ok": True,
                "read_latency_ms": read_ms,
                "latest_id": sample["id"] if sample else 0,
                "latest_received": sample["received"] if sample else None,
                "receipt_unknown_count": unknown_receipts,
                "queue_backlog": backlog,
                "sanitized_records_count": get_sanitized_count(),
            }

        event_meta_match = re.fullmatch(r"/event-meta/(direct|group)/([^/]{1,128})/([^/]{1,128})", path)
        if self.command == "GET" and event_meta_match:
            ekind, ethread, eevent = event_meta_match[1], event_meta_match[2], event_meta_match[3]
            if not is_thread_permitted(ekind, ethread, server):
                raise Problem(403, "Thread not approved")
            row = db.execute(
                "SELECT id, kind, thread, event, sender, sender_name, format, body, received, attachment_meta, direction, origin FROM inbox WHERE kind=? AND thread=? AND event=?",
                (ekind, ethread, eevent),
            ).fetchone()
            if not row:
                raise Problem(404, "Event not found")
            try:
                raw_meta = json.loads(row["attachment_meta"] or "{}")
                if not isinstance(raw_meta, dict):
                    raw_meta = {}
            except ValueError:
                raw_meta = {}
            out = row_to_dict(row)
            out["cli_msg_id"] = str(raw_meta.get("cliMsgId") or "")
            return 200, out

        if self.command == "GET" and path == "/contacts/resolve":
            q_orig = (qs.get("q", [""])[0] or "").strip()
            if not q_orig:
                raise Problem(400, "Query q is required")
            def _fold_vn(s):
                s = (s or "").replace("đ", "d").replace("Đ", "D")
                return "".join(ch for ch in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(ch))
            q_cf = q_orig.casefold()
            q_vn = _fold_vn(q_orig)
            ts_rows = db.execute(
                """SELECT ts.kind, ts.thread, ts.thread_name, ts.message_count, ts.last_received,
                          COALESCE(tp.category, 'unknown') AS category, COALESCE(tp.notes, '') AS notes
                   FROM thread_summary ts
                   LEFT JOIN thread_profiles tp ON tp.kind=ts.kind AND tp.thread=ts.thread
                   WHERE thread_permitted(ts.kind, ts.thread)
                   ORDER BY ts.last_received DESC, ts.last_id DESC"""
            ).fetchall()
            exact_hits = []
            fuzzy_hits = []
            for r in ts_rows:
                tname = r["thread_name"] or ""
                notes = r["notes"] or ""
                if r["thread"] == q_orig or q_cf in tname.casefold() or q_cf in notes.casefold():
                    exact_hits.append(r)
                elif q_vn and (q_vn in _fold_vn(tname) or q_vn in _fold_vn(notes)):
                    fuzzy_hits.append(r)
            matched = (exact_hits + fuzzy_hits)[:20]
            candidates = []
            seen_keys = set()
            for r in matched:
                k, t = r["kind"], r["thread"]
                seen_keys.add((k, t))
                sn_rows = db.execute(
                    "SELECT DISTINCT sender_name FROM (SELECT sender_name FROM inbox WHERE kind=? AND thread=? ORDER BY received DESC, id DESC LIMIT 40) WHERE sender_name != ''",
                    (k, t),
                ).fetchall()
                aliases = sorted({sanitize_str(sr["sender_name"].strip()) for sr in sn_rows if sr["sender_name"] and sr["sender_name"].strip()})
                candidates.append({
                    "kind": k,
                    "thread": t,
                    "display_name": sanitize_str(r["thread_name"] or ""),
                    "aliases": aliases[:8],
                    "message_count": int(r["message_count"] or 0),
                    "last_seen": r["last_received"] or "",
                    "category": r["category"] or "unknown",
                })
            if len(candidates) < 5:
                max_row = db.execute("SELECT MAX(id) FROM inbox").fetchone()
                min_scan_id = max(0, int((max_row[0] if max_row and max_row[0] else 0)) - 30000)
                like_q = f"%{q_cf}%"
                fb_rows = db.execute(
                    """SELECT i.kind, i.thread,
                              COALESCE(NULLIF(MAX(NULLIF(i.thread_name, '')), ''), '') AS display_name,
                              GROUP_CONCAT(DISTINCT NULLIF(i.sender_name, '')) AS aliases_raw,
                              COUNT(*) AS message_count,
                              MAX(i.received) AS last_seen,
                              COALESCE(tp.category, 'unknown') AS category
                       FROM inbox i
                       LEFT JOIN thread_profiles tp ON tp.kind=i.kind AND tp.thread=i.thread
                       WHERE i.id > ? AND thread_permitted(i.kind, i.thread) AND LOWER(i.sender_name) LIKE ?
                       GROUP BY i.kind, i.thread
                       ORDER BY last_seen DESC LIMIT 20""",
                    (min_scan_id, like_q),
                ).fetchall()
                for r in fb_rows:
                    if (r["kind"], r["thread"]) in seen_keys:
                        continue
                    seen_keys.add((r["kind"], r["thread"]))
                    aliases = sorted({sanitize_str(a.strip()) for a in (r["aliases_raw"] or "").split(",") if a.strip()})
                    candidates.append({
                        "kind": r["kind"],
                        "thread": r["thread"],
                        "display_name": sanitize_str(r["display_name"]),
                        "aliases": aliases[:8],
                        "message_count": int(r["message_count"] or 0),
                        "last_seen": r["last_seen"] or "",
                        "category": r["category"] or "unknown",
                    })
                    if len(candidates) >= 20:
                        break
            return 200, {
                "query": q_orig.lower(),
                "count": len(candidates),
                "ambiguous": len(candidates) > 1,
                "candidates": candidates,
            }

        if self.command == "GET" and path == "/status":
            now = time.monotonic()
            with server.cache_lock:
                cached = server._status_cache
                if cached and (now - cached[0]) < 3.0:
                    return 200, cached[1]
            total = db.execute("SELECT COUNT(*) AS c FROM inbox").fetchone()["c"]
            needs_reply = db.execute(
                "SELECT COUNT(*) AS c FROM inbox WHERE approved=0 AND direction='inbound' AND triage_status IN ('needs_reply', 'waiting_for_me')"
            ).fetchone()["c"]
            waiting_for_them = db.execute(
                "SELECT COUNT(*) AS c FROM inbox WHERE triage_status='waiting_for_them'"
            ).fetchone()["c"]
            live_total = db.execute(
                "SELECT COUNT(*) AS c FROM inbox WHERE ingest_source='live'"
            ).fetchone()["c"]
            approved = db.execute("SELECT COUNT(*) AS c FROM inbox WHERE approved=1").fetchone()["c"]
            observed = db.execute("SELECT COUNT(*) AS c FROM observed_threads").fetchone()["c"]
            media_count = db.execute("SELECT COUNT(*) AS c FROM inbox WHERE media_path != ''").fetchone()["c"]
            payload = {
                "status": "ok",
                "send_enabled": bool(server.policy.get("send_enabled", False)),
                "allow_all_threads": bool(server.policy.get("allow_all_threads", False)),
                "retention_days": server.retention_days,
                "allowlist_count": len(server.allowed),
                "blocklist_count": len(server.policy.get("blocklist", [])),
                "counts": {
                    "total": total,
                    "live_total": live_total,
                    "needs_reply": needs_reply,
                    "waiting_for_me": needs_reply,
                    "waiting_for_them": waiting_for_them,
                    "approved": approved,
                    "media_files": media_count,
                    "observed_unapproved_threads": observed,
                },
            }
            with server.cache_lock:
                server._status_cache = (time.monotonic(), payload)
            return 200, payload

        if self.command == "GET" and path == "/policy":
            return 200, server.policy

        if self.command == "POST" and path == "/policy":
            if not server.policy_path:
                raise Problem(400, "Policy file not configured")
            data = self.read_json_body()
            pol = dict(server.policy)
            if "allow_all_threads" in data:
                if data["allow_all_threads"] is True and not ALLOW_ALL_THREADS:
                    raise Problem(403, "Full-account data collection is disabled")
                pol["allow_all_threads"] = data["allow_all_threads"] is True
            if "send_enabled" in data:
                pol["send_enabled"] = data["send_enabled"] is True
            if "blocklist" in data and isinstance(data["blocklist"], list):
                pol["blocklist"] = [
                    [p[0], str(p[1]).strip()]
                    for p in data["blocklist"]
                    if isinstance(p, list) and len(p) == 2 and p[0] in ("direct", "group") and str(p[1]).strip()
                ]
            save_policy(server.policy_path, pol)
            server.policy = pol
            server.invalidate_cache()
            return 200, pol

        if self.command == "GET" and path == "/allowlist":
            pairs = server.allowed
            if qs.get("effective", ["0"])[0] == "1":
                pairs = [pair for pair in pairs if is_thread_permitted(*pair, server)]
            return 200, {"allowlist": sorted([list(p) for p in pairs])}

        if self.command == "GET" and path == "/threads":
            limit_raw = qs.get("limit", ["50"])[0]
            limit = min(max(int(limit_raw), 1), 200) if limit_raw.isdigit() else 50
            now = time.monotonic()
            with server.cache_lock:
                cached = server._threads_cache.get(limit)
                if cached and (now - cached[0]) < 5.0:
                    return 200, [row for row in cached[1] if is_thread_permitted(row["kind"], row["thread"], server)]
            with server.threads_query_lock:
                now = time.monotonic()
                with server.cache_lock:
                    cached = server._threads_cache.get(limit)
                    if cached and (now - cached[0]) < 5.0:
                        return 200, [row for row in cached[1] if is_thread_permitted(row["kind"], row["thread"], server)]
                rows = db.execute(
                    """SELECT i.kind, i.thread,
                       COALESCE(NULLIF(MAX(NULLIF(i.thread_name, '')), ''), '') AS thread_name,
                       COUNT(*) AS message_count,
                       SUM(CASE WHEN i.approved=0 AND i.direction='inbound' AND i.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END) AS needs_reply_count,
                       MAX(i.received) AS last_received,
                       MAX(i.id) AS last_id,
                       (SELECT b.body FROM inbox b WHERE b.kind=i.kind AND b.thread=i.thread ORDER BY b.received DESC, b.id DESC LIMIT 1) AS last_body,
                       (SELECT b.format FROM inbox b WHERE b.kind=i.kind AND b.thread=i.thread ORDER BY b.received DESC, b.id DESC LIMIT 1) AS last_format
                       FROM inbox i WHERE thread_permitted(i.kind, i.thread)
                       GROUP BY i.kind, i.thread ORDER BY last_received DESC, last_id DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
                payload = [
                    {k: sanitize_str(v) for k, v in dict(r).items()}
                    for r in rows
                ]
                with server.cache_lock:
                    server._threads_cache[limit] = (time.monotonic(), payload)
                return 200, [row for row in payload if is_thread_permitted(row["kind"], row["thread"], server)]

        if self.command == "GET" and path == "/threads/oas":
            limit = max(1, min(int(qs.get("limit", ["50"])[0] or 50), 200))
            q_str = (qs.get("query", [""])[0] or "").strip().lower()
            params = []
            extra_where = ""
            if q_str:
                extra_where = " AND (LOWER(i.thread_name) LIKE ? OR LOWER(tp.notes) LIKE ? OR i.thread = ?)"
                params.extend([f"%{q_str}%", f"%{q_str}%", q_str])
            params.append(limit)
            rows = db.execute(
                f"""SELECT i.kind, i.thread,
                   COALESCE(NULLIF(MAX(NULLIF(i.thread_name, '')), ''), '') AS thread_name,
                   COUNT(*) AS message_count,
                   SUM(CASE WHEN i.approved=0 AND i.direction='inbound' AND i.triage_status IN ('needs_reply', 'waiting_for_me') THEN 1 ELSE 0 END) AS needs_reply_count,
                   MAX(i.received) AS last_received,
                   MAX(i.id) AS last_id,
                   (SELECT b.direction FROM inbox b WHERE b.kind=i.kind AND b.thread=i.thread ORDER BY b.received DESC, b.id DESC LIMIT 1) AS last_direction,
                   (SELECT b.body FROM inbox b WHERE b.kind=i.kind AND b.thread=i.thread ORDER BY b.received DESC, b.id DESC LIMIT 1) AS last_body,
                   (SELECT b.format FROM inbox b WHERE b.kind=i.kind AND b.thread=i.thread ORDER BY b.received DESC, b.id DESC LIMIT 1) AS last_format
                   FROM inbox i
                   JOIN thread_profiles tp ON tp.kind=i.kind AND tp.thread=i.thread AND tp.category='oa'
                   WHERE i.kind='direct' AND thread_permitted(i.kind, i.thread){extra_where}
                   GROUP BY i.kind, i.thread
                   ORDER BY last_received DESC, last_id DESC
                   LIMIT ?""",
                tuple(params),
            ).fetchall()
            payload = [{k: sanitize_str(v) for k, v in dict(r).items()} for r in rows]
            return 200, payload

        if self.command == "GET" and path == "/threads/observed":
            rows = db.execute(
                "SELECT kind, thread, last_seen, count FROM observed_threads ORDER BY last_seen DESC LIMIT 100"
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["approved"] = (d["kind"], d["thread"]) in server.allowed
                out.append(d)
            return 200, out

        media_match = re.fullmatch(r"/media/([1-9][0-9]{0,17})", path)
        if self.command == "GET" and media_match:
            row = db.execute(
                "SELECT id, kind, thread, format, body, sender_name, thread_name, received, attachment_meta, media_path, media_mime FROM inbox WHERE id=?",
                (media_match[1],),
            ).fetchone()
            if not row:
                raise Problem(404, "Message not found")
            if not is_thread_permitted(row["kind"], row["thread"], server):
                raise Problem(403, "Thread not approved")
            allow_preview = qs.get("allow_preview", ["0"])[0] == "1"
            mp = resolve_media_path(server.media_dir, row["media_path"])
            mime = row["media_mime"] or "application/octet-stream"
            is_preview = False
            meta_obj = json.loads(row["attachment_meta"] or "{}")
            has_thumb = isinstance(meta_obj.get("thumb"), str) and is_allowed_zalo_cdn(meta_obj.get("thumb"))
            if not mp or not mp.is_file():
                p_lazy, lazy_mime, is_preview, err_reason = lazy_fetch_zalo_media(db, row, server.media_dir, allow_preview=allow_preview)
                if not p_lazy:
                    raise Problem(
                        404,
                        "Original media unavailable",
                        {
                            "code": "media_unavailable",
                            "reason": err_reason or "no_downloaded_media",
                            "original_available": False,
                            "has_preview_thumb": has_thumb,
                            "hint": "Pass allow_preview=1 to inspect cover thumbnail only (not full document)." if has_thumb else "Attachment is metadata-only or CDN link expired.",
                        },
                    )
                p = p_lazy
                mime = lazy_mime or mime
            else:
                p = mp
                if mime == "image/jxl" or p.suffix.lower() == ".jxl":
                    out_jpg = p.with_suffix(".jpg")
                    if convert_jxl_to_jpg(p, out_jpg):
                        p.unlink(missing_ok=True)
                        p = out_jpg
                        mime = "image/jpeg"
                        with db:
                            db.execute("UPDATE inbox SET media_path=?, media_mime=? WHERE id=?", (str(p), mime, row["id"]))
            size = p.stat().st_size
            if size > MAX_LAZY_MEDIA_BYTES:
                raise Problem(413, "Attachment exceeds the size limit")
            try:
                os.utime(p, None)
            except OSError:
                pass
            meta_only = qs.get("meta_only", ["0"])[0] == "1"
            want_extract = qs.get("extract", ["0"])[0] == "1"
            result = {
                "id": row["id"],
                "format": row["format"],
                "filename": p.name,
                "mime_type": mime,
                "size_bytes": size,
                "media_path": str(p),
                "sender_name": sanitize_str(row["sender_name"] or ""),
                "thread_name": sanitize_str(row["thread_name"] or ""),
                "received": row["received"] or "",
                "body": sanitize_str(row["body"] or ""),
                "is_preview": is_preview,
                "original_available": not is_preview,
                "download_state": "preview_only" if is_preview else "cached",
                "attachment_meta": {k: meta_obj[k] for k in ("file_name", "title", "caption", "description") if isinstance(meta_obj.get(k), str)},
            }
            if PORTAL_PUBLIC_URL:
                result["media_view_url"] = f"{PORTAL_PUBLIC_URL}/m/{row['id']}"
            if is_preview:
                result["warning"] = "Thumbnail/cover preview only; original file content was not fetched."
            if meta_only:
                if want_extract and not mime.startswith(("image/", "video/")):
                    extracted = extract_text_from_file(p, mime)
                    if extracted:
                        result["extracted_text"] = extracted
                return 200, result
            if mime in {"image/jpeg", "image/png", "image/gif", "image/webp"} and size <= 8 * 1024 * 1024:
                result["image_base64"] = base64.b64encode(p.read_bytes()).decode("ascii")
            else:
                if qs.get("download", ["0"])[0] == "1" and size <= 20 * 1024 * 1024:
                    result["file_base64"] = base64.b64encode(p.read_bytes()).decode("ascii")
                else:
                    if not result.get("extracted_text"):
                        extracted = extract_text_from_file(p, mime)
                        if extracted and extracted.strip():
                            result["extracted_text"] = extracted
                    if (mime == "application/pdf" or p.suffix.lower() == ".pdf") and not (result.get("extracted_text") or "").strip():
                        pdf_imgs = render_pdf_pages_jpeg(p, max_pages=5)
                        if pdf_imgs:
                            result["pdf_page_images"] = pdf_imgs
                            result["pdf_scanned_rendered_pages"] = len(pdf_imgs)
                    if qs.get("no_file_base64", ["0"])[0] != "1" and size <= 15 * 1024 * 1024:
                        result["file_base64"] = base64.b64encode(p.read_bytes()).decode("ascii")
            return 200, result

        if self.command == "GET" and path == "/search":
            q = (qs.get("q", [""])[0] or "").strip()
            tname = (qs.get("thread_name", [""])[0] or "").strip()
            kind_f = qs.get("kind", [None])[0]
            limit_raw = qs.get("limit", ["30"])[0]
            limit = min(max(int(limit_raw), 1), 100) if limit_raw.isdigit() else 30

            # Fast path: SQLite FTS5 when keyword query is present
            if q:
                # Z19: normalize invoice/amount formats (e.g. 1.500.000đ -> 1500000) as additional candidate
                norm_num = re.sub(r"[.,\s]+", "", q.lower()).rstrip("đd").replace("vnd", "")
                tokens = [re.sub(r'["\'*():^]', '', w) for w in q.split() if len(w.strip()) >= 1]
                tokens = [t for t in tokens if t]
                if tokens:
                    fts_expr = " AND ".join(f'"{t}"*' for t in tokens[:8])
                    where = ["inbox_fts MATCH ?", "thread_permitted(inbox.kind, inbox.thread)"]
                    params = [fts_expr]
                    if tname:
                        where.append("(inbox.thread_name LIKE ? OR inbox.sender_name LIKE ?)")
                        params.extend([f"%{tname}%", f"%{tname}%"])
                    if kind_f in ("direct", "group"):
                        where.append("inbox.kind=?")
                        params.append(kind_f)
                    try:
                        rows = db.execute(
                            f"""SELECT inbox.*,
                                       CASE WHEN LOWER(inbox.body) LIKE ? THEN 0 ELSE 1 END AS exact_rank
                                FROM inbox_fts
                                JOIN inbox ON inbox.id = inbox_fts.rowid
                                WHERE {' AND '.join(where)}
                                ORDER BY exact_rank ASC, inbox.received DESC, inbox.id DESC LIMIT ?""",
                            (f"%{q.lower()}%", *params, limit),
                        ).fetchall()
                        if rows or not (norm_num.isdigit() and len(norm_num) >= 4):
                            out = []
                            for r in rows:
                                d = row_to_dict(r)
                                d.pop("exact_rank", None)
                                out.append(d)
                            return 200, out
                    except sqlite3.Error:
                        pass

            # Fast path: thread_name filter without keyword query — Unicode casefold over thread_summary + idx_inbox_thread_recv
            if not q and tname:
                needle = tname.casefold()
                if kind_f in ("direct", "group"):
                    all_ts = db.execute(
                        "SELECT kind, thread, thread_name FROM thread_summary WHERE kind=? AND thread_permitted(kind, thread) ORDER BY last_received DESC, last_id DESC",
                        (kind_f,),
                    ).fetchall()
                else:
                    all_ts = db.execute(
                        "SELECT kind, thread, thread_name FROM thread_summary WHERE thread_permitted(kind, thread) ORDER BY last_received DESC, last_id DESC"
                    ).fetchall()
                matched_threads = [r for r in all_ts if needle in (r["thread_name"] or "").casefold()][:40]
                if matched_threads:
                    collected = []
                    for mt in matched_threads:
                        t_rows = db.execute(
                            "SELECT * FROM inbox WHERE kind=? AND thread=? ORDER BY received DESC, id DESC LIMIT ?",
                            (mt["kind"], mt["thread"], limit),
                        ).fetchall()
                        collected.extend(t_rows)
                    collected.sort(key=lambda r: (r["received"] or "", int(r["id"] or 0)), reverse=True)
                    return 200, [row_to_dict(r) for r in collected[:limit]]

            where = ["thread_permitted(kind, thread)"]
            params = []
            if q:
                like = f"%{q}%"
                norm_num = re.sub(r"[.,\s]+", "", q.lower()).rstrip("đd").replace("vnd", "")
                if norm_num.isdigit() and len(norm_num) >= 4:
                    where.append("(body LIKE ? OR REPLACE(REPLACE(body, '.', ''), ',', '') LIKE ? OR attachment_meta LIKE ? OR thread_name LIKE ? OR sender_name LIKE ?)")
                    params.extend([like, f"%{norm_num}%", like, like, like])
                else:
                    where.append("(body LIKE ? OR attachment_meta LIKE ? OR thread_name LIKE ? OR sender_name LIKE ?)")
                    params.extend([like, like, like, like])
            if tname:
                tlike = f"%{tname}%"
                where.append("(thread_name LIKE ? OR sender_name LIKE ?)")
                params.extend([tlike, tlike])
            if kind_f in ("direct", "group"):
                where.append("kind=?")
                params.append(kind_f)
            rows = db.execute(
                f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY received DESC, id DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            return 200, [row_to_dict(r) for r in rows]

        if self.command == "GET" and path == "/live-inbox":
            limit_raw = qs.get("limit", ["30"])[0]
            limit = min(max(int(limit_raw), 1), 100) if limit_raw.isdigit() else 30
            status_f = (qs.get("status", ["all"])[0] or "all").strip()
            kind_f = qs.get("kind", [None])[0]
            cursor_raw = qs.get("cursor", [None])[0]
            after_raw = qs.get("after_id", [None])[0]
            preview_flag = qs.get("preview", ["1"])[0] != "0"
            preview_chars = 200 if preview_flag else 0

            where = ["ingest_source='live'", "thread_permitted(kind, thread)"]
            params = []
            if status_f != "all" and status_f in TRIAGE_ALIASES:
                aliases = TRIAGE_ALIASES[status_f]
                placeholders = ",".join("?" for _ in aliases)
                where.append(f"triage_status IN ({placeholders})")
                params.extend(aliases)
                if status_f in ("waiting_for_me", "needs_reply"):
                    where.append("direction='inbound'")
                    where.append("approved=0")
            if kind_f in ("direct", "group"):
                where.append("kind=?")
                params.append(kind_f)

            latest_row = db.execute("SELECT COALESCE(MAX(id), 0) AS m, COALESCE(MIN(id), 0) AS mn FROM inbox WHERE ingest_source='live'").fetchone()
            latest_live_id = int(latest_row["m"]) if latest_row else 0
            min_live_id = int(latest_row["mn"]) if latest_row else 0
            sync_row = db.execute("SELECT COALESCE(MAX(id), 0) AS sm FROM inbox WHERE ingest_source='sync'").fetchone()
            sync_max_id = int(sync_row["sm"]) if sync_row else 0
            gap_detected = False

            if after_raw and after_raw.isdigit() and int(after_raw) > 0:
                after_val = int(after_raw)
                if min_live_id > 0 and after_val < min_live_id - 1:
                    gap_detected = True
                where.append("id>?")
                params.append(after_val)
                rows = db.execute(
                    f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY id ASC LIMIT ?",
                    (*params, limit + 1),
                ).fetchall()
                has_more = len(rows) > limit
                rows = rows[:limit]
                next_cursor = int(rows[-1]["id"]) if (has_more and rows) else None
            else:
                if cursor_raw and cursor_raw.isdigit() and int(cursor_raw) > 0:
                    where.append("id<?")
                    params.append(int(cursor_raw))
                rows = db.execute(
                    f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
                    (*params, limit + 1),
                ).fetchall()
                has_more = len(rows) > limit
                rows = rows[:limit]
                next_cursor = int(rows[-1]["id"]) if (has_more and rows) else None

            return 200, {
                "items": [doorbell.annotate_reply_binding(row_to_dict(r, preview_chars=preview_chars)) for r in rows],
                "shared_cursor_id": doorbell.get_shared_cursor(db)[0],
                "next_cursor": next_cursor,
                "has_more": has_more,
                "latest_live_id": latest_live_id,
                "live_cursor_min_id": min_live_id,
                "live_cursor_max_id": latest_live_id,
                "sync_max_id": sync_max_id,
                "page_complete": True,
                "gap_detected": gap_detected,
                "sanitized_count": get_sanitized_count(),
            }

        ctx_match = re.fullmatch(r"/message/([1-9][0-9]{0,17})/context", path)
        if self.command == "GET" and ctx_match:
            msg_id = int(ctx_match[1])
            target = db.execute("SELECT * FROM inbox WHERE id=?", (msg_id,)).fetchone()
            if not target:
                raise Problem(404, "Message not found")
            if not is_thread_permitted(target["kind"], target["thread"], server):
                raise Problem(403, "Thread not approved")
            before_raw = qs.get("before", ["5"])[0]
            after_raw = qs.get("after", ["10"])[0]
            before_n = min(max(int(before_raw), 0), 20) if before_raw.isdigit() else 5
            after_n = min(max(int(after_raw), 0), 30) if after_raw.isdigit() else 10

            quoted = None
            quote_status = "not_present"
            if target["quote_event_id"]:
                qrow = db.execute(
                    "SELECT * FROM inbox WHERE kind=? AND thread=? AND event=?",
                    (target["kind"], target["thread"], target["quote_event_id"]),
                ).fetchone()
                if qrow:
                    quoted = row_to_dict(qrow)
                    quote_status = "resolved"
                else:
                    quote_status = "unresolved"

            before_rows = db.execute(
                """SELECT * FROM inbox
                   WHERE kind=? AND thread=?
                     AND (received < ? OR (received = ? AND id < ?))
                   ORDER BY received DESC, id DESC LIMIT ?""",
                (target["kind"], target["thread"], target["received"], target["received"], msg_id, before_n + 1),
            ).fetchall()
            has_more_before = len(before_rows) > before_n
            before_rows = before_rows[:before_n]

            after_rows = db.execute(
                """SELECT * FROM inbox
                   WHERE kind=? AND thread=?
                     AND (received > ? OR (received = ? AND id > ?))
                   ORDER BY received ASC, id ASC LIMIT ?""",
                (target["kind"], target["thread"], target["received"], target["received"], msg_id, after_n + 1),
            ).fetchall()
            has_more_after = len(after_rows) > after_n
            after_rows = after_rows[:after_n]

            reply_rows = db.execute(
                "SELECT * FROM inbox WHERE kind=? AND thread=? AND quote_event_id=? ORDER BY id ASC LIMIT 20",
                (target["kind"], target["thread"], target["event"]),
            ).fetchall()
            before_list = [row_to_dict(r) for r in reversed(before_rows)]
            after_list = [row_to_dict(r) for r in after_rows]
            return 200, {
                "target": row_to_dict(target),
                "quote_status": quote_status,
                "quote_event_id": target["quote_event_id"] or "",
                "quote_preview": sanitize_str(target["quote_preview"] or ""),
                "quoted_message": quoted,
                "before": before_list,
                "after": after_list,
                "truncated": bool(has_more_before or has_more_after),
                "before_cursor": before_list[0]["id"] if (has_more_before and before_list) else None,
                "after_cursor": after_list[-1]["id"] if (has_more_after and after_list) else None,
                "direct_replies": [row_to_dict(r) for r in reply_rows],
            }

        if self.command == "GET" and path == "/action-queue":
            status_f = (qs.get("status", ["all"])[0] or "all").strip()
            limit_raw = qs.get("limit", ["30"])[0]
            limit = min(max(int(limit_raw), 1), 100) if limit_raw.isdigit() else 30
            compact_mode = (qs.get("compact", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
            profiles = {
                (r["kind"], r["thread"]): dict(r)
                for r in db.execute("SELECT * FROM thread_profiles").fetchall()
            }

            def enrich(rows):
                out = []
                for r in rows:
                    d = row_to_dict(r, preview_chars=200)
                    prof = profiles.get((d["kind"], d["thread"]))
                    p_cat = prof["category"] if prof else "unknown"
                    p_auto = bool(prof["auto_reply_allowed"]) if prof else False
                    p_notes = sanitize_str((prof["notes"] or "").strip())[:120] if prof else ""
                    if compact_mode:
                        item = {
                            "id": d["id"],
                            "kind": d["kind"],
                            "thread": d["thread"],
                            "thread_name": d.get("thread_name") or d.get("sender_name") or d["thread"],
                            "received": d.get("received") or "",
                            "body": (d.get("body") or "")[:160],
                            "triage_status": d.get("triage_status") or "",
                        }
                        sn = d.get("sender_name") or ""
                        if sn and sn != item["thread_name"]:
                            item["sender_name"] = sn
                        if d.get("triage_reason"):
                            item["triage_reason"] = d["triage_reason"]
                        fmt = d.get("format") or "text"
                        if fmt != "text":
                            item["format"] = fmt
                        if d.get("has_media_file") or d.get("has_attachment") or (d.get("media_status") and d.get("media_status") != "none"):
                            item["has_media"] = True
                            if d.get("media_status") and d.get("media_status") != "none":
                                item["media_status"] = d["media_status"]
                        if d.get("quote_preview"):
                            item["quote_preview"] = str(d["quote_preview"])[:120]
                        if p_cat and p_cat != "unknown":
                            item["thread_category"] = p_cat
                        if p_auto:
                            item["auto_reply_allowed"] = True
                        if p_notes:
                            item["profile_notes"] = p_notes
                        out.append(item)
                    else:
                        if prof:
                            d["thread_category"] = p_cat
                            d["auto_reply_allowed"] = p_auto
                            if p_notes:
                                d["profile_notes"] = p_notes
                        out.append(d)
                return out

            def group_tasks(items, owner_label):
                by_thread = {}
                order = []
                for it in items:
                    key = (it["kind"], it["thread"])
                    if key not in by_thread:
                        entry = {
                            "kind": it["kind"],
                            "thread": it["thread"],
                            "thread_name": it.get("thread_name") or it.get("sender_name") or it["thread"],
                            "owner": owner_label,
                            "message_count": 1,
                            "latest_message_id": it["id"],
                            "earliest_message_id": it["id"],
                            "latest_received": it.get("received"),
                            "latest_body_preview": it.get("body") or f"[{it.get('format', 'text')}]",
                            "thread_category": it.get("thread_category", "unknown"),
                            "auto_reply_allowed": bool(it.get("auto_reply_allowed", False)),
                        }
                        if it.get("triage_reason"):
                            entry["triage_reason"] = it["triage_reason"]
                        if it.get("profile_notes"):
                            entry["profile_notes"] = it["profile_notes"]
                        if not compact_mode:
                            entry["triage_state"] = it.get("triage_state")
                            entry.setdefault("triage_reason", "")
                        by_thread[key] = entry
                        order.append(key)
                    else:
                        g = by_thread[key]
                        g["message_count"] += 1
                        g["earliest_message_id"] = min(g["earliest_message_id"], it["id"])
                if compact_mode:
                    for g in by_thread.values():
                        if g["message_count"] == 1:
                            g.pop("earliest_message_id", None)
                        if not g.get("auto_reply_allowed"):
                            g.pop("auto_reply_allowed", None)
                        if g.get("thread_category") == "unknown":
                            g.pop("thread_category", None)
                return [by_thread[k] for k in order]

            result = {}
            if status_f in ("all", "waiting_for_me", "needs_reply"):
                rows_me = db.execute(
                    """SELECT * FROM inbox
                       WHERE ingest_source='live' AND direction='inbound' AND approved=0
                         AND thread_permitted(kind, thread)
                         AND format != 'sticker'
                         AND triage_status IN ('waiting_for_me', 'needs_reply')
                       ORDER BY id DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
                enriched_me = enrich(rows_me)
                result["waiting_for_me"] = enriched_me
                result["tasks_waiting_for_me"] = group_tasks(enriched_me, "me")
            if status_f in ("all", "waiting_for_them"):
                rows_them = db.execute(
                    """SELECT * FROM inbox
                       WHERE ingest_source='live' AND format != 'sticker' AND triage_status='waiting_for_them'
                         AND thread_permitted(kind, thread)
                       ORDER BY id DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
                enriched_them = enrich(rows_them)
                result["waiting_for_them"] = enriched_them
                result["tasks_waiting_for_them"] = group_tasks(enriched_them, "them")
            return 200, result

        if self.command == "GET" and path == "/reply-brief":
            q_orig = (qs.get("query", [""])[0] or "").strip()
            kind_f = (qs.get("kind", [""])[0] or "").strip()
            thread_f = (qs.get("thread", [""])[0] or "").strip()
            mid_raw = (qs.get("message_id", [""])[0] or "").strip()
            msg_lim_raw = (qs.get("messages_limit", ["15"])[0] or "15").strip()
            sty_lim_raw = (qs.get("style_limit", ["8"])[0] or "8").strip()
            messages_limit = min(max(int(msg_lim_raw), 1), 30) if msg_lim_raw.isdigit() else 15
            style_limit = min(max(int(sty_lim_raw), 0), 20) if sty_lim_raw.isdigit() else 8

            def _fold_vn_rb(s):
                s = (s or "").replace("đ", "d").replace("Đ", "D")
                return "".join(ch for ch in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(ch))

            focus_message_id = None
            resolved_kind = ""
            resolved_thread = ""
            if mid_raw.isdigit() and int(mid_raw) > 0:
                focus_message_id = int(mid_raw)
                mrow = db.execute("SELECT kind, thread FROM inbox WHERE id=? AND thread_permitted(kind, thread)", (focus_message_id,)).fetchone()
                if not mrow:
                    raise Problem(404, "Message not found")
                resolved_kind, resolved_thread = mrow["kind"], mrow["thread"]
            elif kind_f in ("direct", "group") and thread_f:
                perm = db.execute("SELECT thread_permitted(?, ?)", (kind_f, thread_f)).fetchone()[0]
                if not perm:
                    raise Problem(403, "Thread not permitted")
                resolved_kind, resolved_thread = kind_f, thread_f
            elif q_orig:
                q_cf = q_orig.casefold()
                q_vn = _fold_vn_rb(q_orig)
                ts_rows = db.execute(
                    """SELECT ts.kind, ts.thread, ts.thread_name, ts.message_count, ts.needs_reply_count, ts.last_received,
                              COALESCE(tp.category, 'unknown') AS category, COALESCE(tp.notes, '') AS notes
                       FROM thread_summary ts
                       LEFT JOIN thread_profiles tp ON tp.kind=ts.kind AND tp.thread=ts.thread
                       WHERE thread_permitted(ts.kind, ts.thread)
                       ORDER BY ts.last_received DESC, ts.last_id DESC"""
                ).fetchall()
                exact_id = []
                exact_name = []
                substr_hits = []
                fuzzy_hits = []
                for r in ts_rows:
                    tname = r["thread_name"] or ""
                    notes = r["notes"] or ""
                    if r["thread"] == q_orig:
                        exact_id.append(r)
                    elif tname.casefold() == q_cf:
                        exact_name.append(r)
                    elif q_cf in tname.casefold() or q_cf in notes.casefold():
                        substr_hits.append(r)
                    elif q_vn and (q_vn in _fold_vn_rb(tname) or q_vn in _fold_vn_rb(notes)):
                        fuzzy_hits.append(r)
                if len(exact_id) == 1:
                    resolved_kind, resolved_thread = exact_id[0]["kind"], exact_id[0]["thread"]
                elif len(exact_name) == 1:
                    resolved_kind, resolved_thread = exact_name[0]["kind"], exact_name[0]["thread"]
                else:
                    matched = (exact_id + exact_name + substr_hits + fuzzy_hits)[:10]
                    if not matched:
                        return 200, {"found": False, "ambiguous": False, "query": q_orig, "candidates": []}
                    if len(matched) > 1:
                        cands = [{
                            "kind": r["kind"],
                            "thread": r["thread"],
                            "thread_name": sanitize_str(r["thread_name"] or ""),
                            "category": r["category"] or "unknown",
                            "notes": sanitize_str((r["notes"] or "")[:120]),
                            "message_count": int(r["message_count"] or 0),
                            "last_received": r["last_received"] or "",
                        } for r in matched[:8]]
                        return 200, {
                            "found": False,
                            "ambiguous": True,
                            "query": q_orig,
                            "candidates": cands,
                            "note": "Multiple matching conversations. Ask user or call zalo_get_reply_brief with explicit kind + thread.",
                        }
                    resolved_kind, resolved_thread = matched[0]["kind"], matched[0]["thread"]
            else:
                raise Problem(400, "Provide query, message_id, or kind + thread")

            ts_row = db.execute(
                "SELECT thread_name, message_count, needs_reply_count, last_received FROM thread_summary WHERE kind=? AND thread=?",
                (resolved_kind, resolved_thread),
            ).fetchone()
            prof_row = db.execute(
                "SELECT category, notes, auto_reply_allowed FROM thread_profiles WHERE kind=? AND thread=?",
                (resolved_kind, resolved_thread),
            ).fetchone()
            prof_cat = prof_row["category"] if prof_row else "unknown"
            prof_notes = sanitize_str(prof_row["notes"] or "") if prof_row else ""
            prof_auto = bool(prof_row["auto_reply_allowed"]) if prof_row else False

            live_row = db.execute(
                "SELECT COALESCE(MAX(id), 0) AS max_id FROM inbox WHERE kind=? AND thread=? AND ingest_source='live'",
                (resolved_kind, resolved_thread),
            ).fetchone()
            context_last_live_id = int(live_row["max_id"] or 0) if live_row else 0

            msg_rows = db.execute(
                """SELECT id, received, sender_name, direction, origin, format, body, event,
                          quote_event_id, quote_preview, media_status, media_path, triage_status, attachment_meta, thread_name
                   FROM inbox
                   WHERE kind=? AND thread=? AND thread_permitted(kind, thread)
                   ORDER BY received DESC, id DESC LIMIT ?""",
                (resolved_kind, resolved_thread, messages_limit),
            ).fetchall()
            msg_rows = list(reversed(msg_rows))
            thread_name = sanitize_str((ts_row["thread_name"] if ts_row else "") or (msg_rows[-1]["thread_name"] if msg_rows else "") or resolved_thread)

            recent_messages = []
            for r in msg_rows:
                m = {
                    "id": r["id"],
                    "received": r["received"] or "",
                    "direction": r["direction"] or "inbound",
                    "body": sanitize_str(r["body"] or "")[:500],
                }
                if r["sender_name"]:
                    m["sender_name"] = sanitize_str(r["sender_name"])
                if r["origin"] and r["origin"] != "other":
                    m["origin"] = r["origin"]
                if r["format"] and r["format"] != "text":
                    m["format"] = r["format"]
                if r["event"]:
                    m["event"] = r["event"]
                if r["quote_event_id"]:
                    m["quote_event_id"] = r["quote_event_id"]
                if r["quote_preview"]:
                    m["quote_preview"] = sanitize_str(r["quote_preview"])[:140]
                if (r["media_status"] and r["media_status"] != "none") or r["media_path"]:
                    m["has_media"] = True
                    if r["media_status"] and r["media_status"] != "none":
                        m["media_status"] = r["media_status"]
                if r["triage_status"] in ("waiting_for_me", "waiting_for_them", "needs_reply"):
                    m["triage_status"] = r["triage_status"]
                if '"recalled": true' in (r["attachment_meta"] or "") or '"recalled":true' in (r["attachment_meta"] or ""):
                    m["recalled"] = True
                recent_messages.append(m)

            draft_rows = db.execute(
                """SELECT id, version, body, quote_event_id, mention_plan_json, context_last_live_id, updated_at
                   FROM drafts
                   WHERE kind=? AND thread=? AND status='draft'
                   ORDER BY id DESC LIMIT 3""",
                (resolved_kind, resolved_thread),
            ).fetchall()
            pending_drafts = [{
                "draft_id": r["id"],
                "version": r["version"],
                "body": sanitize_str(r["body"] or "")[:500],
                "quote_event_id": r["quote_event_id"] or "",
                **json.loads(r["mention_plan_json"]),
                "context_last_live_id": int(r["context_last_live_id"] or 0),
                "updated_at": r["updated_at"] or "",
            } for r in draft_rows]

            style_samples = []
            style_source = "none"
            if style_limit > 0:
                s_rows = db.execute(
                    """SELECT body, received, quote_preview
                       FROM inbox
                       WHERE kind=? AND thread=? AND thread_permitted(kind, thread)
                         AND direction='outbound' AND origin='human_self' AND format='text' AND body != ''
                       ORDER BY received DESC, id DESC LIMIT ?""",
                    (resolved_kind, resolved_thread, style_limit),
                ).fetchall()
                seen_bodies = set()
                for r in s_rows:
                    b = sanitize_str((r["body"] or "").strip())[:240]
                    if not b or b in seen_bodies:
                        continue
                    seen_bodies.add(b)
                    it = {"body": b, "received": r["received"] or ""}
                    if r["quote_preview"]:
                        it["quote_preview"] = sanitize_str(r["quote_preview"])[:100]
                    style_samples.append(it)
                if style_samples:
                    style_source = "thread"
                if len(style_samples) < min(3, style_limit) and prof_cat != "unknown":
                    need = style_limit - len(style_samples)
                    c_rows = db.execute(
                        """SELECT i.body, i.received, i.quote_preview
                           FROM inbox i
                           JOIN thread_profiles tp ON tp.kind=i.kind AND tp.thread=i.thread
                           WHERE tp.category=? AND thread_permitted(i.kind, i.thread)
                             AND i.direction='outbound' AND i.origin='human_self' AND i.format='text' AND i.body != ''
                           ORDER BY i.received DESC, i.id DESC LIMIT ?""",
                        (prof_cat, need + 5),
                    ).fetchall()
                    added_cat = False
                    for r in c_rows:
                        if len(style_samples) >= style_limit:
                            break
                        b = sanitize_str((r["body"] or "").strip())[:240]
                        if not b or b in seen_bodies:
                            continue
                        seen_bodies.add(b)
                        it = {"body": b, "received": r["received"] or ""}
                        if r["quote_preview"]:
                            it["quote_preview"] = sanitize_str(r["quote_preview"])[:100]
                        style_samples.append(it)
                        added_cat = True
                    if added_cat:
                        style_source = "thread+category" if style_source == "thread" else "category"
                if len(style_samples) < min(3, style_limit):
                    need = style_limit - len(style_samples)
                    g_rows = db.execute(
                        """SELECT body, received, quote_preview
                           FROM inbox
                           WHERE kind=? AND thread_permitted(kind, thread)
                             AND direction='outbound' AND origin='human_self' AND format='text' AND body != ''
                           ORDER BY received DESC, id DESC LIMIT ?""",
                        (resolved_kind, need + 5),
                    ).fetchall()
                    added_g = False
                    for r in g_rows:
                        if len(style_samples) >= style_limit:
                            break
                        b = sanitize_str((r["body"] or "").strip())[:240]
                        if not b or b in seen_bodies:
                            continue
                        seen_bodies.add(b)
                        it = {"body": b, "received": r["received"] or ""}
                        if r["quote_preview"]:
                            it["quote_preview"] = sanitize_str(r["quote_preview"])[:100]
                        style_samples.append(it)
                        added_g = True
                    if added_g:
                        style_source = f"{style_source}+global" if style_source != "none" else "global"

            safe_tid = re.sub(r"[^A-Za-z0-9]", "", resolved_thread)[-6:] or "thread"
            suggested_idem = f"dot-{resolved_kind[0]}-{safe_tid}-{secrets.token_hex(4)}"
            brief_res = {
                "found": True,
                "ambiguous": False,
                "thread_info": {
                    "kind": resolved_kind,
                    "thread": resolved_thread,
                    "thread_name": thread_name,
                    "message_count": int(ts_row["message_count"] or len(recent_messages)) if ts_row else len(recent_messages),
                    "needs_reply_count": int(ts_row["needs_reply_count"] or 0) if ts_row else 0,
                    "last_received": (ts_row["last_received"] if ts_row else "") or (recent_messages[-1]["received"] if recent_messages else ""),
                },
                "profile": {
                    "category": prof_cat,
                    "notes": prof_notes,
                    "auto_reply_allowed": prof_auto,
                },
                "context_last_live_id": context_last_live_id,
                "suggested_idempotency_key": suggested_idem,
                "pending_drafts": pending_drafts,
                "recent_messages": recent_messages,
                "style_source": style_source,
                "style_samples": style_samples,
            }
            if focus_message_id:
                brief_res["focus_message_id"] = focus_message_id
            return 200, brief_res

        if self.command == "GET" and path == "/style-samples":
            limit_raw = qs.get("limit", ["30"])[0]
            limit = min(max(int(limit_raw), 1), 100) if limit_raw.isdigit() else 30
            kind_f = (qs.get("kind", [""])[0] or "").strip()
            thread_f = (qs.get("thread", [""])[0] or "").strip()
            tname_f = (qs.get("thread_name", [""])[0] or "").strip()
            cat_f = (qs.get("category", [""])[0] or "").strip()

            where = ["thread_permitted(i.kind, i.thread)", "i.direction='outbound'", "i.origin='human_self'", "i.format='text'", "i.body != ''"]
            params = []
            join_sql = "LEFT JOIN thread_profiles tp ON tp.kind=i.kind AND tp.thread=i.thread"
            if kind_f in ("direct", "group"):
                where.append("i.kind=?")
                params.append(kind_f)
            if thread_f:
                where.append("i.thread=?")
                params.append(thread_f)
            elif tname_f:
                where.append("i.thread_name LIKE ?")
                params.append(f"%{tname_f}%")
            if cat_f and cat_f in VALID_CATEGORIES:
                where.append("tp.category=?")
                params.append(cat_f)

            rows = db.execute(
                f"""SELECT i.id, i.kind, i.thread, i.thread_name, i.body, i.received, i.quote_preview,
                           COALESCE(tp.category, 'unknown') AS category
                    FROM inbox i {join_sql}
                    WHERE {' AND '.join(where)}
                    ORDER BY i.received DESC, i.id DESC LIMIT ?""",
                (*params, limit),
            ).fetchall()
            samples = [{k: sanitize_str(v) for k, v in dict(r).items()} for r in rows]
            return 200, {
                "samples": samples,
                "count": len(samples),
                "lookup_mode": "thread_id" if thread_f else ("thread_name" if tname_f else "global"),
                "note": "Strictly human_self outbound messages (excludes dot_sent and forwards). Prefer passing thread ID over thread_name.",
            }

        if self.command == "GET" and path == "/sync-coverage":
            limit_raw = qs.get("limit", ["30"])[0]
            limit = min(max(int(limit_raw), 1), 100) if limit_raw.isdigit() else 30
            kind_f = (qs.get("kind", [""])[0] or "").strip()
            thread_f = (qs.get("thread", [""])[0] or "").strip()
            tname_f = (qs.get("thread_name", [""])[0] or "").strip()
            summary_row = db.execute(
                """SELECT
                     COUNT(*) AS total_messages,
                     SUM(CASE WHEN ingest_source='live' THEN 1 ELSE 0 END) AS live_messages,
                     SUM(CASE WHEN ingest_source='sync' THEN 1 ELSE 0 END) AS sync_messages,
                     SUM(CASE WHEN direction='outbound' AND origin='human_self' THEN 1 ELSE 0 END) AS human_self_messages
                   FROM inbox WHERE thread_permitted(kind, thread)"""
            ).fetchone()
            t_where = ["thread_permitted(i.kind, i.thread)"]
            t_params = []
            if kind_f in ("direct", "group"):
                t_where.append("i.kind=?")
                t_params.append(kind_f)
            if thread_f:
                t_where.append("i.thread=?")
                t_params.append(thread_f)
            if tname_f:
                t_where.append("i.thread_name LIKE ?")
                t_params.append(f"%{tname_f}%")
            thread_rows = db.execute(
                f"""SELECT i.kind, i.thread,
                          COALESCE(NULLIF(MAX(NULLIF(i.thread_name, '')), ''), '') AS thread_name,
                          COUNT(*) AS total_messages,
                          SUM(CASE WHEN i.ingest_source='live' THEN 1 ELSE 0 END) AS live_count,
                          SUM(CASE WHEN i.ingest_source='sync' THEN 1 ELSE 0 END) AS sync_count,
                          SUM(CASE WHEN i.direction='outbound' AND i.origin='human_self' THEN 1 ELSE 0 END) AS human_self_count,
                          SUM(CASE WHEN i.format!='text' AND i.media_path!='' THEN 1 ELSE 0 END) AS media_cached_count,
                          SUM(CASE WHEN i.format!='text' AND i.media_path='' AND i.attachment_meta LIKE '%href%' THEN 1 ELSE 0 END) AS media_cdn_count,
                          SUM(CASE WHEN i.format!='text' AND i.media_path='' AND i.attachment_meta NOT LIKE '%href%' THEN 1 ELSE 0 END) AS media_metadata_only_count,
                          MIN(i.received) AS earliest_received,
                          MAX(i.received) AS latest_received
                   FROM inbox i
                   WHERE {' AND '.join(t_where)}
                   GROUP BY i.kind, i.thread
                   ORDER BY latest_received DESC LIMIT ?""",
                (*t_params, limit),
            ).fetchall()
            total_threads = db.execute("SELECT COUNT(*) AS c FROM (SELECT 1 FROM inbox WHERE thread_permitted(kind, thread) GROUP BY kind, thread)").fetchone()["c"]
            return 200, {
                "summary": {
                    "total_threads": total_threads,
                    "total_messages": summary_row["total_messages"] or 0,
                    "live_messages": summary_row["live_messages"] or 0,
                    "sync_messages": summary_row["sync_messages"] or 0,
                    "human_self_messages": summary_row["human_self_messages"] or 0,
                },
                "threads": [{k: sanitize_str(v) for k, v in dict(r).items()} for r in thread_rows],
            }

        if self.command == "GET" and path == "/thread-profiles":
            lim_raw = (qs.get("limit", ["200"])[0] or "200").strip()
            lim = min(max(int(lim_raw), 1), 1000) if lim_raw.isdigit() else 200
            cat_f = (qs.get("category", [""])[0] or "").strip()
            if cat_f and cat_f in VALID_CATEGORIES:
                rows = db.execute(
                    "SELECT * FROM thread_profiles WHERE thread_permitted(kind, thread) AND category=? ORDER BY updated_at DESC LIMIT ?",
                    (cat_f, lim),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM thread_profiles WHERE thread_permitted(kind, thread) ORDER BY updated_at DESC LIMIT ?",
                    (lim,),
                ).fetchall()
            return 200, [{k: sanitize_str(v) for k, v in dict(r).items()} for r in rows]

        if self.command == "POST" and path == "/thread-profiles/sync-aliases":
            data = self.read_json_body()
            aliases = data.get("aliases") or []
            groups = data.get("groups") or []
            if not isinstance(aliases, list) or not isinstance(groups, list):
                raise Problem(400, "aliases and groups must be lists")
            inserted = 0
            notes_filled = 0
            skipped_existing = 0
            group_names_backfilled = 0
            with server.write_lock, db:
                for item in aliases[:2000]:
                    if not isinstance(item, dict):
                        continue
                    uid = str(item.get("userId") or item.get("uid") or item.get("thread") or "").strip()
                    alias = sanitize_str(str(item.get("alias") or "").strip())[:200]
                    if not uid or not alias or len(uid) > 128:
                        continue
                    note_val = f"Zalo alias: {alias}"
                    existing = db.execute("SELECT category, notes, auto_reply_allowed FROM thread_profiles WHERE kind='direct' AND thread=?", (uid,)).fetchone()
                    if existing:
                        if not (existing["notes"] or "").strip():
                            db.execute(
                                "UPDATE thread_profiles SET notes=?, updated_at=CURRENT_TIMESTAMP WHERE kind='direct' AND thread=?",
                                (note_val, uid),
                            )
                            notes_filled += 1
                        else:
                            skipped_existing += 1
                    else:
                        db.execute(
                            "INSERT INTO thread_profiles(kind, thread, category, notes, auto_reply_allowed, updated_at) VALUES('direct', ?, 'unknown', ?, 0, CURRENT_TIMESTAMP)",
                            (uid, note_val),
                        )
                        inserted += 1
                for g in groups[:2000]:
                    if not isinstance(g, dict):
                        continue
                    gid = str(g.get("groupId") or g.get("group_id") or g.get("thread") or "").strip()
                    gname = sanitize_str(str(g.get("name") or "").strip())[:200]
                    if not gid or not gname or len(gid) > 128:
                        continue
                    cur = db.execute(
                        "UPDATE thread_summary SET thread_name=? WHERE kind='group' AND thread=? AND (thread_name='' OR thread_name=thread)",
                        (gname, gid),
                    )
                    if cur.rowcount:
                        group_names_backfilled += int(cur.rowcount)
                total_profiles = db.execute("SELECT COUNT(*) FROM thread_profiles").fetchone()[0]
            if hasattr(server, "invalidate_cache"):
                server.invalidate_cache()
            return 200, {
                "ok": True,
                "inserted": inserted,
                "notes_filled": notes_filled,
                "skipped_existing": skipped_existing,
                "group_names_backfilled": group_names_backfilled,
                "total_profiles": int(total_profiles),
            }

        if self.command == "POST" and path == "/thread-profiles":
            data = self.read_json_body()
            kind = field(data, "kind", 10)
            thread = field(data, "thread", 128)
            if kind not in ("direct", "group"):
                raise Problem(400, "Invalid kind")
            category = str(data.get("category") or "unknown").strip()
            if category not in VALID_CATEGORIES:
                raise Problem(400, f"Invalid category (allowed: {sorted(VALID_CATEGORIES)})")
            notes = sanitize_str(str(data.get("notes") or "").strip()[:1000])
            has_auto = "auto_reply_allowed" in data and data.get("auto_reply_allowed") is not None
            with server.write_lock, db:
                existing = db.execute("SELECT auto_reply_allowed FROM thread_profiles WHERE kind=? AND thread=?", (kind, thread)).fetchone()
                if has_auto:
                    auto_reply = 1 if data.get("auto_reply_allowed") else 0
                else:
                    auto_reply = int(existing["auto_reply_allowed"]) if existing else 0
                db.execute(
                    """INSERT INTO thread_profiles(kind, thread, category, notes, auto_reply_allowed, updated_at)
                       VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)
                       ON CONFLICT(kind, thread) DO UPDATE SET
                         category=excluded.category,
                         notes=excluded.notes,
                         auto_reply_allowed=excluded.auto_reply_allowed,
                         updated_at=CURRENT_TIMESTAMP""",
                    (kind, thread, category, notes, auto_reply),
                )
            return 200, {"kind": kind, "thread": thread, "category": category, "notes": notes, "auto_reply_allowed": bool(auto_reply)}

        if self.command == "POST" and path == "/triage/update":
            data = self.read_json_body()
            msg_id = data.get("message_id")
            if not isinstance(msg_id, int) or msg_id <= 0:
                raise Problem(400, "Invalid message_id")
            new_status = str(data.get("status") or "").strip()
            if new_status not in VALID_TRIAGE:
                raise Problem(400, "Invalid status")
            reason = sanitize_str(str(data.get("reason") or "manual_update").strip()[:128])
            actor = sanitize_str(str(data.get("actor") or "dot").strip()[:32])
            with server.write_lock, db:
                row = db.execute("SELECT id, triage_status FROM inbox WHERE id=? AND thread_permitted(kind, thread)", (msg_id,)).fetchone()
                if not row:
                    raise Problem(404, "Message not found")
                old_status = row["triage_status"]
                db.execute("UPDATE inbox SET triage_status=?, triage_reason=? WHERE id=?", (new_status, reason, msg_id))
                db.execute(
                    "INSERT INTO triage_audit(message_id, old_status, new_status, actor, reason) VALUES(?,?,?,?,?)",
                    (msg_id, old_status, new_status, actor, reason),
                )
            server.invalidate_cache()
            return 200, {"message_id": msg_id, "old_status": old_status, "new_status": new_status, "triage_reason": reason}

        if self.command == "POST" and path == "/events/lookup-recall":
            data = self.read_json_body()
            message_id = data.get("message_id")
            event_id_in = str(data.get("event_id") or "").strip()[:128]
            idem_in = str(data.get("idempotency_key") or "").strip()[:128]
            kind_in = str(data.get("kind") or "").strip()
            thread_in = str(data.get("thread") or "").strip()[:128]

            row = None
            receipt_row = None
            from_receipt = False
            found_idem = idem_in

            if message_id is not None:
                if not isinstance(message_id, int) or isinstance(message_id, bool) or message_id <= 0:
                    raise Problem(400, "Invalid message_id")
                row = db.execute("SELECT * FROM inbox WHERE id=?", (message_id,)).fetchone()
            elif idem_in:
                receipt_row = db.execute("SELECT * FROM send_receipts WHERE idempotency_key=?", (idem_in,)).fetchone()
                if receipt_row:
                    from_receipt = True
                    rk, rt, revent = receipt_row["kind"], receipt_row["thread"], str(receipt_row["zalo_msg_id"] or "").strip()
                    if revent:
                        row = db.execute(
                            "SELECT * FROM inbox WHERE kind=? AND thread=? AND event=?",
                            (rk, rt, revent),
                        ).fetchone()
            elif event_id_in:
                if kind_in and thread_in:
                    if kind_in not in ("direct", "group"):
                        raise Problem(400, "Invalid kind")
                    row = db.execute(
                        "SELECT * FROM inbox WHERE kind=? AND thread=? AND event=?",
                        (kind_in, thread_in, event_id_in),
                    ).fetchone()
                else:
                    row = db.execute(
                        "SELECT * FROM inbox WHERE event=? ORDER BY id DESC LIMIT 1",
                        (event_id_in,),
                    ).fetchone()
            else:
                raise Problem(400, "Provide message_id, event_id, or idempotency_key")

            if not row and not receipt_row:
                raise Problem(404, "Target message not found")

            if row:
                kind = row["kind"]
                thread = row["thread"]
                event_id = str(row["event"] or "")
                direction = row["direction"] or "inbound"
                origin = row["origin"] or "other"
                try:
                    raw_meta = json.loads(row["attachment_meta"] or "{}")
                    if not isinstance(raw_meta, dict):
                        raw_meta = {}
                except ValueError:
                    raw_meta = {}
                cli_msg_id = str(raw_meta.get("cliMsgId") or "").strip()
                if not found_idem:
                    found_idem = str(raw_meta.get("idempotency_key") or "").strip()
            else:
                kind = receipt_row["kind"]
                thread = receipt_row["thread"]
                event_id = str(receipt_row["zalo_msg_id"] or "").strip()
                direction = "outbound"
                origin = "dot_sent"
                raw_meta = {}
                cli_msg_id = ""
                if normalize_receipt_status(receipt_row["status"], receipt_row["updated_at"]) == "RECALLED":
                    raw_meta = {"recalled": True, "recalled_at": str(receipt_row["updated_at"] or "")}

            if not is_thread_permitted(kind, thread, server):
                raise Problem(403, "Thread not approved")

            if not receipt_row and event_id:
                sr = db.execute(
                    "SELECT idempotency_key, status, updated_at FROM send_receipts WHERE zalo_msg_id != '' AND zalo_msg_id = ? ORDER BY updated_at DESC LIMIT 1",
                    (event_id,),
                ).fetchone()
                if sr:
                    from_receipt = True
                    if not found_idem:
                        found_idem = str(sr["idempotency_key"] or "")
                    if not raw_meta.get("recalled") and normalize_receipt_status(sr["status"], sr["updated_at"]) == "RECALLED":
                        raw_meta["recalled"] = True
                        raw_meta.setdefault("recalled_at", str(sr["updated_at"] or ""))

            return 200, {
                "found": True,
                "id": row["id"] if row else None,
                "kind": kind,
                "thread": thread,
                "event_id": event_id,
                "cli_msg_id": cli_msg_id,
                "direction": direction,
                "origin": origin,
                "body": sanitize_str(row["body"] or "") if row else "",
                "received": row["received"] if row else "",
                "recalled": bool(raw_meta.get("recalled")),
                "recalled_at": str(raw_meta.get("recalled_at") or ""),
                "recalled_by": str(raw_meta.get("recalled_by") or ""),
                "recall_reason": str(raw_meta.get("recall_reason") or ""),
                "idempotency_key": found_idem,
                "from_send_receipt": bool(from_receipt),
            }

        if self.command == "POST" and path == "/events/recalled":
            data = self.read_json_body()
            kind = field(data, "kind", 10)
            thread = field(data, "thread", 128)
            if kind not in ("direct", "group"):
                raise Problem(400, "Invalid kind")
            event_id_in = str(data.get("event_id") or "").strip()[:128]
            cli_in = str(data.get("cli_msg_id") or "").strip()[:128]
            actor = sanitize_str(str(data.get("actor") or "dot").strip()[:64])
            reason = sanitize_str(str(data.get("reason") or "recalled").strip()[:240])
            idem_in = str(data.get("idempotency_key") or "").strip()[:128]
            if not event_id_in and not cli_in and not idem_in:
                raise Problem(400, "Provide event_id, cli_msg_id, or idempotency_key")
            utc_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

            with server.write_lock, db:
                row = None
                if event_id_in:
                    row = db.execute(
                        "SELECT id, event, origin, attachment_meta FROM inbox WHERE kind=? AND thread=? AND event=?",
                        (kind, thread, event_id_in),
                    ).fetchone()
                if not row and cli_in and cli_in != "0":
                    needle = f'%"cliMsgId":"{cli_in}"%'
                    row = db.execute(
                        "SELECT id, event, origin, attachment_meta FROM inbox WHERE kind=? AND thread=? AND attachment_meta LIKE ? ORDER BY id DESC LIMIT 1",
                        (kind, thread, needle),
                    ).fetchone()
                if not row and idem_in:
                    sr_row = db.execute("SELECT zalo_msg_id FROM send_receipts WHERE idempotency_key=?", (idem_in,)).fetchone()
                    if sr_row and str(sr_row["zalo_msg_id"] or "").strip():
                        row = db.execute(
                            "SELECT id, event, origin, attachment_meta FROM inbox WHERE kind=? AND thread=? AND event=?",
                            (kind, thread, str(sr_row["zalo_msg_id"]).strip()),
                        ).fetchone()

                target_event = str(row["event"] if row else event_id_in)
                inbox_id = row["id"] if row else None
                origin_val = str(row["origin"] if row else ("dot_sent" if idem_in else ""))

                if row:
                    try:
                        meta = json.loads(row["attachment_meta"] or "{}")
                        if not isinstance(meta, dict):
                            meta = {}
                    except ValueError:
                        meta = {}
                    if meta.get("recalled"):
                        return 200, {
                            "marked": True,
                            "already_recalled": True,
                            "inbox_id": inbox_id,
                            "event_id": target_event,
                            "recalled_at": str(meta.get("recalled_at") or ""),
                        }
                    meta["recalled"] = True
                    meta["recalled_at"] = utc_iso
                    meta["recalled_by"] = actor
                    meta["recall_reason"] = reason
                    if cli_in and cli_in != "0" and not meta.get("cliMsgId"):
                        meta["cliMsgId"] = cli_in
                    db.execute(
                        "UPDATE inbox SET attachment_meta=?, triage_status='done', triage_reason='recalled' WHERE id=?",
                        (json.dumps(meta, ensure_ascii=False, separators=(",", ":")), inbox_id),
                    )

                db.execute(
                    """INSERT INTO recall_log(inbox_id, kind, thread, event_id, cli_msg_id, origin, actor, reason, recalled_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (inbox_id, kind, thread, target_event, cli_in, origin_val, actor, reason, utc_iso),
                )
                if target_event and idem_in:
                    db.execute(
                        "UPDATE send_receipts SET status='RECALLED', updated_at=CURRENT_TIMESTAMP WHERE (zalo_msg_id != '' AND zalo_msg_id = ?) OR idempotency_key = ?",
                        (target_event, idem_in),
                    )
                elif target_event:
                    db.execute(
                        "UPDATE send_receipts SET status='RECALLED', updated_at=CURRENT_TIMESTAMP WHERE zalo_msg_id != '' AND zalo_msg_id = ?",
                        (target_event,),
                    )
                elif idem_in:
                    db.execute(
                        "UPDATE send_receipts SET status='RECALLED', updated_at=CURRENT_TIMESTAMP WHERE idempotency_key = ?",
                        (idem_in,),
                    )

            server.invalidate_cache()
            return 200, {
                "marked": True,
                "already_recalled": False,
                "inbox_id": inbox_id,
                "event_id": target_event,
                "recalled_at": utc_iso,
            }

        if self.command == "POST" and path == "/triage/undo":
            data = self.read_json_body()
            msg_id = data.get("message_id")
            if not isinstance(msg_id, int) or msg_id <= 0:
                raise Problem(400, "Invalid message_id")
            actor = sanitize_str(str(data.get("actor") or "dot").strip()[:32])
            with server.write_lock, db:
                row = db.execute("SELECT id, triage_status FROM inbox WHERE id=? AND thread_permitted(kind, thread)", (msg_id,)).fetchone()
                if not row:
                    raise Problem(404, "Message not found")
                last = db.execute(
                    "SELECT id, old_status, new_status FROM triage_audit WHERE message_id=? ORDER BY id DESC LIMIT 1",
                    (msg_id,),
                ).fetchone()
                if not last:
                    raise Problem(404, "No triage history to undo for this message")
                restored = last["old_status"]
                db.execute("UPDATE inbox SET triage_status=?, triage_reason='undo' WHERE id=?", (restored, msg_id))
                db.execute(
                    "INSERT INTO triage_audit(message_id, old_status, new_status, actor, reason) VALUES(?,?,?,?,?)",
                    (msg_id, row["triage_status"], restored, actor, f"undo:{last['id']}"),
                )
            server.invalidate_cache()
            return 200, {"message_id": msg_id, "restored_status": restored}

        if self.command == "POST" and path == "/drafts":
            data = self.read_json_body()
            kind = field(data, "kind", 10)
            thread = field(data, "thread", 128)
            if kind not in ("direct", "group") or not is_thread_permitted(kind, thread, server):
                raise Problem(403, "Thread not approved")
            body = sanitize_str(str(data.get("body") or "").strip()[:8000])
            quote_event_id = str(data.get("quote_event_id") or "").strip()[:128]
            attachment_name = sanitize_str(str(data.get("attachment_name") or "").strip()[:256])
            attachment_hash = str(data.get("attachment_hash") or "").strip()[:128]
            if not body and not attachment_name:
                raise Problem(400, "Draft requires body or attachment_name")
            draft_id = data.get("draft_id")
            with server.write_lock, db:
                body, mention_plan = make_mention_plan(db, kind, thread, quote_event_id, body, data, add_auto_prefix=True)
                if len(body) > 8000 or (attachment_name and (data.get("mentions") or data.get("auto_mention_quoted_sender"))):
                    raise Problem(400, "Mentions require a text-only draft of at most 8000 characters")
                latest_live = db.execute(
                    "SELECT COALESCE(MAX(id), 0) AS m FROM inbox WHERE kind=? AND thread=? AND ingest_source='live'",
                    (kind, thread),
                ).fetchone()["m"]
                if draft_id is not None:
                    if not isinstance(draft_id, int) or draft_id <= 0:
                        raise Problem(400, "Invalid draft_id")
                    existing = db.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
                    if not existing or not is_thread_permitted(existing["kind"], existing["thread"], server):
                        raise Problem(404, "Draft not found")
                    if existing["status"] == "sent" or db.execute(
                        "SELECT 1 FROM send_receipts WHERE draft_id=? AND UPPER(status) IN ('PENDING','SENDING','UNKNOWN','SENT')",
                        (draft_id,),
                    ).fetchone():
                        raise Problem(409, "Draft has a send attempt and cannot be edited")
                    new_ver = int(existing["version"]) + 1
                    db.execute(
                        """UPDATE drafts
                           SET version=?, kind=?, thread=?, quote_event_id=?, body=?,
                               attachment_name=?, attachment_hash=?, mention_plan_json=?, context_last_live_id=?,
                               status='draft', updated_at=CURRENT_TIMESTAMP
                           WHERE id=?""",
                        (new_ver, kind, thread, quote_event_id, body, attachment_name, attachment_hash, mention_plan, latest_live, draft_id),
                    )
                    row = db.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
                else:
                    cur = db.execute(
                        """INSERT INTO drafts(version, kind, thread, quote_event_id, body, attachment_name, attachment_hash, mention_plan_json, context_last_live_id, status)
                           VALUES(1, ?, ?, ?, ?, ?, ?, ?, ?, 'draft')""",
                        (kind, thread, quote_event_id, body, attachment_name, attachment_hash, mention_plan, latest_live),
                    )
                    row = db.execute("SELECT * FROM drafts WHERE id=?", (cur.lastrowid,)).fetchone()
            return 200, format_draft(row)

        draft_match = re.fullmatch(r"/drafts/([1-9][0-9]{0,17})", path)
        if self.command == "GET" and draft_match:
            row = db.execute("SELECT * FROM drafts WHERE id=?", (int(draft_match[1]),)).fetchone()
            if not row or not is_thread_permitted(row["kind"], row["thread"], server):
                raise Problem(404, "Draft not found")
            return 200, format_draft(row)

        verify_match = re.fullmatch(r"/drafts/([1-9][0-9]{0,17})/verify-before-send", path)
        if self.command == "POST" and verify_match:
            data = self.read_json_body()
            row = db.execute("SELECT * FROM drafts WHERE id=?", (int(verify_match[1]),)).fetchone()
            if not row or not is_thread_permitted(row["kind"], row["thread"], server):
                raise Problem(404, "Draft not found")
            expected_ver = data.get("expected_version")
            if expected_ver is not None and int(expected_ver) != int(row["version"]):
                raise Problem(409, "version_mismatch", {"current_version": row["version"]})
            check_live_id = data.get("context_last_live_id")
            if check_live_id is None:
                check_live_id = row["context_last_live_id"]
            newer = db.execute(
                "SELECT * FROM inbox WHERE kind=? AND thread=? AND ingest_source='live' AND id>? ORDER BY id ASC LIMIT 10",
                (row["kind"], row["thread"], int(check_live_id)),
            ).fetchall()
            if newer:
                raise Problem(
                    409,
                    "context_changed",
                    {
                        "code": "context_changed",
                        "draft_id": row["id"],
                        "checked_live_id": int(check_live_id),
                        "new_messages": [row_to_dict(r, preview_chars=200) for r in newer],
                    },
                )
            return 200, {"ok": True, "draft": format_draft(row)}

        draft_action = re.fullmatch(r"/drafts/([1-9][0-9]{0,17})/(approve|reject)", path)
        if self.command == "POST" and draft_action:
            did = int(draft_action[1])
            act = draft_action[2]
            data = self.read_json_body()
            with server.write_lock, db:
                row = db.execute("SELECT * FROM drafts WHERE id=?", (did,)).fetchone()
                if not row or not is_thread_permitted(row["kind"], row["thread"], server):
                    raise Problem(404, "Draft not found")
                expected_ver = data.get("expected_version")
                if type(expected_ver) is not int or expected_ver != row["version"]:
                    raise Problem(409, "version_mismatch", {"code": "version_mismatch", "current_version": row["version"]})
                if row["status"] == "sent":
                    raise Problem(409, "Draft already sent")
                new_st = "approved" if act == "approve" else "rejected"
                db.execute("UPDATE drafts SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_st, did))
                updated = db.execute("SELECT * FROM drafts WHERE id=?", (did,)).fetchone()
            return 200, format_draft(updated)

        receipt_get = re.fullmatch(r"/receipts/([A-Za-z0-9._:-]{4,128})", path)
        if self.command == "GET" and receipt_get:
            idem = receipt_get[1]
            row = db.execute("SELECT * FROM send_receipts WHERE idempotency_key=?", (idem,)).fetchone()
            if not row or not is_thread_permitted(row["kind"], row["thread"], server):
                return 200, {
                    "idempotency_key": idem,
                    "status": "NOT_FOUND",
                    "retry_allowed": True,
                    "guidance": "No send attempt recorded for this key; safe to send.",
                }
            return 200, format_receipt(row)

        if self.command == "POST" and path == "/receipts/batch-status":
            data = self.read_json_body()
            keys = data.get("idempotency_keys")
            if not isinstance(keys, list) or not keys or len(keys) > 50:
                raise Problem(400, "idempotency_keys must be a list of 1..50 keys")
            out = []
            for k in keys:
                ks = str(k or "").strip()
                if not re.fullmatch(r"[A-Za-z0-9._:-]{4,128}", ks):
                    out.append({"idempotency_key": ks, "status": "INVALID", "retry_allowed": False})
                    continue
                row = db.execute("SELECT * FROM send_receipts WHERE idempotency_key=?", (ks,)).fetchone()
                if not row or not is_thread_permitted(row["kind"], row["thread"], server):
                    out.append({"idempotency_key": ks, "status": "NOT_FOUND", "retry_allowed": True, "guidance": "Safe to send."})
                else:
                    out.append(format_receipt(row))
            return 200, {"count": len(out), "receipts": out}

        if self.command == "POST" and path == "/receipts/claim":
            data = self.read_json_body()
            idem = str(data.get("idempotency_key") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9._:-]{4,128}", idem):
                raise Problem(400, "Invalid idempotency_key (4-128 alphanumeric/._:- chars)")
            kind = field(data, "kind", 10)
            thread = field(data, "thread", 128)
            quote_event_id = str(data.get("quote_event_id") or "").strip()[:128]
            payload_hash = str(data.get("payload_hash") or "").strip()[:128]
            draft_id = data.get("draft_id")
            expected_ver = data.get("expected_version")
            check_live_id = data.get("context_last_live_id")
            require_auto = bool(data.get("require_auto_reply_allowed", False))

            with server.write_lock, db:
                if not server.policy.get("send_enabled") or not is_thread_permitted(kind, thread, server):
                    raise Problem(403, "Sending is disabled for this thread")
                if require_auto:
                    prof = db.execute("SELECT auto_reply_allowed FROM thread_profiles WHERE kind=? AND thread=?", (kind, thread)).fetchone()
                    if not prof or not prof["auto_reply_allowed"]:
                        raise Problem(403, "auto_reply_not_allowed", {"code": "auto_reply_not_allowed", "kind": kind, "thread": thread})
                existing = db.execute("SELECT * FROM send_receipts WHERE idempotency_key=?", (idem,)).fetchone()
                if existing:
                    if (existing["kind"], existing["thread"], existing["draft_id"], existing["payload_hash"]) != (kind, thread, draft_id, payload_hash):
                        raise Problem(409, "Idempotency key belongs to a different request")
                    rec = format_receipt(existing)
                    st = rec["status"]
                    if st == "SENT":
                        return 200, {"action": "already_sent", "receipt": rec}
                    if st in ("PENDING", "UNKNOWN"):
                        raise Problem(
                            409,
                            f"Send status is {st}; do not resend blindly",
                            {"code": "receipt_unknown_or_pending", "status": st, "retry_allowed": False, "receipt": rec},
                        )
                    # st == "FAILED": safe retry with same idempotency_key
                if type(draft_id) is not int or type(expected_ver) is not int or not payload_hash:
                    raise Problem(400, "An approved draft version is required")
                drow = db.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
                if not drow:
                    raise Problem(404, "Draft not found")
                if drow["status"] != "approved":
                    raise Problem(409, "draft_not_approved", {"code": "draft_not_approved"})
                if db.execute(
                    "SELECT 1 FROM send_receipts WHERE draft_id=? AND idempotency_key!=? AND UPPER(status) NOT IN ('FAILED') LIMIT 1",
                    (draft_id, idem),
                ).fetchone():
                    raise Problem(409, "Draft already has a send attempt")
                if expected_ver != drow["version"]:
                    raise Problem(409, "version_mismatch", {"code": "version_mismatch", "current_version": drow["version"]})
                if (drow["kind"], drow["thread"]) != (kind, thread):
                    raise Problem(409, "draft_target_mismatch", {"code": "draft_target_mismatch"})
                if (drow["body"], drow["quote_event_id"], drow["attachment_name"], drow["attachment_hash"]) != (
                    data.get("draft_body"), quote_event_id, data.get("attachment_name", ""), data.get("attachment_hash", ""),
                ):
                    raise Problem(409, "draft_content_mismatch", {"code": "draft_content_mismatch"})
                _, actual_mention_plan = make_mention_plan(
                    db, kind, thread, quote_event_id, drow["body"], data
                )
                if actual_mention_plan != drow["mention_plan_json"]:
                    raise Problem(409, "draft_mentions_mismatch", {"code": "draft_mentions_mismatch"})
                if check_live_id is not None and check_live_id != drow["context_last_live_id"]:
                    raise Problem(409, "draft_context_mismatch", {"code": "draft_context_mismatch"})
                check_live_id = drow["context_last_live_id"]
                if check_live_id is not None:
                    newer = db.execute(
                        "SELECT * FROM inbox WHERE kind=? AND thread=? AND ingest_source='live' AND id>? ORDER BY id ASC LIMIT 10",
                        (kind, thread, int(check_live_id)),
                    ).fetchall()
                    if newer:
                        raise Problem(
                            409,
                            "context_changed",
                            {
                                "code": "context_changed",
                                "checked_live_id": int(check_live_id),
                                "new_messages": [row_to_dict(r, preview_chars=200) for r in newer],
                            },
                        )
                db.execute(
                    """INSERT INTO send_receipts(idempotency_key, draft_id, kind, thread, quote_event_id, payload_hash, status, error, updated_at)
                       VALUES(?,?,?,?,?,?,'PENDING','',CURRENT_TIMESTAMP)
                       ON CONFLICT(idempotency_key) DO UPDATE SET
                         status='PENDING', error='', updated_at=CURRENT_TIMESTAMP""",
                    (idem, draft_id, kind, thread, quote_event_id, payload_hash),
                )
                rec = db.execute("SELECT * FROM send_receipts WHERE idempotency_key=?", (idem,)).fetchone()
            return 200, {"action": "send", "receipt": format_receipt(rec)}

        if self.command == "POST" and path == "/receipts/complete":
            data = self.read_json_body()
            idem = str(data.get("idempotency_key") or "").strip()
            status_v = str(data.get("status") or "").strip().upper()
            if status_v not in ("SENT", "FAILED", "UNKNOWN"):
                raise Problem(400, "Invalid receipt status (use SENT, FAILED, UNKNOWN)")
            zalo_msg_id = str(data.get("zalo_msg_id") or "").strip()[:128]
            quoted_eid = str(data.get("quoted_event_id") or "").strip()[:128]
            mentioned_uids = data.get("mentioned_uids") if isinstance(data.get("mentioned_uids"), list) else []
            mentioned_json = json.dumps([str(u) for u in mentioned_uids[:50]], ensure_ascii=True)
            sig_applied = 1 if data.get("signature_applied") else 0
            err_msg = sanitize_str(str(data.get("error") or "").strip()[:500])
            with server.write_lock, db:
                row = db.execute("SELECT * FROM send_receipts WHERE idempotency_key=?", (idem,)).fetchone()
                if not row:
                    raise Problem(404, "Receipt not found")
                db.execute(
                    """UPDATE send_receipts
                       SET status=?, zalo_msg_id=?, quoted_event_id=?, mentioned_uids_json=?, signature_applied=?, error=?, updated_at=CURRENT_TIMESTAMP
                       WHERE idempotency_key=?""",
                    (status_v, zalo_msg_id, quoted_eid, mentioned_json, sig_applied, err_msg, idem),
                )
                if status_v == "SENT" and row["draft_id"]:
                    db.execute("UPDATE drafts SET status='sent', updated_at=CURRENT_TIMESTAMP WHERE id=?", (row["draft_id"],))
                if status_v == "SENT" and zalo_msg_id:
                    db.execute(
                        "UPDATE inbox SET origin='dot_sent', sender_name='Dot (thay tôi)', attention_reason='dot_sent', triage_reason='dot_sent' WHERE kind=? AND thread=? AND event=? AND origin='human_self'",
                        (row["kind"], row["thread"], zalo_msg_id),
                    )
                rec = db.execute("SELECT * FROM send_receipts WHERE idempotency_key=?", (idem,)).fetchone()
            return 200, format_receipt(rec)

        if self.command == "GET" and path in ("/inbox", "/approved"):
            where = ["approved=?", "thread_permitted(kind, thread)"]
            params = [int(path == "/approved")]
            has_since = False
            preview_chars = 200 if qs.get("preview", ["0"])[0] == "1" else 0
            if path == "/inbox":
                triage = qs.get("triage_status", [None])[0]
                if triage in TRIAGE_ALIASES:
                    aliases = TRIAGE_ALIASES[triage]
                    placeholders = ",".join("?" for _ in aliases)
                    where.append(f"triage_status IN ({placeholders})")
                    params.extend(aliases)
                    if triage in ("needs_reply", "waiting_for_me"):
                        where.append("direction='inbound'")
                source_f = qs.get("source", [None])[0]
                if source_f in VALID_INGEST_SOURCES:
                    where.append("ingest_source=?")
                    params.append(source_f)
                kind_f = qs.get("kind", [None])[0]
                if kind_f in ("direct", "group"):
                    where.append("kind=?")
                    params.append(kind_f)
                since_id = qs.get("since_id", [None])[0]
                if since_id and since_id.isdigit() and int(since_id) > 0:
                    where.append("id>?")
                    params.append(int(since_id))
                    has_since = True
            limit_raw = qs.get("limit", [None])[0]
            limit = min(max(int(limit_raw), 1), 200) if (limit_raw and limit_raw.isdigit()) else 200
            if has_since or path == "/approved" or not server.policy.get("allow_all_threads"):
                rows = db.execute(
                    f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY id ASC LIMIT ?",
                    (*params, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY received DESC, id DESC LIMIT ?",
                    (*params, limit),
                ).fetchall()
            return 200, [row_to_dict(row, preview_chars=preview_chars) for row in rows]

        thread_match = re.fullmatch(r"/thread/(direct|group)/([^/]{1,128})", path)
        if self.command == "GET" and thread_match:
            kind, thread = thread_match[1], thread_match[2]
            if not is_thread_permitted(kind, thread, server):
                raise Problem(403, "Thread not approved")
            limit_raw = qs.get("limit", ["50"])[0]
            limit = min(max(int(limit_raw), 1), 200) if limit_raw.isdigit() else 50
            offset_raw = qs.get("offset", ["0"])[0]
            offset = max(int(offset_raw), 0) if offset_raw.isdigit() else 0
            since_ts = (qs.get("since_ts", [""])[0] or "").strip()[:32]
            until_ts = (qs.get("until_ts", [""])[0] or "").strip()[:32]
            before_id_raw = qs.get("before_id", [None])[0]
            after_id_raw = qs.get("after_id", [None])[0]

            bounds = db.execute(
                "SELECT COUNT(*) AS c, MIN(received) AS mn, MAX(received) AS mx FROM inbox WHERE kind=? AND thread=?",
                (kind, thread),
            ).fetchone()
            total = bounds["c"] or 0
            thread_earliest = bounds["mn"]
            thread_latest = bounds["mx"]

            where = ["kind=?", "thread=?"]
            params = [kind, thread]
            if since_ts:
                norm_since = since_ts if len(since_ts) > 10 else f"{since_ts} 00:00:00"
                where.append("received >= ?")
                params.append(norm_since)
            if until_ts:
                norm_until = until_ts if len(until_ts) > 10 else f"{until_ts} 23:59:59"
                where.append("received <= ?")
                params.append(norm_until)

            has_after = bool(after_id_raw and after_id_raw.isdigit() and int(after_id_raw) > 0)
            cursor_raw = after_id_raw if has_after else before_id_raw
            if cursor_raw and cursor_raw.isdigit() and int(cursor_raw) > 0:
                anchor = db.execute("SELECT received, id FROM inbox WHERE kind=? AND thread=? AND id=?", (kind, thread, int(cursor_raw))).fetchone()
                if not anchor:
                    raise Problem(404, "Conversation cursor not found")
                operator = ">" if has_after else "<"
                where.append(f"(received, id) {operator} (?, ?)")
                params.extend((anchor["received"], anchor["id"]))
            if has_after:
                rows = db.execute(
                    f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY received ASC, id ASC LIMIT ?",
                    (*params, limit + 1),
                ).fetchall()
                has_more = len(rows) > limit
                rows = rows[:limit]
                items = [row_to_dict(r) for r in rows]
                next_before_id = items[0]["id"] if items else None
                next_after_id = items[-1]["id"] if (has_more and items) else None
            elif before_id_raw and before_id_raw.isdigit() and int(before_id_raw) > 0:
                rows = db.execute(
                    f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY received DESC, id DESC LIMIT ?",
                    (*params, limit + 1),
                ).fetchall()
                has_more = len(rows) > limit
                rows = rows[:limit]
                items = [row_to_dict(r) for r in reversed(rows)]
                next_before_id = items[0]["id"] if (has_more and items) else None
                next_after_id = items[-1]["id"] if items else None
            else:
                rows = db.execute(
                    f"SELECT * FROM inbox WHERE {' AND '.join(where)} ORDER BY received DESC, id DESC LIMIT ? OFFSET ?",
                    (*params, limit + 1, offset),
                ).fetchall()
                has_more = len(rows) > limit
                rows = rows[:limit]
                items = [row_to_dict(r) for r in reversed(rows)]
                next_before_id = items[0]["id"] if (has_more and items) else None
                next_after_id = items[-1]["id"] if items else None

            if items:
                sync_state = "has_messages"
            elif total == 0:
                sync_state = "not_synced_or_empty"
            elif since_ts and thread_earliest and (since_ts if len(since_ts) > 10 else f"{since_ts} 00:00:00") < thread_earliest:
                sync_state = "not_synced_to_requested_date"
            else:
                sync_state = "empty_in_covered_range"

            return 200, {
                "kind": kind,
                "thread": thread,
                "total": total,
                "offset": offset,
                "has_more": has_more,
                "next_before_id": next_before_id,
                "next_after_id": next_after_id,
                "covered_from": items[0]["received"] if items else None,
                "covered_to": items[-1]["received"] if items else None,
                "thread_earliest_received": thread_earliest,
                "thread_latest_received": thread_latest,
                "sync_state": sync_state,
                "messages": items,
            }

        if self.command == "GET" and path == "/zca/audit":
            lim_raw = qs.get("limit", ["50"])[0]
            lim = min(max(int(lim_raw), 1), 200) if lim_raw.isdigit() else 50
            act_f = (qs.get("action", [""])[0] or "").strip()[:64]
            if act_f:
                rows = db.execute(
                    "SELECT id, action, kind, thread, status, summary, actor, cid, created_at FROM zca_action_log WHERE action=? ORDER BY id DESC LIMIT ?",
                    (act_f, lim),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT id, action, kind, thread, status, summary, actor, cid, created_at FROM zca_action_log ORDER BY id DESC LIMIT ?",
                    (lim,),
                ).fetchall()
            return 200, {"count": len(rows), "items": [dict(r) for r in rows]}

        if self.command == "POST" and path == "/zca/audit":
            data = self.read_json_body()
            act = str(data.get("action") or "").strip()[:64]
            if not act:
                raise Problem(400, "Missing action")
            kind_v = str(data.get("kind") or "").strip()[:16]
            thread_v = str(data.get("thread") or "").strip()[:128]
            status_v = str(data.get("status") or "ok").strip()[:32]
            summary_v = sanitize_str(str(data.get("summary") or "").strip()[:300])
            actor_v = str(data.get("actor") or "dot").strip()[:32]
            cid_v = str(data.get("cid") or "").strip()[:64]
            new_name = sanitize_str(str(data.get("new_name") or "").strip()[:160])
            summary_updated = False
            with server.write_lock, db:
                cur = db.execute(
                    "INSERT INTO zca_action_log(action, kind, thread, status, summary, actor, cid) VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (act, kind_v, thread_v, status_v, summary_v, actor_v, cid_v),
                )
                row_id = cur.lastrowid
                if status_v == "ok" and thread_v and new_name:
                    if act == "group_rename":
                        u = db.execute("UPDATE thread_summary SET thread_name=? WHERE kind='group' AND thread=?", (new_name, thread_v))
                        summary_updated = u.rowcount > 0
                    elif act == "set_alias":
                        u = db.execute("UPDATE thread_summary SET thread_name=? WHERE kind='direct' AND thread=?", (new_name, thread_v))
                        summary_updated = u.rowcount > 0
            if (summary_updated or act in ("group_rename", "set_alias", "remove_alias")) and hasattr(server, "cache_lock") and hasattr(server, "_threads_cache"):
                with server.cache_lock:
                    server._threads_cache.clear()
            return 200, {"ok": True, "id": row_id, "thread_summary_updated": summary_updated}

        if self.command == "GET" and path == "/doorbell/status":
            return 200, server.doorbell.status(db)

        if self.command == "POST" and path == "/doorbell/config":
            data = self.read_json_body()
            if set(data) != {"enabled"}:
                raise Problem(400, "Only enabled is configurable here")
            try:
                server.doorbell.set_enabled(data["enabled"])
            except OSError:
                raise Problem(503, "Cannot save doorbell configuration") from None
            return 200, {"status": server.doorbell.status(db)}

        if self.command == "POST" and path == "/dot/cursor/claim":
            data = self.read_json_body()
            return 200, doorbell.read_page(db, server, data.get("limit", 20), row_to_dict)

        if self.command == "POST" and path == "/dot/cursor/ack":
            return 200, doorbell.ack_page(db, server, self.read_json_body())

        if self.command == "POST" and path == "/allowlist":
            data = self.read_json_body()
            pairs = data.get("allowlist")
            if not isinstance(pairs, list) or not all(
                isinstance(p, list)
                and len(p) == 2
                and p[0] in ("direct", "group")
                and isinstance(p[1], str)
                and 0 < len(p[1].strip()) <= 128
                for p in pairs
            ):
                raise Problem(400, "Invalid allowlist")
            clean = sorted({(p[0], p[1].strip()) for p in pairs})
            Path(server.allow_path).write_text(json.dumps([list(p) for p in clean], indent=2) + "\n")
            safe_chmod(server.allow_path, 0o600)
            server.allowed = set(clean)
            server.invalidate_cache()
            return 200, {"allowlist": [list(p) for p in clean]}

        if self.command == "POST" and path == "/events/bulk":
            data = self.read_json_body(max_bytes=4 * 1024 * 1024)
            events = data.get("events")
            if not isinstance(events, list) or len(events) > 1000:
                raise Problem(400, "Expected events list (<=1000)")
            inserted_count = 0
            skipped_count = 0
            with server.write_lock, db:
                before = db.execute("SELECT COALESCE(MAX(id),0) FROM inbox").fetchone()[0]
                for ev in events:
                    if not isinstance(ev, dict):
                        skipped_count += 1
                        continue
                    try:
                        kind = field(ev, "kind", 10)
                        thread = field(ev, "thread", 128)
                        if kind not in ("direct", "group") or not is_thread_permitted(kind, thread, server):
                            skipped_count += 1
                            continue
                        fmt = ev.get("format", "unknown")
                        if fmt not in VALID_FORMATS:
                            fmt = "unknown"
                        event_id = field(ev, "event", 128)
                        sender = field(ev, "sender", 128)
                        body = str(ev.get("body") or "")[:8000] if fmt == "text" else ""
                        if fmt == "text" and not body.strip():
                            skipped_count += 1
                            continue
                        meta = sanitize_meta(ev.get("attachment_meta"))
                        triage = ev.get("triage_status", "done")
                        if triage not in VALID_TRIAGE:
                            triage = "done"
                        default_reason = "live_message" if ev.get("ingest_source") == "live" else "synced_history"
                        reason = str(ev.get("attention_reason") or default_reason)[:64]
                        triage_reason = sanitize_str(str(ev.get("triage_reason") or reason).strip()[:128])
                        direction = ev.get("direction", "inbound")
                        if direction not in VALID_DIRECTIONS:
                            direction = "inbound"
                        origin = ev.get("origin", "human_self" if direction == "outbound" else "other")
                        if origin not in VALID_ORIGINS:
                            origin = "other"
                        ingest_src = ev.get("ingest_source", "sync")
                        if ingest_src not in VALID_INGEST_SOURCES:
                            ingest_src = "sync"
                        if reason == "synced_history" or json.loads(meta).get("synced") is True:
                            ingest_src = "sync"
                        mentions_json = sanitize_mentions(ev.get("mentions") if "mentions" in ev else ev.get("mentions_json"))
                        quote_eid = str(ev.get("quote_event_id") or "").strip()[:128]
                        quote_prev = sanitize_str(str(ev.get("quote_preview") or "").strip()[:300])
                        m_status = ev.get("media_status")
                        if m_status not in VALID_MEDIA_STATUS:
                            m_status = compute_media_status(fmt, "", json.loads(meta))
                        sname = sanitize_str(str(ev.get("sender_name") or "").strip()[:128])
                        tname = sanitize_str(str(ev.get("thread_name") or "").strip()[:160])
                        recv = str(ev.get("received") or "").strip()[:32]
                        if recv:
                            cur = db.execute(
                                """INSERT INTO inbox(
                                    kind,thread,event,sender,format,body,received,attachment_meta,
                                    triage_status,attention_reason,sender_name,thread_name,
                                    direction,origin,ingest_source,mentions_json,quote_event_id,quote_preview,media_status,triage_reason
                                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                                ON CONFLICT(kind,thread,event) DO UPDATE SET
                                  format=excluded.format,
                                  body=excluded.body,
                                  attachment_meta=excluded.attachment_meta,
                                  media_status=excluded.media_status,
                                  direction=excluded.direction,
                                  origin=CASE WHEN inbox.origin='dot_sent' THEN 'dot_sent' ELSE excluded.origin END,
                                  sender_name=CASE WHEN excluded.sender_name!='' THEN excluded.sender_name ELSE inbox.sender_name END,
                                  thread_name=CASE WHEN excluded.thread_name!='' THEN excluded.thread_name ELSE inbox.thread_name END
                                WHERE (inbox.body='' AND (excluded.body!='' OR inbox.format='unknown'))
                                   OR (inbox.attachment_meta NOT LIKE '%href%' AND excluded.attachment_meta LIKE '%href%')""",
                                (kind, thread, event_id, sender, fmt, body, recv, meta, triage, reason, sname, tname,
                                 direction, origin, ingest_src, mentions_json, quote_eid, quote_prev, m_status, triage_reason),
                            )
                        else:
                            cur = db.execute(
                                """INSERT INTO inbox(
                                    kind,thread,event,sender,format,body,attachment_meta,
                                    triage_status,attention_reason,sender_name,thread_name,
                                    direction,origin,ingest_source,mentions_json,quote_event_id,quote_preview,media_status,triage_reason
                                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                                ON CONFLICT(kind,thread,event) DO UPDATE SET
                                  format=excluded.format,
                                  body=excluded.body,
                                  attachment_meta=excluded.attachment_meta,
                                  media_status=excluded.media_status,
                                  direction=excluded.direction,
                                  origin=CASE WHEN inbox.origin='dot_sent' THEN 'dot_sent' ELSE excluded.origin END,
                                  sender_name=CASE WHEN excluded.sender_name!='' THEN excluded.sender_name ELSE inbox.sender_name END,
                                  thread_name=CASE WHEN excluded.thread_name!='' THEN excluded.thread_name ELSE inbox.thread_name END
                                WHERE (inbox.body='' AND (excluded.body!='' OR inbox.format='unknown'))
                                   OR (inbox.attachment_meta NOT LIKE '%href%' AND excluded.attachment_meta LIKE '%href%')""",
                                (kind, thread, event_id, sender, fmt, body, meta, triage, reason, sname, tname,
                                 direction, origin, ingest_src, mentions_json, quote_eid, quote_prev, m_status, triage_reason),
                            )
                        if cur.rowcount:
                            inserted_count += 1
                        else:
                            skipped_count += 1
                    except Problem:
                        skipped_count += 1
                queued = doorbell.enqueue_new(db, server.doorbell, before)
            if queued:
                server.doorbell.notify()
            return 200, {"inserted": inserted_count, "skipped": skipped_count}

        match = re.fullmatch(r"/inbox/([1-9][0-9]{0,17})/(draft|approve|triage)", path)
        if self.command != "POST" or not (ingress or match):
            raise Problem(404, "Unknown route")

        data = self.read_json_body()
        if path == "/events":
            with server.write_lock, db:
                status, result = ingest(db, data, server)
                queued = result["new"] and doorbell.enqueue_new(db, server.doorbell, result["id"] - 1)
            server.invalidate_cache()
            if queued:
                server.doorbell.notify()
            return status, result

        with server.write_lock, db:
            if path == "/observed":
                return record_observed(db, data)
            row = db.execute("SELECT draft,approved,triage_status FROM inbox WHERE id=? AND thread_permitted(kind, thread)", (match[1],)).fetchone()
            if not row:
                raise Problem(404, "Message not found")
            if match[2] == "triage":
                ts = data.get("triage_status")
                if ts not in VALID_TRIAGE:
                    raise Problem(400, "Invalid triage_status")
                db.execute("UPDATE inbox SET triage_status=? WHERE id=?", (ts, match[1]))
                server.invalidate_cache()
                return 200, {"id": int(match[1]), "triage_status": ts}
            draft = field(data, "draft", 8000)
            if match[2] == "approve":
                if row["approved"]:
                    raise Problem(409, "Draft already approved")
                if not row["draft"]:
                    raise Problem(409, "No draft to approve")
                if row["draft"] != draft:
                    raise Problem(409, "Draft changed; refresh before approval")
                db.execute("UPDATE inbox SET approved=1, triage_status='handled' WHERE id=?", (match[1],))
                server.invalidate_cache()
                return 200, {"approved": True}
            if row["approved"]:
                raise Problem(409, "Draft already approved")
            db.execute("UPDATE inbox SET draft=? WHERE id=?", (draft, match[1]))
            return 200, {"draft": draft}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--allow", required=True, help="JSON array of [kind, thread] pairs")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--policy", default=os.getenv("INBOX_POLICY_PATH", ""))
    parser.add_argument("--media-dir", default=os.getenv("INBOX_MEDIA_DIR", ""))
    parser.add_argument("--retention-days", type=int, default=int(os.getenv("INBOX_RETENTION_DAYS", "30")))
    args = parser.parse_args()
    if os.name != "nt":
        os.umask(0o077)
    ingress = os.getenv("INBOX_INGRESS_TOKEN", "")
    review = os.getenv("INBOX_REVIEW_TOKEN", "")
    if min(len(ingress), len(review)) < 32 or ingress == review:
        parser.error("Set two distinct tokens of at least 32 characters")
    pairs = json.loads(Path(args.allow).read_text())
    if not isinstance(pairs, list) or not all(
        isinstance(p, list)
        and len(p) == 2
        and p[0] in ("direct", "group")
        and isinstance(p[1], str)
        and p[1]
        for p in pairs
    ):
        parser.error("Invalid allowlist")
    if args.media_dir:
        Path(args.media_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        safe_text = lambda b: b.decode("utf-8", errors="replace")
        init_db = sqlite3.connect(args.db, timeout=30.0)
        try:
            init_db.text_factory = safe_text
            init_db.row_factory = sqlite3.Row
            migrate_db(init_db)
            prune_old(init_db, args.retention_days, args.media_dir or None)
            doorbell.initialize(init_db)
        finally:
            init_db.close()

        tls = threading.local()

        def get_db():
            conn = getattr(tls, "conn", None)
            if conn is None:
                conn = sqlite3.connect(args.db, timeout=30.0)
                conn.text_factory = safe_text
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA busy_timeout=15000")
                conn.create_function("thread_permitted", 2, lambda kind, thread: int(is_thread_permitted(kind, thread, server)))
                tls.conn = conn
            return conn

        server.get_db = get_db
        server.write_lock = threading.RLock()
        server.cache_lock = threading.Lock()
        server.threads_query_lock = threading.Lock()
        server._status_cache = None
        server._threads_cache = {}

        def invalidate_cache():
            with server.cache_lock:
                server._status_cache = None
                server._threads_cache.clear()

        server.invalidate_cache = invalidate_cache
        server.allowed = set(map(tuple, pairs))
        server.allow_path = args.allow
        server.policy_path = args.policy
        server.policy = load_policy(args.policy)
        server.media_dir = args.media_dir
        server.retention_days = args.retention_days
        server.ingress, server.review = ingress, review
        doorbell_cfg_path = os.environ.get(
            "DOORBELL_CONFIG_PATH",
            str(Path(args.policy).parent / "doorbell.json"),
        )
        server.doorbell = doorbell.DoorbellWorker(
            args.db, doorbell_cfg_path, server.write_lock,
            lambda kind, thread: is_thread_permitted(kind, thread, server),
        )
        server.doorbell.start()
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        finally:
            server.doorbell.stop()


if __name__ == "__main__":
    main()
