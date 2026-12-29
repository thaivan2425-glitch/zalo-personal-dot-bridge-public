const fs = require('node:fs');
const path = require('node:path');
const AdmZip = require('adm-zip');
const { getAssetsDir } = require('./runtime');

const READONLY_SKILL_MD = `---
name: zalo-personal-reader
description: Read-only MCP tool interface for personal Zalo conversations, groups, media/PDF attachments, and Zalo Official Accounts (OA).
---

# Zalo Personal Reader — MCP Tool Reference (\`zalo-personal-readonly\`, 24 tools)

Local MCP server exposing 24 strictly read-only tools (\`readOnlyHint: true\`, zero outbound send surface):

- **Status & Streams:** \`zalo_inbox_status\`, \`zalo_list_action_queue\` (default \`compact=true\`), \`zalo_list_inbox\` (\`source="live"|"unprocessed"|"all"\`), \`zalo_list_unread\`, \`zalo_list_threads\`, \`zalo_sync_coverage\`.
- **Context, Search & Media:** \`zalo_get_reply_brief\` (single-call thread profile + recent messages + \`human_self\` style samples + \`context_last_live_id\` + \`suggested_idempotency_key\`), \`zalo_read_thread\`, \`zalo_get_message_context\`, \`zalo_get_media\`, \`zalo_get_media_batch\` (1–4 attachments per call), \`zalo_search_messages\`, \`zalo_resolve_contact\`, \`zalo_get_style_samples\`, \`zalo_list_thread_profiles\`, \`zalo_list_oas\`, \`zalo_list_friends\`, \`zalo_list_groups\`.
- **Send Receipts:** \`zalo_get_send_receipt\`, \`zalo_get_send_receipts_batch\`.
- **Extended Read Groups (\`zca-js 2.4.0\`):** \`zalo_user_lookup\`, \`zalo_group_inspect\`, \`zalo_board_and_reminders\`, \`zalo_chat_org_read\` (hidden-chat PIN always redacted).
`;

const SEND_SKILL_MD = `---
name: zalo-personal-sender
description: Guarded MCP tool interface for drafts, triage, cursor acknowledgments, outbound Zalo messaging, recall, and zca-js management actions.
---

# Zalo Personal Sender — MCP Tool Reference (\`zalo-personal-send\`, 17 tools)

Local MCP server exposing 17 state-management and outbound tools protected by the Desktop/Portal **Kill Switch (\`send_enabled\`)**:

- **Internal State Tools (no outbound Zalo traffic):** \`zalo_ack_live_page\`, \`zalo_update_triage\`, \`zalo_undo_triage\`, \`zalo_save_draft\`, \`zalo_set_thread_profile\`.
- **Guarded Outbound & Recall Tools (require \`send_enabled=true\`):**
  - \`zalo_send_message\` & \`zalo_send_media\`: require approved \`draft_id\`, \`expected_version\`, unique \`idempotency_key\`, and \`context_last_live_id\` (returns \`409 context_changed\` if newer live messages arrived).
  - Group @mentions: save and approve the exact UID/name list and auto-quote flag in the draft; send the same plan and check mentioned_uids in the receipt. Never infer IDs or send @All.
  - \`zalo_react_message\`: adds a reaction when enabled.
  - \`zalo_recall_message\`: two-way recall for outbound messages (\`origin="human_self"\` requires \`confirm_human_message=true\`; \`direction="inbound"\` is rejected with \`403\`).
- **Extended Action Groups (\`zca-js 2.4.0\`, 3-layer guardrails):** \`zalo_send_rich\`, \`zalo_manage_reminders\`, \`zalo_manage_polls_notes\`, \`zalo_manage_chat_org\`, \`zalo_manage_friends\`, \`zalo_manage_groups\`, \`zalo_manage_business\`, \`zalo_manage_account\`. Sensitive actions require \`confirm=true\`; irreversible actions (\`delete_chat\`, \`change_owner\`, \`disperse\`, \`update_hidden_pin\`, \`reset_hidden_pin\`, \`logout\`) additionally require an explicit \`danger_confirm\` token.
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
    version: '1.3.0',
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
- \`zalo-personal-readonly\` (24 công cụ chỉ đọc: hộp thư live, action queue compact, reply brief 1 lượt, tìm kiếm lịch sử, đọc 1–4 ảnh/file/PDF, Zalo OA, tin chưa đọc, mẫu giọng văn, tra cứu SĐT/nhóm/bảng tin/poll/nhắc hẹn/nhãn)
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
      longDescription: 'Kết nối chỉ đọc tới ứng dụng Zalo Dot Desktop trên máy cá nhân (24 công cụ MCP: hộp thư live, hàng chờ compact, reply brief 1 lượt, tìm kiếm lịch sử, đọc lô ảnh/PDF, OA, mẫu giọng văn, tra cứu SĐT/nhóm/bảng tin/nhắc hẹn). Không có quyền gửi tin.',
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
      longDescription: 'Kết nối gửi tin và quản trị hội thoại tới ứng dụng Zalo Dot Desktop (17 công cụ MCP có bản nháp, khóa chống gửi trùng idempotency_key, thu hồi tin nhắn zalo_recall_message, zca-js 2.4.0 khóa 3 lớp và công tắc Kill Switch).',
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
      shortDescription: 'Kết nối trọn bộ đọc & trả lời Zalo cá nhân (41 công cụ MCP) từ ứng dụng Zalo Dot Desktop.',
      longDescription: 'Gói plugin trọn bộ kết nối ChatGPT Dot với ứng dụng Zalo Dot Desktop trên macOS và Windows, tách riêng máy chủ chỉ đọc (24 tools) và máy chủ quản trị, gửi & thu hồi tin có Kill Switch (17 tools).',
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
     1. \`zalo-personal-readonly-chatgpt-plugin.zip\` (24 công cụ chỉ đọc)
     2. \`zalo-personal-send-chatgpt-plugin.zip\` (17 công cụ nháp, gửi, thu hồi & hành động có Kill Switch)
   - **Hoặc bản gộp 1 file:** \`zalo-personal-all-in-one-chatgpt-plugin.zip\` (41 công cụ)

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
