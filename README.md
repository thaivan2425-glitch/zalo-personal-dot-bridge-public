# Zalo Personal → ChatGPT Dot Bridge (v3.3)

![Zalo Personal → ChatGPT Dot Demo](assets/dot-workflow-demo.gif)

**[Xem video giới thiệu 37 giây](https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/assets/facebook/Dot-Bridge-Facebook.mp4)** · [Phụ đề tiếng Việt](assets/facebook/Dot-Bridge-Facebook.vi_VN.srt) · [Ảnh bìa](assets/facebook/Dot-Bridge-Cover.jpg) · [Bài đăng mẫu](assets/facebook/Bai-dang-Facebook.txt)

Video dọc cho Facebook Reels minh họa cách DOT tìm tin cần trả lời, soạn nháp và gửi khi bạn duyệt. Video dùng hội thoại giả lập và giọng đọc AI tiếng Việt.

## Giới thiệu

**Zalo Personal → ChatGPT Dot Bridge** là dự án mã nguồn mở, tự triển khai (self-hosted) trên Linux/VPS giúp bạn kết nối **tài khoản Zalo cá nhân** (chat 1-1, nhóm và Zalo Official Account) với **ChatGPT Dot** để phục vụ công việc và quản lý tin nhắn hằng ngày của riêng bạn.

Thay vì phải tự lướt hàng trăm tin nhắn mỗi ngày, bạn chỉ cần mở **Dot** để:
- **Tổng hợp nhanh việc cần làm & tin nhắn cần trả lời** (`waiting_for_me`), tự động lọc nhiễu nhóm chat và phân biệt rõ tin nhắn từ cá nhân, nhóm và Zalo OA.
- **Đọc ngữ cảnh đầy đủ & gợi ý câu trả lời đúng giọng văn của chính bạn**, sau đó duyệt hoặc ra lệnh để Dot tự động gửi trả lời trực tiếp sang Zalo (có chống gửi trùng, kiểm tra ngữ cảnh mới và Kill Switch tắt/mở tức thì).
- **Kết hợp linh hoạt với các công cụ bạn đã gắn sẵn vào Dot** (như lịch, email, ghi chú, bảng tính hoặc trình quản lý công việc cá nhân của bạn) để Dot vừa nắm thông tin từ Zalo vừa hỗ trợ xử lý công việc liền mạch trong một chỗ duy nhất.

Mọi dữ liệu đều nằm trọn trên máy chủ riêng của bạn (SQLite WAL cục bộ, không qua trung gian bên thứ ba), quản trị qua Portal PWA riêng chạy trên **Tailscale Serve**, và kết nối tới Dot qua **OpenAI Secure MCP Tunnel** tách biệt hai máy chủ MCP (chỉ đọc và quản trị/gửi tin).

## Overview

**Zalo Personal → ChatGPT Dot Bridge** is an open-source, self-hosted Linux bridge that connects your **personal Zalo account** (direct chats, groups, and Zalo Official Accounts) to **ChatGPT Dot** for your own personal workflow.

With this bridge running on your own machine or VPS, you can use **Dot** to:
- **Summarize action items & unanswered messages** (`waiting_for_me`) across personal chats, groups, and Zalo OAs while filtering out group chatter.
- **Review full conversation context & approve or command replies**, letting Dot send messages directly on Zalo with draft approval, idempotency, stale-context protection, and an instant Kill Switch.
- **Combine Zalo with whatever tools you already connect to your own Dot** (calendar, email, notes, task managers, spreadsheets, etc.) to build your personal AI workflow in one place.

All data stays strictly on your own server (local SQLite WAL), managed through a private **Tailscale Serve** PWA portal and exposed to Dot via **OpenAI Secure MCP Tunnel** with separate read-only and write/send MCP servers.

> **Trạng thái mặc định:** Chỉ dùng dữ liệu giả lập. Đăng nhập Zalo, đồng bộ lịch sử, gọi công cụ MCP và gửi tin đều mặc định bị khóa. [Điều 4.7 của Zalo](https://zalo.vn/dieukhoan/) cấm đăng nhập và sử dụng dịch vụ qua phần mềm bên thứ ba chưa được Zalo chấp thuận. Dự án dùng thư viện không chính thức [`zca-js`](https://github.com/RFS-ADRENO/zca-js). Hãy giữ các tính năng kết nối tài khoản thật ở trạng thái tắt khi chưa có chấp thuận của Zalo và căn cứ xử lý dữ liệu phù hợp.

## Điểm nổi bật bản v3.3 (tổng hợp v3.1 → v3.3)

- **Hỗ trợ Zalo Official Account (OA) toàn diện (v3.3):**
  - Tự động nhận diện tên và phân loại Zalo OA (`MiniProfileType.OA = 5`, `ZOA = 7`) qua `api.getMiniProfiles()` cho cả tin nhắn thời gian thực lẫn Sync v2, tự gắn nhãn `category='oa'` trong `thread_profiles`.
  - Gắn `oa_hook` trên WebSocket listener + bật `selfListen: true` để bắt đầy đủ tin 2 chiều với OA và cung cấp endpoint chẩn đoán `/ws/debug`, `/profiles/resolve`, `/unread`.
  - Thêm 2 công cụ MCP chỉ đọc mới: `zalo_list_oas` (liệt kê/lọc hội thoại Zalo OA) và `zalo_list_unread` (đọc đánh dấu chưa đọc trực tiếp từ Zalo `getUnreadMark`, gồm cả OA). Hỗ trợ trả lời OA trực tiếp qua `zalo_send_message` với `kind='direct'` và `thread=<OA thread ID>`.
- **Trích xuất Rich Bot Card, chữ ký AI `black_bold` và telemetry `read_state` (v3.2):** Tự trích xuất nội dung văn bản từ các thẻ bot/payload giàu định dạng, chữ ký AI mặc định kiểu `black_bold` (đen đậm, có fallback chữ thường) và bổ sung telemetry trạng thái đọc.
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
  (SO_PEERCRED + Tailscale-User-Login)         - Apple HIG PWA                               ├─ --mode zalo-readonly (:18770, 18 tools)
                                               - QR 90s (RAM) + Kill Switch                  └─ --mode zalo-send     (:18774, 8 tools)
                                               - Action Queue & Thread Profiles                          │
                                               - History Sync v2 & /messages Viewer            [OpenAI tunnel-client]
                                                                                                         │
                                                                                                   [ChatGPT Dot]
```

- **Không mở cổng công khai:** Mọi service nghe thuần trên `127.0.0.1` hoặc Unix socket `0600`.
- **Xác thực chủ trang 2 lớp (Fail-Closed):** `portal_server.py` kiểm tra `SO_PEERCRED` đúng tiến trình `tailscaled` + `Tailscale-User-Login == OWNER_TAILSCALE_LOGIN` + `X-Internal-Secret` + CSRF trên mọi `POST`.
- **Tách quyền:** `zalo-personal-readonly` có 18 công cụ chỉ đọc (bao gồm OA & unread). `zalo-personal-send` có 4 công cụ quản trị nội bộ và 3 công cụ gửi hoặc thả cảm xúc qua Kill Switch. Gửi văn bản và tệp hỗ trợ `idempotency_key` và kiểm tra ngữ cảnh trước khi gửi.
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

## Danh sách công cụ MCP (v3.3)

### `zalo-personal-readonly` (18 công cụ chỉ đọc)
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
- `zalo_search_messages` — Tìm kiếm toàn văn trên lịch sử tin nhắn đã đồng bộ theo từ khóa, tên người, tên Zalo OA hoặc tên nhóm.
- `zalo_list_oas` — Liệt kê & lọc các cuộc trò chuyện với Zalo Official Account (OA), kèm số tin và trạng thái chờ trả lời.
- `zalo_list_unread` — Kiểm tra danh sách hội thoại đang đánh dấu chưa đọc trực tiếp từ Zalo (gồm chat riêng, nhóm và Zalo OA với `is_oa=true`).

### `zalo-personal-send` (8 tools — 5 quản trị nội bộ + 3 gửi/react có Kill Switch)
- **Quản trị nội bộ (không gửi ra Zalo):**
  - `zalo_ack_live_page` — Xác nhận một trang đã đọc trên Bridge, trả về các ID mới xử lý.
  - `zalo_update_triage` — Cập nhật trạng thái từng tin (`waiting_for_me`, `waiting_for_them`, `done`, `ignored`) có lưu nhật ký.
  - `zalo_undo_triage` — Hoàn tác lần cập nhật trạng thái gần nhất của 1 tin.
  - `zalo_save_draft` — Tạo/cập nhật bản nháp có phiên bản gắn với `context_last_live_id`.
  - `zalo_set_thread_profile` — Phân loại mối quan hệ (`category`, `notes`) và bật/tắt cờ `auto_reply_allowed` khóa cứng theo `(kind, thread ID)`.
- **Gửi và tương tác trên Zalo (qua Kill Switch):**
  - `zalo_send_message` — Gửi văn bản sau khi kiểm tra bản nháp đã duyệt, đúng phiên bản, nội dung, người nhận, tin trích dẫn và ngữ cảnh. Yêu cầu `idempotency_key`.
  - `zalo_send_media` — Gửi tối đa 20 MiB, với bản nháp đã duyệt ràng buộc tên tệp, mã SHA-256 và nội dung chú thích. Nhận trực tiếp dữ liệu base64.
  - `zalo_react_message` — Thả cảm xúc vào một tin nhắn trong hội thoại được cấp quyền, khi tùy chọn riêng cho thao tác này đã được bật.

## Báo tin Zalo cho Dot qua Gmail

Bridge có thể gửi email tín hiệu ngay khi lưu tin đến, gộp các tin sát nhau và thử lại nếu gửi lỗi. Mặc định tính năng này tắt. Xem [cấu hình, cách bật tắt và giao thức đọc bù](docs/doorbell.md).

## Kiểm thử tự động
```bash
python3 tests/smoke_test.py
python3 tests/doorbell_test.py
```

## Tài liệu cài đặt bằng AI Agent & Kiểm thử
- [Prompt để AI Agent tự cài đặt A → Z](AI_AGENT_SETUP_PROMPT.md)
- [Bộ 12 Test Case cho AI Agent tự test với DOT](AI_AGENT_DOT_TEST_CASES.md)
- [Tài liệu bảo mật](SECURITY.md)
