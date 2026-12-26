#!/usr/bin/env python3
"""Anti-bloat maintenance for Zalo Personal Dot Bridge VPS.

Keeps disk & SQLite lean without losing useful history:
1. Media cache LRU + TTL + hard MB cap (deletes orphans & old cached files;
   preserves SQLite metadata + Zalo CDN links for lazy re-fetch).
2. Prunes expired junk rows (old wake_queue, old triage_audit, old send_receipts,
   and empty-body format='unknown' system noise older than 30 days).
3. Truncates SQLite WAL & runs PRAGMA optimize (VACUUM only when freelist > 50 MB).
"""
import argparse
import json
import os
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(os.getenv("INBOX_DB_PATH", "/home/zalo-bot/.local/state/zalo-personal-dot/inbox.sqlite"))
MEDIA_DIR = Path(os.getenv("INBOX_MEDIA_DIR", "/home/zalo-bot/.local/state/zalo-personal-dot/media"))
MEDIA_MAX_MB = float(os.getenv("MEDIA_MAX_MB", "500"))
MEDIA_TTL_DAYS = int(os.getenv("MEDIA_TTL_DAYS", "30"))
WAKE_RETENTION_DAYS = int(os.getenv("WAKE_RETENTION_DAYS", "7"))
AUDIT_RETENTION_DAYS = int(os.getenv("AUDIT_RETENTION_DAYS", "90"))
UNKNOWN_JUNK_DAYS = int(os.getenv("UNKNOWN_JUNK_DAYS", "30"))
VACUUM_FREELIST_MB = float(os.getenv("VACUUM_FREELIST_MB", "50"))


def _compute_status_without_file(fmt: str, meta_raw: str) -> str:
    if fmt == "text":
        return "none"
    try:
        meta = json.loads(meta_raw or "{}")
    except Exception:
        meta = {}
    if isinstance(meta, dict) and (meta.get("href") or meta.get("thumb")):
        return "openable_cdn"
    return "metadata_only"


def run_maintenance(dry_run: bool = False, force_vacuum: bool = False) -> dict:
    now = time.time()
    stats = {
        "dry_run": dry_run,
        "db_mb_before": round(DB_PATH.stat().st_size / 1024 / 1024, 2) if DB_PATH.exists() else 0,
        "wal_mb_before": round((DB_PATH.with_name(DB_PATH.name + "-wal")).stat().st_size / 1024 / 1024, 2)
        if DB_PATH.with_name(DB_PATH.name + "-wal").exists()
        else 0,
        "orphans_deleted": 0,
        "media_evicted": 0,
        "media_freed_mb": 0.0,
        "wake_pruned": 0,
        "audit_pruned": 0,
        "receipts_pruned": 0,
        "unknown_junk_pruned": 0,
        "vacuumed": False,
    }

    con = sqlite3.connect(str(DB_PATH), timeout=30.0)
    con.row_factory = sqlite3.Row
    try:
        # 1. Media cache GC (orphans + TTL + LRU size cap)
        if MEDIA_DIR.is_dir():
            rows = con.execute(
                "SELECT id, format, media_path, attachment_meta FROM inbox WHERE media_path != ''"
            ).fetchall()
            path_to_rows = {}
            for r in rows:
                p_str = str(Path(r["media_path"]).resolve())
                path_to_rows.setdefault(p_str, []).append(r)

            disk_files = [f for f in MEDIA_DIR.iterdir() if f.is_file()]
            kept = []
            freed_bytes = 0

            for f in disk_files:
                rp = str(f.resolve())
                st = f.stat()
                if rp not in path_to_rows or f.suffix.lower() in (".tmp", ".part"):
                    stats["orphans_deleted"] += 1
                    freed_bytes += st.st_size
                    if not dry_run:
                        f.unlink(missing_ok=True)
                    continue
                last_used = max(st.st_atime, st.st_mtime)
                age_days = (now - last_used) / 86400.0
                if MEDIA_TTL_DAYS > 0 and age_days > MEDIA_TTL_DAYS:
                    stats["media_evicted"] += 1
                    freed_bytes += st.st_size
                    if not dry_run:
                        f.unlink(missing_ok=True)
                        for r in path_to_rows[rp]:
                            new_status = _compute_status_without_file(r["format"], r["attachment_meta"])
                            con.execute(
                                "UPDATE inbox SET media_path='', media_status=? WHERE id=?",
                                (new_status, r["id"]),
                            )
                else:
                    kept.append((last_used, st.st_size, f, rp))

            # Enforce hard cap (LRU: evict oldest-accessed first)
            max_bytes = int(MEDIA_MAX_MB * 1024 * 1024)
            total_kept = sum(item[1] for item in kept)
            if total_kept > max_bytes:
                kept.sort(key=lambda x: x[0])  # oldest first
                for last_used, sz, f, rp in kept:
                    if total_kept <= max_bytes:
                        break
                    total_kept -= sz
                    stats["media_evicted"] += 1
                    freed_bytes += sz
                    if not dry_run:
                        f.unlink(missing_ok=True)
                        for r in path_to_rows.get(rp, []):
                            new_status = _compute_status_without_file(r["format"], r["attachment_meta"])
                            con.execute(
                                "UPDATE inbox SET media_path='', media_status=? WHERE id=?",
                                (new_status, r["id"]),
                            )

            stats["media_freed_mb"] = round(freed_bytes / 1024 / 1024, 2)
            stats["media_remaining_mb"] = round(total_kept / 1024 / 1024, 2)
            stats["media_remaining_files"] = len(kept) - (
                stats["media_evicted"] if total_kept > max_bytes else 0
            )
            if not dry_run:
                con.commit()

        # 2. Prune auxiliary tables & empty unknown junk
        def _prune(sql, params=()):
            if dry_run:
                cnt_sql = sql.replace("DELETE FROM", "SELECT COUNT(*) FROM", 1)
                return con.execute(cnt_sql, params).fetchone()[0]
            cur = con.execute(sql, params)
            return cur.rowcount

        try:
            stats["wake_pruned"] = _prune(
                "DELETE FROM wake_queue WHERE status IN ('sent','failed','superseded') "
                "AND created_at < datetime('now', ?)",
                (f"-{WAKE_RETENTION_DAYS} days",),
            )
        except sqlite3.OperationalError:
            pass

        try:
            stats["audit_pruned"] = _prune(
                "DELETE FROM triage_audit WHERE created_at < datetime('now', ?)",
                (f"-{AUDIT_RETENTION_DAYS} days",),
            )
        except sqlite3.OperationalError:
            pass

        try:
            stats["receipts_pruned"] = _prune(
                "DELETE FROM send_receipts WHERE created_at < datetime('now', ?)",
                (f"-{AUDIT_RETENTION_DAYS} days",),
            )
        except sqlite3.OperationalError:
            pass

        try:
            stats["zca_audit_pruned"] = _prune(
                "DELETE FROM zca_action_log WHERE created_at < datetime('now', ?)",
                (f"-{AUDIT_RETENTION_DAYS} days",),
            )
        except sqlite3.OperationalError:
            pass

        try:
            cur_row = con.execute("SELECT cursor_id FROM dot_read_state WHERE key='live_shared'").fetchone()
            shared_cid = int(cur_row[0]) if cur_row and cur_row[0] is not None else 0
            if shared_cid > 0:
                stats["processed_ids_pruned"] = _prune(
                    "DELETE FROM dot_processed_ids WHERE inbox_id <= ? AND processed_at < datetime('now', '-30 days')",
                    (shared_cid,),
                )
        except sqlite3.OperationalError:
            pass

        stats["unknown_junk_pruned"] = _prune(
            "DELETE FROM inbox WHERE format='unknown' AND body='' "
            "AND media_path='' AND media_status IN ('none','metadata_only') "
            "AND received < datetime('now', ?)",
            (f"-{UNKNOWN_JUNK_DAYS} days",),
        )

        if not dry_run:
            con.commit()
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.execute("PRAGMA optimize")

            freelist = con.execute("PRAGMA freelist_count").fetchone()[0]
            page_sz = con.execute("PRAGMA page_size").fetchone()[0]
            freelist_mb = (freelist * page_sz) / 1024 / 1024
            stats["freelist_mb"] = round(freelist_mb, 2)
            if force_vacuum or freelist_mb >= VACUUM_FREELIST_MB:
                con.execute("VACUUM")
                con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                stats["vacuumed"] = True
    finally:
        con.close()

    stats["db_mb_after"] = round(DB_PATH.stat().st_size / 1024 / 1024, 2) if DB_PATH.exists() else 0
    wal_p = DB_PATH.with_name(DB_PATH.name + "-wal")
    stats["wal_mb_after"] = round(wal_p.stat().st_size / 1024 / 1024, 2) if wal_p.exists() else 0
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--vacuum", action="store_true")
    args = ap.parse_args()
    res = run_maintenance(dry_run=args.dry_run, force_vacuum=args.vacuum)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
