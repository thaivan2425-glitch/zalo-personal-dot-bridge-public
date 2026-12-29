"""No external account needed: exercise public MCP dispatch and DB migration."""
import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import api
import mcp_server

# Existing deployments must preserve old drafts and initialize empty mention plans.
db = sqlite3.connect(":memory:")
db.row_factory = sqlite3.Row
db.execute("""CREATE TABLE drafts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, version INTEGER NOT NULL DEFAULT 1,
  kind TEXT NOT NULL, thread TEXT NOT NULL, quote_event_id TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL DEFAULT '', attachment_name TEXT NOT NULL DEFAULT '',
  attachment_hash TEXT NOT NULL DEFAULT '', context_last_live_id INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'draft', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)""")
db.execute("INSERT INTO drafts(kind,thread,body,status) VALUES ('group','g1','old body','approved')")
db.commit()
api.migrate_db(db)
draft = api.format_draft(db.execute("SELECT * FROM drafts").fetchone())
assert draft["body"] == "old body" and draft["status"] == "approved"
assert draft["mentions"] == [] and draft["auto_mention_quoted_sender"] is False
db.commit()
api.migrate_db(db)  # repeat startup is idempotent

captured = []
def fake_post(port, path, token, payload, timeout):
    captured.append((port, path, payload))
    return {"ok": True}

mention_plan = {"auto_mention_quoted_sender": True, "mentions": [{"uid":"202","name":"Thạch"}]}
with patch.object(mcp_server, "local_post_json", side_effect=fake_post):
    args = {"kind":"group","thread":"g1","quote_event_id":"quote-1",**mention_plan}
    mcp_server.call_tool_content("zalo-send", "zalo_save_draft", {**args,"body":"@Thạch chào"})
    mcp_server.call_tool_content("zalo-send", "zalo_send_message", {
        **args, "text":"@Thạch chào","draft_id":12,"expected_version":1,
        "context_last_live_id":123, "idempotency_key":"mcp-test-1"})

assert [x[1] for x in captured] == ["/drafts", "/send/text"]
for _, _, payload in captured:
    assert all(payload[k] == v for k,v in mention_plan.items()), payload
assert captured[1][2]["expected_version"] == 1
print("MCP mention forwarding and legacy draft migration: PASS")
