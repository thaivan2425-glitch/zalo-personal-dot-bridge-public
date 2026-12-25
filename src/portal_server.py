"""Zalo Dot Hub — Apple HIG Standard Private Tailscale Serve PWA.

Design Standard:
- Apple Human Interface Guidelines (macOS Sequoia / iOS 18 Messages & Settings aesthetic)
- Crisp monoline SF-Symbols-style SVGs (zero raw emoji UI clutter)
- Automatic Light & Dark Mode (@media prefers-color-scheme) + manual theme toggle
- Native iOS Segmented Controls, iOS Toggle Switches, Grouped Inset Settings Lists
- Grouped Apple Messages bubble layout, Lightbox with ESC support, Cmd+K quick search
- Full iPhone safe-area-inset support + PWA standalone manifest & service worker

Security Model:
- Front proxy on Unix socket verifies SO_PEERCRED (uid=0, pid=tailscaled MainPID)
  AND Tailscale-User-Login == OWNER_TAILSCALE_LOGIN.
- Loopback backend verifies X-Internal-Secret + Tailscale-User-Login + CSRF on all POSTs.
"""
import argparse
import base64
import csv
import hmac
import html
import http.client
import io
import json
import os
import re
import secrets
import socket
import socketserver
import struct
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlparse

OWNER_LOGIN = os.getenv("OWNER_TAILSCALE_LOGIN", "").strip()
MEDIA_DIR = Path(os.getenv("INBOX_MEDIA_DIR", "/home/zalo-bot/.local/state/zalo-personal-dot/media")).resolve()
INBOX_PORT = int(os.getenv("INBOX_PORT", "18765"))
BRIDGE_PORT = int(os.getenv("BRIDGE_PORT", "18764"))
BACKEND_PORT = int(os.getenv("PORTAL_BACKEND_PORT", "18767"))
INBOX_REVIEW_TOKEN = os.getenv("INBOX_REVIEW_TOKEN", "")
BRIDGE_CONTROL_TOKEN = os.getenv("BRIDGE_CONTROL_TOKEN", "")
INTERNAL_SECRET = secrets.token_hex(32)
CSRF_TOKEN = secrets.token_hex(24)

_TAILSCALED_PID_CACHE = {"pid": 0, "ts": 0.0}

ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#3395FF"/>
      <stop offset="100%" stop-color="#007AFF"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" rx="116" fill="url(#bg)"/>
  <path d="M256 116c-85 0-154 60-154 134 0 42 22 79 57 104-4 19-14 38-25 49 24-2 50-11 67-23 17 5 36 8 55 8 85 0 154-60 154-138S341 116 256 116z" fill="#fff"/>
</svg>"""

MANIFEST_JSON = json.dumps({
    "name": "Zalo Dot",
    "short_name": "Zalo Dot",
    "description": "Private Zalo Personal & Dot Control Hub",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#f5f5f7",
    "theme_color": "#007aff",
    "icons": [{"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}],
})

SW_JS = """self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => e.respondWith(fetch(e.request)));
self.addEventListener('push', e => {
  const data = e.data ? (() => { try { return e.data.json(); } catch { return {title: 'Zalo Dot', body: e.data.text()}; } })() : {title: 'Zalo Dot', body: 'Có tin nhắn Zalo mới'};
  e.waitUntil(self.registration.showNotification(data.title || 'Zalo Dot', {
    body: data.body || '',
    icon: '/icon.svg',
    badge: '/icon.svg',
    data: {url: data.url || '/'}
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const target = (e.notification.data && e.notification.data.url) || '/';
  e.waitUntil(clients.matchAll({type: 'window', includeUncontrolled: true}).then(list => {
    for (const c of list) { if (c.url.includes(target) && 'focus' in c) return c.focus(); }
    return clients.openWindow(target);
  }));
});
"""


def get_tailscaled_pid():
    now = time.monotonic()
    if now - _TAILSCALED_PID_CACHE["ts"] > 10.0 or _TAILSCALED_PID_CACHE["pid"] <= 1:
        try:
            out = subprocess.check_output(
                ["systemctl", "show", "tailscaled", "-p", "MainPID", "--value"],
                timeout=2,
            ).decode("utf-8").strip()
            _TAILSCALED_PID_CACHE["pid"] = int(out) if out.isdigit() else 0
            _TAILSCALED_PID_CACHE["ts"] = now
        except Exception:
            return 0
    return _TAILSCALED_PID_CACHE["pid"]


def is_tailscaled_peer(sock):
    try:
        pid, uid, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    except OSError:
        return False
    if uid != 0 or pid <= 1:
        return False
    return pid == get_tailscaled_pid()


def local_request(port, method, path, token, payload=None, timeout=15):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        headers = {"Authorization": f"Bearer {token}"}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(body))
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, resp.getheader("Content-Type", "application/octet-stream"), raw
    except (http.client.HTTPException, TimeoutError, OSError):
        return 502, "application/json", b'{"error":"Upstream service temporarily unavailable"}'
    finally:
        conn.close()


def render_apple_pwa(default_view="chat"):
    return f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <meta name="theme-color" content="#f5f5f7" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#000000" media="(prefers-color-scheme: dark)">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="default">
  <meta name="apple-mobile-web-app-title" content="Zalo Dot">
  <link rel="manifest" href="/manifest.json">
  <link rel="icon" href="/icon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="/icon.svg">
  <title>Zalo Dot</title>
  <style>
    :root {{
      --bg: #ffffff;
      --bg-sidebar: #f5f5f7;
      --bg-grouped: #f2f2f7;
      --surface: #ffffff;
      --surface-hover: rgba(0, 0, 0, 0.04);
      --surface-selected: rgba(0, 122, 255, 0.12);
      --glass: rgba(255, 255, 255, 0.78);
      --glass-sidebar: rgba(245, 245, 247, 0.85);
      --sep: rgba(60, 60, 67, 0.12);
      --sep-strong: rgba(60, 60, 67, 0.2);
      --label: #1d1d1f;
      --label-2: #6e6e73;
      --label-3: #8e8e93;
      --blue: #007aff;
      --blue-hover: #0066d6;
      --green: #34c759;
      --orange: #ff9500;
      --red: #ff3b30;
      --bubble-other: #e9e9eb;
      --bubble-other-text: #1d1d1f;
      --bubble-me: #007aff;
      --bubble-me-text: #ffffff;
      --seg-bg: rgba(118, 118, 128, 0.12);
      --seg-active: #ffffff;
      --seg-shadow: 0 1px 3px rgba(0, 0, 0, 0.1), 0 1px 1px rgba(0, 0, 0, 0.04);
      --input-bg: rgba(118, 118, 128, 0.11);
      --switch-off: #e5e5ea;
    }}
    @media (prefers-color-scheme: dark) {{
      :root:not([data-theme="light"]) {{
        color-scheme: dark;
        --bg: #000000;
        --bg-sidebar: #1c1c1e;
        --bg-grouped: #000000;
        --surface: #1c1c1e;
        --surface-hover: rgba(255, 255, 255, 0.06);
        --surface-selected: rgba(10, 132, 255, 0.22);
        --glass: rgba(28, 28, 30, 0.78);
        --glass-sidebar: rgba(28, 28, 30, 0.86);
        --sep: rgba(84, 84, 88, 0.36);
        --sep-strong: rgba(84, 84, 88, 0.55);
        --label: #f5f5f7;
        --label-2: #98989d;
        --label-3: #636366;
        --blue: #0a84ff;
        --blue-hover: #409cff;
        --green: #30d158;
        --orange: #ff9f0a;
        --red: #ff453a;
        --bubble-other: #262629;
        --bubble-other-text: #f5f5f7;
        --bubble-me: #0a84ff;
        --bubble-me-text: #ffffff;
        --seg-bg: rgba(118, 118, 128, 0.24);
        --seg-active: #3a3a3c;
        --seg-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
        --input-bg: rgba(118, 118, 128, 0.22);
        --switch-off: #39393d;
      }}
    }}
    :root[data-theme="dark"] {{
      color-scheme: dark;
      --bg: #000000;
      --bg-sidebar: #1c1c1e;
      --bg-grouped: #000000;
      --surface: #1c1c1e;
      --surface-hover: rgba(255, 255, 255, 0.06);
      --surface-selected: rgba(10, 132, 255, 0.22);
      --glass: rgba(28, 28, 30, 0.78);
      --glass-sidebar: rgba(28, 28, 30, 0.86);
      --sep: rgba(84, 84, 88, 0.36);
      --sep-strong: rgba(84, 84, 88, 0.55);
      --label: #f5f5f7;
      --label-2: #98989d;
      --label-3: #636366;
      --blue: #0a84ff;
      --blue-hover: #409cff;
      --green: #30d158;
      --orange: #ff9f0a;
      --red: #ff453a;
      --bubble-other: #262629;
      --bubble-other-text: #f5f5f7;
      --bubble-me: #0a84ff;
      --bubble-me-text: #ffffff;
      --seg-bg: rgba(118, 118, 128, 0.24);
      --seg-active: #3a3a3c;
      --seg-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
      --input-bg: rgba(118, 118, 128, 0.22);
      --switch-off: #39393d;
    }}

    * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
    html, body {{
      margin: 0; padding: 0; height: 100%; width: 100%;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Segoe UI", sans-serif;
      background: var(--bg); color: var(--label);
      -webkit-font-smoothing: antialiased;
      font-variant-numeric: tabular-nums;
      overflow: hidden;
    }}

    .app {{ display: grid; grid-template-columns: 336px 1fr; height: 100dvh; width: 100vw; }}
    .sidebar {{
      background: var(--bg-sidebar);
      border-right: 0.5px solid var(--sep);
      display: flex; flex-direction: column; height: 100dvh; overflow: hidden;
      padding-top: env(safe-area-inset-top);
    }}
    .main {{
      display: flex; flex-direction: column; height: 100dvh; overflow: hidden;
      background: var(--bg); position: relative;
      padding-top: env(safe-area-inset-top);
    }}

    /* Sidebar Top */
    .sb-head {{ padding: 14px 14px 10px; }}
    .sb-title-row {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 11px; }}
    .sb-title {{ font-size: 1.35rem; font-weight: 700; letter-spacing: -0.025em; margin: 0; display: flex; align-items: center; gap: 8px; }}
    .icon-btn {{
      border: none; background: transparent; color: var(--blue);
      width: 34px; height: 34px; border-radius: 9px;
      display: inline-flex; align-items: center; justify-content: center;
      cursor: pointer; transition: background 0.15s;
    }}
    .icon-btn:hover {{ background: var(--surface-hover); }}
    .sb-actions {{ display: flex; align-items: center; gap: 2px; }}

    .status-chip {{
      display: inline-flex; align-items: center; gap: 6px;
      padding: 4px 10px; border-radius: 999px;
      background: var(--surface-hover); color: var(--label-2);
      font-size: 0.74rem; font-weight: 600; border: none; cursor: pointer;
    }}
    .s-dot {{ width: 7px; height: 7px; border-radius: 50%; background: var(--label-3); }}
    .s-dot.ok {{ background: var(--green); }}
    .s-dot.warn {{ background: var(--orange); }}
    .s-dot.err {{ background: var(--red); }}

    /* Apple Search Field */
    .search-wrap {{ position: relative; margin-bottom: 10px; }}
    .search-wrap svg {{ position: absolute; left: 11px; top: 50%; transform: translateY(-50%); color: var(--label-3); pointer-events: none; }}
    .search-wrap input[type=text] {{
      width: 100%; height: 36px; border: none; border-radius: 10px;
      background: var(--input-bg); color: var(--label);
      padding: 0 32px 0 34px; font-size: 0.88rem; outline: none;
      transition: box-shadow 0.15s, background 0.15s;
    }}
    .search-wrap input[type=text]::placeholder {{ color: var(--label-3); }}
    .search-wrap input[type=text]:focus {{ box-shadow: 0 0 0 3px rgba(0, 122, 255, 0.25); background: var(--surface); }}
    .search-clear {{
      position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
      width: 18px; height: 18px; border-radius: 50%; border: none;
      background: var(--label-3); color: var(--surface);
      font-size: 12px; line-height: 1; cursor: pointer;
      display: none; align-items: center; justify-content: center; padding: 0;
    }}
    .search-clear.show {{ display: flex; }}

    /* Apple Segmented Control */
    .segmented {{
      display: grid; grid-template-columns: repeat(3, 1fr);
      background: var(--seg-bg); padding: 2px; border-radius: 9px; gap: 2px;
    }}
    .seg-btn {{
      border: none; background: transparent; color: var(--label);
      font-size: 0.77rem; font-weight: 500; padding: 5px 4px;
      border-radius: 7px; cursor: pointer; transition: all 0.16s ease;
      white-space: nowrap;
    }}
    .seg-btn.active {{ background: var(--seg-active); font-weight: 600; box-shadow: var(--seg-shadow); }}

    /* Conversation List */
    .thread-list {{ flex: 1; overflow-y: auto; padding: 4px 8px 12px; }}
    .thread-row {{
      display: flex; align-items: center; gap: 11px;
      padding: 9px 10px; border-radius: 11px; cursor: pointer;
      transition: background 0.12s; position: relative;
    }}
    .thread-row:hover {{ background: var(--surface-hover); }}
    .thread-row.active {{ background: var(--surface-selected); }}
    .unread-dot {{
      width: 8px; height: 8px; border-radius: 50%; background: var(--blue);
      flex-shrink: 0; opacity: 0;
    }}
    .unread-dot.on {{ opacity: 1; }}
    .avatar {{
      width: 44px; height: 44px; border-radius: 50%; flex-shrink: 0;
      display: flex; align-items: center; justify-content: center;
      color: #fff; font-weight: 600; font-size: 0.92rem; letter-spacing: -0.02em;
    }}
    .t-info {{ flex: 1; min-width: 0; }}
    .t-top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }}
    .t-name {{ font-size: 0.93rem; font-weight: 600; letter-spacing: -0.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .t-time {{ font-size: 0.75rem; color: var(--label-3); flex-shrink: 0; }}
    .t-bot {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-top: 2px; }}
    .t-prev {{ font-size: 0.82rem; color: var(--label-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .t-cnt {{ font-size: 0.72rem; color: var(--label-3); flex-shrink: 0; }}
    .t-cnt.urgent {{ background: var(--blue); color: #fff; padding: 1px 6px; border-radius: 999px; font-weight: 600; }}

    /* Bottom Tab Bar (iOS style) */
    .sb-tabbar {{
      display: grid; grid-template-columns: 1fr 1fr;
      border-top: 0.5px solid var(--sep);
      background: var(--glass-sidebar);
      backdrop-filter: saturate(180%) blur(20px);
      padding: 6px 8px calc(6px + env(safe-area-inset-bottom));
    }}
    .tab-item {{
      border: none; background: transparent; color: var(--label-2);
      display: flex; flex-direction: column; align-items: center; gap: 3px;
      padding: 5px; border-radius: 10px; cursor: pointer;
      font-size: 0.71rem; font-weight: 600;
    }}
    .tab-item.active {{ color: var(--blue); }}

    /* Main Translucent Header */
    .main-head {{
      background: var(--glass);
      backdrop-filter: saturate(180%) blur(20px);
      border-bottom: 0.5px solid var(--sep);
      padding: 10px 18px; min-height: 58px;
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      flex-shrink: 0; z-index: 10;
    }}
    .head-left {{ display: flex; align-items: center; gap: 10px; min-width: 0; }}
    .back-btn {{
      display: none; border: none; background: transparent; color: var(--blue);
      padding: 6px 6px 6px 0; cursor: pointer; font-size: 0.95rem; font-weight: 500;
      align-items: center; gap: 2px;
    }}
    .head-title {{ font-size: 0.98rem; font-weight: 650; letter-spacing: -0.015em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .head-sub {{ font-size: 0.76rem; color: var(--label-2); }}
    .head-right {{ display: flex; align-items: center; gap: 6px; flex-shrink: 0; }}

    /* Apple Messages Canvas */
    .chat-scroll {{ flex: 1; overflow-y: auto; padding: 14px 20px calc(24px + env(safe-area-inset-bottom)); display: flex; flex-direction: column; }}
    .date-pill {{
      width: 100%; text-align: center; font-size: 0.72rem; font-weight: 600; color: var(--label-2);
      margin: 14px 0 8px; letter-spacing: 0.01em;
    }}
    .msg-group {{ display: flex; flex-direction: column; max-width: 72%; margin-bottom: 2px; }}
    .msg-group.spaced {{ margin-top: 10px; }}
    .msg-group.me {{ align-self: flex-end; align-items: flex-end; }}
    .msg-group.other {{ align-self: flex-start; align-items: flex-start; }}
    .msg-sender {{ font-size: 0.72rem; font-weight: 500; color: var(--label-2); margin: 0 12px 3px; }}
    .bubble {{
      padding: 9px 14px; border-radius: 18px;
      font-size: 0.93rem; line-height: 1.42; letter-spacing: -0.005em;
      word-break: break-word; white-space: pre-wrap;
    }}
    .msg-group.other .bubble {{ background: var(--bubble-other); color: var(--bubble-other-text); border-bottom-left-radius: 6px; }}
    .msg-group.me .bubble {{ background: var(--bubble-me); color: var(--bubble-me-text); border-bottom-right-radius: 6px; }}
    .msg-time {{ font-size: 0.69rem; color: var(--label-3); margin: 3px 10px 4px; }}
    .chat-img {{ max-width: 280px; max-height: 280px; border-radius: 14px; display: block; cursor: zoom-in; margin: 2px 0; background: rgba(128,128,128,0.1); }}
    .file-card {{
      display: flex; align-items: center; gap: 10px;
      padding: 8px 11px; border-radius: 12px;
      background: rgba(128,128,128,0.12); color: inherit; text-decoration: none;
      max-width: 300px; margin: 2px 0;
    }}
    .file-icon {{
      width: 36px; height: 36px; border-radius: 9px; flex-shrink: 0;
      background: rgba(0,122,255,0.16); color: var(--blue);
      display: flex; align-items: center; justify-content: center;
      font-size: 0.68rem; font-weight: 700; text-transform: uppercase;
    }}
    .msg-group.me .file-icon {{ background: rgba(255,255,255,0.22); color: #fff; }}
    .file-meta {{ min-width: 0; flex: 1; }}
    .file-name {{ font-size: 0.85rem; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .file-sub {{ font-size: 0.74rem; opacity: 0.75; margin-top: 2px; }}
    .media-pill {{
      display: inline-flex; align-items: center; gap: 7px;
      padding: 6px 10px; border-radius: 10px; font-size: 0.83rem;
      background: rgba(128,128,128,0.12); color: inherit; text-decoration: none;
    }}

    /* Apple Grouped Inset Settings View */
    .settings-wrap {{ flex: 1; overflow-y: auto; background: var(--bg-grouped); padding: 20px 20px calc(36px + env(safe-area-inset-bottom)); }}
    .settings-inner {{ max-width: 680px; margin: 0 auto; }}
    .sec-title {{
      font-size: 0.75rem; font-weight: 600; color: var(--label-2);
      text-transform: uppercase; letter-spacing: 0.04em;
      margin: 18px 0 7px 14px;
    }}
    .sec-title:first-child {{ margin-top: 2px; }}
    .inset-group {{
      background: var(--surface); border-radius: 14px;
      border: 0.5px solid var(--sep); overflow: hidden;
    }}
    .inset-row {{
      display: flex; align-items: center; justify-content: space-between; gap: 14px;
      padding: 13px 16px; border-bottom: 0.5px solid var(--sep);
    }}
    .inset-row:last-child {{ border-bottom: none; }}
    .row-main {{ min-width: 0; flex: 1; }}
    .row-title {{ font-size: 0.93rem; font-weight: 500; }}
    .row-sub {{ font-size: 0.79rem; color: var(--label-2); margin-top: 2px; line-height: 1.35; }}
    .sec-foot {{ font-size: 0.77rem; color: var(--label-2); margin: 7px 14px 0; line-height: 1.4; }}

    /* iOS Toggle Switch */
    .ios-switch {{ position: relative; display: inline-block; width: 51px; height: 31px; flex-shrink: 0; }}
    .ios-switch input {{ opacity: 0; width: 0; height: 0; }}
    .ios-slider {{
      position: absolute; cursor: pointer; inset: 0;
      background: var(--switch-off); border-radius: 31px; transition: 0.22s;
    }}
    .ios-slider:before {{
      content: ""; position: absolute; height: 27px; width: 27px; left: 2px; bottom: 2px;
      background: #fff; border-radius: 50%; transition: 0.22s;
      box-shadow: 0 2px 5px rgba(0,0,0,0.2);
    }}
    .ios-switch input:checked + .ios-slider {{ background: var(--green); }}
    .ios-switch input:checked + .ios-slider:before {{ transform: translateX(20px); }}

    /* Apple Buttons */
    .btn {{
      border: none; border-radius: 10px; padding: 8px 14px;
      font-size: 0.86rem; font-weight: 600; cursor: pointer;
      display: inline-flex; align-items: center; gap: 6px; transition: opacity 0.15s;
    }}
    .btn:active {{ opacity: 0.72; }}
    .btn:disabled {{ opacity: 0.45; cursor: not-allowed; }}
    .btn-blue {{ background: var(--blue); color: #fff; }}
    .btn-tinted {{ background: var(--surface-selected); color: var(--blue); }}
    .btn-red-tinted {{ background: rgba(255,59,48,0.12); color: var(--red); }}
    .btn-sm {{ padding: 6px 11px; font-size: 0.8rem; border-radius: 8px; }}
    select.apple-select {{
      border: 0.5px solid var(--sep-strong); background: var(--surface); color: var(--label);
      border-radius: 9px; padding: 7px 10px; font-size: 0.85rem; font-weight: 500; outline: none;
    }}
    .prog-track {{ height: 6px; background: var(--seg-bg); border-radius: 999px; overflow: hidden; margin: 10px 0 6px; }}
    .prog-fill {{ height: 100%; background: var(--blue); border-radius: 999px; transition: width 0.35s ease; }}
    .mono-chip {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.78rem;
      background: var(--input-bg); padding: 3px 8px; border-radius: 6px; color: var(--label);
    }}
    .pill-tag {{
      display: inline-flex; align-items: center; gap: 4px;
      font-size: 0.72rem; font-weight: 600; padding: 2px 8px; border-radius: 999px;
      background: var(--input-bg); color: var(--label-2);
    }}
    .pill-tag.blue {{ background: var(--surface-selected); color: var(--blue); }}
    .pill-tag.green {{ background: rgba(52,199,89,0.14); color: var(--green); }}
    .pill-tag.orange {{ background: rgba(255,149,0,0.14); color: var(--orange); }}
    .tab-badge {{
      display: inline-flex; align-items: center; justify-content: center;
      min-width: 18px; height: 18px; padding: 0 5px; border-radius: 999px;
      background: var(--red); color: #fff; font-size: 0.68rem; font-weight: 700;
      margin-left: 4px; vertical-align: middle;
    }}
    .apple-input {{
      border: 0.5px solid var(--sep-strong); background: var(--surface); color: var(--label);
      border-radius: 9px; padding: 7px 10px; font-size: 0.85rem; outline: none; width: 100%;
    }}
    .btn-green-tinted {{ background: rgba(52,199,89,0.14); color: var(--green); }}

    .empty {{ margin: auto; text-align: center; padding: 36px; max-width: 340px; color: var(--label-2); }}
    .empty h3 {{ margin: 12px 0 6px; color: var(--label); font-size: 1.05rem; font-weight: 650; }}
    .empty p {{ margin: 0; font-size: 0.86rem; line-height: 1.45; }}

    /* Lightbox */
    .lightbox {{
      position: fixed; inset: 0; background: rgba(0, 0, 0, 0.88);
      backdrop-filter: blur(10px);
      display: none; align-items: center; justify-content: center; z-index: 1000; padding: 24px;
    }}
    .lightbox.open {{ display: flex; }}
    .lightbox img {{ max-width: 94vw; max-height: 90vh; border-radius: 14px; box-shadow: 0 20px 60px rgba(0,0,0,0.5); }}
    .lb-close {{
      position: fixed; top: calc(16px + env(safe-area-inset-top)); right: 18px;
      width: 38px; height: 38px; border-radius: 50%; border: none;
      background: rgba(255,255,255,0.18); color: #fff; font-size: 20px; cursor: pointer;
      display: flex; align-items: center; justify-content: center;
    }}

    @media (max-width: 820px) {{
      .app {{ grid-template-columns: 1fr; }}
      .sidebar {{ display: flex; }}
      .main {{ display: none; }}
      .app.mobile-detail .sidebar {{ display: none; }}
      .app.mobile-detail .main {{ display: flex; }}
      .back-btn {{ display: inline-flex; }}
      .msg-group {{ max-width: 86%; }}
    }}
  </style>
</head>
<body>
  <div id="app" class="app {'mobile-detail' if default_view in ('control', 'queue') else ''}">
    <aside class="sidebar">
      <div class="sb-head">
        <div class="sb-title-row">
          <h1 class="sb-title">Tin nhắn</h1>
          <div class="sb-actions">
            <button class="status-chip" onclick="openControl()" title="Trạng thái Zalo & Đồng bộ">
              <span id="connDot" class="s-dot"></span>
              <span id="connText">Đang tải</span>
            </button>
            <button class="icon-btn" onclick="toggleTheme()" title="Đổi giao diện Sáng / Tối" aria-label="Đổi giao diện">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41"/></svg>
            </button>
          </div>
        </div>

        <div class="search-wrap">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
          <input id="globalSearch" type="text" placeholder="Tìm kiếm (⌘K)" oninput="onSearchInput()">
          <button id="clearSearch" class="search-clear" type="button" onclick="clearSearchInput()" aria-label="Xóa">×</button>
        </div>

        <div class="segmented" role="tablist">
          <button class="seg-btn active" onclick="setFilter('all', this)">Tất cả</button>
          <button class="seg-btn" onclick="setFilter('direct', this)">Cá nhân</button>
          <button class="seg-btn" onclick="setFilter('group', this)">Nhóm</button>
        </div>
      </div>

      <div id="threadList" class="thread-list"></div>

      <nav class="sb-tabbar">
        <button id="tabChat" class="tab-item active" onclick="openChatList()">
          <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/></svg>
          <span>Hội thoại</span>
        </button>
        <button id="tabQueue" class="tab-item" onclick="openQueue()">
          <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
          <span>Hàng chờ<span id="queueBadge" class="tab-badge" style="display:none">0</span></span>
        </button>
        <button id="tabCtrl" class="tab-item" onclick="openControl()">
          <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
          <span>Cài đặt &amp; Sync</span>
        </button>
      </nav>
    </aside>

    <main class="main">
      <header id="mainHeader" class="main-head"></header>
      <div id="mainContent" style="flex:1;display:flex;flex-direction:column;overflow:hidden"></div>
    </main>
  </div>

  <div id="lightbox" class="lightbox" onclick="closeLightbox()">
    <button class="lb-close" onclick="closeLightbox()" aria-label="Đóng">×</button>
    <img id="lightboxImg" src="" alt="Xem ảnh" onclick="event.stopPropagation()">
  </div>

  <script>
    const CSRF = {json.dumps(CSRF_TOKEN)};
    const OWNER = {json.dumps(OWNER_LOGIN)};
    let appState = null;
    let threads = [];
    let threadProfiles = [];
    let actionQueue = {{ waiting_for_me: [], waiting_for_them: [] }};
    let queueTab = 'waiting_for_me';
    let lastTriageId = null;
    let activeFilter = 'all';
    let selectedThread = null;
    let loadedMessages = [];
    let threadTotal = 0;
    let threadHasMore = false;
    let currentView = {json.dumps(default_view)};
    let searchTimer = null;
    let profileFormDirty = false;

    const CAT_LABELS = {{
      unknown: 'Chưa phân loại',
      customer: 'Khách hàng',
      colleague: 'Đồng nghiệp',
      friend: 'Bạn bè',
      family: 'Gia đình',
      group_work: 'Nhóm công việc',
      group_social: 'Nhóm xã hội'
    }};

    if ('serviceWorker' in navigator) {{
      navigator.serviceWorker.register('/sw.js').catch(() => {{}});
    }}

    const savedTheme = localStorage.getItem('zalo_dot_theme');
    if (savedTheme) document.documentElement.setAttribute('data-theme', savedTheme);
    function toggleTheme() {{
      const cur = document.documentElement.getAttribute('data-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
      const next = cur === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      localStorage.setItem('zalo_dot_theme', next);
    }}

    document.addEventListener('keydown', e => {{
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {{
        e.preventDefault();
        const inp = document.getElementById('globalSearch');
        inp.focus(); inp.select();
      }} else if (e.key === 'Escape') {{
        closeLightbox();
      }}
    }});

    const SVG = {{
      back: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></svg>',
      refresh: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36L21 8"/><path d="M21 3v5h-5"/></svg>',
      download: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
      photo: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/></svg>',
      file: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
      video: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2"/></svg>',
      mic: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/></svg>',
      group: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
      msg: '<svg width="42" height="42" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/></svg>'
    }};

    function esc(s) {{
      return String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
    }}

    function avatarGrad(str) {{
      const grads = [
        'linear-gradient(180deg,#5ac8fa,#007aff)',
        'linear-gradient(180deg,#64d2ff,#30b0c7)',
        'linear-gradient(180deg,#34c759,#248a3d)',
        'linear-gradient(180deg,#af52de,#8944ab)',
        'linear-gradient(180deg,#ff9f0a,#ff6b00)',
        'linear-gradient(180deg,#ff375f,#d70015)',
        'linear-gradient(180deg,#5e5ce6,#3634a3)',
      ];
      let h = 0; for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) | 0;
      return grads[Math.abs(h) % grads.length];
    }}

    function initials(name) {{
      const cleaned = String(name || '').replace(/^[^\\p{{L}}\\p{{N}}]+/gu, '').trim();
      const parts = cleaned.split(/[\\s_\\-\\/]+/).filter(Boolean);
      const first = (parts[0] || '').replace(/[^\\p{{L}}\\p{{N}}]/gu, '')[0] || '';
      const last = parts.length > 1 ? ((parts[parts.length - 1] || '').replace(/[^\\p{{L}}\\p{{N}}]/gu, '')[0] || '') : '';
      return (first + last).toUpperCase() || '?';
    }}

    function phaseLabel(phase) {{
      const map = {{
        connected: 'Trực tuyến',
        disconnected: 'Chưa kết nối',
        session_lost: 'Đang kết nối lại',
        conflict_stopped: 'Xung đột Web',
        qr_starting: 'Đang tạo QR',
        qr_pending: 'Chờ quét QR',
        qr_scanned: 'Đã quét QR',
        pending_id_confirmation: 'Chờ xác nhận',
        rejected_wrong_account: 'Sai tài khoản',
        bridge_unavailable: 'Tạm gián đoạn'
      }};
      return map[phase] || 'Chưa kết nối';
    }}

    function syncLabel(phase) {{
      const map = {{
        idle: 'Sẵn sàng',
        waiting_phone_confirm: 'Đang chờ xác nhận trên điện thoại...',
        syncing: 'Đang kéo tin nhắn từ điện thoại...',
        storing: 'Đang lưu dữ liệu...',
        completed: 'Đã đồng bộ xong',
        error: 'Chưa hoàn tất — bấm Đồng bộ lại để tiếp tục'
      }};
      return map[phase] || phase || 'Sẵn sàng';
    }}

    function shortTime(ts) {{
      if (!ts) return '';
      const d = ts.slice(0, 10);
      const today = new Date().toISOString().slice(0, 10);
      return d === today ? ts.slice(11, 16) : ts.slice(8, 10) + '/' + ts.slice(5, 7);
    }}

    function formatPreview(t) {{
      if (t.last_body) return t.last_body;
      const map = {{ image: 'Hình ảnh', file: 'Tệp đính kèm', video: 'Video', voice: 'Tin nhắn thoại', sticker: 'Nhãn dán', unknown: 'Tin nhắn đã đồng bộ' }};
      return map[t.last_format] || '—';
    }}

    async function apiGet(url) {{
      const r = await fetch(url, {{ cache: 'no-store' }});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }}

    async function apiPost(url, body = {{}}) {{
      const r = await fetch(url, {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json', 'X-CSRF-Token': CSRF }},
        body: JSON.stringify(body)
      }});
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }}

    function isEditingControlForm() {{
      if (profileFormDirty) return true;
      const ae = document.activeElement;
      const mc = document.getElementById('mainContent');
      if (ae && mc && mc.contains(ae) && ['INPUT', 'SELECT', 'TEXTAREA'].includes(ae.tagName)) return true;
      return false;
    }}

    async function refreshState() {{
      try {{
        appState = await apiGet('/api/state');
        const phase = appState.bridge?.phase || 'disconnected';
        document.getElementById('connDot').className = 's-dot ' + (phase === 'connected' ? 'ok' : (phase.includes('qr') || phase === 'pending_id_confirmation' ? 'warn' : 'err'));
        document.getElementById('connText').textContent = phaseLabel(phase);
        if (currentView === 'control' && !isEditingControlForm()) renderControlView();
      }} catch {{}}
    }}

    async function loadThreads() {{
      try {{
        threads = await apiGet('/api/threads?limit=200');
        renderThreadList();
      }} catch {{}}
    }}

    async function loadActionQueue() {{
      try {{
        actionQueue = await apiGet('/api/action-queue?status=all&limit=50');
        const cnt = (actionQueue.waiting_for_me || []).length;
        const badge = document.getElementById('queueBadge');
        if (badge) {{
          badge.textContent = cnt > 99 ? '99+' : String(cnt);
          badge.style.display = cnt > 0 ? 'inline-flex' : 'none';
        }}
        if (currentView === 'queue') renderQueueView();
      }} catch {{}}
    }}

    async function loadThreadProfiles() {{
      try {{
        const rows = await apiGet('/api/thread-profiles');
        threadProfiles = Array.isArray(rows) ? rows : [];
        if (currentView === 'control') renderControlView();
      }} catch {{}}
    }}

    function findProfile(kind, thread) {{
      return threadProfiles.find(p => p.kind === kind && p.thread === thread) || null;
    }}

    function resolveThreadLabel(kind, thread) {{
      const t = threads.find(x => x.kind === kind && x.thread === thread);
      return (t && t.thread_name) ? t.thread_name : `${{kind === 'group' ? 'Nhóm' : 'Chat'}} #${{thread}}`;
    }}

    function setActiveTab(tabId) {{
      ['tabChat', 'tabQueue', 'tabCtrl'].forEach(id => {{
        const el = document.getElementById(id);
        if (el) el.classList.toggle('active', id === tabId);
      }});
    }}

    function setFilter(f, btn) {{
      activeFilter = f;
      document.querySelectorAll('.sidebar .seg-btn').forEach(p => p.classList.remove('active'));
      if (btn) btn.classList.add('active');
      renderThreadList();
    }}

    const seenMap = (() => {{
      try {{ return JSON.parse(localStorage.getItem('zalo_dot_seen') || '{{}}'); }} catch {{ return {{}}; }}
    }})();
    function markThreadSeen(kind, thread, lastRecv) {{
      const k = kind + ':' + thread;
      if (lastRecv) {{
        seenMap[k] = lastRecv;
        try {{ localStorage.setItem('zalo_dot_seen', JSON.stringify(seenMap)); }} catch {{}}
      }}
    }}

    function renderThreadList() {{
      const list = document.getElementById('threadList');
      const q = (document.getElementById('globalSearch').value || '').trim().toLowerCase();
      const filtered = threads.filter(t => {{
        if (activeFilter === 'direct' && t.kind !== 'direct') return false;
        if (activeFilter === 'group' && t.kind !== 'group') return false;
        if (q) {{
          const hay = ((t.thread_name || '') + ' ' + (t.thread || '') + ' ' + (t.last_body || '')).toLowerCase();
          return hay.includes(q);
        }}
        return true;
      }});
      if (!filtered.length) {{
        list.innerHTML = '<div style="padding:28px 16px;text-align:center;color:var(--label-2);font-size:0.86rem">Không có hội thoại phù hợp.' + (q ? '<div style="margin-top:12px"><button class="btn btn-tinted btn-sm" onclick="runGlobalSearch()">Tìm trong toàn bộ nội dung</button></div>' : '') + '</div>';
        return;
      }}
      let html = '';
      if (q) {{
        html += `<div style="padding:4px 4px 8px"><button class="btn btn-tinted btn-sm" style="width:100%;justify-content:center" onclick="runGlobalSearch()">Tìm &ldquo;${{esc(q)}}&rdquo; trong toàn bộ tin nhắn</button></div>`;
      }}
      for (const t of filtered) {{
        const label = t.thread_name || (t.kind === 'group' ? 'Nhóm Zalo' : 'Người dùng Zalo');
        const isActive = selectedThread && selectedThread.kind === t.kind && selectedThread.thread === t.thread && currentView === 'chat';
        const k = t.kind + ':' + t.thread;
        const isNew = Boolean(seenMap[k] && t.last_received && t.last_received > seenMap[k] && !isActive);
        html += `
          <div class="thread-row ${{isActive ? 'active' : ''}}" data-kind="${{esc(t.kind)}}" data-thread="${{esc(t.thread)}}" data-label="${{esc(label)}}" data-last="${{esc(t.last_received || '')}}" onclick="selectThreadFromEl(this)">
            <span class="unread-dot ${{isNew ? 'on' : ''}}"></span>
            <div class="avatar" style="background:${{avatarGrad(label)}}">${{esc(initials(label))}}</div>
            <div class="t-info">
              <div class="t-top">
                <div class="t-name">${{esc(label)}}</div>
                <div class="t-time">${{esc(shortTime(t.last_received))}}</div>
              </div>
              <div class="t-bot">
                <div class="t-prev">${{esc(formatPreview(t))}}</div>
                <span class="t-cnt" title="${{t.message_count}} tin đã lưu">${{t.message_count.toLocaleString('vi-VN')}}</span>
              </div>
            </div>
          </div>`;
      }}
      list.innerHTML = html;
    }}

    function selectThreadFromEl(el) {{
      markThreadSeen(el.dataset.kind, el.dataset.thread, el.dataset.last || new Date().toISOString().replace('T',' ').slice(0,19));
      selectThread(el.dataset.kind, el.dataset.thread, el.dataset.label);
    }}

    function reloadActiveThread() {{
      if (selectedThread) selectThread(selectedThread.kind, selectedThread.thread, selectedThread.label, false);
    }}

    function clearSearchInput() {{
      const inp = document.getElementById('globalSearch');
      inp.value = '';
      document.getElementById('clearSearch').classList.remove('show');
      renderThreadList();
      if (currentView === 'search') openChatList();
    }}

    function onSearchInput() {{
      const q = (document.getElementById('globalSearch').value || '').trim();
      document.getElementById('clearSearch').classList.toggle('show', q.length > 0);
      renderThreadList();
      clearTimeout(searchTimer);
      if (q.length >= 2) searchTimer = setTimeout(() => runGlobalSearch(), 450);
    }}

    function setMobileDetail(on) {{
      document.getElementById('app').classList.toggle('mobile-detail', on);
    }}

    function openChatList() {{
      currentView = 'chat';
      profileFormDirty = false;
      setActiveTab('tabChat');
      setMobileDetail(false);
      if (selectedThread) selectThread(selectedThread.kind, selectedThread.thread, selectedThread.label, false);
      else renderEmptyChat();
    }}

    async function openQueue() {{
      currentView = 'queue';
      profileFormDirty = false;
      setActiveTab('tabQueue');
      setMobileDetail(true);
      await loadActionQueue();
      renderQueueView();
    }}

    function setQueueTab(tab) {{
      queueTab = tab;
      renderQueueView();
    }}

    async function updateTriageItem(msgId, status) {{
      try {{
        await apiPost('/api/triage/update', {{ message_id: msgId, status, reason: 'portal_' + status, actor: 'portal' }});
        lastTriageId = msgId;
        await loadActionQueue();
      }} catch (e) {{
        alert('Không thể cập nhật trạng thái: ' + e.message);
      }}
    }}

    async function undoLastTriage() {{
      if (!lastTriageId) return;
      try {{
        await apiPost('/api/triage/undo', {{ message_id: lastTriageId, actor: 'portal' }});
        lastTriageId = null;
        await loadActionQueue();
      }} catch (e) {{
        alert('Không thể hoàn tác: ' + e.message);
      }}
    }}

    function renderQueueView() {{
      const meList = actionQueue.waiting_for_me || [];
      const themList = actionQueue.waiting_for_them || [];
      const items = queueTab === 'waiting_for_me' ? meList : themList;

      document.getElementById('mainHeader').innerHTML = `
        <div class="head-left">
          <button class="back-btn" onclick="setMobileDetail(false)">${{SVG.back}}<span>Tin nhắn</span></button>
          <div>
            <div class="head-title">Hàng chờ công việc (v3)</div>
            <div class="head-sub">Cần trả lời: ${{meList.length}} · Đang chờ họ: ${{themList.length}}</div>
          </div>
        </div>
        <div class="head-right">
          ${{lastTriageId ? `<button class="btn btn-tinted btn-sm" onclick="undoLastTriage()">Hoàn tác #${{lastTriageId}}</button>` : ''}}
          <button class="icon-btn" onclick="loadActionQueue()" title="Làm mới">${{SVG.refresh}}</button>
        </div>`;

      let rowsHtml = '';
      if (!items.length) {{
        rowsHtml = `<div class="empty" style="padding:48px 20px"><h3>${{queueTab === 'waiting_for_me' ? 'Không còn tin chờ trả lời' : 'Chưa có việc đang chờ phản hồi'}}</h3><p>Hệ thống tự động cập nhật khi bạn trả lời từ iPhone/PC hoặc khi Dot gửi tin.</p></div>`;
      }} else {{
        rowsHtml = '<div class="inset-group">';
        for (const m of items) {{
          const tlabel = m.thread_name || resolveThreadLabel(m.kind, m.thread);
          const slabel = m.sender_name || '';
          const catLbl = m.thread_category && m.thread_category !== 'unknown' ? (CAT_LABELS[m.thread_category] || m.thread_category) : '';
          rowsHtml += `
            <div class="inset-row" style="flex-direction:column;align-items:stretch;gap:8px">
              <div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap">
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                  <span class="row-title" style="cursor:pointer" data-kind="${{esc(m.kind)}}" data-thread="${{esc(m.thread)}}" data-label="${{esc(tlabel)}}" onclick="selectThreadFromEl(this)">${{esc(tlabel)}}</span>
                  ${{slabel && slabel !== tlabel ? `<span class="row-sub" style="margin:0">· ${{esc(slabel)}}</span>` : ''}}
                  ${{m.triage_reason ? `<span class="pill-tag blue">${{esc(m.triage_reason)}}</span>` : ''}}
                  ${{catLbl ? `<span class="pill-tag">${{esc(catLbl)}}</span>` : ''}}
                  ${{m.auto_reply_allowed ? `<span class="pill-tag green">Auto-reply</span>` : ''}}
                </div>
                <span class="t-time">${{esc(shortTime(m.received))}}</span>
              </div>
              <div class="row-sub" style="color:var(--label);margin:0;white-space:pre-wrap">${{esc(m.body || '[' + (m.format || 'tin nhắn') + ']')}}</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button class="btn btn-tinted btn-sm" data-kind="${{esc(m.kind)}}" data-thread="${{esc(m.thread)}}" data-label="${{esc(tlabel)}}" onclick="selectThreadFromEl(this)">Mở hội thoại</button>
                <button class="btn btn-green-tinted btn-sm" onclick="updateTriageItem(${{m.id}}, 'done')">Xong</button>
                ${{queueTab === 'waiting_for_me'
                  ? `<button class="btn btn-red-tinted btn-sm" onclick="updateTriageItem(${{m.id}}, 'ignored')">Bỏ qua</button>`
                  : `<button class="btn btn-tinted btn-sm" onclick="updateTriageItem(${{m.id}}, 'waiting_for_me')">Đưa lại cần trả lời</button>`
                }}
              </div>
            </div>`;
        }}
        rowsHtml += '</div>';
      }}

      document.getElementById('mainContent').innerHTML = `
        <div class="settings-wrap"><div class="settings-inner">
          <div class="segmented" style="margin-bottom:14px">
            <button class="seg-btn ${{queueTab === 'waiting_for_me' ? 'active' : ''}}" onclick="setQueueTab('waiting_for_me')">Cần trả lời (${{meList.length}})</button>
            <button class="seg-btn ${{queueTab === 'waiting_for_them' ? 'active' : ''}}" onclick="setQueueTab('waiting_for_them')">Đang chờ họ (${{themList.length}})</button>
          </div>
          ${{rowsHtml}}
        </div></div>`;
    }}

    function renderEmptyChat() {{
      document.getElementById('mainHeader').innerHTML = `
        <div class="head-left">
          <div><div class="head-title">Zalo Dot</div><div class="head-sub">${{(appState?.inbox?.counts?.total || 0).toLocaleString('vi-VN')}} tin nhắn đã lưu trữ</div></div>
        </div>`;
      document.getElementById('mainContent').innerHTML = `
        <div class="empty">
          <div style="color:var(--label-3)">${{SVG.msg}}</div>
          <h3>Chọn một cuộc trò chuyện</h3>
          <p>Xem mạch tin nhắn, hình ảnh, tệp đính kèm hoặc chuyển sang <b>Cài đặt &amp; Sync</b> để đồng bộ lịch sử và quản lý quyền Dot.</p>
        </div>`;
    }}

    async function selectThread(kind, thread, label, switchMobile = true) {{
      currentView = 'chat';
      profileFormDirty = false;
      selectedThread = {{ kind, thread, label }};
      loadedMessages = [];
      threadTotal = 0;
      threadHasMore = false;
      setActiveTab('tabChat');
      if (switchMobile) setMobileDetail(true);
      renderThreadList();

      const prof = findProfile(kind, thread);
      const profBadge = prof ? `${{CAT_LABELS[prof.category] || prof.category}}${{prof.auto_reply_allowed ? ' · Auto-reply' : ''}}` : '';
      const expUrl = `/messages/export.csv?thread_name=${{encodeURIComponent(label)}}&kind=${{encodeURIComponent(kind)}}`;
      document.getElementById('mainHeader').innerHTML = `
        <div class="head-left">
          <button class="back-btn" onclick="setMobileDetail(false)">${{SVG.back}}<span>Tin nhắn</span></button>
          <div class="avatar" style="width:34px;height:34px;font-size:0.8rem;background:${{avatarGrad(label)}}">${{esc(initials(label))}}</div>
          <div style="min-width:0">
            <div class="head-title">${{esc(label)}}</div>
            <div id="threadSub" class="head-sub">${{kind === 'group' ? 'Nhóm Zalo' : 'Cá nhân'}}${{profBadge ? ' · ' + esc(profBadge) : ''}}</div>
          </div>
        </div>
        <div class="head-right">
          <button class="btn btn-tinted btn-sm" onclick="openControlForThread()" title="Phân loại & quyền Auto-reply cho ID này">Hồ sơ</button>
          <a href="${{expUrl}}" style="text-decoration:none"><button class="icon-btn" title="Xuất CSV">${{SVG.download}}</button></a>
          <button class="icon-btn" onclick="reloadActiveThread()" title="Làm mới">${{SVG.refresh}}</button>
        </div>`;

      const box = document.getElementById('mainContent');
      box.innerHTML = '<div class="empty"><p>Đang tải hội thoại...</p></div>';
      try {{
        const data = await apiGet(`/api/thread?kind=${{encodeURIComponent(kind)}}&thread=${{encodeURIComponent(thread)}}&limit=60&offset=0`);
        loadedMessages = data.messages || [];
        threadTotal = data.total || loadedMessages.length;
        threadHasMore = !!data.has_more;
        const sub = document.getElementById('threadSub');
        if (sub) sub.textContent = `${{kind === 'group' ? 'Nhóm Zalo' : 'Cá nhân'}}${{profBadge ? ' · ' + profBadge : ''}} · ${{threadTotal.toLocaleString('vi-VN')}} tin nhắn`;
        renderBubbles(loadedMessages, kind, true);
      }} catch (e) {{
        box.innerHTML = `<div class="empty"><p>Không tải được tin nhắn (${{esc(e.message)}})</p></div>`;
      }}
    }}

    async function loadOlderMessages() {{
      if (!selectedThread || !threadHasMore) return;
      const btn = document.getElementById('loadMoreBtn');
      if (btn) {{ btn.disabled = true; btn.textContent = 'Đang tải...'; }}
      try {{
        const data = await apiGet(`/api/thread?kind=${{encodeURIComponent(selectedThread.kind)}}&thread=${{encodeURIComponent(selectedThread.thread)}}&limit=80&offset=${{loadedMessages.length}}`);
        loadedMessages = [...(data.messages || []), ...loadedMessages];
        threadHasMore = !!data.has_more;
        renderBubbles(loadedMessages, selectedThread.kind, false);
      }} catch {{}}
    }}

    function fmtBytes(b) {{
      const n = Number(b || 0);
      if (!n) return '';
      if (n < 1024) return n + ' B';
      if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
      return (n / (1024 * 1024)).toFixed(1) + ' MB';
    }}

    function imgFallback(el, label) {{
      const d = document.createElement('div');
      d.className = 'media-pill';
      d.innerHTML = SVG.photo + '<span>' + esc(label) + '</span>';
      el.replaceWith(d);
    }}

    function renderBubbles(msgs, kind, scrollBottom = true) {{
      const box = document.getElementById('mainContent');
      if (!msgs.length) {{
        box.innerHTML = '<div class="empty"><p>Chưa có tin nhắn nào.</p></div>';
        return;
      }}
      let html = '<div class="chat-scroll" id="chatScroll">';
      if (threadHasMore) {{
        html += `<div style="text-align:center;margin-bottom:10px"><button id="loadMoreBtn" class="btn btn-tinted btn-sm" onclick="loadOlderMessages()">Tải thêm tin cũ (${{loadedMessages.length}}/${{threadTotal}})</button></div>`;
      }}
      let lastDate = '';
      let prevSender = '';
      for (let i = 0; i < msgs.length; i++) {{
        const m = msgs[i];
        const next = msgs[i + 1];
        const d = (m.received || '').slice(0, 10);
        if (d && d !== lastDate) {{
          html += `<div class="date-pill">${{esc(d)}}</div>`;
          lastDate = d;
          prevSender = '';
        }}
        const isMe = m.direction === 'outbound' || m.sender_name === 'Tôi' || (appState?.bridge?.verified_account_id && m.sender === appState.bridge.verified_account_id);
        const senderKey = isMe ? '__me__' : (m.sender_name || m.sender || '');
        const isFirstInCluster = senderKey !== prevSender;
        const nextKey = next ? ((next.direction === 'outbound' || next.sender_name === 'Tôi' || (appState?.bridge?.verified_account_id && next.sender === appState.bridge.verified_account_id)) ? '__me__' : (next.sender_name || next.sender || '')) : '';
        const isLastInCluster = !next || nextKey !== senderKey || (next.received || '').slice(0, 10) !== d;
        prevSender = senderKey;

        const meta = m.attachment_meta || {{}};
        const hasRemote = Boolean(meta.has_href || meta.has_thumb);
        const canFetch = Boolean(m.has_media_file || hasRemote);
        let inner = '';
        if (m.body) inner += `<div>${{esc(m.body)}}</div>`;

        if (m.format === 'image' && canFetch) {{
          inner += `<img class="chat-img" loading="lazy" src="/messages/media/${{m.id}}" alt="Hình ảnh" onclick="openLightbox('/messages/media/${{m.id}}')" onerror="imgFallback(this,'Hình ảnh đã hết hạn trên Zalo')">`;
          if (meta.caption || meta.description) inner += `<div style="margin-top:4px;font-size:0.84rem;opacity:0.9">${{esc(meta.caption || meta.description)}}</div>`;
        }} else if (m.format === 'file' && meta.sync_msg_type === 15 && !meta.file_name && !meta.file_ext) {{
          const title = meta.title || 'Thông báo từ Zalo';
          const desc = meta.description || '';
          inner += `<div style="font-weight:600;font-size:0.88rem">${{esc(title)}}</div>`;
          if (desc) inner += `<div style="font-size:0.82rem;opacity:0.8;margin-top:3px">${{esc(desc)}}</div>`;
        }} else if (m.format === 'file') {{
          const fn = meta.file_name || meta.title || ('Tệp #' + m.id);
          const ext = (meta.file_ext || (fn.includes('.') ? fn.split('.').pop() : 'FILE')).slice(0, 5);
          const sz = fmtBytes(meta.file_size);
          const sub = [ext.toUpperCase(), sz, canFetch ? 'Bấm để mở' : 'Không có link tải'].filter(Boolean).join(' · ');
          if (meta.has_thumb && !meta.has_href) {{
            inner += `<img class="chat-img" loading="lazy" src="/messages/media/${{m.id}}" alt="Xem trước tệp" onclick="openLightbox('/messages/media/${{m.id}}')" onerror="this.remove()" style="margin-bottom:6px">`;
          }}
          if (canFetch) {{
            inner += `<a class="file-card" href="/messages/media/${{m.id}}" target="_blank"><div class="file-icon">${{esc(ext)}}</div><div class="file-meta"><div class="file-name">${{esc(fn)}}</div><div class="file-sub">${{esc(sub)}}</div></div></a>`;
          }} else {{
            inner += `<div class="file-card"><div class="file-icon">${{esc(ext)}}</div><div class="file-meta"><div class="file-name">${{esc(fn)}}</div><div class="file-sub">${{esc(sub)}}</div></div></div>`;
          }}
        }} else if (m.format === 'video') {{
          if (canFetch) {{
            inner += `<img class="chat-img" loading="lazy" src="/messages/media/${{m.id}}" alt="Video" onclick="openLightbox('/messages/media/${{m.id}}')" onerror="imgFallback(this,'Video đã hết hạn trên Zalo')">`;
          }}
          const dur = meta.duration_ms ? Math.round(meta.duration_ms / 1000) + 's' : '';
          inner += `<div class="media-pill" style="margin-top:4px">${{SVG.video}}<span>Video${{dur ? ' · ' + dur : ''}}</span></div>`;
        }} else if (m.format === 'voice') {{
          if (canFetch) {{
            inner += `<audio controls preload="none" src="/messages/media/${{m.id}}" style="max-width:240px;height:36px"></audio>`;
          }} else {{
            inner += `<div class="media-pill">${{SVG.mic}}<span>Tin nhắn thoại</span></div>`;
          }}
        }} else if (m.has_media_file && (m.media_mime || '').startsWith('image/')) {{
          inner += `<img class="chat-img" loading="lazy" src="/messages/media/${{m.id}}" alt="Ảnh" onclick="openLightbox('/messages/media/${{m.id}}')">`;
        }} else if (!m.body) {{
          const niceText = meta.caption || (meta.description ? `${{meta.description}}${{meta.duration_ms ? ' (' + meta.duration_ms + 's)' : ''}}` : '') || meta.title || '';
          const map = {{
            sticker: [SVG.photo, 'Nhãn dán'],
            image: [SVG.photo, 'Hình ảnh'],
            unknown: [SVG.file, niceText || 'Tin hệ thống']
          }};
          const [ico, lbl] = map[m.format] || [SVG.file, niceText || m.format];
          inner += `<div class="media-pill">${{ico}}<span>${{esc(lbl)}}</span></div>`;
        }}
        html += `
          <div class="msg-group ${{isMe ? 'me' : 'other'}} ${{isFirstInCluster ? 'spaced' : ''}}">
            ${{(!isMe && kind === 'group' && isFirstInCluster) ? `<div class="msg-sender">${{esc(m.sender_name || 'Thành viên')}}</div>` : ''}}
            <div class="bubble">${{inner}}</div>
            ${{isLastInCluster ? `<div class="msg-time">${{esc((m.received || '').slice(11, 16))}}</div>` : ''}}
          </div>`;
      }}
      html += '</div>';
      box.innerHTML = html;
      const sc = document.getElementById('chatScroll');
      if (sc && scrollBottom) sc.scrollTop = sc.scrollHeight;
    }}

    async function runGlobalSearch() {{
      const q = (document.getElementById('globalSearch').value || '').trim();
      if (!q) return;
      currentView = 'search';
      setMobileDetail(true);
      document.getElementById('mainHeader').innerHTML = `
        <div class="head-left">
          <button class="back-btn" onclick="setMobileDetail(false)">${{SVG.back}}<span>Tin nhắn</span></button>
          <div><div class="head-title">Kết quả cho &ldquo;${{esc(q)}}&rdquo;</div><div id="searchSub" class="head-sub">Đang tìm...</div></div>
        </div>
        <div class="head-right">
          <a href="/messages/export.csv?q=${{encodeURIComponent(q)}}" style="text-decoration:none"><button class="icon-btn" title="Xuất CSV">${{SVG.download}}</button></a>
        </div>`;
      const box = document.getElementById('mainContent');
      box.innerHTML = '<div class="empty"><p>Đang tìm kiếm...</p></div>';
      try {{
        const items = await apiGet(`/api/search?q=${{encodeURIComponent(q)}}&limit=100`);
        const sub = document.getElementById('searchSub');
        if (sub) sub.textContent = `${{items.length}} kết quả${{items.length >= 100 ? ' (hiển thị 100 mới nhất)' : ''}}`;
        if (!items.length) {{
          box.innerHTML = '<div class="empty"><h3>Không tìm thấy kết quả</h3><p>Thử từ khóa khác hoặc đồng bộ lại lịch sử trong Cài đặt.</p></div>';
          return;
        }}
        let html = '<div class="settings-wrap"><div class="settings-inner"><div class="inset-group">';
        for (const m of items) {{
          const tlabel = m.thread_name || (m.kind === 'group' ? 'Nhóm Zalo' : 'Người dùng Zalo');
          const slabel = m.sender_name || '';
          html += `
            <div class="inset-row" style="cursor:pointer" data-kind="${{esc(m.kind)}}" data-thread="${{esc(m.thread)}}" data-label="${{esc(tlabel)}}" onclick="selectThreadFromEl(this)">
              <div class="row-main">
                <div style="display:flex;justify-content:space-between;gap:8px;align-items:baseline">
                  <span class="row-title">${{esc(tlabel)}}${{slabel && slabel !== tlabel ? ' · ' + esc(slabel) : ''}}</span>
                  <span class="t-time">${{esc(shortTime(m.received))}}</span>
                </div>
                <div class="row-sub" style="color:var(--label);margin-top:4px;white-space:pre-wrap">${{esc(m.body || '[' + m.format + ']')}}</div>
              </div>
            </div>`;
        }}
        html += '</div></div></div>';
        box.innerHTML = html;
      }} catch (e) {{
        box.innerHTML = `<div class="empty"><p>Lỗi tìm kiếm: ${{esc(e.message)}}</p></div>`;
      }}
    }}

    function openLightbox(src) {{
      document.getElementById('lightboxImg').src = src;
      document.getElementById('lightbox').classList.add('open');
    }}
    function closeLightbox() {{
      document.getElementById('lightbox').classList.remove('open');
    }}

    async function openControl() {{
      currentView = 'control';
      profileFormDirty = false;
      setActiveTab('tabCtrl');
      setMobileDetail(true);
      await loadThreadProfiles();
      renderControlView();
    }}

    async function openControlForThread() {{
      await openControl();
      if (selectedThread) {{
        const sel = document.getElementById('profThreadSelect');
        const key = selectedThread.kind + ':' + selectedThread.thread;
        if (sel) {{
          if (!Array.from(sel.options).some(o => o.value === key)) {{
            const opt = document.createElement('option');
            opt.value = key;
            opt.textContent = `${{selectedThread.label || selectedThread.thread}} (${{selectedThread.kind === 'group' ? 'Nhóm' : 'Cá nhân'}} · ${{selectedThread.thread}})`;
            sel.appendChild(opt);
          }}
          sel.value = key;
          onSelectProfileThread();
        }}
        const sec = document.getElementById('profilesSection');
        if (sec) sec.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
      }}
    }}

    function onSelectProfileThread() {{
      const sel = document.getElementById('profThreadSelect');
      if (!sel || !sel.value) {{
        profileFormDirty = false;
        return;
      }}
      profileFormDirty = true;
      const idx = sel.value.indexOf(':');
      const kind = sel.value.slice(0, idx);
      const thread = sel.value.slice(idx + 1);
      const existing = findProfile(kind, thread);
      const catEl = document.getElementById('profCatSelect');
      const noteEl = document.getElementById('profNotesInput');
      const autoEl = document.getElementById('profAutoToggle');
      if (catEl) catEl.value = existing ? existing.category : 'unknown';
      if (noteEl) noteEl.value = existing ? (existing.notes || '') : '';
      if (autoEl) autoEl.checked = Boolean(existing && existing.auto_reply_allowed);
    }}

    async function saveProfileForm() {{
      const sel = document.getElementById('profThreadSelect');
      if (!sel || !sel.value) return alert('Hãy chọn một hội thoại trước.');
      const idx = sel.value.indexOf(':');
      const kind = sel.value.slice(0, idx);
      const thread = sel.value.slice(idx + 1);
      const category = document.getElementById('profCatSelect').value;
      const notes = document.getElementById('profNotesInput').value.trim();
      const auto_reply_allowed = document.getElementById('profAutoToggle').checked;
      profileFormDirty = false;
      await saveThreadProfile(kind, thread, category, notes, auto_reply_allowed);
    }}

    async function saveThreadProfile(kind, thread, category, notes, auto_reply_allowed) {{
      try {{
        await apiPost('/api/thread-profiles', {{ kind, thread, category, notes: notes || '', auto_reply_allowed: !!auto_reply_allowed }});
        await loadThreadProfiles();
        await loadActionQueue();
      }} catch (e) {{
        alert('Không thể lưu hồ sơ hội thoại: ' + e.message);
      }}
    }}

    function onProfileRowChange(el) {{
      const row = el.closest('.prof-row');
      if (!row) return;
      const kind = row.dataset.kind;
      const thread = row.dataset.thread;
      const existing = findProfile(kind, thread) || {{}};
      const cat = row.querySelector('.prof-cat-sel').value;
      const autoOn = row.querySelector('.prof-auto-chk').checked;
      saveThreadProfile(kind, thread, cat, existing.notes || '', autoOn);
    }}

    function renderControlView() {{
      const prevWrap = document.querySelector('#mainContent .settings-wrap');
      const prevScroll = prevWrap ? prevWrap.scrollTop : 0;
      const b = appState?.bridge || {{}};
      const inb = appState?.inbox || {{}};
      const counts = inb.counts || {{}};
      const sync = b.sync || {{}};
      const allowAll = !!inb.allow_all_threads;
      const sendOn = !!inb.send_enabled;
      const syncBusy = ['waiting_phone_confirm','syncing','storing'].includes(sync.phase);
      const pct = sync.total_conversations > 0 ? Math.min(100, Math.round((sync.conversations / sync.total_conversations) * 100)) : (sync.phase === 'completed' ? 100 : (syncBusy ? 15 : 0));

      document.getElementById('mainHeader').innerHTML = `
        <div class="head-left">
          <button class="back-btn" onclick="setMobileDetail(false)">${{SVG.back}}<span>Tin nhắn</span></button>
          <div><div class="head-title">Cài đặt &amp; Đồng bộ</div><div class="head-sub">${{esc(OWNER)}}</div></div>
        </div>
        <div class="head-right">
          <button class="icon-btn" onclick="refreshState();loadThreads()" title="Làm mới">${{SVG.refresh}}</button>
        </div>`;

      let qrCard = '';
      if (b.qr_active) {{
        qrCard = `
          <div class="sec-title">Xác thực QR</div>
          <div class="inset-group" style="padding:20px;text-align:center">
            <div class="row-title" style="margin-bottom:6px">Quét mã QR bằng Zalo trên điện thoại</div>
            <div class="row-sub" style="margin-bottom:14px">Mã ngắn hạn, tự hủy lúc ${{esc((b.qr_expires_at || '').slice(11, 19))}}</div>
            <img src="/connect/qr?t=${{Date.now()}}" alt="Zalo QR" style="max-width:220px;border-radius:14px;background:#fff;padding:10px;border:0.5px solid var(--sep)">
            <div style="margin-top:14px"><button class="btn btn-red-tinted" onclick="doAction('/api/connect/cancel')">Hủy mã QR</button></div>
          </div>`;
      }} else if (b.phase === 'pending_id_confirmation' && b.pending_account_id) {{
        qrCard = `
          <div class="sec-title">Xác nhận tài khoản</div>
          <div class="inset-group" style="padding:16px">
            <div class="row-title">Xác nhận UID Zalo vừa quét</div>
            <div class="row-sub" style="margin:6px 0 14px">UID số: <span class="mono-chip">${{esc(b.pending_account_id)}}</span></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-blue" onclick="doAction('/api/connect/confirm', {{account_id: '${{esc(b.pending_account_id)}}'}})">Xác nhận &amp; Bật nhận tin</button>
              <button class="btn btn-red-tinted" onclick="doAction('/api/connect/forbid', {{account_id: '${{esc(b.pending_account_id)}}'}})">Chặn ID này</button>
            </div>
          </div>`;
      }}

      document.getElementById('mainContent').innerHTML = `
        <div class="settings-wrap"><div class="settings-inner">
          ${{qrCard}}

          <div class="sec-title">Tài khoản Zalo</div>
          <div class="inset-group">
            <div class="inset-row">
              <div class="row-main">
                <div class="row-title">Trạng thái kết nối</div>
                <div class="row-sub">${{esc(phaseLabel(b.phase))}}</div>
              </div>
              <span class="mono-chip">${{esc(b.verified_account_id || 'Chưa kết nối')}}</span>
            </div>
            <div class="inset-row">
              <div class="row-main">
                <div class="row-title">Quản lý phiên</div>
                <div class="row-sub">Phiên tự lưu an toàn qua khởi động lại</div>
              </div>
              <div style="display:flex;gap:8px">
                <button class="btn btn-tinted btn-sm" onclick="doAction('/api/connect/start')">Quét QR</button>
                <button class="btn btn-red-tinted btn-sm" onclick="doAction('/api/connect/disconnect')">Ngắt</button>
              </div>
            </div>
          </div>

          <div class="sec-title">Quyền điều khiển của Dot</div>
          <div class="inset-group">
            <div class="inset-row">
              <div class="row-main">
                <div class="row-title">Đọc tất cả hội thoại</div>
                <div class="row-sub">Đã lưu ${{(counts.total || 0).toLocaleString('vi-VN')}} tin nhắn · ${{counts.media_files || 0}} tệp media</div>
              </div>
              <label class="ios-switch">
                <input type="checkbox" ${{allowAll ? 'checked' : ''}} onchange="doAction('/api/policy', {{allow_all_threads: this.checked}})">
                <span class="ios-slider"></span>
              </label>
            </div>
            <div class="inset-row">
              <div class="row-main">
                <div class="row-title">Cho phép Dot gửi tin nhắn &amp; ảnh</div>
                <div class="row-sub">Kill Switch — gạt tắt để khóa gửi tức thì trên toàn hệ thống</div>
              </div>
              <label class="ios-switch">
                <input type="checkbox" ${{sendOn ? 'checked' : ''}} onchange="doAction('/api/policy', {{send_enabled: this.checked}})">
                <span class="ios-slider"></span>
              </label>
            </div>
          </div>

          <div class="sec-title">Đồng bộ lịch sử từ điện thoại (Sync v2)</div>
          <div class="inset-group">
            <div class="inset-row" style="flex-direction:column;align-items:stretch;gap:10px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
                <div>
                  <div class="row-title">${{esc(sync.phase === 'paused' ? 'Đã tạm dừng (đã lưu mốc)' : syncLabel(sync.phase))}} ${{sync.total_conversations ? '(' + pct + '%)' : ''}}</div>
                  <div class="row-sub">Hội thoại: <b>${{(sync.conversations || 0).toLocaleString('vi-VN')}}/${{(sync.total_conversations || 0).toLocaleString('vi-VN')}}</b> · Đã lưu mới: <b>${{(sync.messages_stored || 0).toLocaleString('vi-VN')}}</b> · Mốc đã nhớ: ${{(sync.watermarked_conversations || 0).toLocaleString('vi-VN')}} chat</div>
                  <div class="row-sub" style="margin-top:2px">${{sync.speed_msgs_per_sec ? 'Tốc độ: ' + sync.speed_msgs_per_sec.toLocaleString('vi-VN') + ' tin/s' : ''}}${{sync.eta_seconds != null && syncBusy ? ' · Còn lại: ~' + (sync.eta_seconds >= 60 ? Math.floor(sync.eta_seconds/60) + 'p ' + (sync.eta_seconds%60) + 's' : sync.eta_seconds + 's') : ''}}${{sync.skipped_up_to_date ? ' · Bỏ qua đã đủ: ' + sync.skipped_up_to_date : ''}}${{sync.delta_conversations ? ' · Delta mới: ' + sync.delta_conversations : ''}}${{sync.retries ? ' · Tự hồi phục: ' + sync.retries : ''}}</div>
                  ${{sync.last_error ? `<div class="row-sub" style="color:#ff9f0a;margin-top:4px">${{esc(sync.last_error)}}</div>` : ''}}
                </div>
                <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                  <select id="syncDays" class="apple-select" ${{syncBusy ? 'disabled' : ''}}>
                    <option value="0" selected>Tất cả</option>
                    <option value="14">14 ngày</option>
                    <option value="30">30 ngày</option>
                    <option value="90">90 ngày</option>
                  </select>
                  ${{syncBusy
                    ? `<button class="btn btn-red-tinted btn-sm" onclick="doAction('/api/sync/cancel')">Tạm dừng</button>`
                    : `<button class="btn btn-blue btn-sm" onclick="doAction('/api/sync/start', {{days: Number(document.getElementById('syncDays').value)}})">${{(sync.watermarked_conversations || 0) > 0 ? 'Tiếp tục đồng bộ' : 'Đồng bộ ngay'}}</button>`
                  }}
                  ${{!syncBusy && (sync.watermarked_conversations || 0) > 0
                    ? `<button class="btn btn-tinted btn-sm" onclick="if(confirm('Đặt lại mốc đồng bộ để quét lại từ đầu? (Tin đã lưu trong DB không bị xóa)')) doAction('/api/sync/reset')">Đặt lại mốc</button>`
                    : ''
                  }}
                </div>
              </div>
              <div class="prog-track"><div class="prog-fill" style="width:${{pct}}%"></div></div>
            </div>
          </div>
          <div class="sec-foot">Sync v2 tự động kéo từng đợt nhỏ (10 hội thoại, tự hạ xuống 5→2 nếu gặp hội thoại lớn), lưu thẳng vào SQLite sau mỗi đợt và tự nhớ mốc từng hội thoại — bỏ qua chat đã đủ, chỉ kéo tin delta mới.</div>

          <div id="profilesSection" class="sec-title">Hồ sơ hội thoại &amp; Auto-reply (Khóa theo ID)</div>
          <div class="inset-group">
            <div class="inset-row" style="flex-direction:column;align-items:stretch;gap:10px">
              <div class="row-title">Thêm / Cập nhật phân loại hội thoại</div>
              <select id="profThreadSelect" class="apple-select" onchange="onSelectProfileThread()">
                <option value="">-- Chọn hội thoại theo ID --</option>
                ${{threads.map(t => `<option value="${{esc(t.kind + ':' + t.thread)}}">${{esc((t.thread_name || t.thread) + ' (' + (t.kind === 'group' ? 'Nhóm' : 'Cá nhân') + ' · ' + t.thread + ')')}}</option>`).join('')}}
              </select>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                <select id="profCatSelect" class="apple-select" onchange="profileFormDirty=true">
                  ${{Object.entries(CAT_LABELS).map(([k, v]) => `<option value="${{k}}">${{esc(v)}}</option>`).join('')}}
                </select>
                <label style="display:inline-flex;align-items:center;gap:8px;font-size:0.84rem;color:var(--label-2)">
                  <span>Cho phép Auto-reply (ID-locked)</span>
                  <span class="ios-switch"><input id="profAutoToggle" type="checkbox" onchange="profileFormDirty=true"><span class="ios-slider"></span></span>
                </label>
              </div>
              <div style="display:flex;gap:8px;align-items:center">
                <input id="profNotesInput" class="apple-input" type="text" placeholder="Ghi chú văn phong / mối quan hệ (tùy chọn)" oninput="profileFormDirty=true">
                <button class="btn btn-blue btn-sm" style="white-space:nowrap" onclick="saveProfileForm()">Lưu hồ sơ</button>
              </div>
            </div>
            ${{threadProfiles.length
              ? threadProfiles.map(p => {{
                  const lbl = resolveThreadLabel(p.kind, p.thread);
                  const autoOn = !!p.auto_reply_allowed;
                  return `
                    <div class="inset-row prof-row" style="flex-wrap:wrap" data-kind="${{esc(p.kind)}}" data-thread="${{esc(p.thread)}}">
                      <div class="row-main">
                        <div class="row-title">${{esc(lbl)}} <span class="mono-chip">${{esc(p.kind)}}:${{esc(p.thread)}}</span></div>
                        <div class="row-sub">${{p.notes ? esc(p.notes) : 'Chưa có ghi chú'}}</div>
                      </div>
                      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
                        <select class="apple-select prof-cat-sel" onchange="onProfileRowChange(this)">
                          ${{Object.entries(CAT_LABELS).map(([k, v]) => `<option value="${{k}}" ${{p.category === k ? 'selected' : ''}}>${{esc(v)}}</option>`).join('')}}
                        </select>
                        <label class="ios-switch" title="Bật/tắt Auto-reply khóa theo ID">
                          <input class="prof-auto-chk" type="checkbox" ${{autoOn ? 'checked' : ''}} onchange="onProfileRowChange(this)">
                          <span class="ios-slider"></span>
                        </label>
                      </div>
                    </div>`;
                }}).join('')
              : `<div class="inset-row"><div class="row-sub">Chưa có hồ sơ hội thoại nào. Chọn một hội thoại ở trên để phân loại mối quan hệ cho Dot.</div></div>`
            }}
          </div>
          <div class="sec-foot">Cờ Auto-reply luôn khóa cứng theo cặp (kind, thread ID), tuyệt đối không khớp theo tên hiển thị để tránh nhầm người trùng tên.</div>
        </div></div>`;
      const nextWrap = document.querySelector('#mainContent .settings-wrap');
      if (nextWrap && prevScroll) nextWrap.scrollTop = prevScroll;
    }}

    async function doAction(url, body = {{}}) {{
      try {{
        await apiPost(url, body);
        await refreshState();
        await loadThreads();
      }} catch (e) {{
        alert('Không thể thực hiện: ' + e.message);
      }}
    }}

    (async () => {{
      await refreshState();
      await loadThreads();
      await Promise.all([loadActionQueue(), loadThreadProfiles()]);
      if (currentView === 'control') openControl();
      else if (currentView === 'queue') openQueue();
      else renderEmptyChat();
      setInterval(async () => {{
        await refreshState();
        await loadActionQueue();
        const b = appState?.bridge || {{}};
        const busy = ['qr_starting','qr_pending','qr_scanned'].includes(b.phase) || ['waiting_phone_confirm','syncing','storing'].includes(b.sync?.phase);
        if (busy) await loadThreads();
      }}, 3500);
    }})();
  </script>
</body>
</html>"""



def _fmt_size(n):
    try:
        n = int(n)
    except Exception:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024.0
    return ""


def render_media_viewer(data):
    mid = int(data.get("id") or 0)
    fmt = (data.get("format") or "").lower()
    mime = (data.get("mime_type") or "application/octet-stream").lower()
    meta = data.get("attachment_meta") if isinstance(data.get("attachment_meta"), dict) else {}
    raw_name = meta.get("file_name") or meta.get("title") or data.get("filename") or f"media_{mid}"
    fname = html.escape(str(raw_name))
    thread = html.escape(str(data.get("thread_name") or ""))
    sender = html.escape(str(data.get("sender_name") or ""))
    received = html.escape(str(data.get("received") or ""))
    body = str(data.get("body") or "").strip()
    caption = str(meta.get("caption") or meta.get("description") or "").strip()
    note_text = caption or (body if body and not body.startswith("[") else "")
    size_str = _fmt_size(data.get("size_bytes") or 0)
    extracted = str(data.get("extracted_text") or "").strip()
    is_preview = bool(data.get("is_preview"))
    inline_url = f"/messages/media/{mid}?inline=1"
    dl_url = f"/messages/media/{mid}?dl=1"

    ext = Path(str(raw_name)).suffix.lower()
    is_img = mime.startswith("image/") or (fmt == "image" and not mime.startswith("application/"))
    is_vid = mime.startswith("video/") or ext in (".mp4", ".mov", ".webm", ".m4v") or (fmt == "video" and not is_preview and not mime.startswith("image/"))
    is_aud = mime.startswith("audio/") or ext in (".mp3", ".m4a", ".aac", ".wav", ".ogg") or fmt == "voice"
    is_pdf = mime == "application/pdf" or ext == ".pdf"

    if is_img:
        stage = (
            f'<div class="img-wrap"><img id="vimg" src="{inline_url}" alt="{fname}" '
            f'onclick="this.classList.toggle(\'zoom\')"></div>'
            f'<div class="hint">Click image to zoom / reset</div>'
        )
    elif is_vid:
        stage = (
            f'<video class="player" controls playsinline preload="metadata" src="{inline_url}">'
            f'Browser does not support inline video playback.</video>'
        )
    elif is_aud:
        tr_html = (
            f'<div class="doc-box"><div class="doc-head"><span>Transcript</span>'
            f'<button class="btn" onclick="copyDoc()">Copy</button></div>'
            f'<pre id="docText">{html.escape(extracted)}</pre></div>'
            if extracted
            else ""
        )
        stage = (
            f'<div class="audio-card"><div class="audio-title">{fname}</div>'
            f'<audio controls preload="metadata" src="{inline_url}" style="width:100%"></audio></div>{tr_html}'
        )
    elif is_pdf:
        stage = (
            f'<iframe class="pdf-frame" src="{inline_url}" title="{fname}"></iframe>'
            f'<div class="hint">If mobile browser hides embedded PDF, tap '
            f'<a href="{inline_url}" target="_blank" style="color:#0a84ff">Open directly</a>.</div>'
        )
    elif extracted:
        stage = (
            f'<div class="doc-box"><div class="doc-head"><span>{fname} ({html.escape(size_str)})</span>'
            f'<button class="btn" onclick="copyDoc()">Copy</button></div>'
            f'<pre id="docText">{html.escape(extracted)}</pre></div>'
        )
    else:
        badge = html.escape((ext.lstrip(".") or fmt or "FILE").upper()[:6])
        stage = (
            f'<div class="file-box"><div class="file-icon">{badge}</div>'
            f'<div class="file-title">{fname}</div>'
            f'<div class="file-sub">{html.escape(mime)} · {html.escape(size_str)}</div>'
            f'<a class="btn primary" href="{dl_url}">Download file</a></div>'
        )

    warn_html = (
        '<div class="warn">Showing preview thumbnail only (original media expired on Zalo).</div>'
        if is_preview
        else ""
    )
    cap_html = f'<div class="caption">{html.escape(note_text)}</div>' if note_text else ""
    meta_line = " · ".join(x for x in [thread, sender, received, size_str] if x)

    return f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <title>{fname} - Zalo Dot</title>
  <style>
    :root {{ color-scheme: light dark; --bg:#0b0b0c; --card:#18181b; --bd:rgba(255,255,255,.12); --fg:#f4f4f5; --muted:#a1a1aa; --accent:#0a84ff; }}
    @media (prefers-color-scheme: light) {{ :root {{ --bg:#f5f5f7; --card:#ffffff; --bd:rgba(0,0,0,.1); --fg:#111827; --muted:#6b7280; }} }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text",system-ui,sans-serif; background:var(--bg); color:var(--fg); min-height:100dvh; display:flex; flex-direction:column; }}
    header {{ position:sticky; top:0; z-index:10; display:flex; align-items:center; justify-content:space-between; gap:12px; padding:12px 16px; background:var(--card); border-bottom:1px solid var(--bd); }}
    .meta {{ min-width:0; }}
    .title {{ font-weight:600; font-size:0.95rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .sub {{ font-size:0.78rem; color:var(--muted); margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .actions {{ display:flex; gap:8px; flex-shrink:0; }}
    .btn {{ display:inline-flex; align-items:center; gap:6px; padding:7px 12px; border-radius:9px; border:1px solid var(--bd); background:transparent; color:var(--fg); text-decoration:none; font-size:0.84rem; font-weight:500; cursor:pointer; }}
    .btn.primary {{ background:var(--accent); border-color:var(--accent); color:#fff; }}
    main {{ flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:16px; gap:12px; }}
    .img-wrap {{ max-width:100%; overflow:auto; text-align:center; }}
    #vimg {{ max-width:100%; max-height:80dvh; border-radius:12px; cursor:zoom-in; transition:transform .15s ease; box-shadow:0 8px 30px rgba(0,0,0,.28); }}
    #vimg.zoom {{ max-width:none; max-height:none; cursor:zoom-out; }}
    .player {{ width:100%; max-width:960px; max-height:80dvh; border-radius:12px; background:#000; }}
    .pdf-frame {{ width:100%; max-width:1040px; height:82dvh; border:1px solid var(--bd); border-radius:12px; background:#fff; }}
    .audio-card, .file-box {{ width:100%; max-width:520px; padding:20px; border-radius:14px; background:var(--card); border:1px solid var(--bd); text-align:center; }}
    .audio-title, .file-title {{ font-weight:600; margin-bottom:10px; word-break:break-word; }}
    .file-icon {{ display:inline-flex; align-items:center; justify-content:center; width:56px; height:56px; border-radius:14px; background:rgba(10,132,255,.15); color:var(--accent); font-weight:700; margin-bottom:12px; }}
    .file-sub {{ font-size:0.82rem; color:var(--muted); margin-bottom:14px; }}
    .doc-box {{ width:100%; max-width:900px; border-radius:14px; background:var(--card); border:1px solid var(--bd); overflow:hidden; }}
    .doc-head {{ display:flex; align-items:center; justify-content:space-between; padding:10px 14px; border-bottom:1px solid var(--bd); font-size:0.84rem; color:var(--muted); }}
    pre {{ margin:0; padding:16px; max-height:74dvh; overflow:auto; white-space:pre-wrap; word-break:break-word; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:0.86rem; line-height:1.55; }}
    .caption {{ width:100%; max-width:900px; padding:12px 14px; border-radius:12px; background:var(--card); border:1px solid var(--bd); font-size:0.9rem; white-space:pre-wrap; }}
    .warn {{ width:100%; max-width:900px; padding:10px 14px; border-radius:10px; background:rgba(245,158,11,.15); color:#f59e0b; font-size:0.84rem; }}
    .hint {{ font-size:0.78rem; color:var(--muted); }}
  </style>
</head>
<body>
  <header>
    <div class="meta">
      <div class="title">{fname}</div>
      <div class="sub">{meta_line}</div>
    </div>
    <div class="actions">
      <a class="btn" href="{inline_url}" target="_blank">Open raw</a>
      <a class="btn primary" href="{dl_url}">Download</a>
    </div>
  </header>
  <main>
    {warn_html}
    {stage}
    {cap_html}
  </main>
  <script>
    function copyDoc(){{ const el=document.getElementById('docText'); if(!el) return; navigator.clipboard.writeText(el.innerText); }}
  </script>
</body>
</html>"""


class BackendHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def verify_internal(self):
        sec = self.headers.get("X-Internal-Secret", "")
        login = self.headers.get("Tailscale-User-Login", "")
        return hmac.compare_digest(sec, INTERNAL_SECRET) and hmac.compare_digest(login, OWNER_LOGIN)

    def send_raw(self, status, ctype, data, extra_headers=None, cache="no-store, no-cache, must-revalidate, private"):
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", cache)
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", (
                "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
                "img-src 'self' data:; media-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            ))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def read_json_or_form(self):
        size = int(self.headers.get("Content-Length", "0"))
        if size <= 0 or size > 16384:
            return {}
        raw = self.rfile.read(size).decode("utf-8", errors="ignore")
        if "application/json" in (self.headers.get("Content-Type") or ""):
            try:
                body = json.loads(raw)
                return body if isinstance(body, dict) else {}
            except (ValueError, RecursionError):
                return {}
        parsed = parse_qs(raw)
        return {k: v[0] for k, v in parsed.items() if v}

    def verify_csrf(self, body_dict):
        tok = self.headers.get("X-CSRF-Token") or body_dict.get("csrf", "")
        return hmac.compare_digest(str(tok), CSRF_TOKEN)

    def do_GET(self):
        if not self.verify_internal():
            self.send_raw(403, "text/plain; charset=utf-8", b"Forbidden")
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/manifest.json":
            self.send_raw(200, "application/manifest+json; charset=utf-8", MANIFEST_JSON.encode("utf-8"))
            return
        if path == "/icon.svg":
            self.send_raw(200, "image/svg+xml; charset=utf-8", ICON_SVG.encode("utf-8"))
            return
        if path == "/sw.js":
            self.send_raw(200, "application/javascript; charset=utf-8", SW_JS.encode("utf-8"))
            return
        if path == "/health":
            self.send_raw(200, "application/json", json.dumps({"status": "ok", "owner": OWNER_LOGIN}).encode())
            return
        if path == "/connect/qr":
            st, ct, body = local_request(BRIDGE_PORT, "GET", "/qr/image", BRIDGE_CONTROL_TOKEN)
            self.send_raw(st, ct, body)
            return

        if path == "/api/state":
            try:
                _, _, b_raw = local_request(BRIDGE_PORT, "GET", "/status", BRIDGE_CONTROL_TOKEN)
                bridge_st = json.loads(b_raw.decode("utf-8"))
            except Exception:
                bridge_st = {"phase": "bridge_unavailable"}
            try:
                _, _, i_raw = local_request(INBOX_PORT, "GET", "/status", INBOX_REVIEW_TOKEN)
                inbox_st = json.loads(i_raw.decode("utf-8"))
            except Exception:
                inbox_st = {}
            self.send_raw(200, "application/json; charset=utf-8", json.dumps({"bridge": bridge_st, "inbox": inbox_st}, ensure_ascii=False).encode("utf-8"))
            return

        if path == "/api/threads":
            limit = qs.get("limit", ["200"])[0]
            st, ct, body = local_request(INBOX_PORT, "GET", f"/threads?limit={quote(limit)}", INBOX_REVIEW_TOKEN)
            self.send_raw(st, ct, body)
            return

        if path == "/api/thread":
            kind = qs.get("kind", ["direct"])[0]
            thread = qs.get("thread", [""])[0]
            limit = qs.get("limit", ["60"])[0]
            offset = qs.get("offset", ["0"])[0]
            st, ct, body = local_request(INBOX_PORT, "GET", f"/thread/{quote(kind)}/{quote(thread, safe='')}?limit={quote(limit)}&offset={quote(offset)}", INBOX_REVIEW_TOKEN)
            self.send_raw(st, ct, body)
            return

        if path == "/api/search":
            sparams = {}
            for k in ("q", "thread_name", "kind", "limit"):
                v = (qs.get(k, [""])[0] or "").strip()
                if v:
                    sparams[k] = v
            st, ct, body = local_request(INBOX_PORT, "GET", f"/search?{urlencode(sparams)}", INBOX_REVIEW_TOKEN)
            self.send_raw(st, ct, body)
            return

        if path == "/api/action-queue":
            status_f = (qs.get("status", ["all"])[0] or "all").strip()
            limit = (qs.get("limit", ["50"])[0] or "50").strip()
            st, ct, body = local_request(INBOX_PORT, "GET", f"/action-queue?status={quote(status_f)}&limit={quote(limit)}", INBOX_REVIEW_TOKEN)
            self.send_raw(st, ct, body)
            return

        if path == "/api/thread-profiles":
            st, ct, body = local_request(INBOX_PORT, "GET", "/thread-profiles", INBOX_REVIEW_TOKEN)
            self.send_raw(st, ct, body)
            return

        if path == "/messages/export.csv":
            sparams = {"limit": "100"}
            for k in ("q", "thread_name", "kind"):
                v = (qs.get(k, [""])[0] or "").strip()
                if v:
                    sparams[k] = v
            _, _, s_raw = local_request(INBOX_PORT, "GET", f"/search?{urlencode(sparams)}", INBOX_REVIEW_TOKEN)
            items = json.loads(s_raw.decode("utf-8")) if s_raw else []
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["id", "received", "kind", "thread_name", "sender_name", "format", "triage_status", "body"])
            for m in items:
                row = [
                    m.get("id"), m.get("received"), m.get("kind"),
                    m.get("thread_name") or m.get("thread"),
                    m.get("sender_name") or m.get("sender"),
                    m.get("format"), m.get("triage_status"), m.get("body"),
                ]
                w.writerow([
                    "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
                    for value in row
                ])
            self.send_raw(200, "text/csv; charset=utf-8", ("\ufeff" + buf.getvalue()).encode("utf-8"), {"Content-Disposition": 'attachment; filename="zalo-history.csv"'})
            return

        view_m = re.fullmatch(r"/m/([1-9][0-9]{0,17})", path)
        if view_m:
            st, _, raw = local_request(INBOX_PORT, "GET", f"/media/{view_m[1]}?meta_only=1&extract=1", INBOX_REVIEW_TOKEN, timeout=30)
            if st == 404:
                st, _, raw = local_request(INBOX_PORT, "GET", f"/media/{view_m[1]}?meta_only=1&allow_preview=1", INBOX_REVIEW_TOKEN, timeout=30)
            if st != 200:
                self.send_raw(st, "text/html; charset=utf-8", "<!doctype html><html lang=vi><meta charset=utf-8><meta name=viewport content=width=device-width,initial-scale=1><title>Unavailable</title><body style=font-family:system-ui;background:#0b0b0c;color:#f4f4f5;display:flex;align-items:center;justify-content:center;min-height:100dvh;margin:0;padding:24px;text-align:center><div><h3>Media unavailable</h3><p style=color:#a1a1aa>This file has expired on Zalo or is no longer cached locally.</p></div></body></html>".encode("utf-8"))
                return
            data = json.loads(raw.decode("utf-8"))
            self.send_raw(200, "text/html; charset=utf-8", render_media_viewer(data).encode("utf-8"))
            return

        media_m = re.fullmatch(r"/messages/media/([1-9][0-9]{0,17})", path)
        if media_m:
            st, _, raw = local_request(INBOX_PORT, "GET", f"/media/{media_m[1]}?meta_only=1", INBOX_REVIEW_TOKEN, timeout=30)
            if st == 404:
                st, _, raw = local_request(INBOX_PORT, "GET", f"/media/{media_m[1]}?meta_only=1&allow_preview=1", INBOX_REVIEW_TOKEN, timeout=30)
            if st != 200:
                self.send_raw(st, "text/plain; charset=utf-8", b"Media unavailable")
                return
            data = json.loads(raw.decode("utf-8"))
            mime = data.get("mime_type") or "application/octet-stream"
            mp = data.get("media_path") or ""
            try:
                fpath = Path(mp).resolve()
                fpath.relative_to(MEDIA_DIR)
            except Exception:
                self.send_raw(404, "text/plain; charset=utf-8", b"Media file not found")
                return
            if not fpath.is_file():
                self.send_raw(404, "text/plain; charset=utf-8", b"Media file not found")
                return
            meta = data.get("attachment_meta") or {}
            raw_name = meta.get("file_name") or meta.get("title") or data.get("filename") or fpath.name
            fname = re.sub(r"[^a-zA-Z0-9._-]", "_", str(raw_name))[:120] or "file.bin"
            force_dl = qs.get("dl", ["0"])[0] == "1"
            force_inline = qs.get("inline", ["0"])[0] == "1"
            inline_safe = force_inline or mime.startswith(("image/", "video/", "audio/", "text/")) or mime == "application/pdf"
            disp = f'attachment; filename="{fname}"' if (force_dl or not inline_safe) else f'inline; filename="{fname}"'
            fsize = fpath.stat().st_size
            rng = self.headers.get("Range", "")
            start, end = 0, max(fsize - 1, 0)
            status_code = 200
            if rng.startswith("bytes=") and fsize > 0:
                m_rng = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
                if m_rng:
                    s_str, e_str = m_rng.group(1), m_rng.group(2)
                    if s_str and e_str:
                        start, end = int(s_str), min(int(e_str), fsize - 1)
                    elif s_str:
                        start, end = int(s_str), fsize - 1
                    elif e_str:
                        n_last = int(e_str)
                        start, end = max(fsize - n_last, 0), fsize - 1
                    if start > end or start >= fsize:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{fsize}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    status_code = 206
            length = (end - start + 1) if fsize > 0 else 0
            try:
                self.send_response(status_code)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Disposition", disp)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(length))
                if status_code == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{fsize}")
                self.send_header("Cache-Control", "private, max-age=300")
                self.send_header("X-Frame-Options", "SAMEORIGIN")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                if self.command != "HEAD" and length > 0:
                    with open(fpath, "rb") as fh:
                        fh.seek(start)
                        rem = length
                        while rem > 0:
                            chunk = fh.read(min(65536, rem))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            rem -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
            return

        if path in ("/", "/messages", "/control", "/queue"):
            view = "control" if path == "/control" else ("queue" if path == "/queue" else "chat")
            self.send_raw(200, "text/html; charset=utf-8", render_apple_pwa(view).encode("utf-8"))
            return

        self.send_raw(404, "text/plain; charset=utf-8", b"Not Found")

    do_HEAD = do_GET

    def do_POST(self):
        if not self.verify_internal():
            self.send_raw(403, "text/plain; charset=utf-8", b"Forbidden")
            return
        body = self.read_json_or_form()
        if not self.verify_csrf(body):
            self.send_raw(403, "application/json", b'{"error":"Invalid CSRF"}')
            return

        path = urlparse(self.path).path
        routes = {
            "/api/connect/start": (BRIDGE_PORT, "/qr/start", BRIDGE_CONTROL_TOKEN),
            "/api/connect/cancel": (BRIDGE_PORT, "/qr/cancel", BRIDGE_CONTROL_TOKEN),
            "/api/connect/disconnect": (BRIDGE_PORT, "/disconnect", BRIDGE_CONTROL_TOKEN),
            "/api/connect/confirm": (BRIDGE_PORT, "/account/confirm", BRIDGE_CONTROL_TOKEN),
            "/api/connect/forbid": (BRIDGE_PORT, "/account/forbid", BRIDGE_CONTROL_TOKEN),
            "/api/sync/start": (BRIDGE_PORT, "/sync/start", BRIDGE_CONTROL_TOKEN),
            "/api/sync/cancel": (BRIDGE_PORT, "/sync/cancel", BRIDGE_CONTROL_TOKEN),
            "/api/sync/reset": (BRIDGE_PORT, "/sync/reset", BRIDGE_CONTROL_TOKEN),
            "/api/policy": (INBOX_PORT, "/policy", INBOX_REVIEW_TOKEN),
            "/api/triage/update": (INBOX_PORT, "/triage/update", INBOX_REVIEW_TOKEN),
            "/api/triage/undo": (INBOX_PORT, "/triage/undo", INBOX_REVIEW_TOKEN),
            "/api/thread-profiles": (INBOX_PORT, "/thread-profiles", INBOX_REVIEW_TOKEN),
        }
        if path in routes:
            port, target, tok = routes[path]
            st, ct, raw = local_request(port, "POST", target, tok, body)
            self.send_raw(st, ct, raw)
            return
        draft_action = re.fullmatch(r"/api/drafts/([1-9][0-9]{0,17})/(approve|reject)", path)
        if draft_action:
            draft_id, action = draft_action.groups()
            st, ct, raw = local_request(INBOX_PORT, "POST", f"/drafts/{draft_id}/{action}", INBOX_REVIEW_TOKEN, body)
            self.send_raw(st, ct, raw)
            return

        self.send_raw(404, "application/json", b'{"error":"Not Found"}')


class FrontProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def forward(self):
        if not is_tailscaled_peer(self.connection):
            self.reject()
            return
        logins = self.headers.get_all("Tailscale-User-Login") or []
        if logins != [OWNER_LOGIN]:
            self.reject()
            return

        size = int(self.headers.get("Content-Length", "0"))
        if size < 0 or size > 16384:
            self.reject(413)
            return
        body = self.rfile.read(size) if size > 0 else None

        conn = http.client.HTTPConnection("127.0.0.1", BACKEND_PORT, timeout=60)
        try:
            fwd_headers = {
                "X-Internal-Secret": INTERNAL_SECRET,
                "Tailscale-User-Login": OWNER_LOGIN,
            }
            for h in ("Content-Type", "X-CSRF-Token", "Range", "If-Range"):
                if h in self.headers:
                    fwd_headers[h] = self.headers[h]
            if body is not None:
                fwd_headers["Content-Length"] = str(len(body))
            conn.request(self.command, self.path, body=body, headers=fwd_headers)
            resp = conn.getresponse()
            try:
                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    if k.lower() in ("transfer-encoding", "connection"):
                        continue
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
        except (http.client.HTTPException, TimeoutError, OSError):
            self.reject(502, b'{"error":"Backend temporarily unavailable"}', "application/json")
        finally:
            conn.close()

    def reject(self, status=403, msg=b"Forbidden", ctype="text/plain; charset=utf-8"):
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    do_HEAD = do_GET = do_POST = forward


PORTAL_LOCAL_KEY = os.getenv("PORTAL_LOCAL_KEY", "").strip()


class LocalFrontProxyHandler(BaseHTTPRequestHandler):
    """Cross-platform Desktop loopback front proxy (macOS / Windows / Linux).
    Authenticates via ?key=<PORTAL_LOCAL_KEY> (sets HttpOnly cookie), Cookie zalo_dot_key, or X-Portal-Key header.
    """
    def log_message(self, *args):
        pass

    def _has_valid_cookie(self):
        raw_cookie = self.headers.get("Cookie", "")
        for part in raw_cookie.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "zalo_dot_key" and PORTAL_LOCAL_KEY and hmac.compare_digest(v.strip(), PORTAL_LOCAL_KEY):
                return True
        return False

    def _is_valid_local_host(self):
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return True
        hostname = host.split(":", 1)[0]
        return hostname in ("127.0.0.1", "localhost")

    def forward(self):
        if not self._is_valid_local_host():
            self.reject(403, b"Forbidden: invalid Host header")
            return
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            body = b'{"status":"ok","mode":"desktop-local"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if len(PORTAL_LOCAL_KEY) < 32:
            self.reject(403, b"PORTAL_LOCAL_KEY not configured")
            return

        qs = parse_qs(parsed.query)
        qkey = (qs.get("key") or [""])[0]
        hkey = self.headers.get("X-Portal-Key", "").strip()
        if qkey and hmac.compare_digest(qkey, PORTAL_LOCAL_KEY):
            clean_path = parsed.path or "/"
            self.send_response(302)
            self.send_header("Set-Cookie", f"zalo_dot_key={PORTAL_LOCAL_KEY}; HttpOnly; SameSite=Lax; Path=/")
            self.send_header("Location", clean_path)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if not (self._has_valid_cookie() or (hkey and hmac.compare_digest(hkey, PORTAL_LOCAL_KEY))):
            self.reject(403, b"Forbidden: open via Zalo Dot Desktop app")
            return

        size = int(self.headers.get("Content-Length", "0"))
        if size < 0 or size > 16384:
            self.reject(413)
            return
        body = self.rfile.read(size) if size > 0 else None

        conn = http.client.HTTPConnection("127.0.0.1", BACKEND_PORT, timeout=20)
        try:
            fwd_headers = {
                "X-Internal-Secret": INTERNAL_SECRET,
                "Tailscale-User-Login": OWNER_LOGIN,
            }
            for h in ("Content-Type", "X-CSRF-Token", "Range", "If-Range"):
                if h in self.headers:
                    fwd_headers[h] = self.headers[h]
            if body is not None:
                fwd_headers["Content-Length"] = str(len(body))
            conn.request(self.command, self.path, body=body, headers=fwd_headers)
            resp = conn.getresponse()
            data = resp.read()
            try:
                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    if k.lower() in ("transfer-encoding", "connection"):
                        continue
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
        except (http.client.HTTPException, TimeoutError, OSError):
            self.reject(502, b'{"error":"Backend temporarily unavailable"}', "application/json")
        finally:
            conn.close()

    def reject(self, status=403, msg=b"Forbidden", ctype="text/plain; charset=utf-8"):
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    do_HEAD = do_GET = do_POST = forward


def main():
    global OWNER_LOGIN
    parser = argparse.ArgumentParser()
    parser.add_argument("--socket", help="Unix socket path for tailscale serve (Linux)")
    parser.add_argument("--local-port", type=int, help="Loopback HTTP port for Desktop app (macOS/Windows)")
    args = parser.parse_args()
    if os.name != "nt":
        os.umask(0o077)
    if len(INBOX_REVIEW_TOKEN) < 32 or len(BRIDGE_CONTROL_TOKEN) < 32:
        raise SystemExit("INBOX_REVIEW_TOKEN and BRIDGE_CONTROL_TOKEN (>=32 chars) required")

    if args.local_port:
        if not OWNER_LOGIN or "@" not in OWNER_LOGIN:
            OWNER_LOGIN = "desktop@zalo-dot.local"
        if len(PORTAL_LOCAL_KEY) < 32:
            raise SystemExit("PORTAL_LOCAL_KEY (>=32 chars) required for --local-port mode")
        backend = ThreadingHTTPServer(("127.0.0.1", BACKEND_PORT), BackendHandler)
        threading.Thread(target=backend.serve_forever, daemon=True).start()
        with ThreadingHTTPServer(("127.0.0.1", args.local_port), LocalFrontProxyHandler) as front:
            print(f"portal front http://127.0.0.1:{args.local_port} -> backend http://127.0.0.1:{BACKEND_PORT}", flush=True)
            front.serve_forever()
        return

    if not args.socket:
        raise SystemExit("Either --socket or --local-port is required")
    if not OWNER_LOGIN or "@" not in OWNER_LOGIN:
        raise SystemExit("OWNER_TAILSCALE_LOGIN must be set explicitly (fail-closed)")

    sock_path = Path(args.socket)
    sock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if sock_path.exists():
        sock_path.unlink()

    backend = ThreadingHTTPServer(("127.0.0.1", BACKEND_PORT), BackendHandler)
    threading.Thread(target=backend.serve_forever, daemon=True).start()

    with socketserver.ThreadingUnixStreamServer(str(sock_path), FrontProxyHandler) as front:
        os.chmod(sock_path, 0o600)
        print(f"portal front unix:{sock_path} -> backend http://127.0.0.1:{BACKEND_PORT}", flush=True)
        front.serve_forever()


if __name__ == "__main__":
    main()
