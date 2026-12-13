# Zalo Personal → ChatGPT Dot Bridge (v3.1)

## Giới thiệu

Cầu nối tự lưu trữ trên Linux giữa **Zalo cá nhân** và **ChatGPT Dot**. Dự án nhận tin nhắn theo thời gian thực, đồng bộ và tìm kiếm lịch sử, xem tệp đính kèm, theo dõi tin cần phản hồi và lưu bản nháp có phiên bản. Portal riêng chạy qua **Tailscale Serve**. Dot kết nối qua **OpenAI Secure MCP Tunnel**, với hai máy chủ MCP riêng cho đọc và cho quản trị, gửi tin.

## Overview

A self-hosted Linux bridge between **Zalo Personal** and **ChatGPT Dot**. It captures messages in real time, syncs and searches conversation history, previews attachments, tracks messages that need a reply, and saves versioned drafts. The private portal uses **Tailscale Serve**. Dot connects through **OpenAI Secure MCP Tunnel**, with separate MCP servers for read-only access and for inbox management and sending.

> **Trạng thái mặc định:** Chỉ dùng dữ liệu giả lập. Đăng nhập Zalo, đồng bộ lịch sử, gọi công cụ MCP và gửi tin đều mặc định bị khóa. [Điều 4.7 của Zalo](https://zalo.vn/dieukhoan/) cấm đăng nhập và sử dụng dịch vụ qua phần mềm bên thứ ba chưa được Zalo chấp thuận. Dự án dùng thư viện không chính thức [`zca-js`](https://github.com/RFS-ADRENO/zca-js). Hãy giữ các tính năng kết nối tài khoản thật ở trạng thái tắt khi chưa có chấp thuận của Zalo và căn cứ xử lý dữ liệu phù hợp.

## Điểm nổi bật bản v3.1

- **Ghi nhận tin nhắn chiều đi của chính chủ tài khoản (`origin='human_self'`):** Tự động biết cuộc trò chuyện bạn đã trả lời từ iPhone/Zalo PC để chuyển `waiting_for_me` → `waiting_for_them` (chat riêng) hoặc đóng đúng tin được trích dẫn (`quote_event_id`) mà không đóng nhầm cả nhóm.
- **Tách giọng văn thuần khiết (`zalo_get_style_samples`):** Chỉ lọc tin chiều đi do chính bạn viết (`direction='outbound' AND origin='human_self'`), loại trừ 100% tin do trợ lý gửi (`dot_sent`) và tin chuyển tiếp (`forward`).
- **Phân loại nhóm thông minh theo `@mention`:** Giải mã `mentions` trong nhóm; tin chỉ `@tag` người khác (không có bạn) được gắn `triage_status='ignored'` (`group_mentions_other:<Tên>`) ngay cả khi có từ khóa công việc; tin `@tag` bạn, `@All`, hoặc trích dẫn tin của bạn vào `waiting_for_me` kèm `triage_reason` minh bạch.
- **Tách bạch luồng `live` và lịch sử `sync`:** `zalo_list_inbox` mặc định đọc luồng `live` với phân trang con trỏ ổn định (`cursor`, `next_cursor`, `has_more`) và bản xem trước gọn (`compact=true`).
- **Kiểm soát gửi:** Có bản nháp theo phiên bản, biên nhận gửi và kiểm tra ngữ cảnh. Truyền lại cùng `idempotency_key` để tra cứu lần gửi và dùng `context_last_live_id` để phát hiện tin mới trong hội thoại. Biên nhận phân biệt `NOT_FOUND`, `PENDING`, `SENT`, `FAILED` và `UNKNOWN`. Chỉ thử lại khi `retry_allowed` là `true`.
- **Đọc và tra cứu:** Canary kiểm tra luồng đọc, lịch sử hội thoại hỗ trợ lọc theo thời gian và phân trang, tra cứu liên hệ trả về danh sách ứng viên khi tên bị trùng, và tra cứu tối đa 50 biên nhận trong một lần gọi.
- **Đính kèm và trả lời:** Phân biệt tệp gốc với ảnh xem trước. Khi gửi văn bản, bản nháp phải khớp nội dung cuối cùng, kể cả chữ ký nếu có, và phải trỏ đúng tin được trích dẫn.
- **Portal PWA v3 (Apple HIG):** Thêm tab **Hàng chờ công việc** (xem `waiting_for_me` / `waiting_for_them`, đánh dấu `Xong`/`Bỏ qua` & **Hoàn tác**) và mục **Hồ sơ hội thoại & Auto-reply** (phân loại `customer`/`colleague`/`friend`/`family`/`group_work`/`group_social` và công tắc `auto_reply_allowed` khóa cứng theo cặp `(kind, thread ID)`).

## Kiến trúc & Bảo mật

```text
[Phone Zalo] ──(QR / Sync v2 / WebSocket: inbound + outbound self)──▶ [zalo-bridge.mjs :18764]
                                                                               │
                                                                     [api.py + SQLite WAL :18765]
                                                                      /                        \
[Owner Browser] ──(Tailscale Serve HTTPS)──▶ [portal_server.py]                            [mcp_server.py]
  (SO_PEERCRED + Tailscale-User-Login)         - Apple HIG PWA                               ├─ --mode zalo-readonly (:18770, 16 tools)
                                               - QR 90s (RAM) + Kill Switch                  └─ --mode zalo-send     (:18774, 7 tools)
                                               - Action Queue & Thread Profiles                          │
                                               - History Sync v2 & /messages Viewer            [OpenAI tunnel-client]
                                                                                                         │
                                                                                                   [ChatGPT Dot]
```

- **Không mở cổng công khai:** Mọi service nghe thuần trên `127.0.0.1` hoặc Unix socket `0600`.
- **Xác thực chủ trang 2 lớp (Fail-Closed):** `portal_server.py` kiểm tra `SO_PEERCRED` đúng tiến trình `tailscaled` + `Tailscale-User-Login == OWNER_TAILSCALE_LOGIN` + `X-Internal-Secret` + CSRF trên mọi `POST`.
- **Tách quyền:** `zalo-personal-readonly` có 16 công cụ chỉ đọc. `zalo-personal-send` có 4 công cụ quản trị nội bộ và 3 công cụ gửi hoặc thả cảm xúc qua Kill Switch. Gửi văn bản và tệp hỗ trợ `idempotency_key` và kiểm tra ngữ cảnh trước khi gửi.
- **Đồng bộ lịch sử chống rớt `1006` (`resilient-sync.mjs`):** Kéo từng đợt 10 hội thoại (tự hạ batch nếu gặp hội thoại lớn), lưu thẳng SQLite sau mỗi đợt và tự lưu mốc (`sync-checkpoint.json`) để chạy delta không trùng lặp.

## Yêu cầu hệ thống
- Ubuntu 24.04 LTS (hoặc Linux hỗ trợ systemd), Python 3.10+, Node.js 22+.
- [Tailscale](https://tailscale.com/) đã đăng nhập trên VPS và máy cá nhân (bật HTTPS Certificates cho Tailscale Serve, **tắt Funnel**).
- `tunnel-client` của OpenAI (OpenAI Secure MCP Tunnel) và tài khoản ChatGPT hỗ trợ Custom MCP / Plugins.

## Cài đặt nhanh

### 1. Cài dependencies Node (`zca-js@2.4.0`)
```bash
npm ci --ignore-scripts --no-audit --no-fund
```

### 2. Tạo cấu hình bí mật (tách khỏi mã nguồn, quyền `600`/`700`)
```bash
mkdir -p ~/.config/zalo-personal-dot/tunnel/profiles ~/.local/state/zalo-personal-dot/media
chmod 700 ~/.config/zalo-personal-dot ~/.config/zalo-personal-dot/tunnel ~/.local/state/zalo-personal-dot ~/.local/state/zalo-personal-dot/media

cat > ~/.config/zalo-personal-dot/tokens <<EOF
INBOX_INGRESS_TOKEN=$(openssl rand -hex 32)
INBOX_REVIEW_TOKEN=$(openssl rand -hex 32)
BRIDGE_CONTROL_TOKEN=$(openssl rand -hex 32)
EOF
chmod 600 ~/.config/zalo-personal-dot/tokens

cp deploy/config/policy.json.example ~/.config/zalo-personal-dot/policy.json
cp deploy/config/allow.json.example ~/.config/zalo-personal-dot/allow.json
chmod 600 ~/.config/zalo-personal-dot/policy.json ~/.config/zalo-personal-dot/allow.json
```

### 3. Cài systemd services & Tailscale Serve
1. Chép các file trong `deploy/systemd/*.service.example` sang `/etc/systemd/system/` (bỏ đuôi `.example`), sửa `User=`, `WorkingDirectory=`, và `OWNER_TAILSCALE_LOGIN=<email-tailscale-cua-ban>`.
2. Khởi chạy các dịch vụ cốt lõi:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now zalo-inbox-api zalo-inbox-bridge zalo-inbox-portal
   ```
3. Mở cổng HTTPS riêng trên Tailscale Serve (tailnet only, **không bật Funnel**):
   ```bash
   sudo tailscale serve --bg --https=8452 unix:/run/zalo-inbox-portal/portal.sock
   ```

### 4. Truy cập từ ChatGPT Dot

Các service MCP và tunnel chỉ được cài mẫu. Để kiểm thử với dữ liệu giả, chạy bộ smoke test bên dưới. Luồng sử dụng dữ liệu thật, nếu được phép, cần bật riêng quyền MCP và dùng token Bearer độc lập. Xem [SECURITY.md](SECURITY.md) để biết cấu hình mặc định, giới hạn dữ liệu và cách xử lý bản triển khai cũ.

## Danh sách công cụ MCP (v3.1)

### `zalo-personal-readonly` (16 công cụ chỉ đọc)
- `zalo_inbox_status` — Trạng thái kết nối, UID xác minh, tiến độ sync, bộ đếm hộp thư và canary kiểm tra luồng đọc.
- `zalo_list_threads` — Danh sách các cuộc trò chuyện theo tên người/nhóm và số tin đã lưu.
- `zalo_list_inbox` — Tin nhắn theo luồng `live` (mặc định) hoặc `all`, phân trang `cursor`/`next_cursor`/`has_more`, xem trước gọn `compact=true`.
- `zalo_list_action_queue` — Hàng chờ công việc tách riêng `waiting_for_me` (kèm `triage_reason`) và `waiting_for_them`.
- `zalo_get_message_context` — Ngữ cảnh đầy đủ quanh 1 tin nhắn: tin gốc được trích dẫn (`quoted_message`), các tin trước/sau và các tin trả lời trực tiếp.
- `zalo_get_style_samples` — Mẫu câu do chính chủ tài khoản viết (`origin='human_self'`, loại trừ `dot_sent` và `forward`), lọc theo người/nhóm hoặc `category`.
- `zalo_sync_coverage` — Thống kê độ phủ đồng bộ (`live`, `sync`, `human_self`, mốc sớm nhất/muộn nhất của từng hội thoại).
- `zalo_get_send_receipt` — Tra cứu biên nhận gửi tin theo `idempotency_key` khi gặp timeout.
- `zalo_get_send_receipts_batch` — Tra cứu tối đa 50 biên nhận trong một lần gọi.
- `zalo_resolve_contact` — Tìm ứng viên theo tên hoặc bí danh và báo khi có nhiều kết quả phù hợp.
- `zalo_list_thread_profiles` — Xem danh sách hồ sơ quan hệ đã lưu (`category`, `notes`, cờ `auto_reply_allowed` khóa theo ID).
- `zalo_read_thread` — Đọc hội thoại cá nhân hoặc nhóm, lọc theo `since_ts` và `until_ts`, phân trang theo `before_id` hoặc `after_id`, và xem trạng thái đồng bộ.
- `zalo_get_media` — Xem ảnh hoặc trích xuất văn bản từ PDF/DOCX/TXT/CSV/JSON/MD. Dùng `allow_preview` để cho phép ảnh xem trước khi cần.
- `zalo_list_friends` / `zalo_list_groups` — Tra cứu danh bạ bạn bè và nhóm theo tên.
- `zalo_search_messages` — Tìm kiếm toàn văn trên lịch sử tin nhắn đã đồng bộ theo từ khóa, tên người hoặc tên nhóm.

### `zalo-personal-send` (7 tools — 4 quản trị nội bộ + 3 gửi/react có Kill Switch)
- **Quản trị nội bộ (không gửi ra Zalo):**
  - `zalo_update_triage` — Cập nhật trạng thái từng tin (`waiting_for_me`, `waiting_for_them`, `done`, `ignored`) có lưu nhật ký.
  - `zalo_undo_triage` — Hoàn tác lần cập nhật trạng thái gần nhất của 1 tin.
  - `zalo_save_draft` — Tạo/cập nhật bản nháp có phiên bản gắn với `context_last_live_id`.
  - `zalo_set_thread_profile` — Phân loại mối quan hệ (`category`, `notes`) và bật/tắt cờ `auto_reply_allowed` khóa cứng theo `(kind, thread ID)`.
- **Gửi và tương tác trên Zalo (qua Kill Switch):**
  - `zalo_send_message` — Gửi văn bản sau khi kiểm tra bản nháp đã duyệt, đúng phiên bản, nội dung, người nhận, tin trích dẫn và ngữ cảnh. Yêu cầu `idempotency_key`.
  - `zalo_send_media` — Gửi tối đa 20 MiB, với bản nháp đã duyệt ràng buộc tên tệp, mã SHA-256 và nội dung chú thích. Nhận trực tiếp dữ liệu base64.
  - `zalo_react_message` — Thả cảm xúc vào một tin nhắn trong hội thoại được cấp quyền, khi tùy chọn riêng cho thao tác này đã được bật.

## Kiểm thử tự động
```bash
python3 tests/smoke_test.py
```

## Tài liệu bảo mật
Xem chi tiết tại [SECURITY.md](SECURITY.md).
