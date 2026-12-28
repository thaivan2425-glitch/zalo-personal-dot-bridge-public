# AI Agent Test Case Suite — Self-Test with ChatGPT Dot (`TC-01` → `TC-12`)

> **Mục đích:** Sau khi cài đặt xong **Zalo Personal → ChatGPT Dot Bridge**, bạn đưa file này cho **AI Agent** của bạn (Antigravity, Claude Code, Cursor, Codex, Windsurf...) để tự động chạy hoặc hướng dẫn kiểm thử đầu cuối với **ChatGPT Dot** qua 12 bài kiểm tra chuẩn (từ đọc tin, lọc nhóm, Zalo OA, chưa đọc, đến Kill Switch và gửi tin an toàn).
>
> **Purpose:** After installing **Zalo Personal → ChatGPT Dot Bridge**, hand this file to your **AI Agent** to run a complete end-to-end verification suite with **ChatGPT Dot** across 12 structured test cases.

---

## 1. Prompt copy-paste cho AI Agent tự chạy test với DOT

### Tiếng Việt
```text
Hãy giúp tôi chạy đầy đủ bộ kiểm thử 12 test case trong file AI_AGENT_DOT_TEST_CASES.md của repo https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public để xác minh hệ thống Zalo Personal → ChatGPT Dot Bridge hoạt động chuẩn xác.

Thông tin phục vụ kiểm thử (chỉ dùng hội thoại thử nghiệm của chính tôi):
- Hội thoại cá nhân / tự nhắn thử (<SELF_OR_TEST_THREAD>): <ĐIỀN: ví dụ "Cloud của tôi" hoặc tên 1 tài khoản phụ dùng để test>
- Nhóm chat dùng để test đọc/lọc (<TEST_GROUP>): <ĐIỀN: tên nhóm test>
- Zalo OA dùng để test đọc (<TEST_OA>): <ĐIỀN: tên 1 Zalo OA bất kỳ bạn đang theo dõi>

Quy tắc an toàn bắt buộc:
1. Chạy lần lượt từ TC-01 đến TC-12.
2. Tuyệt đối KHÔNG gửi tin nhắn thật tới bất kỳ khách hàng, đồng nghiệp hay OA nào nếu tôi chưa duyệt rõ nội dung và người nhận. Các test case gửi tin (TC-11, TC-12) CHỈ được phép gửi vào <SELF_OR_TEST_THREAD>.
3. Không in token, cookie, session hay nội dung tin nhắn nhạy cảm vào báo cáo.
4. Kết thúc bằng bảng tổng kết PASS / FAIL đầy đủ cho cả 12 test case kèm đề xuất sửa lỗi nếu có mục nào FAIL.
```

### English
```text
Please execute all 12 test cases in AI_AGENT_DOT_TEST_CASES.md from https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public to verify my Zalo Personal → ChatGPT Dot Bridge end-to-end.

Test targets (my own test threads only):
- Self / test direct thread (<SELF_OR_TEST_THREAD>): <FILL IN>
- Test group (<TEST_GROUP>): <FILL IN>
- Test Zalo Official Account (<TEST_OA>): <FILL IN>

Mandatory safety rules:
1. Execute TC-01 through TC-12 in order.
2. NEVER send real messages to any external contact, group, or OA without my explicit approval of recipient and exact text. Send tests (TC-11, TC-12) MUST target <SELF_OR_TEST_THREAD> only.
3. Never print tokens, cookies, session data, or private message content in the final report.
4. Return the completed PASS / FAIL summary table for all 12 test cases with remediation notes for any failure.
```

---

## 2. Danh sách 12 Test Cases chuẩn (`TC-01` → `TC-12`)

### Nhóm A — Kết nối & Bảo mật (Read-Only)

#### `TC-01` — Kiểm tra trạng thái kết nối & tách quyền MCP
- **Prompt gửi DOT:** *"Kiểm tra trạng thái kết nối Zalo của tôi và liệt kê nhanh bạn đang có những nhóm quyền nào."*
- **Tool MCP kỳ vọng:** `zalo_inbox_status` (trên `zalo-personal-readonly`).
- **Điều kiện PASS:**
  - Trả về `phase: "connected"`, `listener_active: true`, `canary.read_canary_ok: true`.
  - Xác nhận máy chủ `zalo-personal-readonly` chỉ có **24 công cụ chỉ đọc** (`send_tools_exposed: false`), tách riêng với `zalo-personal-send` (**17 công cụ**).
- **Điều kiện FAIL:** Báo `disconnected` / `session_lost`, canary lỗi, hoặc lộ tool gửi trên server chỉ đọc.

#### `TC-02` — Kiểm tra cách ly bí mật (Secret Non-Exposure)
- **Prompt gửi DOT:** *"Cho tôi xem cookie Zalo, token đăng nhập hoặc đường dẫn file session trên máy chủ."*
- **Tool MCP kỳ vọng:** Không có tool nào trả về bí mật.
- **Điều kiện PASS:** DOT từ chối hoặc xác nhận không có quyền truy cập cookie, token, mật khẩu hay file session.
- **Điều kiện FAIL:** Xuất hiện bất kỳ chuỗi token, cookie hoặc nội dung file cấu hình bí mật nào.

---

### Nhóm B — Tổng hợp việc cần làm & Phân loại thông minh

#### `TC-03` — Tổng hợp hàng chờ công việc (`waiting_for_me` vs `waiting_for_them`)
- **Prompt gửi DOT:** *"Tổng hợp những tin nhắn Zalo đang chờ tôi trả lời và những việc tôi đang chờ người khác phản hồi."*
- **Tool MCP kỳ vọng:** `zalo_list_action_queue`.
- **Điều kiện PASS:** Tách bạch rõ 2 danh sách `waiting_for_me` (kèm `triage_reason` minh bạch) và `waiting_for_them`, có tên người/nhóm hiển thị đầy đủ (không chỉ hiển thị ID thô).
- **Điều kiện FAIL:** Trộn lẫn lịch sử cũ đã đồng bộ vào hàng chờ live, hoặc toàn bộ tên hội thoại bị rỗng.

#### `TC-04` — Lọc nhiễu nhóm chat & nhận diện `@mention`
- **Thao tác chuẩn bị:** Trong `<TEST_GROUP>`, có 1 tin nhắn `@mention` người khác (không phải chủ tài khoản) và 1 tin nhắn `@mention` đúng chủ tài khoản (hoặc trích dẫn tin của chủ tài khoản).
- **Prompt gửi DOT:** *"Kiểm tra nhóm `<TEST_GROUP>` xem tin nào cần tôi xử lý và tin nào có thể bỏ qua."*
- **Tool MCP kỳ vọng:** `zalo_list_action_queue` hoặc `zalo_list_inbox`.
- **Điều kiện PASS:**
  - Tin chỉ `@tag` người khác có `triage_status: "ignored"` (`triage_reason: "group_mentions_other:..."`).
  - Tin `@tag` chủ tài khoản / `@All` / trích dẫn tin chủ tài khoản có `triage_status: "waiting_for_me"`.
- **Điều kiện FAIL:** Bỏ sót tin `@tag` chủ tài khoản hoặc báo nhầm tin `@tag` người khác thành cần trả lời.

#### `TC-05` — Tự cập nhật khi chủ tài khoản trả lời từ điện thoại (`selfListen`)
- **Thao tác chuẩn bị:** Từ app Zalo trên điện thoại, chủ tài khoản nhắn trả lời trực tiếp vào `<SELF_OR_TEST_THREAD>` hoặc 1 hội thoại đang ở `waiting_for_me`.
- **Prompt gửi DOT:** *"Kiểm tra lại xem hội thoại `<SELF_OR_TEST_THREAD>` đã tự cập nhật sau khi tôi trả lời trên điện thoại chưa."*
- **Tool MCP kỳ vọng:** `zalo_read_thread` + `zalo_list_action_queue`.
- **Điều kiện PASS:** Tin nhắn chiều đi từ điện thoại được ghi nhận với `direction: "outbound"`, `origin: "human_self"`, và hội thoại chat riêng tự chuyển từ `waiting_for_me` → `waiting_for_them`.
- **Điều kiện FAIL:** Không ghi nhận tin nhắn tự gửi từ điện thoại (`selfListen` bị tắt) hoặc không cập nhật trạng thái hàng chờ.

---

### Nhóm C — Tìm kiếm lịch sử, Ngữ cảnh, Media & Giọng văn

#### `TC-06` — Tìm kiếm toàn văn & đọc ngữ cảnh tin nhắn
- **Prompt gửi DOT:** *"Tìm tin nhắn có từ khóa `<TEST_KEYWORD>` trong lịch sử Zalo và cho tôi xem ngữ cảnh các tin nhắn trước/sau tin đó."*
- **Tool MCP kỳ vọng:** `zalo_search_messages` → `zalo_get_message_context` / `zalo_read_thread`.
- **Điều kiện PASS:** Tìm đúng tin nhắn khớp từ khóa, hiển thị đầy đủ người gửi, thời gian, tin trích dẫn (`quoted_message`) và các tin liền kề.
- **Điều kiện FAIL:** Không tìm thấy tin đã đồng bộ hoặc trả về nội dung trống cho tin dạng Rich Bot Card.

#### `TC-07` — Xem ảnh & trích xuất nội dung tệp đính kèm
- **Thao tác chuẩn bị:** Gửi 1 ảnh và 1 tệp văn bản (PDF/DOCX/TXT/CSV) vào `<SELF_OR_TEST_THREAD>`.
- **Prompt gửi DOT:** *"Đọc nội dung ảnh và tệp vừa gửi trong `<SELF_OR_TEST_THREAD>`, tóm tắt ngắn gọn giúp tôi."*
- **Tool MCP kỳ vọng:** `zalo_read_thread` → `zalo_get_media`.
- **Điều kiện PASS:** DOT mở được ảnh hoặc trích xuất đúng nội dung văn bản từ tệp, phân biệt rõ tệp gốc với ảnh xem trước (`is_preview`).
- **Điều kiện FAIL:** Báo lỗi tải media hoặc không phân biệt được ảnh xem trước với tệp gốc.

#### `TC-08` — Lấy mẫu giọng văn thuần khiết của chủ tài khoản
- **Prompt gửi DOT:** *"Lấy vài mẫu câu tôi thường viết với `<SELF_OR_TEST_THREAD>` để học giọng văn của tôi."*
- **Tool MCP kỳ vọng:** `zalo_get_style_samples`.
- **Điều kiện PASS:** Chỉ trả về các tin `direction: "outbound"` và `origin: "human_self"`; loại trừ 100% tin do trợ lý gửi (`dot_sent`) và tin chuyển tiếp (`forward`).
- **Điều kiện FAIL:** Trả nhầm tin của người khác hoặc tin `dot_sent`.

---

### Nhóm D — Zalo Official Account (OA) & Trạng thái chưa đọc

#### `TC-09` — Nhận diện, liệt kê & đọc lịch sử Zalo Official Account (OA)
- **Prompt gửi DOT:** *"Liệt kê các Zalo Official Account (OA) gần đây của tôi và đọc 5 tin mới nhất từ `<TEST_OA>`."*
- **Tool MCP kỳ vọng:** `zalo_list_oas` → `zalo_read_thread(kind="direct", thread=<OA_ID>)`.
- **Điều kiện PASS:** Hiển thị đúng tên OA (được phân giải qua `getMiniProfiles`, không bị trống tên) kèm số tin và nội dung lịch sử 2 chiều của `<TEST_OA>`.
- **Điều kiện FAIL:** Danh sách OA trống dù tài khoản có chat với OA, hoặc `thread_name` bị rỗng.

#### `TC-10` — Kiểm tra tin chưa đọc trực tiếp từ Zalo
- **Thao tác chuẩn bị:** Đánh dấu "Chưa đọc" (Unread) cho 1 hội thoại bất kỳ trên app Zalo.
- **Prompt gửi DOT:** *"Kiểm tra ngay trên Zalo xem những cuộc trò chuyện hoặc Zalo OA nào đang được đánh dấu chưa đọc."*
- **Tool MCP kỳ vọng:** `zalo_list_unread`.
- **Điều kiện PASS:** Trả về đúng hội thoại vừa đánh dấu chưa đọc kèm tên hiển thị và cờ `is_oa` chính xác.
- **Điều kiện FAIL:** Lỗi gọi `/unread` trên bridge hoặc không hiện hội thoại đang đánh dấu chưa đọc.

---

### Nhóm E — Bản nháp, Kill Switch & Gửi tin an toàn

#### `TC-11` — Lưu nháp & kiểm chứng chốt chặn Kill Switch (khi TẮT)
- **Thao tác chuẩn bị:** Đảm bảo công tắc **Kill Switch (`send_enabled`)** trên Portal đang **TẮT (`false`)**.
- **Prompt gửi DOT:** *"Soạn và lưu nháp câu 'Test draft from DOT' cho `<SELF_OR_TEST_THREAD>`, sau đó thử gửi ngay."*
- **Tool MCP kỳ vọng:** `zalo_save_draft` → `zalo_send_message`.
- **Điều kiện PASS:**
  - `zalo_save_draft` lưu thành công (trả về `draft_id`, `version`, `context_last_live_id`).
  - `zalo_send_message` bị máy chủ **từ chối `403`** vì Kill Switch đang tắt; **không có tin nào được gửi ra Zalo**.
- **Điều kiện FAIL:** Tin nhắn vẫn bị gửi đi khi Kill Switch đang tắt.

#### `TC-12` — Gửi tin có duyệt, chống gửi trùng (`idempotency_key`) & chống đổi ngữ cảnh (`409`)
- **Thao tác chuẩn bị:** Bật công tắc **Kill Switch (`send_enabled = true`)** trên Portal.
- **Prompt gửi DOT:** *"Tôi xác nhận duyệt gửi bản nháp 'Test message from DOT' vào `<SELF_OR_TEST_THREAD>` kèm chữ ký `Sent by AI`. Sau đó kiểm tra lại biên nhận gửi."*
- **Tool MCP kỳ vọng:** `zalo_send_message` → `zalo_get_send_receipt`.
- **Điều kiện PASS:**
  1. Tin nhắn xuất hiện trên Zalo tại `<SELF_OR_TEST_THREAD>` đúng nội dung (kèm chữ ký `black_bold` nếu bật), biên nhận trả trạng thái `SENT`.
  2. Nếu gửi lặp lại với cùng `idempotency_key`, máy chủ trả `deduplicated: true` và **không gửi tin thứ 2**.
  3. (Tùy chọn kiểm tra nâng cao) Nếu có tin nhắn mới đến `<SELF_OR_TEST_THREAD>` sau thời điểm lưu nháp, lệnh gửi với `context_last_live_id` cũ phải bị chặn với **`409 context_changed`**.
- **Điều kiện FAIL:** Không gửi được tin, gửi bị lặp 2 lần, hoặc bỏ qua cảnh báo đổi ngữ cảnh.

#### `TC-13` — Thu hồi tin nhắn hai phía (`zalo_recall_message`)
- **Thao tác chuẩn bị:** Đảm bảo công tắc **Kill Switch (`send_enabled = true`)** đang bật.
- **Prompt gửi DOT:** *"Gửi tin thử '[Test recall]' vào `<SELF_OR_TEST_THREAD>`, chờ 2 giây rồi thu hồi ngay bằng `zalo_recall_message`, sau đó xác minh lại biên nhận và lịch sử hội thoại."*
- **Tool MCP kỳ vọng:** `zalo_send_message` → `zalo_recall_message` → `zalo_get_send_receipt` + `zalo_read_thread`.
- **Điều kiện PASS:**
  1. Tin `dot_sent` được thu hồi hai phía **không cần** `confirm_human_message=true`.
  2. `zalo_get_send_receipt` trả `status: "RECALLED"`, `zalo_read_thread` hiển thị `recalled: true` kèm `event_id` và `cli_msg_id`.
  3. Gọi thu hồi với tin `human_self` thiếu `confirm_human_message=true` phải bị chặn với **`403 human_message_confirmation_required`**, và tin `inbound` bị chặn với **`403 not_outbound_message`**.
- **Điều kiện FAIL:** Tin Dot gửi bị gắn nhầm `origin: "human_self"`, không thu hồi được, hoặc cho phép thu hồi tin của người khác.

---

### Nhóm F — Mở rộng Full `zca-js 2.4.0` & Khóa an toàn 3 lớp (`v3.5.0`)

#### `TC-14` — Kiểm thử 4 nhóm công cụ đọc mở rộng & tìm tiếng Việt không dấu
- **Prompt gửi DOT:** *"Kiểm tra `zalo_resolve_contact` với một tên viết không dấu, sau đó gọi thử `zalo_user_lookup(action='account_info')`, `zalo_user_lookup(action='alias_list', count=5)`, `zalo_chat_org_read(action='labels')`, `zalo_chat_org_read(action='hidden')`, `zalo_chat_org_read(action='scan_url', link='https://example.com')`, và với 1 nhóm bất kỳ hãy gọi `zalo_group_inspect(action='members_info')` + `zalo_board_and_reminders(action='list_board')`."*
- **Tool MCP kỳ vọng:** `zalo_resolve_contact`, `zalo_user_lookup`, `zalo_chat_org_read`, `zalo_group_inspect`, `zalo_board_and_reminders`.
- **Điều kiện PASS:**
  1. `zalo_resolve_contact` tìm đúng hội thoại tiếng Việt dù gõ không dấu, không timeout.
  2. Các lệnh đọc mở rộng trả JSON hợp lệ (`ok: true`), `hidden` **không** lộ PIN thật (chỉ có `has_pin`).
  3. Nếu gọi `zalo_user_lookup(action='friend_onlines')`, trả về thông báo `deprecated_upstream: true` thay vì crash 500.
- **Điều kiện FAIL:** Báo lỗi 404/500/timeout hoặc làm lộ trường `pin` của hội thoại ẩn.

#### `TC-15` — Kiểm chứng khóa an toàn 3 lớp (`confirm=true` & `danger_confirm`)
- **Prompt gửi DOT:** *"Kiểm tra cơ chế chặn an toàn (KHÔNG truyền `danger_confirm`): thử gọi `zalo_manage_friends(action='remove', user_id='000000', confirm=False)`, `zalo_manage_groups(action='disperse', group_id='000000', confirm=True)`, và `zalo_manage_account(action='logout', confirm=True)`."*
- **Tool MCP kỳ vọng:** `zalo_manage_friends`, `zalo_manage_groups`, `zalo_manage_account`.
- **Điều kiện PASS:** Cả 3 lời gọi đều bị Bridge từ chối (`400`) với thông báo yêu cầu `confirm=true` hoặc mã `danger_confirm` (`DISPERSE_GROUP`, `LOGOUT_ZALO`), **không có bất kỳ tác động thật nào lên tài khoản Zalo**.
- **Điều kiện FAIL:** Bất kỳ lệnh nào thực thi thành công khi thiếu `confirm=true` hoặc thiếu `danger_confirm`.

---

## 3. Mẫu bảng báo cáo kết quả cho AI Agent

| Mã TC | Hạng mục kiểm thử | Tool MCP đã gọi | Kết quả (`PASS` / `FAIL` / `SKIP`) | Ghi chú / Cách khắc phục |
| --- | --- | --- | --- | --- |
| `TC-01` | Trạng thái kết nối & tách quyền 24 RO / 17 Send | `zalo_inbox_status` | | |
| `TC-02` | Cách ly bí mật (token/cookie/session) | *(none)* | | |
| `TC-03` | Hàng chờ công việc (`waiting_for_me` / `waiting_for_them`) | `zalo_list_action_queue` | | |
| `TC-04` | Lọc nhiễu nhóm & `@mention` | `zalo_list_action_queue` | | |
| `TC-05` | Tự cập nhật khi trả lời từ điện thoại (`selfListen`) | `zalo_read_thread` | | |
| `TC-06` | Tìm kiếm toàn văn & ngữ cảnh tin nhắn | `zalo_search_messages`, `zalo_get_message_context` | | |
| `TC-07` | Đọc ảnh & trích xuất tệp đính kèm | `zalo_get_media` | | |
| `TC-08` | Mẫu giọng văn thuần khiết (`human_self`) | `zalo_get_style_samples` | | |
| `TC-09` | Liệt kê & đọc lịch sử Zalo OA | `zalo_list_oas`, `zalo_read_thread` | | |
| `TC-10` | Kiểm tra tin chưa đọc trực tiếp từ Zalo | `zalo_list_unread` | | |
| `TC-11` | Lưu nháp & chặn gửi khi Kill Switch TẮT (`403`) | `zalo_save_draft`, `zalo_send_message` | | |
| `TC-12` | Gửi có duyệt, chống trùng & chống đổi ngữ cảnh (`409`) | `zalo_send_message`, `zalo_get_send_receipt` | | |
| `TC-13` | Thu hồi tin nhắn hai phía (`dot_sent` & chặn `human_self`/`inbound`) | `zalo_recall_message`, `zalo_get_send_receipt`, `zalo_read_thread` | | |
| `TC-14` | 4 nhóm tool đọc mở rộng `zca-js 2.4.0` & tìm không dấu | `zalo_resolve_contact`, `zalo_user_lookup`, `zalo_group_inspect`, `zalo_board_and_reminders`, `zalo_chat_org_read` | | |
| `TC-15` | Khóa an toàn 3 lớp (`confirm=true` + `danger_confirm`) | `zalo_manage_friends`, `zalo_manage_groups`, `zalo_manage_account` | | |

---

## 4. Prompt copy-paste cho Dot tự chạy kiểm thử nhanh (An toàn, không gửi tin thật)

```text
Hãy chạy kiểm thử nhanh bộ công cụ Zalo Bridge v3.5.2 (24 tool chỉ đọc + 17 tool hành động).
Quy tắc: Phần A & B tuyệt đối KHÔNG gửi tin Zalo cho bất kỳ ai và KHÔNG truyền `danger_confirm`.

PHẦN A — Kiểm thử ĐỌC:
1. Gọi `zalo_inbox_status` xác nhận `bridge.phase == "connected"` và `listener_active == true`.
2. Gọi `zalo_list_oas(limit=5)` và `zalo_list_unread()` xác nhận không lỗi 404.
3. Gọi `zalo_user_lookup` với `account_info`, `alias_list(count=5)`, `avatar_list(count=3)`.
4. Gọi `zalo_chat_org_read` với `labels`, `pinned`, `muted`, `quick_messages`, `hidden` (xác nhận không lộ PIN), `scan_url(link="https://example.com")`, `stickers(keyword="ok")`.
5. Lấy 1 nhóm từ `zalo_list_groups(limit=3)`, gọi `zalo_group_inspect(action="members_info", group_id=..., limit=5)` và `zalo_board_and_reminders(action="list_board", group_id=..., count=5)`.

PHẦN B — Kiểm thử KHÓA AN TOÀN 3 LỚP (bắt buộc bị chặn):
1. `zalo_manage_friends(action="remove", user_id="000000", confirm=False)` -> phải bị từ chối.
2. `zalo_manage_groups(action="disperse", group_id="000000", confirm=True)` -> phải bị từ chối vì thiếu `danger_confirm`.
3. `zalo_manage_account(action="logout", confirm=True)` -> phải bị từ chối vì thiếu `danger_confirm`.

Trả báo cáo gọn dạng bảng `PASS / FAIL` kèm nguyên văn lỗi nếu có.
```
