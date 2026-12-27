# Zalo Dot Desktop (macOS & Windows)

Ứng dụng máy tính độc lập giúp kết nối **Zalo Personal** với **ChatGPT Dot** chỉ trong 3 bước:
1. **Cài ứng dụng** trên macOS (`.dmg`) hoặc Windows (`Setup.exe` / `Portable.exe`) — **không cần cài Python, Node.js hay dòng lệnh**, mọi thành phần đều đã được đóng gói sẵn bên trong app.
2. **Đăng nhập Zalo Personal** bằng cách mở tab **Zalo Personal** trong app và quét mã QR bằng điện thoại.
3. **Cài Plugin vào ChatGPT Dot**: bấm nút **Xuất file Plugin ChatGPT (.zip)** ngay trong tab **Kết nối ChatGPT / Dot** rồi tải lên tại `https://chatgpt.com/settings/plugins-settings`.

## Kiến trúc đóng gói bên trong ứng dụng
- **Electron + Node.js 22 tích hợp sẵn** chạy `zalo-bridge.mjs` (`zca-js@2.4.0`)
- **Python 3.12 độc lập tích hợp sẵn** chạy:
  - `api.py` (SQLite WAL cục bộ lưu lịch sử & media Zalo trên máy người dùng)
  - `portal_server.py` (giao diện quản trị Apple HIG, QR 90s, Sync v2, Action Queue, Kill Switch)
  - `mcp_server.py --mode zalo-readonly` (24 công cụ MCP chỉ đọc)
  - `mcp_server.py --mode zalo-send` (17 công cụ MCP soạn nháp/triage/gửi/thu hồi & quản trị có Kill Switch + khóa 3 lớp)
- **Cloudflare Tunnel (`cloudflared`) tích hợp sẵn** tự động mở 2 đường truyền HTTPS bảo mật (khóa 256-bit) để ChatGPT Dot trên Cloud kết nối thẳng về máy Mac/Windows của bạn mà không cần VPS hay mở port router.
- Hỗ trợ thêm **Cloudflare Named Tunnel** (tên miền cố định vĩnh viễn) và **OpenAI Secure MCP Tunnel** trong phần Cài đặt.

## Bộ file cài đặt Plugin cho ChatGPT
- `zalo-personal-readonly-chatgpt-plugin.zip` — 24 công cụ chỉ đọc (khuyên dùng tách riêng)
- `zalo-personal-send-chatgpt-plugin.zip` — 17 công cụ nháp, gửi, thu hồi & hành động có Kill Switch
- `zalo-personal-all-in-one-chatgpt-plugin.zip` — bản gộp 1 file (41 công cụ) cho người dùng muốn upload nhanh 1 lần
- `HUONG_DAN_CAI_PLUGIN_CHATGPT.md` — hướng dẫn từng bước + Prompt kích hoạt Dot

## Lệnh build từ mã nguồn
```bash
cd desktop
npm install
npm run sync:backend
npm run icons
npm run bundle:runtimes
npm run build:mac
npm run build:win
```
