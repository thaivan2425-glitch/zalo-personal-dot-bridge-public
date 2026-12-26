# AI Agent Setup Prompt (A → Z) — Zalo Personal → ChatGPT Dot Bridge

> **Dành cho người tải dự án:** Bạn chỉ cần copy đoạn prompt bên dưới và dán cho **AI Agent** của bạn (Antigravity, Claude Code, Cursor, Codex, Windsurf...) có quyền truy cập máy chủ Linux/VPS của bạn. AI Agent sẽ tự cài đặt, kiểm tra bảo mật, chạy kiểm thử và hướng dẫn bạn quét QR kết nối ChatGPT Dot từ A → Z.
>
> **For downloaders:** Copy the prompt below and paste it into your **AI Agent** with access to your Linux machine/VPS. It will install, harden, test, and connect your personal bridge to ChatGPT Dot end-to-end.

---

## 1. Prompt copy-paste cho AI Agent (Tiếng Việt)

```text
Hãy giúp tôi cài đặt và cấu hình hoàn chỉnh dự án mã nguồn mở "Zalo Personal → ChatGPT Dot Bridge" từ A đến Z trên máy chủ Linux của tôi theo đúng hướng dẫn kỹ thuật trong file AI_AGENT_SETUP_PROMPT.md của repo https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public.

Thông tin môi trường của tôi:
- Máy chủ / SSH: <ĐIỀN: ví dụ "máy Linux hiện tại" hoặc "ssh user@ip-vps">
- Tài khoản Linux chạy dịch vụ: <ĐIỀN: ví dụ "ubuntu" hoặc "zalo-bot">
- Email đăng nhập Tailscale (chủ Portal): <ĐIỀN: you@example.com>
- Thư mục cài đặt mong muốn: /opt/zalo-personal-dot-bridge
- Biệt danh gọi tên tôi trong nhóm chat (để lọc tin cần trả lời, có thể để trống): <ĐIỀN: ví dụ ["Minh", "Anh Minh"]>
- Chế độ triển khai:
  [ ] Chỉ chạy thử dữ liệu giả (smoke test + Portal nội bộ)
  [x] Kết nối tài khoản Zalo cá nhân của chính tôi để sử dụng cá nhân cùng ChatGPT Dot (tôi hiểu điều khoản sử dụng và tự chịu trách nhiệm)

Yêu cầu bắt buộc trong quá trình cài:
1. Làm tuần tự từ Phase 0 đến Phase 7 trong AI_AGENT_SETUP_PROMPT.md, xác minh xong từng bước mới sang bước tiếp theo.
2. Tuyệt đối KHÔNG in ra màn hình các token, cookie, mật khẩu, hoặc mã QR dạng raw.
3. Giữ toàn bộ dịch vụ chỉ nghe trên 127.0.0.1 hoặc Unix socket 0600, bật Tailscale Serve nội bộ (tuyệt đối KHÔNG bật Tailscale Funnel).
4. Tách riêng 2 MCP server: zalo-personal-readonly (18 tool chỉ đọc) và zalo-personal-send (9 tool quản trị/gửi/thu hồi có Kill Switch).
5. Không tự gửi bất kỳ tin nhắn thật nào ra Zalo khi chưa có sự đồng ý rõ ràng của tôi.
6. Dừng lại và báo tôi khi tới bước cần tôi tự quét QR trên Portal hoặc tự bấm kết nối Tunnel trên ChatGPT Dot.
```

---

## 2. Copy-Paste Prompt for Your AI Agent (English)

```text
Please install and configure the open-source "Zalo Personal → ChatGPT Dot Bridge" end-to-end (A → Z) on my Linux host by strictly following AI_AGENT_SETUP_PROMPT.md from https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public.

My environment details:
- Target host / SSH: <FILL IN: e.g., "local Linux host" or "ssh user@vps-ip">
- Linux service user: <FILL IN: e.g., "ubuntu" or "zalo-bot">
- Portal owner Tailscale login email: <FILL IN: you@example.com>
- Install directory: /opt/zalo-personal-dot-bridge
- Optional owner aliases for group-mention triage: <FILL IN: e.g., ["Alex"]>
- Mode:
  [ ] Synthetic test mode only (smoke tests + local portal)
  [x] Personal live account mode with ChatGPT Dot (I acknowledge the third-party terms and take sole responsibility)

Mandatory guardrails:
1. Follow Phases 0 through 7 in order and verify each phase before proceeding.
2. NEVER print tokens, cookies, session files, passwords, or raw QR secrets in chat output.
3. Keep all services bound to 127.0.0.1 or a 0600 Unix socket; expose the portal ONLY via Tailscale Serve (NEVER enable Tailscale Funnel).
4. Keep read-only (18 tools) and write/send/recall (9 tools, Kill Switch governed) MCP servers strictly separated.
5. NEVER send any real Zalo message without my explicit approval of the recipient and exact text.
6. Pause and notify me when human action is required (scanning QR in the private portal or attaching the MCP tunnel in ChatGPT Dot).
```

---

## 3. Runbook chi tiết cho AI Agent (Phase 0 → Phase 7)

### Phase 0 — Kiểm tra môi trường (Pre-flight)
Xác minh các yêu cầu tối thiểu trước khi cài:
- OS: Linux hỗ trợ `systemd` (khuyến nghị Ubuntu 24.04 LTS).
- Python `>= 3.10` (`python3 --version`).
- Node.js `>= 22` (`node -v`, `npm -v`).
- Tailscale đã cài và đăng nhập (`tailscale status`), đã bật HTTPS Certificates trong Tailscale Admin Console, và **Tailscale Funnel đang TẮT**.
- Nếu thiếu Python/Node/Tailscale, cài đặt từ nguồn chính thức rồi xác minh lại trước khi sang Phase 1.

### Phase 1 — Tải mã nguồn, cài dependency và chạy Smoke Test giả lập
```bash
git clone https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public.git /opt/zalo-personal-dot-bridge
cd /opt/zalo-personal-dot-bridge
npm ci --ignore-scripts --no-audit --no-fund
node --check src/zalo-bridge.mjs src/adapter.mjs src/resilient-sync.mjs
python3 tests/smoke_test.py
```
**Điều kiện đạt:**
- `node --check` thoát mã `0`.
- `python3 tests/smoke_test.py` in dòng bắt đầu bằng `PASS:` (kiểm tra đủ 18 tool chỉ đọc, 9 tool gửi/quản trị/thu hồi, phân quyền allowlist, auto-tag OA, CSRF portal và receipt state machine).

### Phase 2 — Tạo cấu hình bí mật và phân quyền (`600`/`700`)
Có thể dùng trình cài tự động:
```bash
sudo OWNER_TAILSCALE_LOGIN=<you@example.com> SERVICE_USER=<linux-user> bash deploy/install.sh
```
Hoặc tạo thủ công (luôn đặt `umask 077`):
- Thư mục cấu hình (`chmod 700`): `~/.config/zalo-personal-dot/` và `~/.config/zalo-personal-dot/tunnel/profiles/`.
- Thư mục dữ liệu (`chmod 700`): `~/.local/state/zalo-personal-dot/` và `~/.local/state/zalo-personal-dot/media/`.
- File token (`chmod 600`): `~/.config/zalo-personal-dot/tokens` chứa 4 khóa ngẫu nhiên `openssl rand -hex 32`:
  - `INBOX_INGRESS_TOKEN`
  - `INBOX_REVIEW_TOKEN`
  - `BRIDGE_CONTROL_TOKEN`
  - `ZALO_MCP_ACCESS_TOKEN`
- File chính sách (`chmod 600`):
  - `policy.json` (mặc định `send_enabled: false`, `allow_all_threads: false` cho đến khi người dùng chủ động bật).
  - `allow.json` (khởi đầu `[]`).
  - `account.json` (tùy chọn lưu `owner_aliases` để nhận diện khi có người gọi tên trong nhóm).

### Phase 3 — Khởi chạy 3 dịch vụ lõi & mở Portal riêng qua Tailscale Serve
1. Chép và cập nhật 3 unit lõi từ `deploy/systemd/`:
   - `zalo-inbox-api.service` (`127.0.0.1:18765`, SQLite WAL)
   - `zalo-inbox-bridge.service` (`127.0.0.1:18764`, Node `zca-js@2.4.0`)
   - `zalo-inbox-portal.service` (Unix socket `/run/zalo-inbox-portal/portal.sock`, xác thực 2 lớp `SO_PEERCRED` + `Tailscale-User-Login`)
2. Bật chế độ kết nối Zalo thật **chỉ khi người dùng đã chọn chế độ tài khoản cá nhân** (`ZALO_ENABLE_ZALO_ACCESS=1` trong `zalo-inbox-bridge.service`; giữ `ZALO_ENABLE_OUTBOUND=1` nhưng Kill Switch `send_enabled` trong `policy.json` tắt mặc định để người dùng tự gạt trên Portal).
3. Khởi động dịch vụ và mở Tailscale Serve (tailnet only):
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now zalo-inbox-api zalo-inbox-bridge zalo-inbox-portal
   sudo tailscale serve --bg --https=8452 unix:/run/zalo-inbox-portal/portal.sock
   ```
4. Xác minh:
   - `systemctl is-active zalo-inbox-api zalo-inbox-bridge zalo-inbox-portal` đều trả `active`.
   - `tailscale serve status` chỉ hiện `https://<tailscale-host>:8452` (tailnet only, **không có Funnel**).
   - `ss -tlnp` xác nhận `:18764` và `:18765` chỉ nghe trên `127.0.0.1`.

### Phase 4 — Người dùng tự quét QR kết nối Zalo & đồng bộ ban đầu
**AI Agent dừng lại và gửi link Portal riêng** `https://<tailscale-host>:8452/` cho người dùng để người dùng tự thao tác:
1. Mở Portal trên điện thoại hoặc máy tính đã vào cùng mạng Tailscale.
2. Bấm **Quét QR** và dùng app Zalo trên điện thoại quét mã (QR chỉ tồn tại trong RAM 90 giây).
3. Xác nhận đúng UID tài khoản Zalo cá nhân của mình (khóa cứng UID trong `account.json`).
4. Chọn phạm vi đọc (Allowlist hoặc bật **Đọc tất cả hội thoại**) và bấm **Đồng bộ ngay (Sync v2)** nếu muốn kéo lịch sử tin nhắn cũ (kèm tên Zalo OA tự động qua `getMiniProfiles`).

**Xác minh sau khi người dùng báo đã quét xong:**
- Gọi `GET http://127.0.0.1:18764/status` (với `BRIDGE_CONTROL_TOKEN`) → kiểm tra `"phase": "connected"` và `"listener_active": true`.

### Phase 5 — Cấu hình 2 MCP Server độc lập & OpenAI Secure MCP Tunnel
1. Bật 2 dịch vụ MCP tách quyền từ `deploy/systemd/`:
   - `zalo-mcp-readonly.service` (`--mode zalo-readonly --port 18770`, đặt `ZALO_MCP_ALLOW_PERSONAL_DATA=1`) → cung cấp **18 công cụ chỉ đọc** (gồm `zalo_list_action_queue`, `zalo_list_oas`, `zalo_list_unread`, `zalo_search_messages`, `zalo_get_media`...).
   - `zalo-mcp-send.service` (`--mode zalo-send --port 18774`, đặt `ZALO_MCP_ALLOW_PERSONAL_DATA=1`) → cung cấp **9 công cụ quản trị, gửi & thu hồi tin** (chịu kiểm soát của Kill Switch `send_enabled` và bản nháp đã duyệt).
2. Xác minh MCP cục bộ:
   - Gọi JSON-RPC `tools/list` vào `:18770/mcp` → trả đúng **18 tool** (`readOnlyHint: true`, không có tool gửi tin).
   - Gọi JSON-RPC `tools/list` vào `:18774/mcp` → trả đúng **9 tool**.
3. Cài đặt và tạo 2 profile `tunnel-client` (OpenAI Secure MCP Tunnel) dựa theo mẫu trong `deploy/tunnel/`:
   - Profile 1: `zalo-personal-readonly` → trỏ tới `http://127.0.0.1:18770/mcp`
   - Profile 2: `zalo-personal-send` → trỏ tới `http://127.0.0.1:18774/mcp`
4. Khởi chạy `zalo-mcp-readonly-tunnel.service` và `zalo-mcp-send-tunnel.service`, lấy **2 Tunnel ID** (không kèm bất kỳ secret/token nào) để bàn giao cho người dùng.

### Phase 6 — Gắn vào ChatGPT Dot & kiểm thử đầu cuối
AI Agent gửi cho người dùng:
1. Tên 2 kết nối MCP và 2 Tunnel ID tương ứng (`zalo-personal-readonly` và `zalo-personal-send`) để gắn trong phần cài đặt MCP/Connector của ChatGPT Dot.
2. **Prompt mẫu để người dùng dán vào Dot (Memory / Custom Instructions):** Bàn giao toàn bộ prompt vận hành chuẩn (gồm cả quy tắc **thu hồi tin nhắn `zalo_recall_message`** và xử lý lỗi) trong [docs/dot-instructions.md](docs/dot-instructions.md), hoặc dùng prompt kiểm tra nhanh sau:
   - **Tiếng Việt:** *"Kiểm tra trạng thái kết nối Zalo, xem các tin nhắn đang chờ tôi trả lời (`waiting_for_me`), danh sách Zalo OA và tin chưa đọc. Tóm tắt ngắn gọn việc cần làm và gợi ý câu trả lời cho từng mục; chỉ gửi khi tôi xác nhận rõ nội dung."*
   - **English:** *"Check my Zalo connection status, list messages waiting for my reply (`waiting_for_me`), Zalo Official Accounts, and unread marks. Summarize action items and draft suggested replies; only send when I explicitly approve."*
3. Khi người dùng muốn cho Dot gửi tin nhắn sang Zalo (cá nhân, nhóm hoặc Zalo OA), hướng dẫn người dùng bật công tắc **Cho phép Dot gửi tin nhắn & ảnh (Kill Switch)** trên Portal — và có thể gạt tắt bất kỳ lúc nào trong 1 chạm.
4. **Kiểm thử toàn diện 12 kịch bản với DOT:** Chạy bộ kiểm thử chuẩn trong [AI_AGENT_DOT_TEST_CASES.md](AI_AGENT_DOT_TEST_CASES.md) (`TC-01` → `TC-12`) để xác minh kết nối, lọc nhóm, Zalo OA, chưa đọc, Kill Switch, chống gửi trùng và chống đổi ngữ cảnh trước khi bàn giao hoàn tất.

### Phase 7 — Kết hợp công cụ cá nhân & kiểm tra bảo mật lần cuối
- Gợi ý người dùng cách kết hợp Zalo Bridge với các công cụ đã gắn sẵn trên ChatGPT Dot của riêng họ (ví dụ: tổng hợp lịch hẹn từ Zalo rồi ghi vào Lịch cá nhân, gom việc cần làm từ nhóm Zalo sang ứng dụng ghi chú/task manager, hoặc đối chiếu thông tin với email/bảng tính của riêng họ).
- Xác nhận checklist bảo mật:
  - [ ] Không có port công khai nào mở ra Internet (`0.0.0.0`).
  - [ ] Tailscale Funnel đang **TẮT**.
  - [ ] Toàn bộ file token/session/DB đều ở quyền `600`/`700`.
  - [ ] Không có secret/cookie/QR nào bị in ra log hoặc đoạn chat.
