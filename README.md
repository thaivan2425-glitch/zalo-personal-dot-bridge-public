<p align="center">
  <img src="assets/bridge-logo.png" alt="Zalo Personal → ChatGPT Dot Bridge" width="144" height="144">
</p>

<h1 align="center">Zalo Personal → ChatGPT Dot Bridge</h1>

<p align="center">
  <strong>Biến hộp thư Zalo cá nhân thành trợ lý công việc chủ động cùng ChatGPT Dot — 100% dữ liệu nằm trên máy bạn.</strong>
</p>

<p align="center">
  <strong>Tiếng Việt</strong> · <a href="README.en.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest"><img src="https://img.shields.io/badge/Release-v3.5.2%20%7C%20Desktop%20v1.3.0-0066FF?style=for-the-badge" alt="Release v3.5.2 | Desktop v1.3.0"></a>
  <a href="https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest"><img src="https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-2ea44f?style=for-the-badge" alt="Platforms"></a>
  <a href="#danh-sách-41-công-cụ-mcp"><img src="https://img.shields.io/badge/MCP%20Tools-41%20(24%20Read%20%2B%2017%20Send)-7c3aed?style=for-the-badge" alt="41 MCP Tools"></a>
  <a href="SECURITY.md"><img src="https://img.shields.io/badge/Privacy-Local--First%20%26%20Kill%20Switch-111827?style=for-the-badge" alt="Local-First Privacy"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#tải-ứng-dụng-desktop-macos--windows"><strong>Tải App Mac & Windows</strong></a> ·
  <a href="#cách-2-chạy-247-trên-máy-chủ-gói-phần-mềm-vps-linux-zalo-dot"><strong>Cài VPS Linux (zalo-dot)</strong></a> ·
  <a href="#demo-thực-tế">Xem Demo</a> ·
  <a href="#tính-năng-nổi-bật">Tính năng</a> ·
  <a href="#danh-sách-41-công-cụ-mcp">41 Công cụ MCP</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="SECURITY.md">Bảo mật</a>
</p>

---

## Tải ứng dụng Desktop (macOS & Windows)

Không cần VPS. Không cần cài Python hay Node.js. Không cần gõ dòng lệnh. **Tải về, quét QR Zalo, và kết nối ChatGPT Dot chỉ trong 3 bước.**

| Nền tảng | Bộ cài khuyên dùng | Tải trực tiếp (`Desktop v1.3.0`) | Ghi chú |
| --- | --- | --- | --- |
| **macOS (Apple Silicon M1/M2/M3/M4)** | Bộ cài `.dmg` | [**Tải Zalo-Dot-1.3.0-macOS-arm64.dmg**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-1.3.0-macOS-arm64.dmg) | Kéo thả vào **Applications** ([bản `.zip`](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-1.3.0-macOS-arm64.zip)) |
| **Windows 10 / 11 (64-bit)** | Bộ cài 1-click `.exe` | [**Tải Zalo-Dot-Setup-1.3.0-Windows-x64.exe**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-Setup-1.3.0-Windows-x64.exe) | Tự tạo shortcut Desktop & tự khởi động |
| **Windows 10 / 11 (Portable)** | Chạy ngay không cần cài | [**Tải Zalo-Dot-Portable-1.3.0-Windows-x64.exe**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/Zalo-Dot-Portable-1.3.0-Windows-x64.exe) | Phù hợp chạy thử hoặc lưu USB |
| **Kiểm tra toàn vẹn tệp** | Mã băm SHA-256 | [**SHA256SUMS.txt**](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest/download/SHA256SUMS.txt) | Xem đầy đủ trên [GitHub Releases](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/releases/latest) |

> Xem hướng dẫn cài đặt & sử dụng chi tiết bằng tiếng Việt tại [desktop/HUONG_DAN_SU_DUNG.md](desktop/HUONG_DAN_SU_DUNG.md).

---

## Demo thực tế

<p align="center">
  <img src="assets/dot-workflow-demo.gif" alt="DOT tìm tin cần trả lời, theo dõi người đang chờ phản hồi và lưu bản nháp để bạn duyệt trước khi gửi">
</p>

*Minh họa quy trình thực tế: DOT tự động lọc tin cần trả lời, chỉ rõ ai đang chờ phản hồi, đọc lại ngữ cảnh cũ và soạn sẵn bản nháp ở trạng thái **Chờ duyệt** — chỉ gửi đi khi bạn đồng ý.*

---

## Tại sao bạn cần Zalo Personal → ChatGPT Dot Bridge?

Mỗi ngày công việc trên Zalo bị phân mảnh giữa hàng chục chat 1-1, nhóm dự án ồn ào và tin nhắn từ Zalo OA. Bạn dễ bỏ sót lời hẹn, quên trả lời khách hàng, hoặc mất hàng chục phút cuộn lịch sử chỉ để tìm lại một file PDF.

**Zalo Personal → ChatGPT Dot Bridge** kết nối hộp thư Zalo cá nhân với **ChatGPT Dot** qua chuẩn mở **Model Context Protocol (MCP)**, giúp bạn làm việc theo cách hoàn toàn mới:

- **Không còn trôi việc:** Hỏi Dot *"Hôm nay ai đang chờ tôi trả lời và tôi đang chờ ai?"* — Dot tự lọc nhiễu nhóm chat, tách rõ tin `@tag` bạn khỏi tin tán gẫu, và tự cập nhật khi bạn đã nhắn trả lời từ điện thoại.
- **Trả lời đúng giọng văn của chính bạn:** Dot học phong cách nhắn tin thuần khiết của bạn (`human_self`), đọc đủ ảnh/PDF/DOCX đính kèm và soạn nháp sẵn để bạn duyệt 1 chạm.
- **Dùng mọi nơi trên điện thoại & máy tính:** Chỉ cần app Desktop chạy ngầm trên máy cá nhân (hoặc chạy 24/7 trên VPS Linux), bạn có thể mở ChatGPT Dot trên iOS, Android hay Web ở bất cứ đâu.
- **Quyền riêng tư tuyệt đối (Local-First):** Toàn bộ cơ sở dữ liệu SQLite, lịch sử và tệp đính kèm lưu **ngay trên máy của bạn**, không qua máy chủ trung gian của bên thứ ba. Quyền gửi tin có **Kill Switch** tắt mặc định.

---

## Tính năng nổi bật

| Nhóm tính năng | Khả năng nổi bật |
| --- | --- |
| **Ứng dụng Desktop Mac & Windows (`v1.3.0`)** | Đóng gói sẵn Node 22 + Python 3.12 + `cloudflared` + trọn bộ 41 công cụ MCP (`Bridge v3.5.2`). Quét QR ngay trong app, xuất file `Zalo-Dot-ChatGPT-Plugin.zip` chỉ với 1 nút bấm, hỗ trợ **Tailscale Funnel** giữ link cố định miễn phí vĩnh viễn. |
| **Gói phần mềm VPS Linux (`zalo-dot` CLI + `.deb` / `.tar.gz`)** | Cài 1 dòng cho Ubuntu/Debian (tự cài Node 22, Python Pillow, JXL/Poppler/FFmpeg, đủ 4 token 256-bit, 8 systemd services + maintenance timer, gắn `PORTAL_PUBLIC_URL`). Quản trị toàn diện qua `/usr/local/bin/zalo-dot` (`doctor`, `mode`, `kill-switch`, `tunnel`, `doorbell`, `export-plugin`, `backup`, `upgrade`). |
| **Hàng chờ công việc & lọc nhóm thông minh** | Tách bạch luồng `live` và lịch sử `sync`; phân loại `waiting_for_me` / `waiting_for_them`; nhận diện `@mention` trong nhóm để bỏ qua tin chỉ tag người khác; tự cập nhật trạng thái khi bạn trả lời từ điện thoại (`selfListen`). |
| **Hỗ trợ Zalo Official Account (OA) & Chưa đọc** | Tự động nhận diện tên và hội thoại Zalo OA (`getMiniProfiles`, `oa_hook`), liệt kê riêng qua `zalo_list_oas`, đọc đánh dấu chưa đọc trực tiếp từ Zalo qua `zalo_list_unread`, và hỗ trợ trả lời trực tiếp cho OA. |
| **Tìm kiếm toàn văn & Đọc tệp đa định dạng** | Tìm kiếm siêu nhanh SQLite FTS5 theo từ khóa, tên người/nhóm/OA; giải mã ảnh JXL → JPG; trích xuất văn bản từ PDF/DOCX/TXT/CSV/JSON/MD; **tự render trang PDF scan thành ảnh gửi trực tiếp cho Dot**; hỗ trợ tải tệp gốc PDF/Excel qua Zalo CDN (`.dlfl.vn`, `.zalo.cloud`); trình xem media `/m/<id>` streaming HTTP Range & dọn rác tự động `maintenance.py`. |
| **Soạn nháp đúng giọng, Gửi & Thu hồi tin an toàn** | Học giọng văn thuần `human_self` (loại trừ 100% tin AI gửi & chuyển tiếp); lưu bản nháp theo phiên bản; chống gửi trùng bằng `idempotency_key` + biên nhận gửi; chặn gửi nếu hội thoại vừa có tin mới (`409 context_changed`); **thu hồi tin nhắn hai phía (`zalo_recall_message`) khi Dot nhắn lộn hoặc theo yêu cầu của bạn**; Kill Switch bật/tắt tức thì. |
| **Báo tin tức thì qua Email tín hiệu (Doorbell)** | Gửi email văn bản cố định **không chứa bất kỳ dữ liệu cá nhân nào** khi có tin Zalo mới để đánh thức Dot ngay lập tức, gộp sự kiện 3 giây, thử lại 8 lần và đồng bộ con trỏ đọc bù `zalo_ack_live_page`. |
| **Đồng bộ lịch sử bền bỉ (Sync Engine v2)** | Lưu mốc riêng từng hội thoại (watermarks), chạy delta không trùng lặp, tự hạ kích thước lô chống rớt kết nối `1006`, hỗ trợ tạm dừng / tiếp tục / ước tính ETA. |

---

## Chọn cách cài đặt

### Cách 1 (Khuyên dùng): Ứng dụng Zalo Dot Desktop cho macOS & Windows

Phù hợp cho **mọi người dùng** muốn cài nhanh trong 2 phút mà không cần VPS hay kỹ thuật dòng lệnh:

1. **Cài ứng dụng:** Tải bộ cài [macOS `.dmg` hoặc Windows `Setup.exe` / `Portable.exe`](#tải-ứng-dụng-desktop-macos--windows) và mở ứng dụng **Zalo Dot**.
2. **Đăng nhập Zalo cá nhân:** Bấm **Hiện mã QR đăng nhập Zalo** và quét bằng Zalo trên điện thoại (QR chỉ giữ trong RAM 90 giây).
3. **Kết nối ChatGPT Dot (3 nút bấm):**
   - Bấm **`1. Tải file kết nối ChatGPT`** → tạo sẵn `Zalo-Dot-ChatGPT-Plugin.zip`.
   - Bấm **`2. Mở trang cài đặt ChatGPT`** → tải file `.zip` vừa tạo lên.
   - Bấm **`3. Copy câu lệnh kích hoạt`** → dán vào khung chat với Dot.
4. *(Tùy chọn miễn phí)* Bật **Tailscale Funnel** ngay trên Trang chính của app để có **link HTTPS cố định vĩnh viễn** — tắt máy bật lại Dot vẫn tự kết nối mà không cần mua tên miền hay VPS.

### Cách 2 (Chạy 24/7 trên máy chủ): Gói phần mềm VPS Linux (`zalo-dot`)

Phù hợp cho người dùng muốn bridge hoạt động 24/7 trên Ubuntu/Debian VPS, quản trị qua **Tailscale Serve** (tailnet-only), **OpenAI Secure MCP Tunnel** và công cụ CLI `zalo-dot`:

- **Cài 1 dòng (nhanh nhất — hỗ trợ cả Wizard tương tác lẫn truyền cờ tự động):**
  ```bash
  # Chạy tương tác (tự hỏi email Tailscale, chế độ chạy và gợi ý cài Tailscale nếu chưa có)
  curl -fsSL https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/deploy/install.sh | sudo bash

  # Hoặc cài tự động 1 lệnh (bật sẵn chế độ live với đủ 41 công cụ MCP, Kill Switch vẫn TẮT mặc định)
  curl -fsSL https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/deploy/install.sh | sudo bash -s -- --tailscale-login you@example.com --mode live
  ```
- **Hoặc cài từ gói phần mềm đóng gói (`.deb` / `.tar.gz`):**
  ```bash
  # Cài trên Ubuntu/Debian bằng gói .deb
  sudo apt install ./zalo-dot-bridge_3.5.2_all.deb
  sudo zalo-dot setup --tailscale-login you@example.com --mode live

  # Hoặc cài từ gói .tar.gz trên mọi Linux systemd
  tar -xzf zalo-dot-vps-3.5.2-linux.tar.gz && cd zalo-dot-vps-3.5.2-linux
  sudo ./install.sh --tailscale-login you@example.com --mode live
  ```

<details>
<summary><strong>Danh sách lệnh quản trị VPS bằng <code>zalo-dot</code> CLI (bấm để xem)</strong></summary>

| Lệnh | Công dụng |
| --- | --- |
| `sudo zalo-dot status` | Xem trạng thái 8 service + timer, phiên Zalo, Portal URL, Kill Switch & Doorbell |
| `sudo zalo-dot doctor` | Kiểm tra chẩn đoán đầy đủ: deps, quyền `600`/`700`, loopback-only, Tailscale Funnel OFF, và xác nhận đủ **41 công cụ MCP** (`24 RO + 17 Send`) |
| `sudo zalo-dot mode <live\|eval\|status>` | Chuyển chế độ chạy thật (bật Zalo + 41 MCP) hoặc chế độ thử nghiệm an toàn qua systemd drop-in |
| `sudo zalo-dot kill-switch <on\|off\|status>` | Bật/tắt tức thì công tắc gửi tin Zalo qua API (0 ms downtime) |
| `sudo zalo-dot tunnel setup-openai` | Cấu hình & khởi chạy 2 OpenAI Secure MCP Tunnel (`readonly` + `send`, quyền `600`) |
| `sudo zalo-dot doorbell setup\|on\|off\|status` | Cấu hình SMTP Gmail/Dotmail báo tin tức thì và bật/tắt nhanh |
| `zalo-dot export-plugin --ro-url ... --send-url ...` | Xuất file `Zalo-Dot-ChatGPT-Plugin.zip` (gộp hoặc `--mode split`) trực tiếp từ VPS |
| `sudo zalo-dot rotate-tokens` | Đổi mới cả 4 khóa 256-bit và tự khởi động lại dịch vụ |
| `sudo zalo-dot backup [file.tar.gz]` | Sao lưu online an toàn SQLite + cấu hình + session (`chmod 600`) |
| `sudo zalo-dot upgrade [url\|tar.gz\|dir]` | Nâng cấp mã nguồn mới mà giữ nguyên 100% DB, session, token & cấu hình |
| `sudo zalo-dot logs [api\|bridge\|portal\|ro\|send\|tunnels\|all]` | Xem nhật ký trực tiếp theo từng dịch vụ |
| `sudo zalo-dot uninstall [--purge]` | Gỡ dịch vụ sạch sẽ (giữ lại dữ liệu trừ khi thêm `--purge`) |

</details>

- **Cài tự động bằng AI Agent (A → Z):** Copy kịch bản cài đặt kỹ thuật trong [AI_AGENT_SETUP_PROMPT.md](AI_AGENT_SETUP_PROMPT.md) cho AI Agent của bạn, sau đó xác minh bằng [AI_AGENT_DOT_TEST_CASES.md](AI_AGENT_DOT_TEST_CASES.md).
- **Bật báo tin tức thì qua Gmail/Dotmail (tùy chọn):** Xem hướng dẫn chi tiết tại [docs/doorbell.md](docs/doorbell.md).

---

## Kiến trúc & Bảo mật theo thiết kế

```mermaid
flowchart LR
    Zalo["Zalo Cá nhân / Nhóm / OA"]
    Bridge["Zalo Bridge (Node.js 22 · zca-js)"]
    API["Inbox API (Python 3.12 · SQLite WAL)"]
    Portal["Portal Apple HIG (Loopback / Tailscale Serve)"]
    MCPRO["MCP Read-Only (24 công cụ)"]
    MCPSend["MCP Manage & Send (17 công cụ · Kill Switch)"]
    Tunnel["HTTPS Tunnel (Cloudflare / Tailscale / OpenAI)"]
    Dot["ChatGPT Dot (iOS / Android / Web)"]

    Zalo -.-> Bridge
    Bridge --> API
    Portal --> API
    API --> MCPRO
    API --> MCPSend
    MCPRO --> Tunnel
    MCPSend --> Tunnel
    Tunnel --> Dot
```

- **Tách quyền nghiêm ngặt (41 công cụ MCP):** Máy chủ chỉ đọc (`24 công cụ`) tách biệt hoàn toàn với máy chủ quản trị, gửi & thu hồi tin (`17 công cụ`), đi kèm công tắc **Kill Switch** tắt mặc định và khóa an toàn 3 lớp.
- **Không mở cổng công khai ra Internet:** Mọi dịch vụ lõi chỉ lắng nghe trên `127.0.0.1` hoặc Unix socket `0600`.
- **Chống tấn công qua Tunnel & DNS-rebinding:** Endpoint `/health` trả `404` khi đi qua reverse proxy; `/mcp` từ chối mọi yêu cầu chưa xác thực (`401`); xác thực token 256-bit theo thời gian hằng số (`compare_digest`); Portal cục bộ từ chối `Host` header lạ (`403`).
- **Vệ sinh bí mật & dữ liệu:** QR chỉ lưu trên RAM 90 giây; tải media giới hạn 20 MB từ đúng tên miền CDN chính thức của Zalo; đổi token 1 chạm; tự động ẩn bí mật trong log.

Xem chi tiết mô hình bảo mật tại [SECURITY.md](SECURITY.md).

---

### @tag thật trong nhóm (structured mentions)

1. Lấy UID thật bằng `zalo_group_inspect(action="members_info", group_id=...)`. Dùng `mentions=[{"uid":"UID","name":"Tên hiển thị"}]` và viết đúng `@Tên hiển thị` trong nội dung. Muốn tag tác giả tin gốc, truyền `quote_event_id` và `auto_mention_quoted_sender=true`.
2. Gọi `zalo_save_draft` với các tham số trên. Xem **body, danh sách UID/tên và version** mà draft trả về (tự thêm @tên người được quote nếu cần). Chủ tài khoản duyệt đúng phiên bản.
3. Gọi `zalo_send_message` với nội dung đã duyệt, cùng quote và mention plan, `draft_id`, `expected_version`, `context_last_live_id`, `idempotency_key`. Kiểm tra `sent`, `quoted`, `mentioned_uids` trong receipt. Không gửi lại khi UNKNOWN/PENDING.

Chỉ hỗ trợ nhóm và thành viên đã xác minh; không @All, không tự bỏ tag khi lỗi, không mở Kill Switch. Draft cũ không có mention phải tạo phiên bản mới và duyệt lại. Sau nâng cấp cả API/bridge/MCP từ cùng commit, làm mới kết nối MCP để Dot đọc schema mới; không cần đổi URL hoặc token nếu không có lý do.

## Danh sách 41 công cụ MCP (Full `zca-js 2.4.0`: 172/174 API)

> Xem bộ kịch bản kiểm thử kỹ thuật đầu cuối cho các công cụ MCP tại [AI_AGENT_DOT_TEST_CASES.md](AI_AGENT_DOT_TEST_CASES.md).

<details>
<summary><strong>zalo-personal-readonly — 24 công cụ chỉ đọc (bấm để xem chi tiết)</strong></summary>

1. `zalo_inbox_status` — Trạng thái kết nối, UID xác minh, tiến độ sync, bộ đếm hộp thư và canary kiểm tra luồng đọc.
2. `zalo_list_threads` — Danh sách cuộc trò chuyện theo tên người/nhóm/OA và số tin đã lưu.
3. `zalo_list_inbox` — Đọc tin theo luồng `live` (mặc định), `unprocessed` hoặc `all`, phân trang con trỏ và chế độ gọn `compact=true`.
4. `zalo_list_action_queue` — Hàng chờ công việc tách riêng `waiting_for_me` (kèm `triage_reason`) và `waiting_for_them`.
5. `zalo_get_message_context` — Ngữ cảnh đầy đủ quanh một tin nhắn: tin trích dẫn gốc, các tin liền kề và phản hồi trực tiếp.
6. `zalo_get_style_samples` — Mẫu câu do chính chủ tài khoản viết (`origin='human_self'`, loại trừ tin AI gửi và chuyển tiếp).
7. `zalo_sync_coverage` — Độ phủ đồng bộ (`live`, `sync`, `human_self`, mốc thời gian) theo từng hội thoại.
8. `zalo_get_send_receipt` — Tra cứu biên nhận gửi theo `idempotency_key` (`NOT_FOUND`/`PENDING`/`SENT`/`FAILED`/`UNKNOWN`).
9. `zalo_get_send_receipts_batch` — Tra cứu tối đa 50 biên nhận trong một lần gọi.
10. `zalo_resolve_contact` — Tìm ứng viên theo tên hoặc bí danh và cảnh báo khi có nhiều kết quả trùng tên.
11. `zalo_list_thread_profiles` — Danh sách hồ sơ quan hệ (`category`, `notes`, cờ `auto_reply_allowed` khóa theo ID).
12. `zalo_read_thread` — Đọc lịch sử hội thoại, lọc theo khoảng thời gian (`since_ts`/`until_ts`), phân trang 2 chiều (`before_id`/`after_id`).
13. `zalo_get_media` — Xem ảnh hoặc trích xuất văn bản từ PDF, DOCX, TXT, CSV, JSON, Markdown (phân biệt tệp gốc & ảnh xem trước).
14. `zalo_list_friends` — Tra cứu danh bạ bạn bè theo tên.
15. `zalo_list_groups` — Tra cứu danh sách nhóm chat theo tên.
16. `zalo_search_messages` — Tìm kiếm toàn văn (FTS5) theo từ khóa, tên người, tên nhóm hoặc tên Zalo OA.
17. `zalo_list_oas` — Liệt kê & lọc các hội thoại Zalo Official Account (OA).
18. `zalo_list_unread` — Đọc danh sách hội thoại và Zalo OA đang đánh dấu chưa đọc trực tiếp từ Zalo.
19. `zalo_get_reply_brief` — **1 lệnh chuẩn bị trả lời (<20 ms):** trả trọn bộ hồ sơ quan hệ (`category`, `notes`/alias, `auto_reply_allowed`), 15 tin gần nhất, 8 mẫu giọng văn `human_self` (tự fallback theo category), nháp đang chờ, `context_last_live_id` và `suggested_idempotency_key`; tự cảnh báo `ambiguous=true` khi trùng tên.
20. `zalo_get_media_batch` — Đọc cùng lúc 1–4 ảnh/tệp đính kèm trong 1 lượt gọi MCP (tự nén ảnh lớn xuống `<=1024px` JPEG khi có Pillow để tăng tốc và tiết kiệm context).
21. `zalo_user_lookup` — 19 thao tác tra cứu người dùng & tài khoản: tìm theo SĐT/username, `user_info`, `last_online`, `alias_list`, `close_friends`, `account_info`, `biz_account`, `devices`, `qr`, nhóm chung (`related_groups`), avatar.
22. `zalo_group_inspect` — 11 thao tác soi nhóm & lịch sử cloud: `group_info`, `members_info` (tự giải tên thành viên từ `group_id`), `pending_members`, `blocked_members`, `link_info`/`link_detail`, `invite_boxes`, `chat_history`, `cloud_messages`.
23. `zalo_board_and_reminders` — 6 thao tác đọc bảng tin/ghim nhóm (`list_board`), bảng tin 1-1 (`friend_board`), danh sách & phản hồi nhắc hẹn (`list_reminders`, `get_reminder`, `reminder_responses`), chi tiết bình chọn (`get_poll`).
24. `zalo_chat_org_read` — 30 thao tác đọc tổ chức hội thoại: nhãn (`labels`), ghim, tắt tiếng, lưu trữ, ẩn (tự che PIN), tự xóa, lời mời kết bạn, tin nhắn nhanh, auto-reply, catalog/sản phẩm Biz, ngân hàng, `parse_link`, `scan_url` (quét link an toàn), sticker & Giphy, `settings`.

</details>

<details>
<summary><strong>zalo-personal-send — 17 công cụ quản trị nội bộ, gửi, thu hồi & hành động có Kill Switch + khóa 3 lớp (bấm để xem chi tiết)</strong></summary>

- **5 công cụ quản trị nội bộ (không gửi ra Zalo):**
  1. `zalo_ack_live_page` — Xác nhận trang tin live đã xử lý trên Bridge (dùng với con trỏ chung & Doorbell).
  2. `zalo_update_triage` — Cập nhật trạng thái công việc (`waiting_for_me`, `waiting_for_them`, `done`, `ignored`).
  3. `zalo_undo_triage` — Hoàn tác lần cập nhật trạng thái gần nhất.
  4. `zalo_save_draft` — Lưu bản nháp theo phiên bản gắn với `context_last_live_id`.
  5. `zalo_set_thread_profile` — Phân loại mối quan hệ và bật/tắt quyền tự động trả lời khóa cứng theo `(kind, thread_id)`.
- **4 công cụ gửi, tương tác & thu hồi trên Zalo (chịu kiểm soát Kill Switch):**
  6. `zalo_send_message` — Gửi văn bản, trích dẫn và @tag thật trong nhóm theo bản nháp đã duyệt, phiên bản, ngữ cảnh và `idempotency_key`.
  7. `zalo_send_media` — Gửi ảnh/tệp tối đa 20 MiB có ràng buộc tên tệp, SHA-256 và chú thích đã duyệt.
  8. `zalo_react_message` — Thả cảm xúc vào tin nhắn (khi công tắc reaction riêng đã bật).
  9. `zalo_recall_message` — Thu hồi (unsend) tin nhắn hai phía khi Dot nhắn lộn (`origin='dot_sent'`) hoặc theo yêu cầu của bạn (tin `human_self` bắt buộc `confirm_human_message=true`), có nhật ký `recall_log` và cập nhật biên nhận sang `RECALLED`.
- **8 công cụ hành động `zca-js 2.4.0` mở rộng (chịu Kill Switch + `confirm=true` + `danger_confirm` cho thao tác không thể đảo ngược):**
  10. `zalo_send_rich` — Chuyển tiếp (`forward`), gửi link preview, danh thiếp, sticker, voice, video, thẻ QR ngân hàng, upload tệp, `typing`, `mark_seen`, `mark_delivered`, `mark_unread`/`unmark_unread`, `delete_message` (`confirm=true`), `send_report` (`confirm=true`).
  11. `zalo_manage_reminders` — Tạo, sửa, xóa nhắc hẹn 1-1 & nhóm (hỗ trợ lặp lại ngày/tuần/tháng).
  12. `zalo_manage_polls_notes` — Tạo/thêm lựa chọn/vote/khóa/chia sẻ bình chọn (Poll) và tạo/sửa/ghim ghi chú nhóm.
  13. `zalo_manage_chat_org` — Đặt tên gợi nhớ bạn bè, tắt tiếng, ghim, lưu trữ, tự xóa, ẩn hội thoại, cập nhật nhãn, tin nhắn nhanh, auto-reply, `delete_chat` (khóa 3 lớp `DELETE_CHAT`).
  14. `zalo_manage_friends` — Gửi/chấp nhận/từ chối/thu hồi lời mời kết bạn, chặn/bỏ chặn/xóa bạn/chặn xem nhật ký.
  15. `zalo_manage_groups` — Tạo/đổi tên/đổi avatar nhóm, thêm/xóa thành viên, phó nhóm, cài đặt nhóm, link mời, duyệt chờ, nâng cấp cộng đồng, `change_owner` (`CHANGE_OWNER`), `disperse` (`DISPERSE_GROUP`).
  16. `zalo_manage_business` — Quản lý Catalog, Sản phẩm và Tài khoản ngân hàng Zalo Business.
  17. `zalo_manage_account` — Cập nhật bio/hồ sơ/avatar/cài đặt/ngôn ngữ/trạng thái hiện diện, đổi/xóa PIN hội thoại ẩn (`UPDATE_PIN`/`RESET_PIN`), `logout` (`LOGOUT_ZALO`).

</details>

---

## Chạy thử & Tự build từ mã nguồn

### Chạy bộ kiểm thử tự động (không cần tài khoản Zalo thật)
```bash
python3 tests/smoke_test.py
python3 tests/doorbell_test.py
python3 tests/security_desktop_test.py
python3 tests/vps_package_test.py
```
Cả 4 bộ kiểm thử chạy trên dữ liệu giả lập cục bộ và in dòng bắt đầu bằng `PASS:` khi thành công.

### Tự đóng gói bộ cài VPS Linux (`.deb` & `.tar.gz`) từ mã nguồn
```bash
bash deploy/build-vps-package.sh
# Kết quả trong dist-vps/: zalo-dot-bridge_3.5.2_all.deb, zalo-dot-vps-3.5.2-linux.tar.gz, SHA256SUMS.txt
```

### Tự build ứng dụng Desktop (macOS & Windows) từ mã nguồn
```bash
cd desktop
npm install
npm run sync:backend
npm run icons
npm run bundle:runtimes
npm run build:mac   # hoặc: npm run build:win
```

---

## Lưu ý minh bạch & Pháp lý

- **Mặc định an toàn:** Khi chạy từ mã nguồn server, mọi công tắc kết nối tài khoản Zalo thật, đồng bộ lịch sử, truy cập dữ liệu qua MCP và gửi tin đều **tắt mặc định** để bạn đánh giá an toàn bằng dữ liệu giả.
- **Điều khoản Zalo & thư viện cộng đồng:** Dự án sử dụng thư viện cộng đồng [`zca-js`](https://github.com/RFS-ADRENO/zca-js). [Điều 4.7 Điều khoản sử dụng Zalo](https://zalo.vn/dieukhoan/) nghiêm cấm truy cập dịch vụ qua phần mềm bên thứ ba chưa được chấp thuận. Người dùng tự chịu trách nhiệm tuân thủ điều khoản dịch vụ và quy định bảo vệ dữ liệu cá nhân khi sử dụng với tài khoản thật.
- **Đồng thực hiện ý tưởng:** Dự án được đồng thực hiện ý tưởng cùng **ChienhoangHKC**.

---

## Đóng góp & Giấy phép

Nếu dự án hữu ích, hãy bấm **Star** trên GitHub để ủng hộ và dễ tìm lại! Mọi báo lỗi, cải tiến tài liệu hoặc Pull Request đều được chào đón tại mục **Issues / Pull Requests** (vui lòng không đính kèm tin nhắn thật, token hay thông tin cá nhân).

Phát hành theo giấy phép [MIT License](LICENSE).
