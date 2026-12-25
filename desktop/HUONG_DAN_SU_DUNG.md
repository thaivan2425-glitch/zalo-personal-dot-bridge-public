# Hướng dẫn cài đặt & sử dụng Zalo Dot (macOS & Windows)

**Zalo Dot** là ứng dụng chạy hoàn toàn trên máy tính cá nhân của bạn (Mac hoặc Windows), giúp **ChatGPT Dot** đọc, tìm lịch sử, xem ảnh/PDF và trả lời tin nhắn Zalo cá nhân của bạn một cách bảo mật.

> **Nguyên tắc hoạt động:**
> - Toàn bộ tin nhắn và file Zalo được lưu **ngay trên máy tính của bạn** (không lưu trên máy chủ bên thứ ba).
> - Chỉ cần **máy tính còn mở** (ứng dụng chạy ngầm), bạn mở **ChatGPT Dot trên điện thoại (iOS/Android) hay máy tính** ở bất cứ đâu đều dùng được với Zalo.

---

## Phần 1: Cài đặt ứng dụng (chỉ làm 1 lần)

Không cần cài Python, Node.js hay bất kỳ phần mềm phụ nào khác — mọi thứ đã được đóng gói sẵn bên trong bộ cài.

### Trên máy Mac (Apple Silicon M1/M2/M3/M4)
1. Mở file **`Zalo-Dot-1.2.1-macOS-arm64.dmg`**.
2. Kéo biểu tượng **Zalo Dot** thả vào thư mục **Applications**.
3. **Lần mở đầu tiên:** Vào **Applications** → bấm **chuột phải vào Zalo Dot → chọn Mở (Open)** → bấm **Open** để xác nhận mở ứng dụng.
   - *(Nếu macOS vẫn chặn do tải từ Internet, mở Terminal và chạy 1 dòng: `xattr -cr "/Applications/Zalo Dot.app"`, sau đó mở lại bình thường).*

### Trên máy Windows (Windows 10 / 11 64-bit)
- **Cách 1 (Khuyên dùng — Cài đặt 1-click):** Chạy file **`Zalo-Dot-Setup-1.2.1-Windows-x64.exe`**.
  - Nếu hiện màn hình xanh *"Windows protected your PC"* → bấm **More info** → bấm **Run anyway**.
  - Ứng dụng sẽ tự cài, tạo biểu tượng **Zalo Dot** trên màn hình Desktop và tự mở lên ngay.
- **Cách 2 (Không cần cài):** Chạy thẳng file **`Zalo-Dot-Portable-1.2.1-Windows-x64.exe`**.

---

## Phần 2: Đăng nhập Zalo cá nhân (30 giây)

1. Mở ứng dụng **Zalo Dot** — màn hình chính sẽ hiện **Bước 1: Đăng nhập Zalo cá nhân**.
2. Bấm nút xanh **Hiện mã QR đăng nhập Zalo**.
3. Mở ứng dụng **Zalo trên điện thoại** → bấm biểu tượng **Quét mã QR** ở góc trên → hướng camera vào mã QR trên màn hình máy tính và bấm **Đăng nhập**.
4. Khi màn hình hiện màu xanh **Đã kết nối Zalo cá nhân**:
   - Bấm nút **Đồng bộ tin nhắn cũ** nếu muốn Dot đọc được cả lịch sử tin nhắn cũ (nhớ bấm **Xác nhận** trên điện thoại Zalo khi có thông báo).

> **Lưu ý quan trọng:** Bạn vẫn dùng **Zalo trên điện thoại** và **Zalo PC** song song bình thường, nhưng **không mở `chat.zalo.me` trên trình duyệt web** cùng tài khoản đó (Zalo chỉ cho phép 1 phiên web hoạt động tại một thời điểm).

---

## Phần 3: Kết nối với ChatGPT Dot (3 bước kéo-thả)

Ngay trên **Trang chính** của ứng dụng Zalo Dot, làm lần lượt theo 3 nút ở **Bước 2**:

1. **Bấm nút `1. Tải file kết nối ChatGPT`:**
   - Ứng dụng sẽ tự tạo file **`Zalo-Dot-ChatGPT-Plugin.zip`** (đã nhúng sẵn đường truyền bảo mật riêng của máy bạn) trong thư mục **Downloads** và tự mở thư mục bôi sáng sẵn file này.
2. **Bấm nút `2. Mở trang cài đặt ChatGPT`:**
   - Trình duyệt sẽ mở trang `https://chatgpt.com/settings/plugins-settings`.
   - Chọn **Tải lên Plugin / Upload Plugin** và chọn (hoặc kéo thả) file `Zalo-Dot-ChatGPT-Plugin.zip` vừa tạo.
3. **Bấm nút `3. Copy câu lệnh kích hoạt`:**
   - Mở khung chat với **Dot** (trên máy tính hoặc điện thoại), bật Plugin vừa cài và **dán (Paste)** đoạn lệnh vừa copy rồi gửi.
   - Dot sẽ tự kiểm tra kết nối và tóm tắt ngay các tin nhắn Zalo đang chờ bạn trả lời!

---

## Phần 4: Sử dụng hằng ngày

### Trên điện thoại hoặc máy tính (trong khung chat với Dot)
Bạn chỉ cần nhắn tự nhiên bằng tiếng Việt:
- *"Hôm nay có tin nhắn Zalo nào quan trọng cần trả lời không?"*
- *"Tìm giúp anh tin nhắn cũ về [từ khóa / tên người / tên nhóm]"*
- *"Đọc ảnh / file PDF mà [Tên] vừa gửi rồi tóm tắt giúp anh"*
- *"Soạn tin trả lời [Tên] theo đúng giọng văn của anh, cho anh xem trước khi gửi"*
- *"Chat luôn với [Tên]"* (cho phép Dot tự trả lời đúng người/nhóm đó) hoặc *"Dừng tự chat với [Tên]"*

### Điều khiển an toàn trên ứng dụng Zalo Dot
- **Công tắc `Cho phép Dot gửi tin nhắn Zalo thay bạn`:**
  - **TẮT (mặc định):** Dot chỉ đọc tin và soạn sẵn nháp cho bạn xem, tuyệt đối không tự gửi đi.
  - **BẬT:** Dot có thể gửi tin nhắn/ảnh/file sang Zalo khi bạn ra lệnh. Bạn có thể tắt/bật tức thì bất cứ lúc nào.
- **Tự mở cùng máy tính & chạy ngầm:** Mặc định bật sẵn. Khi bạn bấm dấu `X` đóng cửa sổ, ứng dụng sẽ thu nhỏ xuống thanh trạng thái (góc trên bên phải trên Mac / góc dưới bên phải trên Windows) để giữ kết nối liên tục cho điện thoại.

---

## Phần 5: Hỏi đáp & Xử lý nhanh

1. **Tôi tắt máy tính rồi bật lại thì Dot báo không kết nối được Zalo — làm sao giữ link cố định vĩnh viễn miễn phí?**
   - Mặc định app dùng đường truyền tạm (không cần cài thêm gì) nên tắt máy bật lại link sẽ đổi.
   - **Cách giữ link cố định vĩnh viễn MIỄN PHÍ 100% trên chính máy tính của bạn (chỉ làm 1 lần, không cần mua tên miền, không cần VPS):**
     1. Ngay trên **Trang chính** của app Zalo Dot, tìm mục **Giữ link cố định vĩnh viễn bằng Tailscale (Miễn phí)** → bấm **Tải Tailscale miễn phí (Mac / Win)** và cài vào máy.
     2. Mở ứng dụng **Tailscale** vừa cài → đăng nhập nhanh bằng tài khoản **Google / Apple / Microsoft**.
     3. Quay lại app **Zalo Dot** → bấm nút xanh **Bật link cố định bằng Tailscale**. *(Nếu lần đầu Tailscale yêu cầu duyệt bật Funnel, app sẽ tự hiện nút **Kích hoạt Funnel trên Tailscale (1 lần)** — bấm vào, chọn Enable trên web rồi quay lại bấm **Bật link cố định bằng Tailscale** một lần nữa).*
     4. Bấm lại **`1. Tải file kết nối ChatGPT`** và tải file `.zip` mới lên ChatGPT **1 lần duy nhất** → từ đó trở đi tắt máy mở lại Dot luôn tự kết nối lại vĩnh viễn!
2. **Gập nắp laptop thì điện thoại có dùng Dot với Zalo được không?**
   - Khi gập nắp laptop (máy ngủ sâu), card mạng bị ngắt nên Dot tạm không gọi về máy được. Khi mở máy lại, ứng dụng tự kết nối lại trong vài giây. Để dùng cả ngày, hãy để máy tính mở (có thể tắt màn hình cho đỡ tốn điện).
3. **Muốn xem toàn bộ tin nhắn hoặc lịch sử trực tiếp trên máy tính?**
   - Bấm tab **Hộp thư Zalo** ở thanh bên trái ứng dụng.
4. **Muốn hủy quyền truy cập cũ ngay lập tức?**
   - Bấm **"Hiện mục Nâng cao (Kỹ thuật)"** → **MCP & Đường truyền** → bấm **Đổi khóa bảo mật (Rotate Token)** — mọi link/plugin cũ sẽ lập tức mất hiệu lực.
