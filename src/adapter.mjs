// zca-js message projection. The caller supplies a listener and an ingress-only sink.
// Binding never starts a listener or logs in. Return the promise so a caller can handle failures.
const formats = new Map([
  ['webchat', 'text'], ['chat.photo', 'image'], ['share.file', 'file'],
  ['chat.video.msg', 'video'], ['chat.voice', 'voice'], ['chat.sticker', 'sticker']
]);

const DEFAULT_OWNER_ALIASES = [];

function safeStr(val, maxLen = 240) {
  if (typeof val !== 'string') return '';
  const trimmed = val.trim();
  return trimmed.length > maxLen ? trimmed.slice(0, maxLen) : trimmed;
}

export function extractMentions(message, body, options = {}) {
  const raw = Array.isArray(message?.data?.mentions) ? message.data.mentions : [];
  const out = [];
  for (const m of raw.slice(0, 50)) {
    const uid = String(m?.uid ?? '').trim();
    if (!uid) continue;
    let name = '';
    if (uid === '-1' || m?.type === 1) {
      name = 'All';
    } else if (typeof options.resolveUserName === 'function') {
      name = safeStr(options.resolveUserName(uid) || '', 128);
    }
    if (!name && typeof body === 'string' && Number.isInteger(m?.pos) && Number.isInteger(m?.len) && m.len > 0) {
      const slice = body.slice(m.pos, m.pos + m.len).replace(/^@+/, '').trim();
      if (slice) name = safeStr(slice, 128);
    }
    if (!name && typeof m?.name === 'string') {
      name = safeStr(m.name, 128);
    }
    out.push({uid, name});
  }
  return out;
}

export function extractQuote(message) {
  const q = message?.data?.quote;
  if (!q || typeof q !== 'object') {
    return {quote_event_id: '', quote_preview: '', quote_owner_uid: ''};
  }
  const quote_event_id = String(q.globalMsgId || q.msgId || q.cliMsgId || '').trim();
  const quote_preview = safeStr(typeof q.msg === 'string' ? q.msg : '', 240);
  const quote_owner_uid = String(q.ownerId || q.fromD || '').trim();
  return {quote_event_id, quote_preview, quote_owner_uid};
}

const MEDIA_FORMATS = new Set(['image', 'file', 'video', 'voice', 'sticker']);

function extractRichTextContent(data) {
  const content = data?.content;
  if (typeof content === 'string') {
    const trimmed = content.trim();
    if (!trimmed) return '';
    if (trimmed.startsWith('{') && trimmed.endsWith('}')) {
      try {
        return extractRichTextFromObject(JSON.parse(trimmed));
      } catch {
        return trimmed;
      }
    }
    return trimmed;
  }
  if (content && typeof content === 'object') {
    return extractRichTextFromObject(content);
  }
  return '';
}

function extractRichTextFromObject(obj) {
  if (!obj || typeof obj !== 'object' || obj.deleteMsg) return '';
  const parts = [];
  const seen = new Set();
  for (const key of ['title', 'description', 'msg', 'message', 'text', 'caption']) {
    const val = obj[key];
    if (typeof val === 'string') {
      const s = val.trim();
      if (s && !seen.has(s)) {
        seen.add(s);
        parts.push(s);
      }
    }
  }
  if (typeof obj.href === 'string' && obj.href.trim() && !seen.has(obj.href.trim())) {
    parts.push(obj.href.trim());
  }
  return parts.join('\n').trim();
}

export function project(message, options = {}) {
  const kind = ['direct', 'group'][message?.type];
  const data = message?.data;
  const isSelf = message?.isSelf === true;
  if (!options.captureSelf && message?.isSelf !== false) return null;
  if (!Number.isInteger(message?.type) || !kind || !data) return null;
  const rawSender = String(data.uidFrom ?? '').trim();
  const sender = (isSelf && (!rawSender || rawSender === '0') && options.ownId)
    ? String(options.ownId).trim()
    : rawSender;
  if (![message.threadId, data.msgId, sender].every(id => typeof id === 'string' && id.trim())) return null;
  let format = formats.get(data.msgType) || 'unknown';
  let bodyText = '';
  if (format === 'text') {
    if (typeof data.content === 'string' && data.content.trim()) {
      bodyText = data.content.slice(0, 8000);
    } else {
      format = 'unknown';
    }
  } else if (!MEDIA_FORMATS.has(format)) {
    const extracted = extractRichTextContent(data);
    if (extracted) {
      format = 'text';
      bodyText = extracted.slice(0, 8000);
    }
  }
  return {
    kind,
    thread: String(message.threadId).trim(),
    event: String(data.msgId).trim(),
    sender,
    format,
    body: format === 'text' ? bodyText : ''
  };
}

const ALLOWED_ZALO_CDN_SUFFIXES = ['.zdn.vn', '.zadn.vn', '.dlfl.vn', '.zalo.me', '.zaloapp.com', '.zalo.cloud', '.vngcloud.vn', '.zing.vn'];

function safeZaloCdnUrl(raw) {
  if (typeof raw !== 'string') return '';
  const trimmed = raw.trim();
  if (!trimmed || trimmed.length > 2048) return '';
  try {
    const u = new URL(trimmed);
    if (u.protocol !== 'https:' || u.username || u.password) return '';
    if (u.port && u.port !== '443') return '';
    const host = u.hostname.toLowerCase();
    if (ALLOWED_ZALO_CDN_SUFFIXES.some(s => host.endsWith(s) || host === s.slice(1))) {
      return trimmed;
    }
  } catch {}
  return '';
}

export function extractAttachmentMeta(message, format) {
  const data = message?.data || {};
  const content = data.content;
  const meta = {
    msg_type: safeStr(data.msgType, 64) || 'unknown',
    content_downloaded: false,
    capability: format === 'text' ? 'text_body_read' : 'metadata_only_no_download'
  };
  const cliId = String(data.cliMsgId || '').trim();
  if (cliId && cliId !== '0') meta.cliMsgId = cliId;
  if (format === 'text') {
    if (content && typeof content === 'object') {
      const fullRich = extractRichTextContent(data);
      meta.rich_text_extracted = true;
      if (fullRich.length > 8000) {
        meta.body_truncated_at_source = true;
        meta.original_char_length = fullRich.length;
      }
      if (content.title) meta.title = safeStr(String(content.title), 300);
    }
    return meta;
  }
  if (content && typeof content === 'object') {
    if (content.title) meta.title = safeStr(String(content.title), 300);
    if (content.description) meta.description = safeStr(String(content.description), 2000);
    if (content.fileName || content.filename) meta.file_name = safeStr(String(content.fileName || content.filename), 200);
    let parsedParams = null;
    if (content.params && typeof content.params === 'string') {
      try {
        parsedParams = JSON.parse(content.params);
        if (parsedParams.fileSize) meta.file_size = Number(parsedParams.fileSize) || undefined;
        if (parsedParams.fileExt) meta.file_ext = safeStr(String(parsedParams.fileExt), 20);
        if (parsedParams.duration) meta.duration_ms = Number(parsedParams.duration) || undefined;
      } catch {}
    }
    const hrefCandidates = [content.fileUrl, parsedParams?.fileUrl, content.href, content.url, parsedParams?.href, parsedParams?.url];
    const thumbCandidates = [content.thumb, content.thumbUrl, parsedParams?.thumb, parsedParams?.thumbUrl];
    const validHref = hrefCandidates.map(safeZaloCdnUrl).find(Boolean) || '';
    const validThumb = thumbCandidates.map(safeZaloCdnUrl).find(Boolean) || '';
    if (validHref) {
      meta.href = validHref;
      meta.has_url = true;
      meta.capability = 'lazy_cdn_fetch';
    } else if (content.href || content.fileUrl) {
      meta.has_url = true;
      try {
        const u = new URL(String(content.fileUrl || content.href).trim());
        meta.href_rejected_host = `${u.protocol}//${u.hostname.toLowerCase()}`;
      } catch {}
    }
    if (validThumb) {
      meta.thumb = validThumb;
      meta.has_thumb = true;
      if (meta.capability === 'metadata_only_no_download') meta.capability = 'lazy_cdn_fetch';
    } else if (content.thumb) {
      meta.has_thumb = true;
    }
  }
  return meta;
}

export function classifyTriage(message, format, body, options = {}) {
  if (message?.isSelf === true) {
    return {triage_status: 'done', attention_reason: 'outbound_self', triage_reason: 'outbound_self'};
  }
  if (format === 'sticker') {
    return {triage_status: 'ignored', attention_reason: 'sticker_ignored', triage_reason: 'sticker_ignored'};
  }
  const kind = ['direct', 'group'][message?.type];
  if (kind === 'direct') {
    return {triage_status: 'waiting_for_me', attention_reason: 'direct_message', triage_reason: 'direct_unanswered'};
  }
  const ownId = options.ownId ? String(options.ownId) : '';
  const mentions = extractMentions(message, body, options);
  const mentionedSelf = Boolean(ownId && mentions.some(m => m.uid === ownId));
  if (mentionedSelf) {
    return {triage_status: 'waiting_for_me', attention_reason: 'group_mention', triage_reason: 'group_mentions_me'};
  }
  // Ignore automated bot reports / system broadcasts unless owner was directly mentioned above
  const lower = (body || '').toLocaleLowerCase('vi');
  if (/^(báo cáo tự động|bot report|🔔\s*báo cáo|\[auto[\s-]?report\])/i.test((body || '').trim())) {
    return {triage_status: 'ignored', attention_reason: 'group_bot_report', triage_reason: 'group_bot_report'};
  }
  const mentionedAll = mentions.some(m => m.uid === '-1' || m.name === 'All');
  if (mentionedAll) {
    return {triage_status: 'waiting_for_me', attention_reason: 'group_mention_all', triage_reason: 'group_mentions_all'};
  }
  // If the group message explicitly @mentions other people (and NOT the owner), do NOT flag as waiting_for_me
  if (mentions.length > 0) {
    const others = mentions.map(m => m.name || m.uid).filter(Boolean).slice(0, 3).join(',');
    return {
      triage_status: 'ignored',
      attention_reason: 'group_mentions_other',
      triage_reason: `group_mentions_other:${others || 'other'}`
    };
  }
  const quote = extractQuote(message);
  if (ownId && quote.quote_owner_uid && quote.quote_owner_uid === ownId) {
    return {triage_status: 'waiting_for_me', attention_reason: 'group_replies_to_me', triage_reason: 'group_replies_to_me'};
  }
  const aliases = Array.isArray(options.ownerAliases) && options.ownerAliases.length
    ? options.ownerAliases
    : DEFAULT_OWNER_ALIASES;
  if (lower && aliases.some(a => {
    const clean = String(a || '').trim().toLocaleLowerCase('vi');
    if (!clean) return false;
    const escaped = clean.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp(`(^|[\\s,.;:!?@])${escaped}($|[\\s,.;:!?])`, 'i').test(lower);
  })) {
    return {triage_status: 'waiting_for_me', attention_reason: 'group_names_me', triage_reason: 'group_names_me'};
  }
  return {triage_status: 'ignored', attention_reason: 'group_fyi', triage_reason: 'group_general_chatter'};
}

export function projectRich(message, options = {}) {
  const base = project(message, options);
  if (!base) return null;
  const isSelf = message?.isSelf === true;
  const isForward = Boolean(
    message?.data?.msgType === 'chat.forward' ||
    message?.data?.propertyExt?.isForward ||
    message?.data?.propertyExt?.forwardFrom
  );
  const direction = isSelf ? 'outbound' : 'inbound';
  const origin = isForward ? 'forward' : (isSelf ? (options.origin || 'human_self') : 'other');
  const attachment_meta = extractAttachmentMeta(message, base.format);
  const mentions = extractMentions(message, base.body, options);
  const quote = extractQuote(message);
  const {triage_status, attention_reason, triage_reason} = classifyTriage(message, base.format, base.body, options);
  return {
    ...base,
    direction,
    origin,
    ingest_source: 'live',
    mentions,
    quote_event_id: quote.quote_event_id,
    quote_preview: quote.quote_preview,
    attachment_meta,
    triage_status,
    attention_reason,
    triage_reason
  };
}

export function bindInbound(listener, store, onFailure, options = {}) {
  const receive = async (message) => {
    const event = options.rich ? projectRich(message, options) : project(message);
    if (!event) return;
    try { await store(event); } catch (error) { onFailure(error, event); }
  };
  listener.on('message', receive);
  return () => listener.off('message', receive);
}

export function localSink(port, token) {
  if (!Number.isInteger(port) || port < 1 || port > 65535 || !token) throw new Error('Invalid ingress settings');
  return async event => {
    const response = await fetch('http://127.0.0.1:' + port + '/events', {
      method: 'POST', redirect: 'error', signal: AbortSignal.timeout(5000),
      headers: {Authorization: 'Bearer ' + token, 'Content-Type': 'application/json'},
      body: JSON.stringify(event)
    });
    if (!response.ok) {
      const err = new Error('Ingress HTTP ' + response.status);
      err.status = response.status;
      throw err;
    }
    return response.json();
  };
}
