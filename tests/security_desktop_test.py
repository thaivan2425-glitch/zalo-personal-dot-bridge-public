"""Negative security tests for desktop hardening (v1.1.1):
1. Proxied GET /health (CF-Connecting-IP) is denied with 404.
2. Proxied POST /mcp (tools/list) without token is denied with 401.
3. Proxied POST /t/<token>/mcp (tools/list) succeeds with 200 and no wildcard CORS.
4. Portal --local-port rejects DNS-rebinding Host headers (evil.com -> 403).
"""
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def req(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
            hdrs["Content-Length"] = str(len(raw))
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        return resp.status, dict(resp.getheaders()), data
    finally:
        conn.close()


def main():
    mcp_port = free_port()
    portal_port = free_port()
    portal_backend_port = free_port()
    tok = secrets.token_hex(32)
    portal_key = secrets.token_hex(32)

    mcp_env = {
        **os.environ,
        "ZALO_MCP_ACCESS_TOKEN": tok,
        "ZALO_MCP_ALLOW_PERSONAL_DATA": "1",
        "INBOX_REVIEW_TOKEN": secrets.token_hex(32),
        "BRIDGE_CONTROL_TOKEN": secrets.token_hex(32),
    }
    portal_env = {
        **os.environ,
        "PORTAL_LOCAL_KEY": portal_key,
        "PORTAL_BACKEND_PORT": str(portal_backend_port),
        "INBOX_REVIEW_TOKEN": secrets.token_hex(32),
        "BRIDGE_CONTROL_TOKEN": secrets.token_hex(32),
    }

    p_mcp = subprocess.Popen(
        [sys.executable, str(SRC_DIR / "mcp_server.py"), "--mode", "zalo-readonly", "--port", str(mcp_port)],
        env=mcp_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    p_portal = subprocess.Popen(
        [sys.executable, str(SRC_DIR / "portal_server.py"), "--local-port", str(portal_port)],
        env=portal_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        assert wait_port(mcp_port), "mcp_server did not start"
        assert wait_port(portal_port), "portal_server did not start"

        # 1. Local /health succeeds
        st, hdrs, _ = req(mcp_port, "GET", "/health")
        assert st == 200, f"expected 200 on local /health, got {st}"
        assert "Access-Control-Allow-Origin" not in hdrs, "wildcard CORS must not be set"

        # 2. Proxied /health is hidden (404)
        st, _, _ = req(mcp_port, "GET", "/health", headers={"CF-Connecting-IP": "1.2.3.4"})
        assert st == 404, f"expected 404 on proxied /health, got {st}"

        # 3. Proxied POST /mcp tools/list without auth is denied (401)
        st, _, _ = req(
            mcp_port, "POST", "/mcp",
            body={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"CF-Connecting-IP": "1.2.3.4"},
        )
        assert st == 401, f"expected 401 on unauth proxied /mcp, got {st}"

        # 4. Proxied POST /t/<token>/mcp tools/list succeeds (200) with 18 tools
        st, hdrs, data = req(
            mcp_port, "POST", f"/t/{tok}/mcp",
            body={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            headers={"CF-Connecting-IP": "1.2.3.4"},
        )
        assert st == 200, f"expected 200 on tokenized proxied MCP, got {st}"
        assert "Access-Control-Allow-Origin" not in hdrs, "wildcard CORS must not be set on MCP"
        parsed = json.loads(data.decode("utf-8"))
        assert len(parsed["result"]["tools"]) == 18, "expected 18 readonly tools"

        # 5. Portal rejects DNS-rebinding Host header
        st, _, _ = req(portal_port, "GET", f"/?key={portal_key}", headers={"Host": "evil.example.com"})
        assert st == 403, f"expected 403 on DNS-rebinding Host, got {st}"

        # 6. Portal accepts valid localhost Host
        st, _, _ = req(portal_port, "GET", "/health", headers={"Host": f"127.0.0.1:{portal_port}"})
        assert st == 200, f"expected 200 on valid local Host, got {st}"

        print("PASS: desktop security hardening tests (proxied /health 404, proxied unauth MCP 401, no wildcard CORS, portal DNS-rebinding 403)")
    finally:
        p_mcp.terminate()
        p_portal.terminate()
        p_mcp.wait(timeout=5)
        p_portal.wait(timeout=5)


if __name__ == "__main__":
    main()
