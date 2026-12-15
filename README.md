<p align="center">
  <img src="assets/bridge-logo.png" width="104" height="104" alt="Hai bong bóng chat nối với nhau bằng một cây cầu">
</p>

<h1 align="center">Zalo Personal → ChatGPT Dot Bridge</h1>

<p align="center">
  <strong>Đã đọc hết tin nhắn Zalo. Còn ai đang chờ bạn trả lời?</strong>
</p>

<p align="center">
  <a href="https://raw.githubusercontent.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/main/assets/facebook/Dot-Bridge-Facebook.mp4"><strong>▶ Xem video 37 giây</strong></a> ·
  <a href="#chạy-thử-với-dữ-liệu-mẫu"><strong>Thử với dữ liệu mẫu</strong></a> ·
  <a href="#cài-portal-nội-bộ">Tự triển khai</a> ·
  <a href="README.en.md">English</a>
</p>

**Dot Bridge** kết nối Zalo cá nhân với ChatGPT Dot để bạn theo dõi công việc từ chat riêng, nhóm và Zalo OA. Dot tìm những tin cần trả lời, nhắc bạn đang chờ ai và soạn lời nhắn theo cách bạn thường viết. **Bạn quyết định tin nào được gửi.**

Mã nguồn mở theo [giấy phép MIT](LICENSE). Bạn tự chạy Bridge trên máy chủ Linux của mình.

![Dot tổng hợp tin từ Minh Anh, nhóm Alpha và Zalo OA, sau đó gửi các câu đã duyệt và giữ lại một bản nháp](assets/dot-workflow-demo.gif)

*Video dùng hội thoại giả lập và giọng đọc AI tiếng Việt.* [Xem bản ngang HD](assets/dot-workflow-demo.mp4) · [Phụ đề video dọc](assets/facebook/Dot-Bridge-Facebook.vi_VN.srt)

## Một câu hỏi cho cả buổi sáng

> **Bạn** · “Dot ơi, sáng nay mình cần trả lời ai trên Zalo? Mình còn chờ ai phản hồi?”

> **Dot** · “Có hai cuộc trò chuyện cần bạn trả lời. Bạn còn đang chờ nhà in xác nhận lịch giao.”

| Trạng thái | Hội thoại | Việc tiếp theo |
| --- | --- | --- |
| **Cần bạn trả lời** | Minh Anh | Xác nhận có thể chốt thiết kế lúc **15h hôm nay**. |
| **Cần bạn trả lời** | Nhóm Alpha | Bạn được nhắc tên để xem **báo giá mới**. Nhóm đang đợi góp ý. |
| **Đang chờ phản hồi** | Nhà in | Bạn đã gửi file. Bên in chưa xác nhận ngày giao. |

> **Bạn** · “Soạn lời xác nhận với Minh Anh. Với nhóm Alpha, hẹn tối nay mình góp ý. Lưu cả hai dưới dạng nháp.”

Bạn có thể duyệt câu “Ok, 3 giờ chiều mình chốt thiết kế nhé!” cho Minh Anh và giữ nháp của nhóm Alpha đến khi xem xong báo giá. Nếu hội thoại có tin mới làm thay đổi ngữ cảnh, Bridge yêu cầu bạn xem lại trước khi gửi.

## Bạn có thể hỏi Dot những gì?

| Thử hỏi | Dot có thể làm gì |
| --- | --- |
| “Trong nhóm dự án, ai nhắc đích danh mình?” | Tìm lượt nhắc tên và tin trả lời trực tiếp, kèm đoạn chat trước và sau để bạn hiểu câu chuyện. |
| “Báo giá mới nhất khác gì bản tuần trước?” | Tìm lại tệp trong hội thoại và đối chiếu phần văn bản đọc được trong tệp PDF, DOCX hoặc CSV. |
| “Bên hỗ trợ trả lời mình thế nào rồi?” | Tìm cuộc trò chuyện với Zalo Official Account (OA) và đọc lại phản hồi gần nhất. |
| “Viết ngắn như mình vẫn nhắn với Minh Anh.” | Tham khảo câu bạn từng tự viết cho người đó, loại tin chuyển tiếp và tin do Dot gửi. |
| “Lúc 15h mình có trống không?” | Đối chiếu giờ hẹn trong Zalo với lịch nếu bạn đã kết nối lịch và cấp quyền đọc cho Dot. |

Muốn báo cho Dot khi có tin mới? [Bật thông báo qua Dotmail hoặc Gmail](docs/doorbell.md). Bridge gửi một email báo hiệu, không kèm tên người gửi hay nội dung chat. Dot đọc tin được phép qua MCP. Tính năng này mặc định tắt.

## Toàn bộ tính năng

| Nhóm | Tính năng chính |
| --- | --- |
| **Đồng bộ & Lưu trữ Zalo** | Hỗ trợ đầy đủ **chat cá nhân, nhóm và Zalo Official Account (OA)**; đồng bộ lịch sử theo lô có checkpoint tự tiếp tục khi gián đoạn; tách riêng luồng tin mới (`live`) và lịch sử đồng bộ (`sync`); tìm kiếm toàn văn SQLite FTS5. |
| **Thông báo gần realtime (Doorbell)** | Chuông báo qua **Dotmail / SMTP** ngay khi có tin mới, không gửi dữ liệu Zalo vào email; tự gộp tin đến sát nhau (coalesce), thử lại giãn cách khi lỗi mạng; dùng chung mốc đọc (`source="unprocessed"` + `zalo_ack_live_page`) với lịch rà định kỳ để **0 bỏ sót, 0 báo trùng**, không phụ thuộc trạng thái đã đọc trên ứng dụng Zalo. |
| **Xem ảnh, phát video/audio & đọc tệp từ VPS** | Trình xem riêng `/m/<id>` qua Tailscale với **HTTP `206 Partial Content` (`Accept-Ranges: bytes`)** streaming: xem ảnh zoom, phát video/voice (kể cả `.mp4`/`.mov`/`.mp3`/`.m4a` gửi dạng tệp), xem PDF inline, đọc nhanh nội dung DOCX/TXT/CSV/JSON/MD/XLSX; xuất trường `media_view_url` để Dot gắn hyperlink ngắn gọn ngay cạnh tin. |
| **Quản lý công việc & Văn phong cá nhân** | Hàng chờ `waiting_for_me` / `waiting_for_them` kèm lý do và nhật ký hoàn tác (`undo`); đọc ngữ cảnh đầy đủ quanh tin trích dẫn (`quoted_message`); học văn phong từ chính tin bạn tự viết (`origin='human_self'`, loại bỏ tin chuyển tiếp và tin Dot gửi); hồ sơ quan hệ từng hội thoại (`category`, `notes`). |
| **Gửi tin an toàn (Human-in-the-loop)** | Tách cứng **2 máy chủ MCP** (`zalo-personal-readonly` 18 công cụ chỉ đọc và `zalo-personal-send` 8 công cụ quản trị/gửi); duyệt đúng phiên bản nháp qua portal; tự kiểm tra người nhận, nội dung, SHA-256 tệp đính kèm và ngữ cảnh mới trước khi gửi; hỗ trợ `idempotency_key` chống gửi trùng, tra cứu biên nhận và **Kill Switch** khóa gửi tức thì. |
| **Portal riêng & Bảo mật** | Giao diện PWA chuẩn Apple HIG (Dark/Light, tối ưu iPhone/macOS) chạy riêng qua **Tailscale Serve** (tailnet-only, không mở cổng công khai, xác thực `SO_PEERCRED` + chủ sở hữu + CSRF); toàn bộ dịch vụ nội bộ chỉ nghe trên `127.0.0.1` / Unix socket. |
| **Chống phình dữ liệu & Tự bảo trì** | SQLite không lưu binary blob; [`src/maintenance.py`](src/maintenance.py) + systemd timer chạy hằng ngày: dọn cache media theo **LRU + TTL 30 ngày + trần 500 MB** (vẫn giữ metadata & link CDN để tải lại khi bấm `/m/<id>`), dọn bảng phụ và tin hệ thống rỗng, tự chạy `wal_checkpoint(TRUNCATE)` & `PRAGMA optimize`. |
| **Cài đặt & Kiểm thử tự động** | Bộ kiểm thử cục bộ bằng dữ liệu giả (`smoke_test.py`, `doorbell_test.py`), [12 kịch bản test với Dot](AI_AGENT_DOT_TEST_CASES.md) và [prompt để AI Agent cài đặt A → Z](AI_AGENT_SETUP_PROMPT.md). |

## Chạy thử với dữ liệu mẫu

Bạn cần **Python 3.10+**, **Node.js 22+** và Git. Bộ kiểm thử chạy cục bộ, không cần tài khoản Zalo, ChatGPT, Tailscale hay khóa truy cập thật.

```bash
git clone https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public.git
cd zalo-personal-dot-bridge-public
python3 tests/smoke_test.py
python3 tests/doorbell_test.py
```

Nếu đã tải ZIP, mở thư mục vừa giải nén và chạy hai lệnh Python. Khi **cả hai lệnh in ra `PASS`**, bạn đã kiểm tra được luồng xử lý tin, duyệt nháp, phân quyền và báo tin qua email giả lập. Các lệnh này chạy kiểm thử rồi thoát.

[Thử 12 tình huống với Dot](AI_AGENT_DOT_TEST_CASES.md) · [Dùng AI Agent hỗ trợ cài đặt](AI_AGENT_SETUP_PROMPT.md) — khi đánh giá, chọn **Chỉ chạy thử dữ liệu giả** và bỏ chọn kết nối tài khoản thật.

## Bạn kiểm soát những gì?

- **Hội thoại nào được đọc.** Bạn chọn từng hội thoại được phép truy cập. Bridge lưu dữ liệu trên máy chủ của bạn bằng SQLite. Khi bật MCP, nội dung được truy vấn có thể được chuyển tới nền tảng AI đã kết nối.
- **Quyền nào được mở.** Máy chủ MCP chỉ đọc tách riêng với máy chủ quản lý và gửi tin. Bạn có thể bắt đầu với quyền chỉ đọc. Kết nối Zalo, đồng bộ lịch sử, truy cập dữ liệu qua MCP và gửi tin đều tắt mặc định.
- **Tin nào được gửi.** Chủ tài khoản duyệt đúng phiên bản nháp qua API của portal. Bridge kiểm tra người nhận, nội dung và ngữ cảnh trước khi gửi văn bản hoặc tệp. Bạn có thể tắt gửi bằng Kill Switch và kiểm tra biên nhận khi chưa rõ kết quả.

> [!IMPORTANT]
> Dot Bridge là dự án cộng đồng dùng [zca-js](https://github.com/RFS-ADRENO/zca-js). [Điều 4.7 của Zalo](https://zalo.vn/dieukhoan/) cấm truy cập qua phần mềm bên thứ ba chưa được chấp thuận. Hãy dùng dữ liệu giả lập cho đến khi có chấp thuận của Zalo và căn cứ hợp pháp để xử lý dữ liệu. Đọc [hướng dẫn bảo mật](SECURITY.md) trước khi kết nối tài khoản thật.

## Cài portal nội bộ

Trên **Ubuntu 24.04 LTS** có systemd, Python 3.10+, Node.js 22+ và npm, đăng nhập Tailscale trên máy chủ và thiết bị cá nhân. Bật HTTPS Certificates cho Tailscale Serve và giữ Funnel ở trạng thái tắt.

Đọc [trình cài đặt](deploy/install.sh), thay địa chỉ mẫu bằng email đăng nhập Tailscale của bạn rồi chạy từ thư mục dự án.

```bash
sudo OWNER_TAILSCALE_LOGIN=you@example.com bash deploy/install.sh
```

Trình cài khởi động API và Bridge, đồng thời mở portal riêng qua Tailscale Serve trên cổng HTTPS `8452`. Bản cài mới chưa kết nối Zalo hay ChatGPT Dot. Để dùng Dot, bạn cần tài khoản hỗ trợ MCP, OpenAI Secure MCP Tunnel và token riêng theo [hướng dẫn bảo mật](SECURITY.md).

<details>
<summary><strong>Cách dữ liệu đi từ Zalo đến Dot</strong></summary>

```mermaid
flowchart LR
    Z[Zalo cá nhân] <--> B[Bridge Node.js]
    B <--> A[API Python và SQLite]
    P[Portal riêng qua Tailscale Serve] <--> A
    A <--> R[MCP chỉ đọc]
    A <--> S[MCP quản lý và gửi]
    R <--> T[OpenAI Secure MCP Tunnel]
    S <--> T
    T <--> D[ChatGPT Dot]
```

Các dịch vụ lắng nghe trên loopback hoặc Unix socket. Portal xác minh tiến trình Tailscale, tài khoản chủ sở hữu và mã CSRF cho thao tác ghi. Đồng bộ lịch sử theo lô có lưu mốc để tiếp tục sau khi gián đoạn. Tin mới được theo dõi riêng với lịch sử đồng bộ.

</details>

<details>
<summary><strong>Cài thủ công trên Linux có systemd</strong></summary>

Các bước sau dành cho bản cài mới. Dùng tài khoản dịch vụ riêng, giữ cấu hình bên ngoài thư mục mã nguồn và đảm bảo máy có npm cùng OpenSSL. Với hệ thống đang chạy, hãy [kiểm tra cấu hình hiện tại](SECURITY.md) trước khi thay đổi.

Chạy bước 1 trong thư mục cài đặt. Chạy bước 2 bằng tài khoản dịch vụ.

### 1. Cài thư viện Node.js (`zca-js@2.4.0`)
```bash
npm ci --ignore-scripts --no-audit --no-fund
```

### 2. Tạo cấu hình bí mật (tách khỏi mã nguồn, quyền `600`/`700`)
```bash
(
set -euC
mkdir -p ~/.config/zalo-personal-dot/tunnel/profiles ~/.local/state/zalo-personal-dot/media
chmod 700 ~/.config/zalo-personal-dot ~/.config/zalo-personal-dot/tunnel/profiles ~/.config/zalo-personal-dot/tunnel ~/.local/state/zalo-personal-dot ~/.local/state/zalo-personal-dot/media

umask 077
cat > ~/.config/zalo-personal-dot/tokens <<EOF
INBOX_INGRESS_TOKEN=$(openssl rand -hex 32)
INBOX_REVIEW_TOKEN=$(openssl rand -hex 32)
BRIDGE_CONTROL_TOKEN=$(openssl rand -hex 32)
EOF
chmod 600 ~/.config/zalo-personal-dot/tokens

cp -n deploy/config/policy.json.example ~/.config/zalo-personal-dot/policy.json
cp -n deploy/config/allow.json.example ~/.config/zalo-personal-dot/allow.json
chmod 600 ~/.config/zalo-personal-dot/policy.json ~/.config/zalo-personal-dot/allow.json
)
```

### 3. Cấu hình dịch vụ systemd và Tailscale Serve
1. Sao chép ba mẫu `zalo-inbox-*.service.example` từ [deploy/systemd](deploy/systemd) vào `/etc/systemd/system/`, bỏ đuôi `.example`. Điều chỉnh `User=`, `Group=`, `WorkingDirectory=`, đường dẫn tuyệt đối, đường dẫn Node.js và `OWNER_TAILSCALE_LOGIN` theo máy chủ.
2. Khởi chạy các dịch vụ cốt lõi.
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now zalo-inbox-api zalo-inbox-bridge zalo-inbox-portal
   ```
3. Mở cổng HTTPS riêng trên Tailscale Serve (tailnet only, **không bật Funnel**).
   ```bash
   sudo tailscale serve --bg --https=8452 unix:/run/zalo-inbox-portal/portal.sock
   ```

</details>

<details>
<summary><strong>Tra cứu 26 công cụ MCP</strong></summary>

Xem [tham số từng công cụ](src/mcp_server.py) và [cách xác nhận tin chưa xử lý](docs/doorbell.md).

### `zalo-personal-readonly` (18 công cụ chỉ đọc)
- `zalo_inbox_status` — Trạng thái kết nối, UID xác minh, tiến độ đồng bộ, số tin trong hộp thư và kết quả kiểm tra luồng đọc.
- `zalo_list_threads` — Danh sách các cuộc trò chuyện theo tên người/nhóm và số tin đã lưu.
- `zalo_list_inbox` — Tin nhắn theo luồng `live` (mặc định), `all` hoặc `unprocessed`, phân trang `cursor`/`next_cursor`/`has_more`, xem trước gọn `compact=true`.
- `zalo_list_action_queue` — Hàng chờ công việc tách riêng `waiting_for_me` (kèm `triage_reason`) và `waiting_for_them`.
- `zalo_get_message_context` — Ngữ cảnh đầy đủ quanh một tin nhắn gồm tin gốc được trích dẫn (`quoted_message`), các tin trước/sau và các tin trả lời trực tiếp.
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
- `zalo_list_oas` — Liệt kê và lọc các cuộc trò chuyện với Zalo Official Account (OA), kèm số tin và trạng thái chờ trả lời.
- `zalo_list_unread` — Kiểm tra danh sách hội thoại đang đánh dấu chưa đọc trực tiếp từ Zalo (gồm chat riêng, nhóm và Zalo OA với `is_oa=true`).

### `zalo-personal-send` (5 công cụ quản lý và 3 công cụ gửi hoặc thả cảm xúc)
- **Quản trị nội bộ (không gửi ra Zalo)**
  - `zalo_ack_live_page` — Xác nhận một trang đã đọc trên Bridge và trả về ID mới xử lý. Thao tác này không đánh dấu đã xem trên Zalo.
  - `zalo_update_triage` — Cập nhật trạng thái từng tin (`waiting_for_me`, `waiting_for_them`, `done`, `ignored`) có lưu nhật ký.
  - `zalo_undo_triage` — Hoàn tác lần cập nhật trạng thái gần nhất của một tin.
  - `zalo_save_draft` — Tạo/cập nhật bản nháp có phiên bản gắn với `context_last_live_id`.
  - `zalo_set_thread_profile` — Phân loại mối quan hệ (`category`, `notes`) và bật/tắt cờ `auto_reply_allowed` khóa cứng theo `(kind, thread ID)`.
- **Gửi và tương tác trên Zalo (qua Kill Switch)**
  - `zalo_send_message` — Gửi văn bản sau khi kiểm tra bản nháp đã duyệt, đúng phiên bản, nội dung, người nhận, tin trích dẫn và ngữ cảnh. Yêu cầu `idempotency_key`.
  - `zalo_send_media` — Gửi tối đa 20 MiB, với bản nháp đã duyệt ràng buộc tên tệp, mã SHA-256 và nội dung chú thích. Nhận trực tiếp dữ liệu base64.
  - `zalo_react_message` — Thả cảm xúc vào một tin nhắn trong hội thoại được cấp quyền, khi tùy chọn riêng cho thao tác này đã được bật.

</details>

## Xem ảnh, phát video/audio & đọc tệp trực tiếp từ VPS (`/m/<id>`)

- Đặt biến môi trường `PORTAL_PUBLIC_URL` (ví dụ `https://your-vps.your-tailnet.ts.net:8452`) trong `zalo-inbox-api.service` để mọi tin nhắn có ảnh, video, voice hoặc tệp đính kèm tự động trả về trường `media_view_url`.
- Bấm vào `/m/<id>` (chỉ mở được qua Tailscale của chủ sở hữu) để:
  - **Ảnh**: xem sắc nét, bấm phóng to/thu nhỏ, tải về.
  - **Video & Voice/Audio** (kể cả `.mp4`, `.mov`, `.mp3`, `.m4a` gửi dưới dạng tệp): phát trực tiếp trên trình duyệt nhờ **HTTP `206 Partial Content` (`Accept-Ranges: bytes`)** streaming theo chunk.
  - **PDF & Tài liệu (DOCX, TXT, CSV, JSON, MD, XLSX)**: PDF mở trực tiếp trong khung (`inline`), tài liệu chữ hiển thị khung đọc nhanh có nút sao chép.
- Gợi ý quy tắc ngắn cho Dot: khi tin có `media_view_url`, chèn hyperlink gọn ngay cạnh nội dung (`[Xem ảnh](media_view_url)`, `[Xem video](media_view_url)`, `[Nghe voice](media_view_url)`, `[Mở: tên_file](media_view_url)`), không dán URL thô.

## Chống phình dữ liệu & bảo trì tự động (`src/maintenance.py`)

- SQLite chỉ lưu metadata và đường dẫn tệp (không lưu binary blob).
- Script [`src/maintenance.py`](src/maintenance.py) + systemd timer mẫu (`deploy/systemd/zalo-inbox-maintenance.{service,timer}.example`) chạy hằng ngày để:
  - **Media Cache LRU + TTL**: tự xóa tệp mồ côi, dọn cache quá 30 ngày không mở và giới hạn cứng dung lượng (`MEDIA_MAX_MB=500`). Khi dọn tệp cũ trên đĩa, metadata + link CDN trong SQLite vẫn được giữ để `/m/<id>` tự tải lại khi cần.
  - **Dọn dữ liệu rác**: xóa hàng đợi chuông báo quá 7 ngày, nhật ký triage/biên nhận quá 90 ngày, và tin hệ thống rỗng (`format='unknown'`, `body=''`) quá 30 ngày.
  - **Tối ưu SQLite**: chạy `PRAGMA wal_checkpoint(TRUNCATE)` và `PRAGMA optimize` hằng ngày (chỉ `VACUUM` khi freelist vượt ngưỡng).

## Đóng góp cho Dot Bridge

Có tình huống nào Dot phân loại chưa đúng? [Mở một issue](https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public/issues) kèm đoạn chat **giả lập**, kết quả bạn mong đợi và kết quả thực tế. Vui lòng giữ kín tin nhắn thật, token và địa chỉ máy chủ.

Nếu muốn chia sẻ dự án, bạn có thể dùng [video dọc](assets/facebook/Dot-Bridge-Facebook.mp4), [ảnh bìa](assets/facebook/Dot-Bridge-Cover.jpg) và [bài đăng mẫu](assets/facebook/Bai-dang-Facebook.txt). Bấm **Star** để dễ tìm lại repo.

Đồng phát triển ý tưởng cùng **ChienhoangHKC** · [Giấy phép MIT](LICENSE)
