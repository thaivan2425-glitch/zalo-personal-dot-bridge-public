const fs = require('node:fs');
const path = require('node:path');
const AdmZip = require('adm-zip');
const { getAssetsDir } = require('./runtime');

const READONLY_SKILL_MD = `---
name: zalo-personal-reader
description: Read, triage, search, and analyze personal Zalo conversations, groups, media/PDFs, and Zalo Official Accounts (OA) for ChatGPT Dot.
---

# Zalo Personal Reader — Hướng dẫn vận hành cho ChatGPT Dot

Bạn được kết nối tới ứng dụng **Zalo Dot Desktop** đang chạy cục bộ trên máy của người dùng thông qua MCP Server \`zalo-personal-readonly\` (24 công cụ chỉ đọc — full \`zca-js 2.4.0\`).

## Quy trình đọc tin chuẩn
1. **Kiểm tra trạng thái:** Gọi \`zalo_inbox_status\` để xem trạng thái kết nối Zalo, số tin chờ trả lời và tiến độ đồng bộ.
2. **Đọc việc cần xử lý trước:** Gọi \`zalo_list_action_queue\` (mặc định \`compact=true\`, kèm \`profile_notes\` & \`triage_reason\`) và \`zalo_list_unread\` để biết chính xác ai đang chờ chủ tài khoản trả lời.
3. **1 lệnh lấy đủ ngữ cảnh trước khi trả lời:** Gọi \`zalo_get_reply_brief(query=...)\` hoặc \`(message_id=...)\` / \`(kind, thread)\` để lấy trọn bộ hồ sơ quan hệ, 15 tin gần nhất, 8 mẫu văn phong \`human_self\`, nháp đang chờ, \`context_last_live_id\` và \`suggested_idempotency_key\` trong 1 lượt (<20 ms).
4. **Đọc tin live theo con trỏ:** Gọi \`zalo_list_inbox\` với \`source="live"\`, \`compact=true\` để nắm tin mới nhất mà không lẫn lịch sử sync cũ.
5. **Đọc ảnh/file/PDF:** Dùng \`zalo_get_media_batch(message_ids=[...])\` để xem cùng lúc 1–4 ảnh/tệp trong 1 lượt, hoặc \`zalo_get_media\` cho 1 tệp/PDF đơn lẻ.
6. **Tra cứu lịch sử, OA & tính năng mở rộng:** Dùng \`zalo_search_messages\` để tìm lịch sử, \`zalo_list_oas\` xem Zalo OA, \`zalo_resolve_contact\` (hỗ trợ tiếng Việt không dấu) khi tên dễ trùng, và 4 công cụ mở rộng \`zalo_user_lookup\` (tìm theo SĐT/tên gợi nhớ), \`zalo_group_inspect\` (thành viên/link/cloud history), \`zalo_board_and_reminders\` (bảng tin/poll/nhắc hẹn), \`zalo_chat_org_read\` (nhãn/ghim/quét link an toàn/sticker).

## Nguyên tắc hiển thị
- Luôn gọi cuộc trò chuyện bằng **tên người / tên nhóm / tên OA** dễ hiểu (không chỉ đọc mã ID số).
- Không bịa nội dung nếu dữ liệu chưa đồng bộ; nói rõ trạng thái cho người dùng biết.
`;

const SEND_SKILL_MD = `---
name: zalo-personal-sender
description: Safely draft, triage, manage thread auto-reply profiles, and send personal Zalo messages/media/reactions with Kill Switch and idempotency protection.
---

# Zalo Personal Sender — Quy tắc an toàn khi trả lời Zalo cho ChatGPT Dot

Bạn được kết nối tới MCP Server \`zalo-personal-send\` (17 công cụ quản trị, gửi, thu hồi & hành động \`zca-js 2.4.0\`, bảo vệ bởi Kill Switch + khóa xác nhận 3 lớp trên ứng dụng Zalo Dot Desktop).

## 5 Luật an toàn bắt buộc
1. **Nháp trước khi gửi (Draft-first):** Luôn kiểm tra ngữ cảnh mới nhất (\`zalo_read_thread\` / \`zalo_get_message_context\`), lưu bản nháp bằng \`zalo_save_draft\` và hỏi người dùng xác nhận trước khi gọi \`zalo_send_message\` hoặc \`zalo_send_media\`, trừ các hội thoại mà người dùng đã bật rõ \`auto_reply_allowed=true\`.
2. **Chống gửi trùng tuyệt đối:** Mọi lần gọi \`zalo_send_message\` / \`zalo_send_media\` phải có \`idempotency_key\` duy nhất và truyền \`context_last_live_id\`. Nếu gặp lỗi timeout, tra cứu \`zalo_get_send_receipt\` trước khi thử lại.
3. **Quản lý quyền tự động trả lời theo tên:**
   - Khi người dùng nói *"Chat luôn với [Tên]"*: tìm đúng hội thoại qua \`zalo_resolve_contact\` rồi bật \`zalo_set_thread_profile(..., auto_reply_allowed=true)\`.
   - Khi người dùng nói *"Dừng tự chat với [Tên]"*: tắt ngay \`auto_reply_allowed=false\`.
4. **Tôn trọng Kill Switch:** Nếu ứng dụng trả về lỗi \`send_enabled=false\`, báo người dùng bật công tắc **Cho phép gửi tin (Kill Switch)** ngay trên app Zalo Dot Desktop.
5. **Thu hồi tin nhắn (\`zalo_recall_message\`):**
   - **Khi Dot nhắn lộn (\`origin="dot_sent"\`):** Gọi ngay \`zalo_recall_message\` trong 1–2 giây bằng \`event_id\` (\`zalo_msg_id\`) hoặc \`idempotency_key\`, kèm \`kind\`, \`thread\` và \`reason="dot_wrong_recipient"\` / \`"dot_wrong_content"\` / \`"dot_duplicate"\`. KHÔNG cần \`confirm_human_message\`.
   - **Khi người dùng yêu cầu thu hồi:** Gọi \`zalo_resolve_contact\` → \`zalo_read_thread\` xác định đúng \`message_id\` và \`origin\`. Nếu trùng tên hoặc nhiều tin giống nhau, hỏi người dùng chọn trước. Với tin \`origin="human_self"\`, chỉ truyền \`confirm_human_message=true\` sau khi người dùng xác nhận rõ; tuyệt đối KHÔNG thu hồi tin \`direction="inbound"\`.
   - **Xác minh sau thu hồi:** Gọi \`zalo_get_send_receipt\` xác nhận \`status="RECALLED"\` và/hoặc \`zalo_read_thread\` xác nhận \`recalled=true\`, rồi báo ngắn gọn \`event_id\`, \`cli_msg_id\` và \`reason\`.
   - **Xử lý lỗi:** \`403 send_enabled=false\` (báo bật Kill Switch); \`409 cli_msg_id_unavailable\` (tin cũ thiếu \`cliMsgId\`, cần thu hồi tay); \`422 zalo_undo_failed\` (thường quá hạn ~24h của Zalo); timeout mạng thì kiểm tra trạng thái trước rồi mới gọi lại (idempotent).
6. **Khóa an toàn 3 lớp & Zero-Noise:** Các hành động mở rộng (\`zalo_send_rich\`, \`zalo_manage_reminders\`, \`zalo_manage_polls_notes\`, \`zalo_manage_chat_org\`, \`zalo_manage_friends\`, \`zalo_manage_groups\`, \`zalo_manage_business\`, \`zalo_manage_account\`) luôn hỏi người dùng trước khi sửa dữ liệu công khai; các lệnh không thể đảo ngược yêu cầu cả \`confirm=true\` lẫn \`danger_confirm\`. Với lỗi thoáng qua tự retry thành công, không spam cảnh báo kỹ thuật vào chat.
`;

const COMBINED_SKILL_MD = `${READONLY_SKILL_MD}\n---\n\n${SEND_SKILL_MD}`;

function buildPluginJson({ name, displayName, shortDescription, longDescription, mcpUrl, serverKey, serversMap }) {
  const mcpServers = serversMap || {
    [serverKey]: {
      url: mcpUrl,
      transport: 'streamable-http',
    },
  };
  return {
    $schema: 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json',
    name,
    version: '1.0.0',
    description: shortDescription,
    skills: './skills',
    mcp: './mcp.json',
    extensions: {
      'com.openai': {
        presentation: {
          display_name: displayName,
          short_description: shortDescription,
          long_description: longDescription,
          logo: './assets/logo.png',
        },
        interface: {
          displayName,
          shortDescription,
          longDescription,
        },
        mcp_servers: mcpServers,
      },
    },
  };
}

function buildMcpJson(servers) {
  const mcpServers = {};
  for (const [key, url] of Object.entries(servers)) {
    mcpServers[key] = {
      type: 'streamable-http',
      url,
    };
  }
  return {
    $schema: 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json',
    mcpServers,
  };
}

function getLogoBuffer() {
  const candidates = [
    path.join(getAssetsDir(), 'icon.png'),
    path.resolve(__dirname, '..', 'assets', 'icon.png'),
  ];
  for (const p of candidates) {
    if (fs.existsSync(p)) return fs.readFileSync(p);
  }
  return null;
}

function createPluginZip(outPath, { pluginJson, mcpJson, skillFolder, skillMd }) {
  const zip = new AdmZip();
  zip.addFile('plugin.json', Buffer.from(JSON.stringify(pluginJson, null, 2) + '\n', 'utf8'));
  zip.addFile('mcp.json', Buffer.from(JSON.stringify(mcpJson, null, 2) + '\n', 'utf8'));
  zip.addFile(`skills/${skillFolder}/SKILL.md`, Buffer.from(skillMd, 'utf8'));
  const logo = getLogoBuffer();
  if (logo) {
    zip.addFile('assets/logo.png', logo);
  }
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  zip.writeZip(outPath);
  return outPath;
}

function buildDotActivationPrompt(roUrl, sendUrl) {
  return `Mình vừa kết nối ứng dụng Zalo Dot Desktop trên máy cá nhân với bạn qua 2 plugin MCP:
- \`zalo-personal-readonly\` (22 công cụ chỉ đọc: hộp thư live, action queue, tìm kiếm lịch sử, xem ảnh/file/PDF, Zalo OA, tin chưa đọc, mẫu giọng văn, tra cứu SĐT/nhóm/bảng tin/poll/nhắc hẹn/nhãn)
- \`zalo-personal-send\` (17 công cụ quản trị nháp/triage, gửi/thu hồi tin và hành động mở rộng qua Kill Switch + khóa 3 lớp)

Hãy làm ngay 3 bước kiểm tra:
1. Gọi \`zalo_inbox_status\` để xác nhận đã kết nối thành công với Zalo cá nhân của mình.
2. Gọi \`zalo_list_action_queue\` và \`zalo_list_threads(limit=10)\` để tóm tắt nhanh các tin nhắn mới nhất đang chờ mình trả lời (dùng tên người/nhóm, không đọc mã ID).
3. Ghi nhớ quy tắc chung:
   - Mặc định luôn đọc ngữ cảnh + mẫu giọng văn (\`zalo_get_style_samples\`), soạn nháp và hỏi mình duyệt trước khi gửi.
   - Nếu bạn nhắn nhầm người / sai nội dung / trùng tin (\`origin="dot_sent"\`), gọi ngay \`zalo_recall_message\` bằng \`event_id\` hoặc \`idempotency_key\` (không cần \`confirm_human_message\`), sau đó kiểm tra \`status="RECALLED"\` / \`recalled=true\`. Với tin \`origin="human_self"\`, chỉ thu hồi (\`confirm_human_message=true\`) khi mình yêu cầu rõ ràng.
   - Khi mình nói "Chat luôn với [Tên]", bật \`auto_reply_allowed=true\` cho đúng hội thoại đó; khi mình nói "Dừng tự chat với [Tên]", tắt ngay.`;
}

function exportChatGptPlugins(targetDir, { readonlyMcpUrl, sendMcpUrl }) {
  fs.mkdirSync(targetDir, { recursive: true });
  const roUrl = readonlyMcpUrl || 'https://REPLACE-WITH-YOUR-READONLY-TUNNEL-URL/t/YOUR-TOKEN/mcp';
  const sUrl = sendMcpUrl || 'https://REPLACE-WITH-YOUR-SEND-TUNNEL-URL/t/YOUR-TOKEN/mcp';

  // 1. Readonly plugin .zip (recommended separate plugin)
  const roZipPath = path.join(targetDir, 'zalo-personal-readonly-chatgpt-plugin.zip');
  createPluginZip(roZipPath, {
    pluginJson: buildPluginJson({
      name: 'zalo-personal-readonly',
      displayName: 'Zalo Personal (Chỉ đọc)',
      shortDescription: 'Đọc tin nhắn Zalo cá nhân, nhóm, Zalo OA, ảnh/PDF và tìm kiếm toàn bộ lịch sử cho ChatGPT Dot.',
      longDescription: 'Kết nối chỉ đọc tới ứng dụng Zalo Dot Desktop trên máy cá nhân (22 công cụ MCP: hộp thư live, hàng chờ công việc, tìm kiếm lịch sử, xem ảnh/PDF, OA, mẫu giọng văn, tra cứu SĐT/nhóm/bảng tin/nhắc hẹn). Không có quyền gửi tin.',
      mcpUrl: roUrl,
      serverKey: 'zalo-personal-readonly',
    }),
    mcpJson: buildMcpJson({ 'zalo-personal-readonly': roUrl }),
    skillFolder: 'zalo-personal-reader',
    skillMd: READONLY_SKILL_MD,
  });

  // 2. Send plugin .zip (separate guarded write plugin)
  const sendZipPath = path.join(targetDir, 'zalo-personal-send-chatgpt-plugin.zip');
  createPluginZip(sendZipPath, {
    pluginJson: buildPluginJson({
      name: 'zalo-personal-send',
      displayName: 'Zalo Personal (Nháp & Gửi tin)',
      shortDescription: 'Soạn nháp, quản lý trạng thái việc và gửi tin nhắn/ảnh/file Zalo có Kill Switch an toàn cho ChatGPT Dot.',
      longDescription: 'Kết nối gửi tin và quản trị hội thoại tới ứng dụng Zalo Dot Desktop (9 công cụ MCP có bản nháp, khóa chống gửi trùng idempotency_key, thu hồi tin nhắn zalo_recall_message và công tắc Kill Switch).',
      mcpUrl: sUrl,
      serverKey: 'zalo-personal-send',
    }),
    mcpJson: buildMcpJson({ 'zalo-personal-send': sUrl }),
    skillFolder: 'zalo-personal-sender',
    skillMd: SEND_SKILL_MD,
  });

  // 3. All-in-one plugin .zip (single upload convenience bundle)
  const combinedZipPath = path.join(targetDir, 'zalo-personal-all-in-one-chatgpt-plugin.zip');
  createPluginZip(combinedZipPath, {
    pluginJson: buildPluginJson({
      name: 'zalo-personal-dot',
      displayName: 'Zalo Personal cho ChatGPT Dot',
      shortDescription: 'Kết nối trọn bộ đọc & trả lời Zalo cá nhân (27 công cụ MCP) từ ứng dụng Zalo Dot Desktop.',
      longDescription: 'Gói plugin trọn bộ kết nối ChatGPT Dot với ứng dụng Zalo Dot Desktop trên macOS và Windows, tách riêng máy chủ chỉ đọc (18 tools) và máy chủ gửi/thu hồi tin có Kill Switch (9 tools).',
      serversMap: {
        'zalo-personal-readonly': { url: roUrl, transport: 'streamable-http' },
        'zalo-personal-send': { url: sUrl, transport: 'streamable-http' },
      },
    }),
    mcpJson: buildMcpJson({
      'zalo-personal-readonly': roUrl,
      'zalo-personal-send': sUrl,
    }),
    skillFolder: 'zalo-personal-dot',
    skillMd: COMBINED_SKILL_MD,
  });

  // 4. Connection guide markdown
  const guidePath = path.join(targetDir, 'HUONG_DAN_CAI_PLUGIN_CHATGPT.md');
  const guideMd = `# Hướng dẫn cài đặt Plugin Zalo Personal vào ChatGPT Dot

## Cách 1: Tải lên file Plugin (.zip) trực tiếp (Khuyên dùng)
1. Mở **ChatGPT Plugins / Connectors Settings**: https://chatgpt.com/settings/plugins-settings
2. Chọn **Upload Plugin / Tạo Plugin mới** và tải lên:
   - **Khuyên dùng (tách quyền bảo mật chuẩn Dot):**
     1. \`zalo-personal-readonly-chatgpt-plugin.zip\` (18 công cụ chỉ đọc)
     2. \`zalo-personal-send-chatgpt-plugin.zip\` (9 công cụ nháp, gửi & thu hồi tin có Kill Switch)
   - **Hoặc bản gộp 1 file:** \`zalo-personal-all-in-one-chatgpt-plugin.zip\`

## Cách 2: Dán trực tiếp URL MCP Server (nếu ChatGPT yêu cầu nhập URL)
1. Mở https://chatgpt.com/settings/plugins-settings → **New MCP Connector / Add Custom MCP**.
2. Tạo kết nối 1 — **zalo-personal-readonly** (Authentication: **None** vì token bảo mật 256-bit đã nằm trong đường dẫn):
   - URL: \`${roUrl}\`
3. Tạo kết nối 2 — **zalo-personal-send** (Authentication: **None**):
   - URL: \`${sUrl}\`

> **Lưu ý bảo mật:** Không chia sẻ các file \`.zip\` hoặc URL trên cho người khác vì chúng chứa mã khóa riêng của máy bạn. Bạn có thể bấm **Đổi khóa bảo mật (Rotate Token)** bất cứ lúc nào ngay trong ứng dụng Zalo Dot Desktop.

## Bước cuối: Kích hoạt trong ChatGPT Dot
Mở cuộc trò chuyện với **Dot**, bật 2 plugin vừa cài và gửi đoạn lệnh sau:

\`\`\`text
${buildDotActivationPrompt(roUrl, sUrl)}
\`\`\`
`;
  fs.writeFileSync(guidePath, guideMd, 'utf8');

  return {
    targetDir,
    files: [roZipPath, sendZipPath, combinedZipPath, guidePath],
  };
}

function exportSingleSimplePluginZip(outFilePath, { readonlyMcpUrl, sendMcpUrl }) {
  const roUrl = readonlyMcpUrl || 'https://REPLACE-WITH-YOUR-READONLY-TUNNEL-URL/t/YOUR-TOKEN/mcp';
  const sUrl = sendMcpUrl || 'https://REPLACE-WITH-YOUR-SEND-TUNNEL-URL/t/YOUR-TOKEN/mcp';
  return createPluginZip(outFilePath, {
    pluginJson: buildPluginJson({
      name: 'zalo-personal-dot',
      displayName: 'Zalo Personal cho ChatGPT Dot',
      shortDescription: 'Kết nối trọn bộ đọc & trả lời Zalo cá nhân từ máy tính của bạn.',
      longDescription: 'Kết nối ChatGPT Dot với ứng dụng Zalo Dot chạy trên máy tính cá nhân của bạn (đọc tin nhắn, tìm lịch sử, xem ảnh/PDF, soạn nháp và trả lời Zalo an toàn).',
      serversMap: {
        'zalo-personal-readonly': { url: roUrl, transport: 'streamable-http' },
        'zalo-personal-send': { url: sUrl, transport: 'streamable-http' },
      },
    }),
    mcpJson: buildMcpJson({
      'zalo-personal-readonly': roUrl,
      'zalo-personal-send': sUrl,
    }),
    skillFolder: 'zalo-personal-dot',
    skillMd: COMBINED_SKILL_MD,
  });
}

module.exports = {
  exportChatGptPlugins,
  exportSingleSimplePluginZip,
  buildDotActivationPrompt,
};
