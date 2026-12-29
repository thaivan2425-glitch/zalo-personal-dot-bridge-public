# Changelog — Zalo Personal → ChatGPT Dot Bridge

Tổng hợp toàn bộ các tính năng mới và lỗi đã được khắc phục từ bản phát hành đầu tiên đến bản **Bridge v3.5.2 & Desktop App v1.3.0 (macOS & Windows)**.

*Full changelog of all new features and bug fixes from the initial release through **Bridge v3.5.2 & Desktop App v1.3.0 (macOS & Windows)**.*

---

## Unreleased — Approved group mentions

- Real group @mentions via `zalo_save_draft` and `zalo_send_message`: explicit UID/name and optional quoted sender, verified member identity, UTF-16 spans, exact draft-version binding and idempotent receipt `mentioned_uids`. No @All; fail closed if identity or approval differs.
- Offline regression tests for migration, MCP forwarding, receipt guards and membership.

## Bridge v3.5.2 & Desktop App v1.3.0 (2026-12) — Speed & Context Understanding Pack (41 MCP Tools)

### Tính năng mới & Tối ưu tốc độ / New Features & Performance
- **Gói phần mềm VPS Linux hoàn chỉnh (`deploy/zalo-dot` CLI, `deploy/install.sh`, `deploy/build-vps-package.sh`):** Đóng gói bản cài VPS thành gói `.deb` (Ubuntu/Debian), `.tar.gz` (mọi Linux `systemd`) + `SHA256SUMS.txt` và trình cài 1 dòng tự cài Node 22, `python3-pil`, `libjxl-tools`, `poppler-utils`, `ffmpeg`, sinh đủ 4 token 256-bit (gồm `ZALO_MCP_ACCESS_TOKEN`), cài `zalo-inbox-maintenance.timer`, hỗ trợ wizard tương tác qua `/dev/tty`, kiểm tra input chặt chống injection và quản trị toàn diện bằng `/usr/local/bin/zalo-dot` (`status`, `doctor` kiểm chứng 41 tool MCP, `mode`, `kill-switch` đồng bộ API tức thì, `tunnel`, `doorbell`, `export-plugin`, `rotate-tokens`, `backup`, `upgrade`, `uninstall`), kèm bộ test tự động `tests/vps_package_test.py`.
- **Desktop App `v1.3.0` (macOS Apple Silicon & Windows 64-bit):** Đóng gói trọn bộ **Bridge `v3.5.2` (41 công cụ MCP: 24 Read-Only + 17 Send/Action, Full `zca-js@2.4.0` 172/174 API)** bên trong `.dmg` / `.zip` và `Setup.exe` / `Portable.exe`; cập nhật trình xuất `Zalo-Dot-ChatGPT-Plugin.zip` (`plugin-exporter.js`) và giao diện MCP lên chuẩn 41 công cụ.
- **1-call Pre-Reply Brief (`GET /reply-brief` + `zalo_get_reply_brief`, Read-Only #19):** Gom 4–5 lượt gọi MCP trước khi trả lời thành **1 lần gọi SQLite duy nhất (<20 ms)** trả về `thread_info`, `profile` (`category`, `notes`/alias, `auto_reply_allowed`), 15 tin nhắn gần nhất gọn nhẹ, 8 mẫu giọng văn `human_self` (tự fallback theo `category` hoặc `kind`), `pending_drafts`, `context_last_live_id`, và `suggested_idempotency_key`; tự báo `ambiguous=true` khi tên trùng.
- **Đọc nhiều ảnh/tệp trong 1 lượt (`zalo_get_media_batch`, Read-Only #20):** Nhận 1–4 `message_ids`, tự thu nhỏ ảnh lớn (`<=1024px` JPEG khi có Pillow, tự fallback an toàn khi không có Pillow) để giảm latency và tiết kiệm ngữ cảnh khi khách gửi liền nhiều ảnh.
- **Nén gọn & Tăng tốc 40× cho `zalo_list_action_queue` (`compact=true` mặc định + index `idx_inbox_live_triage`):** Bỏ các trường rỗng/metadata thừa, đính kèm sẵn `profile_notes`, giảm **~70% dung lượng JSON** và tăng tốc truy vấn hàng chờ xuống còn vài chục mili-giây trên hộp thư hàng trăm nghìn tin.
- **Đồng bộ tên gợi nhớ Zalo vào `thread_profiles` (`POST /thread-profiles/sync-aliases`):** Nạp an toàn `alias_list` vào `thread_profiles.notes` (tuyệt đối không ghi đè ghi chú/phân loại/cờ `auto_reply_allowed` người dùng đã cấu hình) và bổ khuyết `thread_summary.thread_name` cho nhóm.
- Nâng tổng số công cụ MCP lên **41 công cụ** (**24** `zalo-personal-readonly` + **17** `zalo-personal-send`), kèm kiểm thử tự động trong `tests/smoke_test.py` (#13) và `tests/security_desktop_test.py`.
- **Gắn chuẩn `origin="dot_sent"` cho nhóm lệnh gửi nâng cao (`zalo_send_rich`) & chống lỗi tra cứu nhắc hẹn:** Các thao tác `send_link`, `send_sticker`, `send_card`, `send_voice`, `send_video`, `send_bank_card`, `forward` trên `/zca/action` tự động đánh dấu fingerprint và ghi nhận `origin="dot_sent"` (không làm lẫn mẫu văn phong `human_self` và hỗ trợ thu hồi nhanh); `get_reminder` và `reminder_responses` xử lý an toàn mã `-1: null` khi nhắc hẹn thuộc hội thoại 1-1 hoặc đã bị xóa.
- **Phạm vi kho mã nguồn công khai (Pure Bridge & Tooling):** Gỡ bỏ tài liệu huấn luyện hành vi trợ lý khỏi kho công khai để giữ repository thuần túy về mã nguồn cầu nối, kiến trúc kết nối và danh mục công cụ MCP giữa Zalo Personal và ChatGPT Dot.

---

## Bridge v3.5.1 (2026-12) — SQLite Sync & Audit Hardening
- Bổ sung bảng `thread_summary` kèm 3 trigger đồng bộ tức thì và backfill một lần cho `src/api.py`, tăng tốc `/threads`, `/contacts/resolve` và `/search`.
- Bổ sung bảng `zca_action_log` (`GET/POST /zca/audit`), tự đồng bộ tức thì `thread_summary.thread_name` sau `group_rename`/`set_alias`, và tự dọn dữ liệu cũ định kỳ trong `src/maintenance.py`.

---

## Bridge v3.5.0 (2026-12)

### Tính năng mới / New Features
- **Tích hợp đầy đủ năng lực `zca-js@2.4.0` (172/174 API → 39 công cụ MCP: 22 Read-Only + 17 Send/Action):**
  - Bổ sung module `src/zca-extended.mjs` + 3 route cho phép trên `zalo-bridge.mjs` (`GET /zca/capabilities`, `POST /zca/read` với 66 thao tác chỉ đọc, `POST /zca/action` với 93 thao tác ghi/tương tác bảo vệ bởi **Kill Switch `send_enabled`**).
  - Bổ sung module `src/zalo_extended_tools.py` gắn vào `src/mcp_server.py`:
    - **4 công cụ chỉ đọc mới (`zalo-personal-readonly`: 18 → 22):** `zalo_user_lookup`, `zalo_group_inspect`, `zalo_board_and_reminders`, `zalo_chat_org_read` (tự che PIN hội thoại ẩn, không lộ cookie/context phiên).
    - **8 công cụ hành động mới (`zalo-personal-send`: 9 → 17):** `zalo_send_rich`, `zalo_manage_reminders`, `zalo_manage_polls_notes`, `zalo_manage_chat_org`, `zalo_manage_friends`, `zalo_manage_groups`, `zalo_manage_business`, `zalo_manage_account`.
  - **Khóa an toàn 3 lớp:** Kill Switch (`send_enabled`) + `confirm=true` cho thao tác nhạy cảm + mã `danger_confirm` tường minh (`DELETE_CHAT`, `CHANGE_OWNER`, `DISPERSE_GROUP`, `UPDATE_PIN`, `RESET_PIN`, `LOGOUT_ZALO`) cho thao tác không thể đảo ngược.
- **Proactive Doorbell phân tầng (`src/doorbell.py`):**
  - Thêm `group_coalesce_seconds`, `skip_ignored_noise`, và `skip_categories` (`["oa", "fyi", "news", "muted"]`): tin nhắn 1-1 người thật và `@mention`/reply chủ tài khoản đánh thức ngay; nhóm thường gom theo cửa sổ cấu hình; bỏ đánh thức tức thì cho OA/nhiễu (vẫn lưu đủ trong SQLite).
- **Cập nhật Bộ kiểm thử kỹ thuật & Plugin metadata (`AI_AGENT_DOT_TEST_CASES.md`, `desktop/electron/plugin-exporter.js`):**
  - Bổ sung kịch bản kiểm thử kỹ thuật `TC-14` & `TC-15` cho nhóm tool mở rộng và khóa an toàn 3 lớp, cập nhật danh mục công cụ MCP đóng gói trong Desktop App.

### Sửa lỗi & Tối ưu hiệu năng / Bug Fixes & Performance
- **Tối ưu tốc độ `/contacts/resolve` và `/search` theo tên hội thoại (`src/api.py`):** Chuyển sang tra cứu qua `thread_summary` với chuẩn hóa Unicode & tiếng Việt không dấu (`_fold_vn`) + chỉ mục `idx_inbox_thread_recv`, loại bỏ hoàn toàn lỗi 504 timeout trên hộp thư hàng trăm nghìn tin nhắn.
- **Thu gọn payload JSON (`src/mcp_server.py`):** Bỏ `indent=2` trên `zalo_list_inbox` và `zalo_list_action_queue`, giảm ~28% dung lượng trả về giúp hạn chế reset sandbox phía ChatGPT Dot.
- **Chống race condition `/readyz` & tăng tốc hồi phục Tunnel (`deploy/systemd/zalo-mcp-*-tunnel.service.example`):** Bổ sung `ExecStartPre` chờ cổng local `/health` sẵn sàng trước khi chạy `tunnel-client` và tinh chỉnh `CONTROL_PLANE_POLL_TIMEOUT=10s` / `GUARDRAIL=4s`.

---

## Bridge v3.4.1 & Desktop App v1.2.2 (2026-12)

### Tính năng mới / New Features
- **Thu hồi tin nhắn Zalo cho Dot (`zalo_recall_message` / `POST /send/recall`):**
  - Cho phép **ChatGPT Dot thu hồi (unsend) tin nhắn hai phía** qua `zca-js` `api.undo({ msgId, cliMsgId }, threadId, type)` (trong khung thời gian thu hồi của Zalo, ~24 giờ; vẫn chịu sự kiểm soát của **Kill Switch** `send_enabled`).
  - **Tự động sửa sai tức thì (`origin='dot_sent'`):** Khi Dot nhắn nhầm người hoặc sai nội dung, Dot có thể gọi ngay `zalo_recall_message` theo `message_id`, `event_id` (`zalo_msg_id`) hoặc `idempotency_key` mà không cần duyệt lại bản nháp trên Portal.
  - **Thu hồi tin của chủ tài khoản theo yêu cầu (`origin='human_self'`):** Bắt buộc truyền `confirm_human_message=true` và chỉ thực hiện khi người dùng yêu cầu rõ ràng; chặn tuyệt đối thu hồi tin của người khác (`not_outbound_message`).
  - **Lưu trữ & bù `cliMsgId` tự động:** Ghi nhận `cliMsgId` trên `adapter.mjs`, Sync v2 và phản hồi `/send/text` + `/send/media`; tự động backfill `cliMsgId` từ echo `selfListen` trùng `(kind, thread, event)` trong `api.py` mà không gây lỗi `409 Conflict`.
  - **Đồng bộ sự kiện `undo` thời gian thực & nhật ký kiểm toán (`recall_log`):** Lắng nghe `api.listener.on('undo', ...)` cập nhật tức thì cờ `recalled=true` trên `inbox`, chuyển trạng thái `send_receipts` sang `RECALLED`, ghi vết đầy đủ vào bảng `recall_log`, và hỗ trợ gọi lặp an toàn (idempotent).
  - Nâng tổng số công cụ MCP lên **27 công cụ** (**18** `zalo-personal-readonly` + **9** `zalo-personal-send`).
- **Desktop App `v1.2.2` (macOS & Windows):** Đóng gói lại sạch với backend **v3.4.1** đầy đủ (`zalo_recall_message`, cập nhật kỹ năng plugin & nhãn UI 27 công cụ, trình xem media `/m/<id>`, render ảnh PDF scan và sửa allowlist CDN `.dlfl.vn`/`.zalo.cloud`).

---

## Bridge v3.4.0 & Desktop App v1.2.1 (2026-12)

### Tính năng mới / New Features

#### 1. Ứng dụng máy tính Zalo Dot Desktop (macOS Apple Silicon & Windows 64-bit) — `v1.2.1`
- **Đóng gói độc lập 100% (Zero-Dependency):** Tích hợp sẵn Electron + Node.js 22 + Python 3.12 độc lập + `cloudflared` bên trong bộ cài (`.dmg`/`.zip` cho macOS Apple Silicon, `Setup.exe` & `Portable.exe` cho Windows 10/11 x64). Người dùng không cần cài Python, Node.js hay gõ bất kỳ dòng lệnh nào.
- **Giao diện Chế độ Đơn giản (3 bước kết nối):** Quét mã QR Zalo cá nhân (lưu tạm RAM 90 giây) → Bấm 1 nút xuất file `Zalo-Dot-ChatGPT-Plugin.zip` đã nhúng sẵn đường truyền bảo mật → Dán câu lệnh kích hoạt vào ChatGPT Dot.
- **Xuất bộ Plugin ChatGPT (.zip) tự động:** Hỗ trợ xuất bản gộp 1 file (`all-in-one`) cho người dùng phổ thông hoặc tách riêng 2 plugin (`zalo-personal-readonly` & `zalo-personal-send`) cho người dùng nâng cao, kèm sẵn mô tả kỹ thuật danh mục công cụ MCP (`SKILL.md`).
- **Đa chế độ đường truyền & Link cố định miễn phí:**
  - **Cloudflare Quick Tunnel** (mặc định, tự động 100%, không cần tài khoản).
  - **Tailscale Funnel** (miễn phí vĩnh viễn trên chính máy cá nhân — tích hợp **Local Unified MCP Gateway** định tuyến `/ro/t/...` và `/send/t/...` qua 1 cổng duy nhất để tắt máy mở lại không đổi link).
  - **Cloudflare Named Tunnel** (tên miền riêng cố định), **OpenAI Secure MCP Tunnel**, và **Local-only**.
- **Điều khiển an toàn hằng ngày:** Công tắc Kill Switch (`Cho phép Dot gửi tin nhắn Zalo thay bạn` — mặc định TẮT), tự khởi động cùng hệ thống, thu nhỏ xuống khay hệ thống (System Tray) chạy ngầm liên tục, đổi khóa bảo mật 256-bit (`Rotate Token`) trong 1 chạm và tự động ẩn bí mật trong nhật ký ứng dụng.
- **Tương thích đa nền tảng cho backend (`api.py`, `portal_server.py`, `mcp_server.py`, `zalo-bridge.mjs`):**
  - Chế độ `--local-port` cho `portal_server.py` (chạy trên macOS/Windows mà không cần Unix socket `SO_PEERCRED` của Linux).
  - Bảo vệ an toàn `safe_chmod` / `umask` trên Windows, tự tìm `djxl`/`ffmpeg`/`pdftotext` qua `shutil.which`, và bổ sung bộ trích xuất văn bản PDF thuần Python khi máy không cài `poppler`.

#### 2. Bảo mật nâng cao cho Desktop & MCP Endpoint
- **Ẩn `/health` qua tunnel công khai:** Mọi yêu cầu `GET /health` đi qua reverse proxy/tunnel (`CF-Connecting-IP`, `Cf-Ray`, `X-Forwarded-For`, `X-Forwarded-Host`) đều trả `404`.
- **Chặn MCP chưa xác thực qua tunnel:** Mọi yêu cầu `/mcp` đi qua tunnel không có token hợp lệ trả `401`; hỗ trợ xác thực path-token 256-bit `/t/<token>/mcp` bằng `secrets.compare_digest`, không phát wildcard CORS, bổ sung `X-Content-Type-Options: nosniff`.
- **Chống DNS-rebinding trên Portal cục bộ:** `LocalFrontProxyHandler` từ chối mọi `Host` header không thuộc `127.0.0.1` / `localhost` với mã `403`.
- **Kiểm thử bảo mật tự động:** Thêm bộ kiểm thử `tests/security_desktop_test.py` chạy trực tiếp trên CI.

#### 3. Báo tin tức thì qua Email tín hiệu — Doorbell (`v3.4`)
- **Email tín hiệu không chứa dữ liệu cá nhân (`src/doorbell.py`, `docs/doorbell.md`):** Khi có tin Zalo mới, tiến trình nền gửi email văn bản cố định (không chứa tên người nhắn, nội dung tin, liên kết, tệp hay ID Zalo) để đánh thức ChatGPT Dot qua Gmail/Dotmail.
- **Gộp sự kiện & thử lại bền bỉ:** Tự động gộp tối đa 200 sự kiện trong cửa sổ `cooldown_seconds` (mặc định 3 giây) và thử lại theo cấp số nhân tối đa 8 lần khi SMTP lỗi.
- **Con trỏ dùng chung & công cụ MCP mới `zalo_ack_live_page`:** Bổ sung chế độ đọc `source="unprocessed"` trên `zalo_list_inbox` và công cụ `zalo_ack_live_page` trên `zalo-personal-send` (nâng tổng số công cụ MCP lên **26 công cụ**: 18 chỉ đọc + 8 quản trị/gửi), kèm bộ kiểm thử tự động `tests/doorbell_test.py`.

#### 4. Trình xem Media `/m/<id>`, Đọc PDF Scan bằng ảnh MCP & Bảo trì chống phình dung lượng
- **Trình xem Media riêng qua Portal (`/m/<id>`):** Hỗ trợ stream video/ảnh/tài liệu bằng HTTP `Range` trực tiếp qua Tailscale Serve (`PORTAL_PUBLIC_URL`), trả về liên kết gọn `media_view_url` trong `zalo_get_media`.
- **Tự động render PDF dạng ảnh scan sang MCP image:** Khi tệp PDF không có lớp chữ (PDF scan), `zalo_get_media` tự chuyển các trang đầu thành ảnh JPEG gửi trực tiếp cho ChatGPT Dot xem và lược bỏ `file_base64` thô gây nặng payload.
- **Bảo trì chống phình dung lượng tự động (`src/maintenance.py`):** Bổ sung script & systemd timer (`zalo-inbox-maintenance.{service,timer}.example`) giúp dọn cache media cũ và tối ưu SQLite định kỳ trên VPS.

---

## Bridge v3.3 (2026-12)

### Tính năng mới / New Features
- **Hỗ trợ Zalo Official Account (OA) toàn diện:**
  - Tự động phân giải tên và gắn nhãn `category='oa'` cho Zalo OA (`MiniProfileType.OA = 5`, `ZOA = 7`) qua `api.getMiniProfiles()` cho cả tin thời gian thực lẫn Sync v2.
  - Gắn `oa_hook` trên WebSocket listener để bắt đầy đủ tin 2 chiều với OA; bổ sung endpoint chẩn đoán `/ws/debug`, `/profiles/resolve`, `/unread`.
  - Thêm 2 công cụ MCP chỉ đọc mới: `zalo_list_oas` (liệt kê & lọc Zalo OA) và `zalo_list_unread` (đọc trạng thái chưa đọc trực tiếp từ Zalo `getUnreadMark`, gồm cả OA) — nâng `zalo-personal-readonly` từ 16 lên **18 công cụ**.
  - Hỗ trợ trả lời Zalo OA trực tiếp qua `zalo_send_message` (`kind='direct'`).
- **Tài liệu cài đặt tự động cho AI Agent & Bộ 12 Test Case:**
  - Thêm `AI_AGENT_SETUP_PROMPT.md` (runbook A → Z Phase 0 → Phase 7 song ngữ Việt/Anh).
  - Thêm `AI_AGENT_DOT_TEST_CASES.md` (12 kịch bản tự kiểm thử đầu cuối `TC-01` → `TC-12` cùng DOT).
- **Siết chặt bảo mật Portal & CI:** Bổ sung quy tắc `.gitignore`, kiểm tra bảo mật trong `tests/smoke_test.py` và GitHub Actions CI.

---

## Bridge v3.2 (2026-12)

### Sửa lỗi & Cải tiến / Fixes & Improvements
- **Bật `selfListen: true` cho luồng live & OA:** Ghi nhận đầy đủ tin nhắn chiều đi từ chính chủ tài khoản và tương tác 2 chiều với Zalo OA.
- **Trích xuất Rich Bot Card:** Tự động bóc tách văn bản có nghĩa từ các thẻ tin nhắn bot / payload giàu định dạng thay vì trả chuỗi rỗng.
- **Chữ ký AI `black_bold` & Telemetry `read_state`:** Mặc định chữ ký AI kiểu đen đậm (có fallback chữ thường) và bổ sung telemetry trạng thái đã đọc.

---

## Bridge v3.1 (2026-12)

### Tính năng mới / New Features
- **Máy trạng thái biên nhận gửi (`NOT_FOUND`, `PENDING`, `SENT`, `FAILED`, `UNKNOWN`):** Hỗ trợ tra cứu đơn lẻ (`zalo_get_send_receipt`) và hàng loạt tối đa 50 biên nhận (`zalo_get_send_receipts_batch`) kèm cờ `retry_allowed`.
- **Canary kiểm tra luồng đọc:** Xác minh nhanh sức khỏe luồng đọc ngay trong `zalo_inbox_status`.
- **Lọc lịch sử theo khoảng thời gian & phân trang 2 chiều:** `zalo_read_thread` hỗ trợ `since_ts`, `until_ts`, `before_id`, `after_id`.
- **Chuẩn hóa media & phân biệt ảnh xem trước:** Tách rõ tệp gốc với ảnh xem trước (`is_preview`, `allow_preview`).
- **Xác thực `@mention` thật, trích dẫn chặt (`quote_event_id`) & kiểm tra ngữ cảnh:** Bản nháp gửi văn bản/media phải khớp phiên bản đã duyệt, người nhận, tin trích dẫn, mã SHA-256 tệp và ngữ cảnh mới nhất (`409 context_changed`).
- **Tra cứu liên hệ đa ứng viên (`zalo_resolve_contact`):** Trả danh sách ứng viên khi tên bị trùng thay vì đoán nhầm người nhận.

---

## Bridge v3.0 & Core Engine (v1.0 → v3.0)

### Tính năng mới / New Features
- **Ghi nhận tin chiều đi chính chủ (`origin='human_self'`):** Tự nhận biết bạn đã trả lời từ điện thoại/Zalo PC để chuyển `waiting_for_me` → `waiting_for_them` hoặc đóng đúng tin được trích dẫn.
- **Phân loại nhóm thông minh theo `@mention`:** Tin trong nhóm chỉ `@tag` người khác tự động gắn `ignored`; tin `@tag` bạn, `@All` hoặc trích dẫn tin bạn vào `waiting_for_me` kèm `triage_reason`.
- **Tách luồng `live` và lịch sử `sync`:** Tránh lịch sử đồng bộ cũ làm nhiễu hàng chờ công việc hiện tại.
- **Mẫu giọng văn thuần khiết (`zalo_get_style_samples`):** Chỉ lấy tin do chính bạn viết (`human_self`), loại trừ 100% tin AI gửi (`dot_sent`) và tin chuyển tiếp (`forward`).
- **Portal PWA v3 (Apple HIG):** Thêm giao diện Hàng chờ công việc (`waiting_for_me` / `waiting_for_them`, Xong / Bỏ qua / Hoàn tác) và Hồ sơ hội thoại (`zalo_list_thread_profiles`, `zalo_set_thread_profile`, cờ `auto_reply_allowed` khóa cứng theo `(kind, thread_id)`).
- **Sync Engine v2 (`src/resilient-sync.mjs`):** Mốc đồng bộ riêng từng hội thoại (watermarks), đồng bộ tăng dần (delta sync), tự điều chỉnh kích thước lô chống rớt `1006`, hỗ trợ Tạm dừng / Tiếp tục / ETA.
- **Đọc media đa định dạng & tìm kiếm toàn văn:** Giải mã ảnh JXL → JPG, tìm kiếm toàn văn SQLite FTS5, trích xuất văn bản PDF/DOCX/TXT/CSV/JSON/MD, hỗ trợ trích dẫn & thả cảm xúc, thông báo PWA, trình cài 1 dòng `deploy/install.sh` và GitHub Actions CI.

---

## Tổng hợp các lỗi quan trọng đã sửa / Consolidated Bug Fixes

| Hạng mục | Lỗi gặp phải | Cách khắc phục |
| --- | --- | --- |
| **SQLite đồng thời (503)** | Gọi nhiều công cụ MCP song song gây lỗi `503` do dùng chung kết nối SQLite giữa các luồng | Chuyển sang kết nối SQLite riêng theo từng luồng (per-thread connections) và chuẩn hóa sắp xếp hộp thư mới nhất lên đầu |
| **Emoji / UTF-8 lỗi (503)** | Byte emoji không chuẩn từ dữ liệu đồng bộ làm sập truy vấn SQLite với mã `503` | Thiết lập `sqlite3` `text_factory` với chế độ `UTF-8 replace` |
| **UTF-16 lone surrogates** | Ký tự surrogate đơn lẻ gây lỗi tuần tự hóa JSON ở `api.py` và `mcp_server.py` | Bổ sung bộ lọc làm sạch UTF-16 lone surrogates trước khi trả JSON |
| **Hiệu năng & ngắt kết nối socket** | Truy vấn chậm khi hộp thư lớn và lỗi ngoại lệ khi client ngắt kết nối đột ngột | Bổ sung SQLite indexes, TTL cache và xử lý an toàn `BrokenPipeError` / `ConnectionResetError` |
| **Portal v3 ghi đè form** | Vòng lặp poll trạng thái 3.5 giây làm xóa trắng form Hồ sơ hội thoại đang nhập, lọc sidebar sai phạm vi, mất badge hồ sơ và lỗi khi `limit=null` | Chặn poll ghi đè form đang chỉnh sửa, giới hạn đúng phạm vi bộ lọc sidebar, giữ nguyên badge hồ sơ và xử lý an toàn `limit=null` |
| **Thiếu tin tự gửi & OA / Bot Card** | Không bắt được tin nhắn tự gửi từ điện thoại / tin OA 2 chiều và trả rỗng với thẻ bot giàu định dạng | Bật `selfListen: true`, gắn `oa_hook`, phân giải OA qua `getMiniProfiles()`, và thêm bộ trích xuất Rich Bot Card |
| **Tải tệp PDF/Excel báo `no_cdn_url`** | `extractAttachmentMeta` không giữ lại URL `href`/`thumb` hợp lệ khi nhận tin live PDF/Excel | Xác thực và lưu giữ URL thuộc danh sách Zalo CDN an toàn (`safeZaloCdnUrl`) ngay khi nhận tin live |
| **PDF/Excel chỉ tải ảnh xem trước** | Tên miền CDN tệp `.dlfl.vn` và `.zalo.cloud` chưa nằm trong danh sách cho phép | Bổ sung `.dlfl.vn` và `.zalo.cloud` vào `ALLOWED_ZALO_CDN_SUFFIXES` ở cả `adapter.mjs`, `api.py` và `zalo-bridge.mjs` |
| **Iframe Portal trên Electron** | Nạp Portal qua `file://` → `http://127.0.0.1` bị chặn cookie `SameSite` trên Desktop App | Tự động gắn header `X-Portal-Key` ở tầng Electron `webRequest.onBeforeSendHeaders` |
| **Tài liệu & đồng bộ phiên bản** | Tên bộ cài trong `HUONG_DAN_SU_DUNG.md` ghi `1.2.0` trong khi bộ cài là `1.2.1`; số lượng tool `zalo-personal-send` ghi 7 thay vì 8 | Cập nhật đồng bộ toàn bộ lên `v1.2.1` và 26 công cụ MCP (`18 readonly` + `8 send`) |
