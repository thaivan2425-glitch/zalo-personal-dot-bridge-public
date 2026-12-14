<p align="center">
  <img src="assets/bridge-logo.png" alt="Biểu trưng hai khung chat nối thành cầu" width="144" height="144">
</p>

# Zalo Personal → ChatGPT Dot Bridge

**Tiếng Việt** · [English](README.en.md)

**Theo dõi công việc và xử lý tin nhắn Zalo với DOT.**

**[Xem GIF demo](#gif-demo)** · [Prompt AI tự cài A→Z](AI_AGENT_SETUP_PROMPT.md) · [Bộ test case với DOT](AI_AGENT_DOT_TEST_CASES.md) · [Chạy thử](#chạy-thử) · [Xem tính năng](#tính-năng) · [Tìm công cụ MCP](#tìm-công-cụ-mcp) · [Cài portal](#cài-portal-nội-bộ) · [Bảo mật](SECURITY.md)

## Giới thiệu

**Zalo Personal → ChatGPT Dot Bridge** là dự án mã nguồn mở, tự triển khai (self-hosted) trên máy chủ Linux của bạn để dùng riêng cho mục đích cá nhân — kết nối **Zalo cá nhân** (chat 1-1, nhóm và **Zalo Official Account**) trực tiếp với **ChatGPT Dot**.

Một lời hẹn trong chat riêng, một câu hỏi trong nhóm, hay tin nhắn hỗ trợ từ Zalo OA đều có thể được **DOT** tổng hợp ngay trong một chỗ: xem việc nào cần xử lý, đang chờ ai, đọc lại ngữ cảnh đầy đủ và gợi ý câu trả lời đúng giọng văn của bạn. Khi bạn duyệt hoặc ra lệnh, DOT có thể gửi trả lời trực tiếp sang Zalo (kèm kiểm soát bản nháp, chống gửi trùng và Kill Switch).

Đặc biệt, dự án hoạt động qua chuẩn **MCP**, giúp bạn kết hợp liền mạch dữ liệu Zalo với bất kỳ công cụ nào bạn đã gắn sẵn vào DOT của mình (như lịch, email, ghi chú, bảng tính hoặc trình quản lý công việc cá nhân).

Đồng thực hiện ý tưởng cùng **ChienhoangHKC**.

**Bản công khai đầu tiên.** Dùng dữ liệu giả lập để đánh giá. Kết nối tài khoản Zalo, đồng bộ lịch sử, truy cập dữ liệu qua MCP và gửi tin đều tắt mặc định. Dự án dùng thư viện cộng đồng `zca-js`. Điều 4.7 của Zalo cấm truy cập qua phần mềm bên thứ ba chưa được chấp thuận. [Điều khoản Zalo](https://zalo.vn/dieukhoan/) · [Mã nguồn zca-js](https://github.com/RFS-ADRENO/zca-js)

## GIF demo

![DOT tổng hợp việc cần làm và tin nhắn cần trả lời trên Zalo (chat riêng, nhóm, Zalo OA), gợi ý câu trả lời và tự động gửi sang Zalo khi người dùng ra lệnh.](assets/dot-workflow-demo.gif)

Demo minh họa trọn luồng làm việc với hội thoại giả: hỏi DOT tổng hợp việc cần làm & tin nhắn cần trả lời → DOT gợi ý câu trả lời cho từng hội thoại → người dùng ra lệnh gửi → DOT tự động gửi trả lời sang Zalo và cập nhật trạng thái ngay lập tức.

> Xem bản video độ nét cao: [Video Demo MP4 (HD 720p, có thuyết minh tiếng Việt)](assets/dot-workflow-demo.mp4)

## Chạy thử

Bạn cần **Python 3.10+** và **Node.js 22+**. Tải mã qua **Code → Download ZIP**, giải nén, rồi chạy lệnh sau trong thư mục vừa giải nén.

```bash
python3 tests/smoke_test.py
```

Khi thành công, lệnh in dòng bắt đầu bằng `PASS:`. Bộ kiểm thử tự tạo hội thoại giả và chạy các dịch vụ trên máy của bạn để kiểm tra tìm kiếm, phân trang, phân quyền, duyệt nháp và ghi biên nhận. Bạn có thể chạy mà không cần tài khoản Zalo, token thật, Tailscale hay ChatGPT.

## Tính năng

| Việc cần làm | Dự án hỗ trợ như thế nào |
| --- | --- |
| Ưu tiên tin mới | Tách tin đến theo thời gian thực khỏi lịch sử đồng bộ. Hàng chờ cho biết mình cần phản hồi hay đang chờ bên kia. Có thể đánh dấu xong, bỏ qua và hoàn tác. |
| Theo dõi chat riêng, nhóm và Zalo OA | Dùng thông tin `@mention` và tin trích dẫn để phân loại nhóm; tự nhận diện tên & gắn nhãn **Zalo Official Account (OA)** qua `getMiniProfiles`, bắt tin 2 chiều (`selfListen` + `oa_hook`) và trích xuất nội dung từ thẻ bot giàu định dạng (Rich Bot Card). |
| Kiểm tra chưa đọc và gửi trực tiếp | Đọc danh sách đánh dấu chưa đọc trực tiếp từ Zalo (`zalo_list_unread`), liệt kê riêng các hội thoại Zalo OA (`zalo_list_oas`), và trả lời cá nhân, nhóm hoặc Zalo OA qua `zalo_send_message` với chữ ký AI `black_bold` tùy chọn. |
| Tìm lại cuộc trò chuyện | Tìm toàn văn theo từ khóa hoặc tên người và nhóm. Lọc theo khoảng ngày, xem tin trước và sau, mở tin được trích dẫn và các câu trả lời trực tiếp. |
| Xem tệp đính kèm | Xem ảnh, phân biệt ảnh xem trước với tệp gốc, hoặc đọc văn bản trích xuất từ định dạng hỗ trợ như PDF, DOCX, TXT, CSV, JSON và Markdown. Tệp chỉ được tải từ nguồn Zalo được phép khi cần. |
| Soạn trả lời theo ngữ cảnh | Lưu bản nháp theo phiên bản, kèm mốc tin gần nhất. Hồ sơ hội thoại lưu nhóm quan hệ và ghi chú. Công cụ mẫu câu lấy tin do chủ tài khoản gửi để làm ví dụ văn phong. |
| Kiểm soát việc gửi | Khi kích hoạt tính năng gửi, chủ tài khoản phải duyệt bản nháp qua API của portal. Máy chủ đối chiếu người nhận, nội dung và ngữ cảnh trước khi gửi. Nếu kết quả chưa rõ, tra biên nhận theo `idempotency_key` trước khi thử lại. |

### Ví dụ sử dụng

Một nhóm dự án nhờ bạn chốt lịch họp, còn một người khác chưa xác nhận đã nhận tệp. Bạn có thể hỏi DOT **“Tin nào cần tôi trả lời, và tôi đang chờ ai?”** DOT có thể đọc hai nhóm trạng thái trong hàng chờ, tìm lại tin nhắn về lịch họp và soạn lời xác nhận để bạn duyệt. Nếu có tin mới sau khi lưu nháp, máy chủ yêu cầu xem lại nội dung trước khi gửi.

## Tìm công cụ MCP

| Bạn muốn | Công cụ |
| --- | --- |
| Xem hộp thư, tin cần trả lời và chưa đọc | `zalo_list_inbox`, `zalo_list_action_queue`, `zalo_list_unread` |
| Quản lý Zalo Official Account (OA) | `zalo_list_oas`, `zalo_read_thread`, `zalo_send_message` |
| Tìm tin, hội thoại hoặc liên hệ | `zalo_search_messages`, `zalo_list_threads`, `zalo_resolve_contact` |
| Đọc lịch sử hoặc ngữ cảnh của một tin | `zalo_read_thread`, `zalo_get_message_context` |
| Xem ảnh hoặc đọc tệp | `zalo_get_media` |
| Soạn nháp và cập nhật trạng thái | `zalo_save_draft`, `zalo_update_triage`, `zalo_undo_triage` |
| Kiểm tra một tin đã gửi chưa | `zalo_get_send_receipt`, `zalo_get_send_receipts_batch` |

Ví dụ tham số `tools/call` để tìm tối đa 10 tin có từ khóa “lịch họp” trong dữ liệu giả.

```json
{"name": "zalo_search_messages", "arguments": {"query": "lịch họp", "limit": 10}}
```

Xem [danh sách công cụ MCP](#danh-sách-công-cụ-mcp) và [schema đầu vào](src/mcp_server.py).

## Kiến trúc và bảo mật

```mermaid
flowchart LR
    Zalo["Zalo cá nhân"]
    Bridge["Bridge Node.js"]
    Inbox["API Python và SQLite"]
    Portal["Portal riêng qua Tailscale Serve"]
    MCP["MCP chỉ đọc hoặc quản trị và gửi"]
    Dot["ChatGPT Dot qua OpenAI Secure MCP Tunnel"]
    Zalo -.-> Bridge
    Bridge --> Inbox
    Portal --> Inbox
    Dot -.-> MCP
    MCP --> Inbox
    MCP -.-> Bridge
```

- **Dữ liệu và truy cập.** API lưu hội thoại được phép vào SQLite trên máy chủ của bạn. Các dịch vụ chỉ lắng nghe trên loopback hoặc Unix socket. Portal xác minh tài khoản chủ sở hữu qua Tailscale và yêu cầu CSRF cho thao tác ghi. Giữ Tailscale Funnel ở trạng thái tắt.
- **Tách quyền MCP.** Máy chủ chỉ đọc cung cấp 18 công cụ (gồm OA và trạng thái chưa đọc). Máy chủ quản trị và gửi cung cấp 7 công cụ, gồm phân loại, nháp, hồ sơ hội thoại và thao tác gửi. Truy cập dữ liệu qua MCP cần bật riêng và xác thực bằng token.
- **An toàn khi gửi.** Văn bản và tệp cần bản nháp đã duyệt. Bản nháp tệp liên kết tên, mã SHA-256 và nội dung chú thích. Gửi tin và thả cảm xúc có công tắc riêng. Đồng bộ lịch sử chạy theo lô và lưu mốc để có thể tiếp tục sau gián đoạn.

Xem cấu hình mặc định, quyền truy cập và điều kiện cần có trước khi dùng dữ liệu thật trong [hướng dẫn bảo mật](SECURITY.md).

## Cài portal nội bộ

> **Muốn AI Agent tự cài đặt từ A → Z?** Copy prompt trong [AI_AGENT_SETUP_PROMPT.md](AI_AGENT_SETUP_PROMPT.md) đưa cho AI Agent của bạn (Antigravity, Claude Code, Cursor, Codex, Windsurf...), sau đó dùng bộ 12 kịch bản trong [AI_AGENT_DOT_TEST_CASES.md](AI_AGENT_DOT_TEST_CASES.md) để AI Agent tự kiểm thử đầu cuối với ChatGPT Dot.

Triển khai portal cần Linux có systemd, Python 3.10+, Node.js 22+ và Tailscale trên máy chủ lẫn máy truy cập. Bật HTTPS Certificates cho Tailscale Serve và giữ Funnel ở trạng thái tắt. Nếu chỉ muốn xem các luồng hoạt động thế nào, bắt đầu với [bộ kiểm thử dữ liệu giả](#chạy-thử).

Trên Ubuntu 24.04 LTS, chạy trình cài từ thư mục mã nguồn. Thay email mẫu bằng tài khoản Tailscale của chủ portal. Trình cài khởi động API, bridge và portal với kết nối Zalo và MCP tắt mặc định. [Xem trình cài](deploy/install.sh)

```bash
sudo OWNER_TAILSCALE_LOGIN=you@example.com bash deploy/install.sh
```

<details>
<summary>Cài thủ công</summary>

### 1. Cài thư viện Node

```bash
npm ci --ignore-scripts --no-audit --no-fund
```

### 2. Tạo cấu hình bí mật (tách khỏi mã nguồn, quyền `600`/`700`)
```bash
umask 077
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
1. Chép các file trong `deploy/systemd/*.service.example` sang `/etc/systemd/system/` và bỏ đuôi `.example`. Cập nhật `User=`, `Group=`, `WorkingDirectory=`, các đường dẫn tuyệt đối và `OWNER_TAILSCALE_LOGIN` theo máy chủ của bạn.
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

Repo cung cấp mẫu cấu hình cho các dịch vụ MCP và tunnel. Để kiểm thử với dữ liệu giả, xem [Chạy thử](#chạy-thử). Nếu được phép sử dụng dữ liệu thật, bật riêng quyền MCP và dùng token Bearer độc lập. [Cấu hình mặc định và giới hạn dữ liệu](SECURITY.md)

</details>

## Danh sách công cụ MCP

### `zalo-personal-readonly` (18 công cụ chỉ đọc)
- `zalo_inbox_status` — Trạng thái kết nối, bộ đếm hộp thư và kết quả kiểm tra luồng đọc.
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
- `zalo_list_friends` / `zalo_list_groups` — Tra cứu bạn bè và nhóm có trong danh sách hội thoại được phép.
- `zalo_search_messages` — Tìm kiếm toàn văn trên lịch sử tin nhắn đã đồng bộ theo từ khóa, tên người, tên Zalo OA hoặc tên nhóm.
- `zalo_list_oas` — Liệt kê và lọc các cuộc trò chuyện với Zalo Official Account (OA) kèm số tin và trạng thái chờ trả lời.
- `zalo_list_unread` — Kiểm tra danh sách hội thoại đang được đánh dấu chưa đọc trực tiếp từ Zalo (chat riêng, nhóm và Zalo OA với `is_oa=true`).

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

## Góp ý và đóng góp

Hãy mở **Issues** nếu bạn gặp lỗi, thấy tài liệu khó làm theo hoặc muốn đề xuất một luồng hữu ích cho cộng đồng. Với lỗi kỹ thuật, hãy ghi kết quả mong đợi, kết quả thực tế và các bước tái hiện bằng dữ liệu giả. Giữ nội dung tin nhắn thật, thông tin đăng nhập và địa chỉ triển khai ở ngoài issue và pull request công khai.

Bạn có thể bắt đầu đóng góp bằng ví dụ sử dụng, cải tiến hướng dẫn hoặc bổ sung kiểm thử. Nếu dự án hữu ích, hãy bấm **Star** để đánh dấu và dễ tìm lại.

Donation: <img width="331" height="197" alt="image" src="https://github.com/user-attachments/assets/89e01277-0856-44fd-bb18-e763ef0371a8" />


Dự án phát hành theo [giấy phép MIT](LICENSE).
