const $ = (id) => document.getElementById(id);

let currentSnap = null;
let portalLoadedUrl = '';
let snackTimer = null;
let qrPollTimer = null;
let pendingConfirmId = null;
let tsApproveUrl = '';
let advVisible = false;

function showSnack(msg) {
  const el = $('snackbar');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(snackTimer);
  snackTimer = setTimeout(() => el.classList.remove('show'), 3000);
}

// Tab switching
function switchTab(tabName) {
  document.querySelectorAll('.nav-btn').forEach((b) => b.classList.toggle('active', b.dataset.tab === tabName));
  document.querySelectorAll('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === `tab-${tabName}`));
}

document.querySelectorAll('.nav-btn').forEach((btn) => {
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});

// Toggle Advanced (Technical) sidebar items
$('btn-toggle-adv').addEventListener('click', () => {
  advVisible = !advVisible;
  $('adv-divider').classList.toggle('hidden', !advVisible);
  document.querySelectorAll('.adv-item').forEach((el) => el.classList.toggle('hidden', !advVisible));
  $('btn-toggle-adv').textContent = advVisible ? 'Ẩn mục Nâng cao' : 'Hiện mục Nâng cao (Kỹ thuật)';
  if (!advVisible) switchTab('home');
});

function updateTunnelFieldsVisibility() {
  const mode = $('sel-tunnel-mode').value;
  $('cf-named-fields').classList.toggle('hidden', mode !== 'cloudflare-named');
  $('openai-tunnel-fields').classList.toggle('hidden', mode !== 'openai-tunnel');
}
$('sel-tunnel-mode').addEventListener('change', updateTunnelFieldsVisibility);

function renderSnapshot(snap) {
  if (!snap) return;
  currentSnap = snap;

  if (snap.portalUrl && snap.portalUrl !== portalLoadedUrl) {
    portalLoadedUrl = snap.portalUrl;
    const frame = $('portal-frame');
    frame.src = snap.portalUrl;
    frame.onload = () => $('portal-loading').classList.add('hidden');
  }

  const ro = snap.tunnels?.readonly || {};
  const sd = snap.tunnels?.send || {};
  $('url-readonly').value = ro.mcpUrl || (ro.status === 'starting' ? 'Đang tạo đường truyền HTTPS...' : 'Chưa sẵn sàng');
  $('url-send').value = sd.mcpUrl || (sd.status === 'starting' ? 'Đang tạo đường truyền HTTPS...' : 'Chưa sẵn sàng');

  const tunnelsOk = ro.status === 'ready' && sd.status === 'ready';
  $('dot-tunnel').className = `nav-dot ${tunnelsOk ? 'ok' : ''}`;
  $('side-tunnel-state').textContent = tunnelsOk
    ? (ro.mode === 'tailscale-funnel' ? 'Cố định (Tailscale)' : 'Sẵn sàng')
    : 'Đang kết nối...';

  // Tailscale Funnel state in Simple Mode
  const isTsMode = (snap.settings?.tunnelMode === 'tailscale-funnel');
  tsApproveUrl = snap.tunnels?.tailscaleEnableUrl || '';
  $('btn-ts-approve').classList.toggle('hidden', !tsApproveUrl);
  if (isTsMode && tunnelsOk) {
    $('ts-badge').className = 'wizard-badge done';
    $('ts-badge').textContent = 'Đang bật';
    $('ts-feedback').textContent = `✓ Đang dùng link cố định vĩnh viễn: ${ro.publicUrl} — Tắt máy mở lại không đổi link!`;
  } else if (snap.tunnels?.tailscaleError) {
    $('ts-badge').className = 'wizard-badge';
    $('ts-badge').textContent = 'Cần thao tác';
    $('ts-feedback').textContent = snap.tunnels.tailscaleError;
  }

  const s = snap.settings || {};
  if (document.activeElement?.tagName !== 'SELECT' && document.activeElement?.tagName !== 'INPUT') {
    $('sel-tunnel-mode').value = s.tunnelMode || 'cloudflare-quick';
    $('in-cf-ro-url').value = s.cloudflareReadonlyUrl || '';
    $('in-cf-ro-token').value = s.cloudflareReadonlyToken || '';
    $('in-cf-send-url').value = s.cloudflareSendUrl || '';
    $('in-cf-send-token').value = s.cloudflareSendToken || '';
    $('in-oa-ro-id').value = s.openaiReadonlyTunnelId || '';
    $('in-oa-ro-key').value = s.openaiReadonlyApiKey || '';
    $('in-oa-send-id').value = s.openaiSendTunnelId || '';
    $('in-oa-send-key').value = s.openaiSendApiKey || '';
    $('chk-autostart').checked = s.autoStart !== false;
    $('chk-simple-autostart').checked = s.autoStart !== false;
    $('chk-tray').checked = s.minimizeToTray !== false;
    updateTunnelFieldsVisibility();
  }

  const grid = $('svc-grid');
  grid.innerHTML = '';
  for (const svc of snap.services || []) {
    const cls = svc.status === 'running' ? '' : (svc.status === 'error' ? 'err' : 'warn');
    const card = document.createElement('div');
    card.className = 'svc-card';
    card.innerHTML = `
      <div>
        <div class="svc-name">${svc.name}</div>
        <div class="svc-sub">${svc.port ? `127.0.0.1:${svc.port}` : 'Outbound tunnel'}${svc.pid ? ` · PID ${svc.pid}` : ''}</div>
      </div>
      <span class="svc-pill ${cls}">${svc.status}</span>
    `;
    grid.appendChild(card);
  }
}

async function pollZaloStatus() {
  try {
    const z = await window.zaloDot.getZaloStatus();
    if (!z) return;
    const phase = z.bridge?.phase || '';
    const connected = phase === 'connected' || Boolean(z.bridge?.connected);
    const pendingId = phase === 'pending_id_confirmation' ? z.bridge?.pending_account_id : null;
    pendingConfirmId = pendingId || null;
    const total = z.inbox?.total_messages ?? z.inbox?.counts?.total ?? 0;
    const tunnelsOk = currentSnap?.tunnels?.readonly?.status === 'ready' && currentSnap?.tunnels?.send?.status === 'ready';

    $('dot-zalo').className = `nav-dot ${connected ? 'ok' : ''}`;
    $('dot-home').className = `nav-dot ${connected && tunnelsOk ? 'ok' : ''}`;
    $('side-zalo-state').textContent = connected ? 'Đã kết nối' : (pendingId ? 'Chờ xác nhận' : 'Chưa đăng nhập');
    $('side-msg-count').textContent = String(total);

    // Update Simple Mode Home
    $('simple-qr-card').classList.toggle('hidden', connected);
    $('simple-connected-card').classList.toggle('hidden', !connected);
    $('wbadge-1').classList.toggle('done', connected);
    $('btn-confirm-account').classList.toggle('hidden', !pendingId);
    if (pendingId) {
      $('qr-img').classList.add('hidden');
      $('qr-placeholder').textContent = `Đã quét QR thành công! Bấm "Xác nhận đăng nhập tài khoản này" (ID: ${pendingId}) để hoàn tất.`;
      $('qr-placeholder').classList.remove('hidden');
      $('qr-hint').textContent = 'Chỉ cần bấm nút xanh để lưu cố định tài khoản Zalo này cho máy tính của bạn.';
    }

    const pill = $('hero-pill');
    if (connected && tunnelsOk) {
      pill.className = 'status-pill ok';
      pill.textContent = '● Đang hoạt động — Dùng được trên cả Điện thoại & Máy tính';
      $('hero-title').textContent = 'Zalo của bạn đã kết nối với ChatGPT Dot';
      stopQrPolling();
    } else if (connected) {
      pill.className = 'status-pill';
      pill.textContent = '● Đã đăng nhập Zalo — Đang nối với ChatGPT...';
      $('hero-title').textContent = 'Zalo đã kết nối, đang hoàn tất đường truyền';
      stopQrPolling();
    } else {
      pill.className = 'status-pill';
      pill.textContent = '○ Chờ đăng nhập Zalo cá nhân';
      $('hero-title').textContent = 'Đăng nhập Zalo để bắt đầu dùng Dot';
    }

    if (connected) {
      const accName = z.bridge?.account_name || z.bridge?.own_id || 'Tài khoản Zalo cá nhân';
      $('connected-name').textContent = `Đã kết nối: ${accName}`;
      $('connected-meta').textContent = `Đã lưu ${total} tin nhắn an toàn ngay trên máy tính này.`;
    }

    if (z.policy && typeof z.policy.send_enabled === 'boolean') {
      $('chk-simple-send').checked = z.policy.send_enabled;
    }
  } catch {}
}

function stopQrPolling() {
  if (qrPollTimer) {
    clearInterval(qrPollTimer);
    qrPollTimer = null;
  }
}

async function refreshQrImage() {
  const dataUrl = await window.zaloDot.zaloGetQr();
  if (dataUrl) {
    $('qr-img').src = dataUrl;
    $('qr-img').classList.remove('hidden');
    $('qr-placeholder').classList.add('hidden');
    $('btn-cancel-qr').classList.remove('hidden');
    $('qr-hint').textContent = 'Hãy mở Zalo trên điện thoại và quét mã QR này ngay.';
  }
}

$('btn-show-qr').addEventListener('click', async () => {
  $('qr-placeholder').textContent = 'Đang tạo mã QR Zalo...';
  $('qr-placeholder').classList.remove('hidden');
  $('qr-img').classList.add('hidden');
  try {
    const startRes = await window.zaloDot.zaloStartQr();
    if (startRes && startRes.status >= 400) {
      $('qr-placeholder').textContent = `Không tạo được mã QR: ${startRes.json?.error || startRes.text || 'Lỗi kết nối Zalo'}`;
      return;
    }
  } catch (err) {
    $('qr-placeholder').textContent = `Lỗi tạo mã QR: ${err.message || err}`;
    return;
  }
  stopQrPolling();
  let tries = 0;
  qrPollTimer = setInterval(async () => {
    tries += 1;
    await refreshQrImage();
    await pollZaloStatus();
    if (tries > 60) stopQrPolling();
  }, 1200);
  setTimeout(refreshQrImage, 500);
});

$('btn-confirm-account').addEventListener('click', async () => {
  if (!pendingConfirmId) return;
  try {
    const res = await window.zaloDot.zaloConfirmAccount(pendingConfirmId);
    if (res && res.status === 200) {
      showSnack('Đăng nhập Zalo cá nhân thành công!');
      await pollZaloStatus();
    } else {
      showSnack(`Không thể xác nhận: ${res?.json?.error || 'Lỗi không rõ'}`);
    }
  } catch (err) {
    showSnack(`Lỗi xác nhận: ${err.message || err}`);
  }
});

$('btn-cancel-qr').addEventListener('click', async () => {
  stopQrPolling();
  await window.zaloDot.zaloCancelQr();
  $('qr-img').classList.add('hidden');
  $('qr-placeholder').textContent = 'Đã hủy mã QR. Bấm nút bên dưới để tạo mã mới.';
  $('qr-placeholder').classList.remove('hidden');
  $('btn-cancel-qr').classList.add('hidden');
});

// Simple Mode 1-click actions
$('btn-simple-export').addEventListener('click', async () => {
  const tunnelsOk = currentSnap?.tunnels?.readonly?.status === 'ready' && currentSnap?.tunnels?.send?.status === 'ready';
  if (!tunnelsOk) {
    showSnack('Đang kết nối đường truyền ChatGPT, vui lòng đợi vài giây rồi bấm lại...');
    return;
  }
  const res = await window.zaloDot.exportSimplePlugin();
  if (res && res.ok) {
    $('wbadge-2').classList.add('done');
    $('simple-export-feedback').textContent = `✓ Đã tạo sẵn file: ${res.filePath} (đã mở thư mục cho bạn)`;
    showSnack('Đã tải file Zalo-Dot-ChatGPT-Plugin.zip vào Downloads!');
  }
});

$('btn-simple-open-settings').addEventListener('click', () => {
  window.zaloDot.openExternal('https://chatgpt.com/settings/plugins-settings');
});

$('btn-hero-open-dot').addEventListener('click', () => {
  window.zaloDot.openExternal('https://chatgpt.com/');
});

$('btn-simple-copy-prompt').addEventListener('click', async () => {
  const prompt = await window.zaloDot.getDotPrompt();
  await window.zaloDot.copyText(prompt);
  showSnack('Đã copy câu lệnh kích hoạt! Hãy dán vào khung chat với Dot.');
});

$('btn-simple-sync').addEventListener('click', async () => {
  $('sync-feedback').textContent = 'Đang gửi yêu cầu đồng bộ tin nhắn cũ... Hãy bấm Xác nhận trên điện thoại Zalo nếu có thông báo.';
  try {
    await window.zaloDot.zaloStartSync(0);
    showSnack('Đã bắt đầu đồng bộ toàn bộ tin nhắn cũ!');
  } catch (err) {
    $('sync-feedback').textContent = `Không thể đồng bộ lúc này: ${err.message || err}`;
  }
});

$('chk-simple-send').addEventListener('change', async (e) => {
  const enabled = e.target.checked;
  try {
    await window.zaloDot.zaloSetSend(enabled);
    showSnack(enabled ? 'Đã BẬT quyền cho Dot gửi tin nhắn Zalo.' : 'Đã TẮT quyền gửi tin — Dot chỉ đọc và soạn nháp.');
  } catch {
    e.target.checked = !enabled;
    showSnack('Không thể thay đổi trạng thái lúc này.');
  }
});

$('chk-simple-autostart').addEventListener('change', async (e) => {
  const checked = e.target.checked;
  $('chk-autostart').checked = checked;
  $('chk-tray').checked = checked;
  await window.zaloDot.saveSettings({ autoStart: checked, minimizeToTray: checked });
  showSnack(checked ? 'Đã bật tự khởi động cùng máy tính.' : 'Đã tắt tự khởi động cùng máy tính.');
});

// Advanced mode actions
function appendLog(entry) {
  const box = $('log-box');
  const line = `[${entry.ts.slice(11, 19)}] [${entry.service}] ${entry.message}\n`;
  box.textContent += line;
  if (box.textContent.length > 40000) box.textContent = box.textContent.slice(-30000);
  box.scrollTop = box.scrollHeight;
}

document.querySelectorAll('[data-copy]').forEach((btn) => {
  btn.addEventListener('click', async () => {
    const val = $(btn.dataset.copy).value;
    if (!val || val.startsWith('Đang ')) {
      showSnack('Đường truyền chưa sẵn sàng, vui lòng đợi vài giây...');
      return;
    }
    await window.zaloDot.copyText(val);
    showSnack('Đã copy URL MCP bảo mật!');
  });
});

async function doExportPlugins() {
  const res = await window.zaloDot.exportPlugins();
  if (res && !res.canceled) {
    $('export-feedback').textContent = `Đã xuất 3 file Plugin (.zip) + Hướng dẫn tại: ${res.targetDir}`;
    showSnack('Đã xuất bộ file cài đặt Plugin ChatGPT (.zip)!');
  }
}
$('btn-export-plugins').addEventListener('click', doExportPlugins);
$('btn-export-plugins-2').addEventListener('click', doExportPlugins);
$('btn-open-chatgpt').addEventListener('click', () => window.zaloDot.openExternal('https://chatgpt.com/settings/plugins-settings'));

$('btn-copy-prompt').addEventListener('click', async () => {
  const prompt = await window.zaloDot.getDotPrompt();
  await window.zaloDot.copyText(prompt);
  showSnack('Đã copy Prompt kích hoạt cho Dot!');
});

$('btn-test-mcp').addEventListener('click', async () => {
  $('test-res-readonly').textContent = 'Đang kiểm tra...';
  $('test-res-send').textContent = 'Đang kiểm tra...';
  const res = await window.zaloDot.testMcp();
  for (const slot of ['readonly', 'send']) {
    const r = res[slot];
    const el = $(`test-res-${slot}`);
    if (r && r.ok) {
      el.className = 'mcp-test-res ok';
      el.textContent = `✓ OK (${r.toolCount} tools)`;
    } else {
      el.className = 'mcp-test-res err';
      el.textContent = `✗ Lỗi: ${r?.error || 'Không kết nối được'}`;
    }
  }
});

$('btn-save-tunnel').addEventListener('click', async () => {
  const snap = await window.zaloDot.saveSettings({
    tunnelMode: $('sel-tunnel-mode').value,
    cloudflareReadonlyUrl: $('in-cf-ro-url').value.trim(),
    cloudflareReadonlyToken: $('in-cf-ro-token').value.trim(),
    cloudflareSendUrl: $('in-cf-send-url').value.trim(),
    cloudflareSendToken: $('in-cf-send-token').value.trim(),
    openaiReadonlyTunnelId: $('in-oa-ro-id').value.trim(),
    openaiReadonlyApiKey: $('in-oa-ro-key').value.trim(),
    openaiSendTunnelId: $('in-oa-send-id').value.trim(),
    openaiSendApiKey: $('in-oa-send-key').value.trim(),
  });
  renderSnapshot(snap);
  showSnack('Đã lưu cấu hình đường truyền và khởi động lại!');
});

$('btn-rotate-tokens').addEventListener('click', async () => {
  showSnack('Đang đổi khóa bảo mật mới...');
  const snap = await window.zaloDot.rotateTokens();
  renderSnapshot(snap);
  showSnack('Đã đổi khóa bảo mật mới! Hãy xuất lại file Plugin (.zip) cho ChatGPT.');
});

$('chk-autostart').addEventListener('change', async (e) => {
  $('chk-simple-autostart').checked = e.target.checked;
  await window.zaloDot.saveSettings({ autoStart: e.target.checked });
  showSnack('Đã cập nhật tùy chọn tự khởi động.');
});

$('chk-tray').addEventListener('change', async (e) => {
  await window.zaloDot.saveSettings({ minimizeToTray: e.target.checked });
  showSnack('Đã cập nhật tùy chọn chạy ngầm.');
});

$('btn-open-data').addEventListener('click', () => window.zaloDot.openDataDir());
$('btn-restart-all').addEventListener('click', async () => {
  showSnack('Đang khởi động lại toàn bộ dịch vụ...');
  const snap = await window.zaloDot.restartAll();
  renderSnapshot(snap);
  showSnack('Đã khởi động lại tất cả dịch vụ!');
});

async function refreshTailscaleUi() {
  try {
    const ts = await window.zaloDot.getTailscaleInfo();
    if (!ts) return;
    const isTsActive = currentSnap?.settings?.tunnelMode === 'tailscale-funnel' && currentSnap?.tunnels?.readonly?.status === 'ready';
    if (isTsActive) return;
    if (!ts.installed) {
      $('ts-desc').innerHTML = 'Chưa thấy <strong>Tailscale</strong> trên máy tính này. Bấm <strong>Tải Tailscale miễn phí</strong>, cài xong đăng nhập bằng Google rồi quay lại bấm <strong>Bật link cố định bằng Tailscale</strong> để tắt máy bật lại không bao giờ đổi link.';
    } else if (!ts.loggedIn) {
      $('ts-desc').innerHTML = 'Đã cài <strong>Tailscale</strong> nhưng chưa đăng nhập. Hãy mở ứng dụng Tailscale trên máy, đăng nhập bằng tài khoản Google/Apple rồi bấm <strong>Bật link cố định bằng Tailscale</strong>.';
    } else {
      $('ts-desc').innerHTML = `Đã nhận diện <strong>Tailscale</strong> trên máy này (<code>${ts.dnsName}</code>). Bấm <strong>Bật link cố định bằng Tailscale</strong> để kích hoạt link cố định vĩnh viễn — tắt máy mở lại không bao giờ đổi link!`;
    }
  } catch {}
}

$('btn-ts-download').addEventListener('click', () => {
  window.zaloDot.openExternal('https://tailscale.com/download');
});

$('btn-ts-approve').addEventListener('click', () => {
  if (tsApproveUrl) window.zaloDot.openExternal(tsApproveUrl);
});

$('btn-ts-refresh').addEventListener('click', async () => {
  await refreshTailscaleUi();
  showSnack('Đã kiểm tra lại trạng thái Tailscale.');
});

$('btn-ts-enable').addEventListener('click', async () => {
  $('ts-feedback').textContent = 'Đang kích hoạt link cố định Tailscale Funnel...';
  const res = await window.zaloDot.enableTailscaleFunnel();
  if (res && res.snapshot) {
    renderSnapshot(res.snapshot);
    if (res.snapshot.tunnels?.readonly?.status === 'ready') {
      showSnack('Đã bật link cố định Tailscale thành công! Hãy bấm lại Bước 1 để tải file kết nối mới.');
    } else {
      showSnack(res.snapshot.tunnels?.tailscaleError || 'Chưa bật được Tailscale Funnel.');
    }
  }
});

async function init() {
  window.zaloDot.onState(renderSnapshot);
  window.zaloDot.onLog(appendLog);
  const snap = await window.zaloDot.getStatus();
  renderSnapshot(snap);
  await refreshTailscaleUi();
  const logs = await window.zaloDot.getLogs();
  for (const entry of logs) appendLog(entry);
  await pollZaloStatus();
  setInterval(pollZaloStatus, 4000);
}

init();
