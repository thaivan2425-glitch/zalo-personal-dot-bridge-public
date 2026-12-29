/**
 * Zalo Personal Bridge (zca-js 2.4.0 locked).
 * - Short-lived in-memory QR PNG (90s TTL), cancelable, verified by numeric UID.
 * - Full inbound capture: all texts + auto-download images/files/video-thumbs/voice from official Zalo CDN hosts.
 * - Full outbound send (controlled by policy.send_enabled kill switch): text replies, images, files + friends/groups lookup.
 */
import http from 'node:http';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import {Zalo, ThreadType, Reactions, TextStyle, LoginQRCallbackEventType as E} from 'zca-js';
import {projectRich, localSink} from './adapter.mjs';
import {planGroupMentions, verifyGroupMentionMembers} from './mentions.mjs';
import {runResilientSync, loadWatermarks, resetWatermarks} from './resilient-sync.mjs';
import {handleZcaRead, handleZcaAction, ZCA_READ_ACTIONS, ZCA_ACTION_NAMES} from './zca-extended.mjs';

if (process.platform !== 'win32' && typeof process.umask === 'function') {
  try { process.umask(0o077); } catch {}
}

const DEFAULT_HOME = os.homedir() || os.tmpdir();
const CONTROL_PORT = Number(process.env.BRIDGE_PORT || 18764);
const CONTROL_TOKEN = process.env.BRIDGE_CONTROL_TOKEN || '';
const INBOX_PORT = Number(process.env.INBOX_PORT || 18765);
const INBOX_INGRESS_TOKEN = process.env.INBOX_INGRESS_TOKEN || '';
const INBOX_REVIEW_TOKEN = process.env.INBOX_REVIEW_TOKEN || '';
const ACCOUNT_CONFIG_PATH = process.env.ACCOUNT_CONFIG_PATH || path.join(DEFAULT_HOME, '.config', 'zalo-inbox-pilot', 'account.json');
const SESSION_PATH = process.env.SESSION_PATH || path.join(DEFAULT_HOME, '.local', 'state', 'zalo-inbox-pilot', 'session.json');
const MEDIA_DIR = process.env.INBOX_MEDIA_DIR || path.join(DEFAULT_HOME, '.local', 'state', 'zalo-inbox-pilot', 'media');
const QR_TTL_MS = Number(process.env.QR_TTL_MS || 90000);
const MAX_MEDIA_BYTES = 20 * 1024 * 1024;
const ZALO_ACCESS_ENABLED = process.env.ZALO_ENABLE_ZALO_ACCESS === '1';
const OUTBOUND_ENABLED = process.env.ZALO_ENABLE_OUTBOUND === '1';

const ALLOWED_MEDIA_HOST_SUFFIXES = [
  '.zdn.vn', '.zadn.vn', '.dlfl.vn', '.zalo.me', '.zaloapp.com', '.zalo.cloud', '.vngcloud.vn', '.zing.vn'
];

if (CONTROL_TOKEN.length < 32 || INBOX_INGRESS_TOKEN.length < 32) {
  console.error('BRIDGE_CONTROL_TOKEN and INBOX_INGRESS_TOKEN (>=32 chars) are required');
  process.exit(1);
}

fs.mkdirSync(MEDIA_DIR, {recursive: true, mode: 0o700});

// Zero-dependency image dimension parser (PNG, JPEG, GIF, WebP) for zca-js imageMetadataGetter
async function imageMetadataGetter(filePath) {
  const buf = fs.readFileSync(filePath);
  const size = buf.length;
  let width = 800;
  let height = 600;
  try {
    // PNG
    if (size >= 24 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) {
      width = buf.readUInt32BE(16);
      height = buf.readUInt32BE(20);
    } else if (size >= 10 && buf.toString('ascii', 0, 3) === 'GIF') {
      width = buf.readUInt16LE(6);
      height = buf.readUInt16LE(8);
    } else if (size >= 30 && buf.toString('ascii', 0, 4) === 'RIFF' && buf.toString('ascii', 8, 12) === 'WEBP') {
      const chunk = buf.toString('ascii', 12, 16);
      if (chunk === 'VP8X' && size >= 30) {
        width = 1 + (buf[24] | (buf[25] << 8) | (buf[26] << 16));
        height = 1 + (buf[27] | (buf[28] << 8) | (buf[29] << 16));
      } else if (chunk === 'VP8 ' && size >= 30) {
        width = buf.readUInt16LE(26) & 0x3fff;
        height = buf.readUInt16LE(28) & 0x3fff;
      }
    } else if (size >= 4 && buf[0] === 0xff && buf[1] === 0xd8) {
      // JPEG SOF0/SOF2
      let i = 2;
      while (i + 9 < size) {
        if (buf[i] !== 0xff) { i++; continue; }
        const marker = buf[i + 1];
        if (marker === 0xc0 || marker === 0xc2) {
          height = buf.readUInt16BE(i + 5);
          width = buf.readUInt16BE(i + 7);
          break;
        }
        const len = buf.readUInt16BE(i + 2);
        if (len < 2) break;
        i += 2 + len;
      }
    }
  } catch {}
  return {width, height, size};
}

function isAllowedZaloCdnUrl(rawUrl) {
  try {
    const u = new URL(rawUrl);
    if (u.protocol !== 'https:') return false;
    const host = u.hostname.toLowerCase();
    return ALLOWED_MEDIA_HOST_SUFFIXES.some(s => host.endsWith(s) || host === s.slice(1));
  } catch {
    return false;
  }
}

function loadAccountConfig() {
  try {
    if (fs.existsSync(ACCOUNT_CONFIG_PATH)) {
      const parsed = JSON.parse(fs.readFileSync(ACCOUNT_CONFIG_PATH, 'utf8'));
      return {
        expected_account_id: typeof parsed.expected_account_id === 'string' && parsed.expected_account_id.trim()
          ? parsed.expected_account_id.trim() : null,
        forbidden_account_ids: Array.isArray(parsed.forbidden_account_ids)
          ? parsed.forbidden_account_ids.map(x => String(x).trim()).filter(Boolean) : [],
        task_keywords: Array.isArray(parsed.task_keywords) ? parsed.task_keywords : [],
        owner_aliases: Array.isArray(parsed.owner_aliases) ? parsed.owner_aliases : []
      };
    }
  } catch {}
  return {expected_account_id: null, forbidden_account_ids: [], task_keywords: [], owner_aliases: []};
}

function saveAccountConfig(cfg) {
  fs.mkdirSync(path.dirname(ACCOUNT_CONFIG_PATH), {recursive: true, mode: 0o700});
  fs.writeFileSync(ACCOUNT_CONFIG_PATH, JSON.stringify(cfg, null, 2) + '\n', {mode: 0o600});
}

let accountConfig = loadAccountConfig();

const state = {
  phase: 'disconnected',
  verified_account_id: null,
  pending_account_id: null,
  rejected_account_id: null,
  qr_session_id: null,
  qr_expires_at: null,
  listener_active: false,
  conflict_detected: false,
  last_event_at: null,
  last_error: null,
  updated_at: new Date().toISOString()
};

const WATERMARKS_PATH = path.join(path.dirname(SESSION_PATH), 'sync-watermarks.json');
const LEGACY_CHECKPOINT_PATH = path.join(path.dirname(SESSION_PATH), 'sync-checkpoint.json');

const syncState = {
  phase: 'idle', // idle | waiting_phone_confirm | syncing | paused | completed | error
  days: 0,
  conversations: 0,
  total_conversations: 0,
  watermarked_conversations: 0,
  skipped_up_to_date: 0,
  delta_conversations: 0,
  messages_received: 0,
  messages_stored: 0,
  messages_skipped: 0,
  speed_msgs_per_sec: 0,
  eta_seconds: null,
  batch_size: 10,
  retries: 0,
  errors_count: 0,
  last_error: null,
  started_at: null,
  finished_at: null
};
let syncCancelRequested = false;

function refreshWatermarkCount() {
  try {
    const wm = loadWatermarks(WATERMARKS_PATH, LEGACY_CHECKPOINT_PATH);
    syncState.watermarked_conversations = Object.keys(wm.partitions || {}).length;
  } catch {}
}
refreshWatermarkCount();

let activeQrBuffer = null;
let activeQrAbort = null;
let activeQrTimer = null;
let pendingApi = null;
let activeApi = null;
let unbindListener = null;

function touch() { state.updated_at = new Date().toISOString(); }

function clearQr() {
  if (activeQrTimer) { clearTimeout(activeQrTimer); activeQrTimer = null; }
  activeQrBuffer = null;
  activeQrAbort = null;
  state.qr_session_id = null;
  state.qr_expires_at = null;
}

function stopListener(nextPhase = 'disconnected', reason = null) {
  if (unbindListener) { try { unbindListener(); } catch {} unbindListener = null; }
  if (activeApi?.listener) { try { activeApi.listener.stop(); } catch {} }
  activeApi = null;
  pendingApi = null;
  state.listener_active = false;
  state.verified_account_id = null;
  state.pending_account_id = null;
  state.phase = nextPhase;
  state.last_error = reason;
  touch();
}

async function reportObserved(kind, thread) {
  try {
    await fetch(`http://127.0.0.1:${INBOX_PORT}/observed`, {
      method: 'POST', redirect: 'error', signal: AbortSignal.timeout(4000),
      headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({kind, thread})
    });
  } catch {}
}

async function isSendEnabled() {
  try {
    const r = await fetch(`http://127.0.0.1:${INBOX_PORT}/health`, {signal: AbortSignal.timeout(3000)});
    if (!r.ok) return false;
    const d = await r.json();
    return Boolean(d.send_enabled);
  } catch {
    return false;
  }
}

function saveSession(api, ownId) {
  try {
    const ctx = api.getContext();
    const rawCookie = api.getCookie();
    const cookie = typeof rawCookie?.toJSON === 'function' ? rawCookie.toJSON() : rawCookie;
    if (!ctx?.imei || !ctx?.userAgent || !cookie) return;
    fs.mkdirSync(path.dirname(SESSION_PATH), {recursive: true, mode: 0o700});
    fs.writeFileSync(
      SESSION_PATH,
      JSON.stringify({ownId, imei: ctx.imei, userAgent: ctx.userAgent, cookie}, null, 2),
      {mode: 0o600}
    );
  } catch {}
}

function clearSavedSession() {
  try { fs.rmSync(SESSION_PATH, {force: true}); } catch {}
}

async function tryRestoreSession() {
  try {
    if (!fs.existsSync(SESSION_PATH)) return;
    const saved = JSON.parse(fs.readFileSync(SESSION_PATH, 'utf8'));
    accountConfig = loadAccountConfig();
    if (!saved?.cookie || !saved?.imei || !saved?.userAgent) return;
    if (accountConfig.expected_account_id && saved.ownId !== accountConfig.expected_account_id) return;
    const api = await new Zalo({logging: false, selfListen: true, imageMetadataGetter}).login({
      cookie: saved.cookie,
      imei: saved.imei,
      userAgent: saved.userAgent
    });
    const ownId = String(api.getOwnId ? api.getOwnId() : '').trim();
    if (!ownId || (accountConfig.expected_account_id && ownId !== accountConfig.expected_account_id)) {
      clearSavedSession();
      return;
    }
    activateVerifiedListener(api, ownId);
  } catch {
    state.last_error = 'Saved session expired; please scan QR again.';
    touch();
  }
}

const userNameCache = new Map();
const groupNameCache = new Map();
const recentRawByEvent = new Map(); // eventId -> {msgId, cliMsgId, uidFrom, content, msgType, ts, propertyExt, ttl}
const recentDotSentIds = new Set();
const recentDotSentAt = new Map(); // eventId -> epochMs
const recentDotSendFingerprints = new Map();
const recentDotRecallMeta = new Map(); // eventId -> {actor, reason, exp}

async function resolveQuoteTarget(kind, thread, quoteEventId, requireTrustedRow = false) {
  if (!quoteEventId) return null;
  const cached = recentRawByEvent.get(quoteEventId);
  // Cache must never resolve a quote belonging to another conversation.
  if (!requireTrustedRow && cached?.kind === kind && cached?.thread === thread) {
    return cached;
  }
  // Reconstruct quote payload from SQLite inbox for older/synced messages
  try {
    const r = await fetch(`http://127.0.0.1:${INBOX_PORT}/event-meta/${kind}/${encodeURIComponent(thread)}/${encodeURIComponent(quoteEventId)}`, {
      method: 'GET',
      redirect: 'error',
      signal: AbortSignal.timeout(4000),
      headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`}
    });
    if (!r.ok) return null;
    const row = await r.json();
    // Exact ID + thread lookup confirms identity. Prefer the full cached
    // quote wire payload only if it agrees with that persisted identity.
    if (row.recalled || row.attachment_meta?.recalled) return null;
    if (cached?.kind === kind && cached?.thread === thread &&
        String(cached.uidFrom) === String(row.sender) && cached.cliMsgId !== '0') {
      return {...cached, sender_name: row.sender_name || '', direction: row.direction || '',
        recalled: false, kind, thread};
    }
    const cliMsgId = String(row.cli_msg_id || row.attachment_meta?.cliMsgId || '0');
    if (requireTrustedRow && cliMsgId === '0') return null;
    const msgTypeMap = {
      text: 'webchat', image: 'chat.photo', file: 'share.file',
      video: 'chat.video.msg', voice: 'chat.voice', sticker: 'chat.sticker'
    };
    const tsMs = row.received ? Date.parse(String(row.received).replace(' ', 'T') + 'Z') : Date.now();
    return {
      msgId: String(row.event || quoteEventId),
      cliMsgId,
      uidFrom: String(row.sender || ''),
      content: row.format === 'text' ? String(row.body || '') : String(row.attachment_meta?.title || row.attachment_meta?.file_name || `[${row.format}]`),
      msgType: row.attachment_meta?.msg_type || msgTypeMap[row.format] || 'webchat',
      ts: String(Number.isFinite(tsMs) ? tsMs : Date.now()),
      ttl: 0,
      sender_name: row.sender_name || '',
      direction: row.direction || '',
      recalled: Boolean(row.recalled || row.attachment_meta?.recalled),
      kind, thread
    };
  } catch {
    return null;
  }
}

function appendSignatureWithStyles(msg, signature, signatureStyle = 'black_bold') {
  const cleanSig = String(signature || '').replace(/[\r\n]+/g, ' ').trim().slice(0, 120);
  if (!cleanSig) return {msg, styles: undefined, signatureApplied: false, signatureStyled: false};
  const sep = '\n';
  const start = msg.length + sep.length;
  const fullMsg = `${msg}${sep}${cleanSig}`;
  if (signatureStyle === 'plain') {
    return {msg: fullMsg, styles: undefined, signatureApplied: true, signatureStyled: false};
  }
  const len = cleanSig.length;
  if (signatureStyle === 'small_red_italic') {
    return {
      msg: fullMsg,
      styles: [
        {start, len, st: TextStyle.Small},
        {start, len, st: TextStyle.Red},
        {start, len, st: TextStyle.Italic}
      ],
      signatureApplied: true,
      signatureStyled: true
    };
  }
  const styles = [{start, len, st: TextStyle.Bold}];
  return {msg: fullMsg, styles, signatureApplied: true, signatureStyled: true};
}

function trackDotSendFingerprint(kind, thread, text) {
  const key = `${kind}|${thread}|${String(text || '').trim().slice(0, 200)}`;
  const now = Date.now();
  recentDotSendFingerprints.set(key, now + 15000);
  if (recentDotSendFingerprints.size > 200) {
    for (const [k, exp] of recentDotSendFingerprints.entries()) {
      if (exp < now) recentDotSendFingerprints.delete(k);
    }
  }
}

function consumeDotSendFingerprint(kind, thread, text) {
  const key = `${kind}|${thread}|${String(text || '').trim().slice(0, 200)}`;
  const exp = recentDotSendFingerprints.get(key);
  if (exp && exp >= Date.now()) {
    recentDotSendFingerprints.delete(key);
    return true;
  }
  return false;
}

function trackDotSentId(id) {
  if (!id) return;
  const s = String(id);
  recentDotSentIds.add(s);
  recentDotSentAt.set(s, Date.now());
  if (recentDotSentIds.size > 300) {
    const first = recentDotSentIds.values().next().value;
    recentDotSentIds.delete(first);
  }
  if (recentDotSentAt.size > 300) {
    const first = recentDotSentAt.keys().next().value;
    recentDotSentAt.delete(first);
  }
}

async function claimSendReceipt(payload) {
  const r = await fetch(`http://127.0.0.1:${INBOX_PORT}/receipts/claim`, {
    method: 'POST',
    redirect: 'error',
    signal: AbortSignal.timeout(8000),
    headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  const data = await r.json().catch(() => ({error: 'Invalid response'}));
  return {status: r.status, ok: r.ok, data};
}

async function completeSendReceipt(idempotencyKey, status, zaloMsgId = '', error = '', extra = {}) {
  try {
    await fetch(`http://127.0.0.1:${INBOX_PORT}/receipts/complete`, {
      method: 'POST',
      redirect: 'error',
      signal: AbortSignal.timeout(8000),
      headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({
        idempotency_key: idempotencyKey,
        status: String(status || 'UNKNOWN').toUpperCase(),
        zalo_msg_id: String(zaloMsgId || ''),
        quoted_event_id: String(extra.quoted_event_id || ''),
        mentioned_uids: Array.isArray(extra.mentioned_uids) ? extra.mentioned_uids : [],
        signature_applied: Boolean(extra.signature_applied),
        error: String(error || '').slice(0, 500)
      })
    });
  } catch {}
}

async function ingestDotSentEvent({kind, thread, eventId, format, body, quoteEventId, attachmentMeta, mentions = []}) {
  if (!eventId) return;
  trackDotSentId(eventId);
  const threadName = kind === 'group'
    ? (groupNameCache.get(thread) || '')
    : (userNameCache.get(thread) || '');
  try {
    await fetch(`http://127.0.0.1:${INBOX_PORT}/events`, {
      method: 'POST',
      redirect: 'error',
      signal: AbortSignal.timeout(5000),
      headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({
        kind,
        thread,
        event: String(eventId),
        sender: String(state.verified_account_id || 'self'),
        sender_name: 'Dot (thay tôi)',
        thread_name: threadName,
        format,
        body: format === 'text' ? body : '',
        attachment_meta: attachmentMeta || {sent_by: 'dot'},
        direction: 'outbound',
        origin: 'dot_sent',
        ingest_source: 'live',
        quote_event_id: quoteEventId || '',
        mentions,
        triage_status: 'done',
        attention_reason: 'dot_sent',
        triage_reason: 'dot_sent'
      })
    });
  } catch {}
}

function rememberRawMessage(eventId, data, kind = '', thread = '') {
  if (!eventId || !data) return;
  recentRawByEvent.set(String(eventId), {
    kind, thread,
    msgId: String(data.msgId || eventId),
    cliMsgId: String(data.cliMsgId || '0'),
    uidFrom: String(data.uidFrom || ''),
    content: data.content ?? '',
    msgType: data.msgType || 'webchat',
    ts: String(data.ts || Date.now()),
    propertyExt: data.propertyExt,
    ttl: Number(data.ttl || 0)
  });
  if (recentRawByEvent.size > 500) {
    const firstKey = recentRawByEvent.keys().next().value;
    recentRawByEvent.delete(firstKey);
  }
}

async function warmNameCaches(api) {
  try {
    const friends = await api.getAllFriends();
    if (Array.isArray(friends)) {
      for (const u of friends) {
        const uid = String(u.userId || u.uid || '').trim();
        const name = String(u.displayName || u.zaloName || '').trim();
        if (uid && name) userNameCache.set(uid, name);
      }
    }
  } catch {}
  try {
    const groups = await api.getAllGroups();
    const ids = Object.keys(groups?.gridVerMap || {});
    if (ids.length > 0 && typeof api.getGroupInfo === 'function') {
      for (let i = 0; i < ids.length; i += 40) {
        try {
          const info = await api.getGroupInfo(ids.slice(i, i + 40));
          const map = info?.gridInfoMap || {};
          for (const [gid, g] of Object.entries(map)) {
            if (g?.name) groupNameCache.set(String(gid), String(g.name).trim());
          }
        } catch {}
      }
    }
  } catch {}
}

const oaProfileCache = new Map(); // id -> { name, type, is_oa, avatar }
const recentWsFrames = []; // ring buffer of non-standard / OA WS frames (metadata only)

async function decodeWsEventData(parsed, cipherKey) {
  if (!parsed || typeof parsed.data !== 'string' || typeof parsed.encrypt !== 'number') return null;
  const encryptType = parsed.encrypt;
  if (encryptType === 0) return JSON.parse(parsed.data);
  const rawStr = encryptType === 1 ? parsed.data : decodeURIComponent(parsed.data);
  const decodedBuffer = Buffer.from(rawStr, 'base64');
  let decryptedBuffer = decodedBuffer;
  if (encryptType !== 1) {
    if (!cipherKey || decodedBuffer.length < 48) return null;
    const algorithm = {
      name: 'AES-GCM',
      iv: decodedBuffer.subarray(0, 16),
      tagLength: 128,
      additionalData: decodedBuffer.subarray(16, 32)
    };
    const cryptoKey = await crypto.subtle.importKey('raw', Buffer.from(cipherKey, 'base64'), algorithm, false, ['decrypt']);
    const pt = await crypto.subtle.decrypt(algorithm, cryptoKey, decodedBuffer.subarray(32));
    decryptedBuffer = Buffer.from(pt);
  }
  const outBuf = encryptType === 3 ? decryptedBuffer : zlib.inflateSync(decryptedBuffer);
  const text = outBuf.toString('utf8');
  return text ? JSON.parse(text) : null;
}

function recordWsFrame(entry) {
  recentWsFrames.push({ts: new Date().toISOString(), ...entry});
  if (recentWsFrames.length > 50) recentWsFrames.shift();
}

async function resolveMiniProfiles(api, ids) {
  const out = {};
  if (!api || typeof api.getMiniProfiles !== 'function') return out;
  const clean = [...new Set((Array.isArray(ids) ? ids : [ids]).map(x => String(x || '').trim()).filter(Boolean))];
  const missing = [];
  for (const id of clean) {
    const cached = oaProfileCache.get(id);
    if (cached) {
      out[id] = cached;
    } else {
      missing.push(id);
    }
  }
  for (let i = 0; i < missing.length; i += 40) {
    const chunk = missing.slice(i, i + 40);
    try {
      const res = await api.getMiniProfiles(chunk);
      const profilesMap = res?.profiles || res?.data?.profiles || res?.changed_profiles || res || {};
      if (profilesMap && typeof profilesMap === 'object') {
        const entries = Array.isArray(profilesMap)
          ? profilesMap.map(p => [String(p?.uid || p?.userId || p?.id || ''), p])
          : Object.entries(profilesMap);
        for (const [k, p] of entries) {
          if (!p || typeof p !== 'object') continue;
          const uid = String(p.uid || p.userId || p.id || k || '').trim();
          const name = String(p.displayName || p.zaloName || p.name || '').trim();
          const pType = Number(p.type ?? p.accountType ?? 0);
          const isOa = pType === 5 || pType === 7;
          if (uid && (name || isOa)) {
            const prof = {name, type: pType, is_oa: isOa, avatar: String(p.avatar || '')};
            oaProfileCache.set(uid, prof);
            if (name) userNameCache.set(uid, name);
            out[uid] = prof;
          }
        }
      }
    } catch {}
  }
  return out;
}

async function resolveNames(api, message, event) {
  const isOutbound = event.direction === 'outbound';
  const dName = !isOutbound && typeof message?.data?.dName === 'string' ? message.data.dName.trim() : '';
  let senderName = isOutbound ? 'Tôi' : (dName || userNameCache.get(event.sender) || '');
  if (!isOutbound && !senderName && typeof api.getUserInfo === 'function') {
    try {
      const info = await api.getUserInfo(event.sender);
      const prof = info?.changed_profiles?.[event.sender] || info?.unchanged_profiles?.[event.sender];
      if (prof?.displayName || prof?.zaloName) {
        senderName = String(prof.displayName || prof.zaloName).trim();
      }
    } catch {}
  }
  if (!isOutbound && !senderName) {
    const mp = await resolveMiniProfiles(api, [event.sender]);
    if (mp[event.sender]?.name) senderName = mp[event.sender].name;
  }
  if (!isOutbound && senderName) userNameCache.set(event.sender, senderName);

  let threadName = '';
  if (event.kind === 'direct') {
    threadName = isOutbound
      ? (userNameCache.get(event.thread) || '')
      : (senderName || userNameCache.get(event.thread) || '');
    if (!threadName && typeof api.getUserInfo === 'function') {
      try {
        const info = await api.getUserInfo(event.thread);
        const prof = info?.changed_profiles?.[event.thread] || info?.unchanged_profiles?.[event.thread];
        if (prof?.displayName || prof?.zaloName) {
          threadName = String(prof.displayName || prof.zaloName).trim();
          userNameCache.set(event.thread, threadName);
        }
      } catch {}
    }
    if (!threadName) {
      const mp = await resolveMiniProfiles(api, [event.thread]);
      if (mp[event.thread]?.name) {
        threadName = mp[event.thread].name;
        userNameCache.set(event.thread, threadName);
      }
    }
  } else {
    threadName = groupNameCache.get(event.thread) || '';
    if (!threadName && typeof api.getGroupInfo === 'function') {
      try {
        const info = await api.getGroupInfo([event.thread]);
        const g = info?.gridInfoMap?.[event.thread];
        if (g?.name) {
          threadName = String(g.name).trim();
          groupNameCache.set(event.thread, threadName);
        }
      } catch {}
    }
  }
  return {sender_name: senderName, thread_name: threadName};
}

function activateVerifiedListener(api, ownId) {
  saveSession(api, ownId);
  warmNameCaches(api);
  const sink = localSink(INBOX_PORT, INBOX_INGRESS_TOKEN);
  activeApi = api;
  pendingApi = null;
  state.verified_account_id = ownId;
  state.pending_account_id = null;
  state.rejected_account_id = null;
  state.conflict_detected = false;
  state.last_error = null;
  state.phase = 'connected';
  state.listener_active = true;
  touch();

  const onMessage = async (message, sourceOverride = 'live') => {
    const rawMsgId = String(message?.data?.msgId || '').trim();
    const rawCliId = String(message?.data?.cliMsgId || '').trim();
    const rawContentStr = typeof message?.data?.content === 'string' ? message.data.content : '';
    const msgKind = ['direct', 'group'][message?.type] || 'direct';
    const isDotEcho = Boolean(
      message?.isSelf === true &&
      ((rawMsgId && recentDotSentIds.has(rawMsgId)) ||
       (rawCliId && recentDotSentIds.has(rawCliId)) ||
       consumeDotSendFingerprint(msgKind, String(message?.threadId || ''), rawContentStr))
    );
    const event = projectRich(message, {
      ownId,
      captureSelf: true,
      origin: isDotEcho ? 'dot_sent' : 'human_self',
      resolveUserName: (uid) => userNameCache.get(String(uid)) || '',
      taskKeywords: accountConfig.task_keywords,
      ownerAliases: accountConfig.owner_aliases
    });
    if (!event) return;
    if (sourceOverride !== 'live') event.ingest_source = sourceOverride;
    rememberRawMessage(event.event, message?.data, event.kind, String(event.thread));
    const names = await resolveNames(api, message, event);
    event.sender_name = isDotEcho ? 'Dot (thay tôi)' : names.sender_name;
    event.thread_name = names.thread_name;
    if (event.kind === 'direct' && oaProfileCache.get(event.thread)?.is_oa) {
      event.is_oa = true;
    }
    try {
      await sink(event);
      state.last_event_at = new Date().toISOString();
      touch();
    } catch (err) {
      if (err && err.status === 403) {
        if (process.env.ZALO_ENABLE_THREAD_DISCOVERY === '1') await reportObserved(event.kind, event.thread);
        return;
      }
      state.last_error = 'Ingress store error (event not persisted)';
      touch();
    }
  };

  const onOldMessages = async (messages) => {
    for (const m of (Array.isArray(messages) ? messages : [])) {
      try {
        await onMessage(m, 'sync');
      } catch {}
    }
  };
  const onUndo = async (undoObj) => {
    try {
      const kind = undoObj?.isGroup ? 'group' : 'direct';
      const thread = String(undoObj?.threadId || '').trim();
      const content = undoObj?.data?.content || {};
      const eventId = String(content.globalMsgId || undoObj?.data?.realMsgId || '').trim();
      const cliMsgId = String(content.cliMsgId || '').trim();
      if (!thread || (!eventId && !cliMsgId)) return;
      const meta = eventId ? recentDotRecallMeta.get(eventId) : null;
      const useMeta = meta && meta.exp >= Date.now();
      if (useMeta) recentDotRecallMeta.delete(eventId);
      await fetch(`http://127.0.0.1:${INBOX_PORT}/events/recalled`, {
        method: 'POST',
        redirect: 'error',
        signal: AbortSignal.timeout(5000),
        headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
        body: JSON.stringify({
          kind,
          thread,
          event_id: eventId,
          cli_msg_id: cliMsgId,
          actor: useMeta ? meta.actor : (undoObj?.isSelf ? 'self_zalo' : 'other_party'),
          reason: useMeta ? meta.reason : 'zalo_undo_event'
        })
      });
    } catch {}
  };
  api.listener.on('message', onMessage);
  api.listener.on('old_messages', onOldMessages);
  api.listener.on('undo', onUndo);
  unbindListener = () => {
    api.listener.off('message', onMessage);
    api.listener.off('old_messages', onOldMessages);
    api.listener.off('undo', onUndo);
  };

  api.listener.on('closed', (code, reason) => {
    const r = String(reason || code || 'closed');
    const isConflict = /duplicate|conflict|replace|kick|another|3000|4000/i.test(r);
    state.conflict_detected = isConflict;
    stopListener(
      isConflict ? 'conflict_stopped' : 'session_lost',
      isConflict
        ? 'Stopped: web listener conflict detected (another Zalo Web session active).'
        : `Listener closed (${r}).`
    );
    if (!isConflict && /1006/.test(`${code} ${r}`) && fs.existsSync(SESSION_PATH)) {
      setTimeout(() => {
        if (state.phase === 'session_lost') {
          tryRestoreSession();
        }
      }, 4000);
    }
  });

  api.listener.on('error', (err) => {
    state.last_error = String(err?.message || 'Listener error').slice(0, 160);
    touch();
  });

  const KNOWN_ZCA_CMDS = new Set([1, 2, 501, 521, 551, 601, 602, 502, 522, 610, 611, 612, 510, 511, 3000]);
  const hookRawWs = () => {
    const ws = api.listener?.ws;
    if (!ws || ws.__oaHooked) return;
    ws.__oaHooked = true;
    ws.on('message', async (data) => {
      try {
        if (!Buffer.isBuffer(data) || data.length < 4) return;
        const version = data[0];
        const cmd = data.readUInt16LE(1);
        const subCmd = data[3];
        if (cmd === 2 || cmd === 1) return;
        const isUnknown = !KNOWN_ZCA_CMDS.has(cmd);
        if (!isUnknown && cmd !== 551) return;
        const decodedStr = data.subarray(4).toString('utf8');
        if (!decodedStr) return;
        const parsed = JSON.parse(decodedStr);
        const decoded = await decodeWsEventData(parsed, api.listener?.cipherKey).catch(() => null);
        const payload = decoded?.data || decoded || {};
        const payloadKeys = payload && typeof payload === 'object' ? Object.keys(payload).slice(0, 20) : [];
        if (cmd === 551 && Array.isArray(payload.msgs) && payload.msgs.length > 0 && !isUnknown) {
          recordWsFrame({version, cmd, subCmd, handled_by: 'zca-js', msgs_count: payload.msgs.length, keys: payloadKeys});
          return;
        }
        recordWsFrame({version, cmd, subCmd, handled_by: 'oa_hook', keys: payloadKeys});
        const candidateLists = [payload.oaMsgs, payload.oa_msgs, payload.msgs, payload.messages].filter(Array.isArray);
        for (const list of candidateLists) {
          for (const rawMsg of list) {
            if (!rawMsg || typeof rawMsg !== 'object') continue;
            if (typeof rawMsg.content === 'object' && rawMsg.content?.deleteMsg) continue;
            const uidFrom = String(rawMsg.uidFrom ?? rawMsg.fromUid ?? rawMsg.oaId ?? '').trim();
            const idTo = String(rawMsg.idTo ?? rawMsg.toUid ?? '').trim();
            const isSelf = uidFrom === '0' || uidFrom === ownId;
            const threadId = isSelf ? idTo : uidFrom;
            if (!threadId || !rawMsg.msgId) continue;
            const normalized = {
              type: ThreadType.User,
              threadId,
              isSelf,
              data: {
                ...rawMsg,
                uidFrom: uidFrom === '0' ? ownId : uidFrom,
                idTo: idTo === '0' ? ownId : idTo
              }
            };
            await onMessage(normalized, 'live');
          }
        }
      } catch {}
    });
  };

  api.listener.on('connected', hookRawWs);
  api.listener.start();
  hookRawWs();
}

async function startQrLogin() {
  if (['qr_starting', 'qr_pending', 'qr_scanned'].includes(state.phase)) {
    return {started: false, reason: 'QR session already active', status: publicStatus()};
  }
  if (state.phase === 'connected') {
    return {started: false, reason: 'Already connected. Disconnect first.', status: publicStatus()};
  }

  clearQr();
  pendingApi = null;
  state.phase = 'qr_starting';
  state.rejected_account_id = null;
  state.pending_account_id = null;
  state.last_error = null;
  state.conflict_detected = false;
  const sessionId = crypto.randomBytes(12).toString('hex');
  state.qr_session_id = sessionId;
  state.qr_expires_at = new Date(Date.now() + QR_TTL_MS).toISOString();
  touch();

  let abortedLocally = false;
  activeQrAbort = () => { abortedLocally = true; };

  activeQrTimer = setTimeout(() => {
    if (state.qr_session_id === sessionId && (state.phase === 'qr_starting' || state.phase === 'qr_pending')) {
      abortedLocally = true;
      try { if (typeof activeQrAbort === 'function') activeQrAbort(); } catch {}
      clearQr();
      state.phase = 'disconnected';
      state.last_error = 'QR code expired before scan.';
      touch();
    }
  }, QR_TTL_MS);

  let resolveQrReady;
  const qrReadyPromise = new Promise(resolve => { resolveQrReady = resolve; });

  (async () => {
    try {
      const api = await new Zalo({logging: false, selfListen: true, imageMetadataGetter}).loginQR({}, (e) => {
        if (abortedLocally) { try { e.actions?.abort?.(); } catch {} return; }
        if (e.type === E.QRCodeGenerated) {
          activeQrBuffer = Buffer.from(e.data.image, 'base64');
          activeQrAbort = () => { abortedLocally = true; try { e.actions?.abort?.(); } catch {} };
          state.phase = 'qr_pending';
          state.qr_expires_at = new Date(Date.now() + QR_TTL_MS).toISOString();
          touch();
          if (resolveQrReady) { resolveQrReady(true); resolveQrReady = null; }
        } else if (e.type === E.QRCodeScanned) {
          activeQrBuffer = null;
          state.phase = 'qr_scanned';
          touch();
        } else if (e.type === E.GotLoginInfo) {
          activeQrBuffer = null;
          touch();
        } else if (e.type === E.QRCodeExpired || e.type === E.QRCodeDeclined) {
          clearQr();
          state.phase = 'disconnected';
          state.last_error = e.type === E.QRCodeExpired ? 'QR expired' : 'Login declined on phone';
          touch();
          try { e.actions?.abort?.(); } catch {}
          if (resolveQrReady) { resolveQrReady(false); resolveQrReady = null; }
        }
      });

      clearQr();
      if (abortedLocally || !api) { state.phase = 'disconnected'; touch(); return; }
      const ownId = String(api.getOwnId ? api.getOwnId() : '').trim();
      if (!ownId) { state.phase = 'error'; state.last_error = 'Could not read numeric Zalo UID.'; touch(); return; }

      accountConfig = loadAccountConfig();
      if (accountConfig.forbidden_account_ids.includes(ownId)) {
        state.phase = 'rejected_wrong_account';
        state.rejected_account_id = ownId;
        state.last_error = 'Rejected: scanned account ID is on the forbidden list.';
        touch();
        return;
      }
      if (accountConfig.expected_account_id) {
        if (ownId !== accountConfig.expected_account_id) {
          state.phase = 'rejected_wrong_account';
          state.rejected_account_id = ownId;
          state.last_error = 'Rejected: scanned account ID does not match locked account ID.';
          touch();
          return;
        }
        activateVerifiedListener(api, ownId);
        return;
      }

      pendingApi = api;
      state.pending_account_id = ownId;
      state.phase = 'pending_id_confirmation';
      state.last_error = null;
      touch();
    } catch {
      clearQr();
      if (!abortedLocally && state.phase !== 'disconnected') {
        state.phase = 'error';
        state.last_error = 'Zalo QR login did not complete.';
        touch();
      }
      if (resolveQrReady) { resolveQrReady(false); resolveQrReady = null; }
    }
  })();

  await Promise.race([qrReadyPromise, new Promise(r => setTimeout(() => r(false), 10000))]);
  return {started: state.phase === 'qr_pending', status: publicStatus()};
}

function publicStatus() {
  return {
    phase: state.phase,
    verified_account_id: state.verified_account_id,
    pending_account_id: state.pending_account_id,
    rejected_account_id: state.rejected_account_id,
    expected_account_id: accountConfig.expected_account_id,
    forbidden_account_ids: accountConfig.forbidden_account_ids,
    qr_active: Boolean(activeQrBuffer && state.phase === 'qr_pending'),
    qr_session_id: state.qr_session_id,
    qr_expires_at: state.qr_expires_at,
    listener_active: state.listener_active,
    conflict_detected: state.conflict_detected,
    last_event_at: state.last_event_at,
    last_error: state.last_error,
    updated_at: state.updated_at,
    capabilities: {
      inbound_media_download: true,
      outbound_text_and_media: true,
      contacts_and_groups_lookup: true,
      phone_history_sync: true
    },
    sync: {...syncState}
  };
}

function classifySyncedMsg(msg) {
  const raw = typeof msg.content === 'string' ? msg.content.trim() : '';
  const attachs = Array.isArray(msg.meta?.attachs) ? msg.meta.attachs : [];
  const a0 = attachs.find(a => a && (a.href || a.thumb || a.title || a.type || a.params)) || null;
  const meta = {sync_msg_type: msg.msgType, synced: true};

  if (a0) {
    if (a0.title) meta.title = String(a0.title).slice(0, 200);
    if (a0.description) meta.description = String(a0.description).slice(0, 240);
    if (a0.type) meta.attach_type = String(a0.type).slice(0, 64);
    if (a0.href && isAllowedZaloCdnUrl(String(a0.href))) {
      meta.href = String(a0.href);
      meta.has_url = true;
    }
    if (a0.thumb && isAllowedZaloCdnUrl(String(a0.thumb))) {
      meta.thumb = String(a0.thumb);
      meta.has_thumb = true;
    }
    if (a0.params && typeof a0.params === 'string') {
      try {
        const p = JSON.parse(a0.params);
        if (p.fileName || p.filename) meta.file_name = String(p.fileName || p.filename).slice(0, 200);
        if (p.fileSize) meta.file_size = Number(p.fileSize) || undefined;
        if (p.fileExt) meta.file_ext = String(p.fileExt).slice(0, 20);
        if (p.duration) meta.duration_ms = Number(p.duration) || undefined;
      } catch {}
    }
    if (raw && !raw.startsWith('{')) meta.caption = raw.slice(0, 500);

    const hint = `${a0.type || ''} ${a0.title || ''} ${a0.href || ''}`.toLowerCase();
    let fmt = 'unknown';
    if (msg.msgType === 4 || /photo|image|\.(jpg|jpeg|png|webp|gif)/.test(hint)) fmt = 'image';
    else if (msg.msgType === 15 || msg.msgType === 14 || /file|\.(pdf|docx?|xlsx?|pptx?|zip|rar|csv|txt)/.test(hint)) fmt = 'file';
    else if (msg.msgType === 11 || msg.msgType === 22 || /video|\.mp4/.test(hint)) fmt = 'video';
    else if (msg.msgType === 6 || msg.msgType === 19 || /voice|audio|\.(aac|m4a|mp3)/.test(hint)) fmt = 'voice';
    else if (msg.msgType === 3 || msg.msgType === 5 || /sticker/.test(hint)) fmt = 'sticker';
    else if (meta.href || meta.thumb) fmt = 'image';
    return {format: fmt, body: '', attachment_meta: meta};
  }

  // Plain text in Zalo Sync v2 is msgType 0 (and occasionally 1 or others with plain text content)
  if (raw && (msg.msgType === 0 || msg.msgType === 1 || (!raw.startsWith('{') && !raw.startsWith('[')))) {
    return {format: 'text', body: raw.slice(0, 8000), attachment_meta: meta};
  }

  // Fallback JSON content blob with href/thumb or rich bot text
  if (raw.startsWith('{')) {
    try {
      const obj = JSON.parse(raw);
      if (obj.title) meta.title = String(obj.title).slice(0, 300);
      if (obj.description) meta.description = String(obj.description).slice(0, 2000);
      if (obj.href && isAllowedZaloCdnUrl(String(obj.href))) { meta.href = String(obj.href); meta.has_url = true; }
      if (obj.thumb && isAllowedZaloCdnUrl(String(obj.thumb))) { meta.thumb = String(obj.thumb); meta.has_thumb = true; }
      if (!meta.href && !meta.thumb && !obj.deleteMsg) {
        const parts = [];
        for (const k of ['title', 'description', 'msg', 'message', 'text', 'caption']) {
          if (typeof obj[k] === 'string' && obj[k].trim() && !parts.includes(obj[k].trim())) {
            parts.push(obj[k].trim());
          }
        }
        const combined = parts.join('\n').trim();
        if (combined) {
          meta.rich_text_extracted = true;
          if (combined.length > 8000) meta.body_truncated_at_source = true;
          return {format: 'text', body: combined.slice(0, 8000), attachment_meta: meta};
        }
      }
    } catch {}
  }
  let fmt = 'unknown';
  if (msg.msgType === 4) fmt = 'image';
  else if (msg.msgType === 3 || msg.msgType === 5) fmt = 'sticker';
  else if (msg.msgType === 6 || msg.msgType === 19) fmt = 'voice';
  else if (msg.msgType === 14 || msg.msgType === 15) fmt = 'file';
  else if (msg.msgType === 11 || msg.msgType === 22) fmt = 'video';
  return {format: fmt, body: '', attachment_meta: meta};
}

async function waitForReconnect(maxMs = 20000) {
  const deadline = Date.now() + maxMs;
  while (Date.now() < deadline) {
    if (activeApi && state.phase === 'connected') return true;
    await new Promise(r => setTimeout(r, 1000));
  }
  return Boolean(activeApi && state.phase === 'connected');
}

async function flushSyncedConversations(conversations) {
  const batch = [];
  const flushBatch = async () => {
    if (batch.length === 0) return;
    const toSend = batch.splice(0, batch.length);
    const r = await fetch(`http://127.0.0.1:${INBOX_PORT}/events/bulk`, {
      method: 'POST',
      redirect: 'error',
      signal: AbortSignal.timeout(20000),
      headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
      body: JSON.stringify({events: toSend})
    });
    if (r.ok) {
      const j = await r.json();
      syncState.messages_stored += Number(j.inserted || 0);
      syncState.messages_skipped += Number(j.skipped || 0);
    }
  };

  // Resolve missing direct/OA names in batch via getMiniProfiles before flushing
  const missingDirectIds = [];
  for (const conv of (conversations || [])) {
    if (conv.threadId && conv.type !== ThreadType.Group) {
      const tid = String(conv.threadId);
      if (!userNameCache.has(tid)) missingDirectIds.push(tid);
    }
  }
  if (missingDirectIds.length > 0 && activeApi) {
    await resolveMiniProfiles(activeApi, missingDirectIds).catch(() => {});
  }

  for (const conv of (conversations || [])) {
    if (!conv.threadId) continue;
    const kind = conv.type === ThreadType.Group ? 'group' : 'direct';
    const thread = String(conv.threadId);
    const threadName = kind === 'group'
      ? (groupNameCache.get(thread) || '')
      : (userNameCache.get(thread) || '');
    for (const msg of (conv.messages || [])) {
      const eventId = (msg.msgId && msg.msgId !== '0') ? String(msg.msgId) : String(msg.cliMsgId || '');
      if (!eventId) continue;
      const sender = String(msg.uidFrom || thread);
      const senderName = userNameCache.get(sender) || (sender === state.verified_account_id ? 'Tôi' : '');
      const {format, body, attachment_meta} = classifySyncedMsg(msg);
      if (msg.cliMsgId && String(msg.cliMsgId) !== '0') {
        attachment_meta.cliMsgId = String(msg.cliMsgId);
      }
      if (format === 'text' && !body.trim()) continue;
      const tsMs = Number(msg.ts || 0);
      const received = tsMs > 1000000000000
        ? new Date(tsMs).toISOString().replace('T', ' ').slice(0, 19)
        : '';
      const isSelfSync = Boolean(state.verified_account_id && sender === state.verified_account_id);
      batch.push({
        kind, thread, event: eventId, sender,
        sender_name: senderName, thread_name: threadName,
        is_oa: kind === 'direct' && Boolean(oaProfileCache.get(thread)?.is_oa),
        format, body, received, attachment_meta,
        direction: isSelfSync ? 'outbound' : 'inbound',
        origin: isSelfSync ? 'human_self' : 'other',
        ingest_source: 'sync',
        triage_status: 'done', attention_reason: 'synced_history', triage_reason: 'synced_history'
      });
      if (batch.length >= 200) await flushBatch();
    }
  }
  await flushBatch();
}

async function startHistorySync(daysRaw) {
  if (!activeApi || state.phase !== 'connected') {
    throw new Error('Zalo chưa kết nối. Hãy kết nối Zalo trước.');
  }
  if (['waiting_phone_confirm', 'syncing', 'storing'].includes(syncState.phase)) {
    return {started: false, reason: 'Đang đồng bộ rồi', sync: {...syncState}};
  }
  const daysNum = Number(daysRaw ?? 0);
  const days = Number.isFinite(daysNum) && daysNum > 0 ? Math.min(daysNum, 3650) : 0;
  syncCancelRequested = false;
  refreshWatermarkCount();
  syncState.phase = 'waiting_phone_confirm';
  syncState.days = days;
  syncState.conversations = 0;
  syncState.total_conversations = 0;
  syncState.skipped_up_to_date = 0;
  syncState.delta_conversations = 0;
  syncState.messages_received = 0;
  syncState.messages_stored = 0;
  syncState.messages_skipped = 0;
  syncState.speed_msgs_per_sec = 0;
  syncState.eta_seconds = null;
  syncState.batch_size = 10;
  syncState.retries = 0;
  syncState.errors_count = 0;
  syncState.last_error = null;
  syncState.started_at = new Date().toISOString();
  syncState.finished_at = null;

  (async () => {
    try {
      if (userNameCache.size === 0) warmNameCaches(activeApi);
      const fromTs = days === 0 ? 0 : (Date.now() - days * 86400 * 1000);
      console.log(`[sync-v2] starting resilient sync days=${days} fromTs=${fromTs}`);
      const res = await runResilientSync({
        getActiveApi: () => (state.phase === 'connected' ? activeApi : null),
        waitForReconnect,
        shouldCancel: () => syncCancelRequested,
        fromTs,
        watermarksPath: WATERMARKS_PATH,
        legacyCheckpointPath: LEGACY_CHECKPOINT_PATH,
        deviceName: 'VPS Dot Sync',
        onBatchReady: async (convs) => {
          await flushSyncedConversations(convs);
          refreshWatermarkCount();
        },
        onProgress: (p) => {
          if (p.type === 'conversations') {
            syncState.phase = 'syncing';
            syncState.total_conversations = p.total || 0;
            syncState.conversations = p.already_done || 0;
            syncState.skipped_up_to_date = p.skipped_up_to_date || 0;
            syncState.delta_conversations = p.delta_conversations || 0;
          } else if (p.type === 'messages') {
            syncState.phase = 'syncing';
            syncState.conversations = p.conversations || 0;
            syncState.total_conversations = p.totalConversations || syncState.total_conversations;
            syncState.messages_received = p.messages || 0;
            syncState.errors_count = p.errors || 0;
            syncState.retries = p.retries || 0;
            syncState.batch_size = p.batch_size || syncState.batch_size;
            syncState.speed_msgs_per_sec = p.speed_msgs_per_sec || 0;
            syncState.eta_seconds = p.eta_seconds ?? null;
          } else if (p.type === 'retry') {
            syncState.retries = p.retries || (syncState.retries + 1);
            if (p.batch_size) syncState.batch_size = p.batch_size;
            syncState.last_error = `Tự động thử lại (${p.reason || 'tạm nghẽn'})...`;
          }
        }
      });
      refreshWatermarkCount();
      if (res?.cancelled) {
        syncState.phase = 'paused';
        syncState.last_error = 'Đã tạm dừng theo yêu cầu. Bấm Tiếp tục để kéo tiếp từ đúng vị trí dừng.';
      } else {
        syncState.phase = 'completed';
        syncState.last_error = null;
        syncState.eta_seconds = 0;
      }
      syncState.finished_at = new Date().toISOString();
    } catch (err) {
      refreshWatermarkCount();
      syncState.phase = 'error';
      syncState.last_error = String(err?.message || 'Đồng bộ bị gián đoạn; dữ liệu đã kéo trước đó đã được lưu an toàn và có thể bấm tiếp tục.').slice(0, 220);
      syncState.finished_at = new Date().toISOString();
    }
  })();

  return {started: true, sync: {...syncState}};
}

function checkAuth(req) {
  const got = Buffer.from(req.headers.authorization || '', 'utf8');
  const exp = Buffer.from(`Bearer ${CONTROL_TOKEN}`, 'utf8');
  return got.length === exp.length && crypto.timingSafeEqual(got, exp);
}

function readJson(req, maxBytes = 25 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let total = 0;
    req.on('data', chunk => {
      total += chunk.length;
      if (total > maxBytes) { reject(new Error('Body too large')); req.destroy(); return; }
      chunks.push(chunk);
    });
    req.on('end', () => {
      if (!total) return resolve({});
      try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))); } catch { reject(new Error('Invalid JSON')); }
    });
    req.on('error', reject);
  });
}

const server = http.createServer(async (req, res) => {
  res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate, private');
  res.setHeader('Pragma', 'no-cache');

  if (!checkAuth(req)) {
    res.writeHead(401, {'Content-Type': 'application/json'});
    res.end(JSON.stringify({error: 'Unauthorized'}));
    return;
  }

  try {
    const urlObj = new URL(req.url, `http://127.0.0.1:${CONTROL_PORT}`);
    const pathname = urlObj.pathname;

    if (req.method === 'GET' && pathname === '/status') {
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify(publicStatus()));
      return;
    }

    if (!ZALO_ACCESS_ENABLED) {
      res.writeHead(403, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({error: 'Zalo account access is disabled'}));
      return;
    }

    if (req.method === 'GET' && pathname === '/qr/image') {
      if (!activeQrBuffer || state.phase !== 'qr_pending') {
        res.writeHead(404, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'No active QR'}));
        return;
      }
      res.writeHead(200, {'Content-Type': 'image/png', 'Content-Length': activeQrBuffer.length});
      res.end(activeQrBuffer);
      return;
    }

    if (req.method === 'POST' && pathname === '/qr/start') {
      const result = await startQrLogin();
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify(result));
      return;
    }

    if (req.method === 'POST' && pathname === '/qr/cancel') {
      if (typeof activeQrAbort === 'function') { try { activeQrAbort(); } catch {} }
      clearQr();
      pendingApi = null;
      state.pending_account_id = null;
      if (state.phase !== 'connected') { state.phase = 'disconnected'; state.last_error = 'Cancelled by owner.'; }
      touch();
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({cancelled: true, status: publicStatus()}));
      return;
    }

    if (req.method === 'POST' && pathname === '/account/confirm') {
      if (state.phase !== 'pending_id_confirmation' || !pendingApi || !state.pending_account_id) {
        res.writeHead(409, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'No pending account confirmation'}));
        return;
      }
      const body = await readJson(req, 16384);
      const confirmId = String(body.account_id || '').trim();
      if (confirmId !== state.pending_account_id) {
        res.writeHead(400, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Account ID mismatch'}));
        return;
      }
      accountConfig.expected_account_id = confirmId;
      saveAccountConfig(accountConfig);
      activateVerifiedListener(pendingApi, confirmId);
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({confirmed: true, status: publicStatus()}));
      return;
    }

    if (req.method === 'POST' && pathname === '/account/forbid') {
      const body = await readJson(req, 16384);
      const badId = String(body.account_id || state.pending_account_id || '').trim();
      if (!badId || !/^[0-9]{4,32}$/.test(badId)) {
        res.writeHead(400, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Invalid numeric account_id'}));
        return;
      }
      if (!accountConfig.forbidden_account_ids.includes(badId)) accountConfig.forbidden_account_ids.push(badId);
      if (accountConfig.expected_account_id === badId) accountConfig.expected_account_id = null;
      saveAccountConfig(accountConfig);
      if (state.pending_account_id === badId || state.verified_account_id === badId) {
        stopListener('rejected_wrong_account', `Marked account ID ${badId} as forbidden.`);
      }
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({forbidden: badId, status: publicStatus()}));
      return;
    }

    if (req.method === 'POST' && pathname === '/disconnect') {
      if (typeof activeQrAbort === 'function') { try { activeQrAbort(); } catch {} }
      clearQr();
      clearSavedSession();
      stopListener('disconnected', 'Disconnected by owner.');
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({disconnected: true, status: publicStatus()}));
      return;
    }

    if (req.method === 'GET' && pathname === '/sync/status') {
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify(syncState));
      return;
    }

    if (req.method === 'POST' && pathname === '/sync/start') {
      if (process.env.ZALO_ENABLE_HISTORY_SYNC !== '1') {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Bulk history sync is disabled'}));
        return;
      }
      const body = await readJson(req, 4096);
      const result = await startHistorySync(body.days);
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify(result));
      return;
    }

    if (req.method === 'POST' && pathname === '/sync/cancel') {
      syncCancelRequested = true;
      if (syncState.phase === 'waiting_phone_confirm') {
        syncState.phase = 'paused';
        syncState.last_error = 'Đã tạm dừng.';
        syncState.finished_at = new Date().toISOString();
      }
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({cancelling: true, sync: {...syncState}}));
      return;
    }

    if (req.method === 'POST' && pathname === '/sync/reset') {
      if (['waiting_phone_confirm', 'syncing'].includes(syncState.phase)) {
        res.writeHead(409, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Hãy tạm dừng đồng bộ trước khi đặt lại mốc.'}));
        return;
      }
      resetWatermarks(WATERMARKS_PATH, LEGACY_CHECKPOINT_PATH);
      refreshWatermarkCount();
      syncState.phase = 'idle';
      syncState.conversations = 0;
      syncState.skipped_up_to_date = 0;
      syncState.last_error = null;
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({reset: true, sync: {...syncState}}));
      return;
    }

    if (req.method === 'POST' && pathname === '/profiles/resolve') {
      if (!activeApi) { res.writeHead(503, {'Content-Type': 'application/json'}); res.end(JSON.stringify({error: 'Zalo not connected'})); return; }
      const body = await readJson(req, 1024 * 1024);
      const ids = Array.isArray(body.ids) ? body.ids.slice(0, 600) : [];
      const profiles = await resolveMiniProfiles(activeApi, ids);
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({count: Object.keys(profiles).length, profiles}));
      return;
    }

    if (req.method === 'GET' && pathname === '/unread') {
      if (!activeApi) { res.writeHead(503, {'Content-Type': 'application/json'}); res.end(JSON.stringify({error: 'Zalo not connected'})); return; }
      const raw = typeof activeApi.getUnreadMark === 'function' ? await activeApi.getUnreadMark() : null;
      const data = raw?.data || raw || {};
      const convUsers = Array.isArray(data.convsUser) ? data.convsUser : [];
      const convGroups = Array.isArray(data.convsGroup) ? data.convsGroup : [];
      const userIds = convUsers.map(u => String(u?.id || u || '').trim()).filter(Boolean);
      const missingUserIds = userIds.filter(id => !userNameCache.has(id));
      if (missingUserIds.length > 0) await resolveMiniProfiles(activeApi, missingUserIds).catch(() => {});
      const unread_users = convUsers.map(u => {
        const id = String(u?.id || u || '').trim();
        const mp = oaProfileCache.get(id);
        return {
          thread: id,
          kind: 'direct',
          name: userNameCache.get(id) || mp?.name || '',
          is_oa: Boolean(mp?.is_oa),
          profile_type: mp?.type ?? 0,
          cliMsgId: u?.cliMsgId || null,
          ts: u?.ts || null
        };
      });
      const unread_groups = convGroups.map(g => {
        const id = String(g?.id || g || '').trim();
        return {
          thread: id,
          kind: 'group',
          name: groupNameCache.get(id) || '',
          cliMsgId: g?.cliMsgId || null,
          ts: g?.ts || null
        };
      });
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({
        unread_users,
        unread_groups,
        total: unread_users.length + unread_groups.length,
        status: raw?.status ?? null
      }));
      return;
    }

    if (req.method === 'GET' && pathname === '/ws/debug') {
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({count: recentWsFrames.length, frames: recentWsFrames}));
      return;
    }

    // --- Contacts & Groups lookup (requires connected Zalo session) ---
    if (req.method === 'GET' && pathname === '/contacts/friends') {
      if (!activeApi) { res.writeHead(503, {'Content-Type': 'application/json'}); res.end(JSON.stringify({error: 'Zalo not connected'})); return; }
      const raw = await activeApi.getAllFriends();
      const friends = (Array.isArray(raw) ? raw : []).map(u => ({
        uid: String(u.userId || u.uid || ''),
        display_name: u.displayName || u.zaloName || '',
        username: u.username || ''
      }));
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({count: friends.length, friends}));
      return;
    }

    if (req.method === 'GET' && pathname === '/contacts/groups') {
      if (!activeApi) { res.writeHead(503, {'Content-Type': 'application/json'}); res.end(JSON.stringify({error: 'Zalo not connected'})); return; }
      const raw = await activeApi.getAllGroups();
      const ids = Object.keys(raw?.gridVerMap || {});
      let groups = ids.map(id => ({group_id: id, name: ''}));
      if (ids.length > 0 && typeof activeApi.getGroupInfo === 'function') {
        try {
          const info = await activeApi.getGroupInfo(ids.slice(0, 50));
          const map = info?.gridInfoMap || {};
          groups = ids.map(id => ({
            group_id: id,
            name: map[id]?.name || '',
            total_member: map[id]?.totalMember || null
          }));
        } catch {}
      }
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({count: groups.length, groups}));
      return;
    }

    // --- Recall / Unsend an outbound Zalo message (governed by policy.send_enabled kill switch) ---
    if (req.method === 'POST' && pathname === '/send/recall') {
      if (!OUTBOUND_ENABLED || !(await isSendEnabled())) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Sending/recalling is currently paused (send_enabled=false on portal).'}));
        return;
      }
      if (!activeApi) {
        res.writeHead(503, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Zalo not connected'}));
        return;
      }
      const body = await readJson(req, 64 * 1024);
      const lookupPayload = {};
      if (body.message_id !== undefined && body.message_id !== null) lookupPayload.message_id = Number(body.message_id);
      if (body.event_id) lookupPayload.event_id = String(body.event_id).trim();
      if (body.idempotency_key) lookupPayload.idempotency_key = String(body.idempotency_key).trim();
      if (body.kind) lookupPayload.kind = String(body.kind).trim();
      if (body.thread) lookupPayload.thread = String(body.thread).trim();

      const lookupRes = await fetch(`http://127.0.0.1:${INBOX_PORT}/events/lookup-recall`, {
        method: 'POST',
        redirect: 'error',
        signal: AbortSignal.timeout(5000),
        headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
        body: JSON.stringify(lookupPayload)
      });
      const target = await lookupRes.json().catch(() => ({error: 'Invalid lookup response'}));
      if (!lookupRes.ok) {
        res.writeHead(lookupRes.status, {'Content-Type': 'application/json'});
        res.end(JSON.stringify(target));
        return;
      }
      if (target.recalled === true) {
        res.writeHead(200, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({
          recalled: true,
          already_recalled: true,
          message_id: target.id,
          event_id: target.event_id,
          kind: target.kind,
          thread: target.thread,
          recalled_at: target.recalled_at || ''
        }));
        return;
      }
      if (target.direction !== 'outbound' && target.from_send_receipt !== true) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({
          error: 'Can only recall your own outbound messages (dot_sent or human_self).',
          code: 'not_outbound_message'
        }));
        return;
      }
      const isDotSent = target.origin === 'dot_sent' || target.from_send_receipt === true;
      if (!isDotSent && body.confirm_human_message !== true) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({
          error: 'This message was sent by the account owner (human_self), not Dot. Pass confirm_human_message=true only when the user explicitly requested recalling it.',
          code: 'human_message_confirmation_required',
          message_id: target.id,
          event_id: target.event_id,
          origin: target.origin
        }));
        return;
      }

      const eventId = String(target.event_id || '').trim();
      let cliMsgId = String(body.cli_msg_id || '').trim();
      if (!cliMsgId || cliMsgId === '0') cliMsgId = String(recentRawByEvent.get(eventId)?.cliMsgId || '').trim();
      if (!cliMsgId || cliMsgId === '0') cliMsgId = String(target.cli_msg_id || '').trim();

      if ((!cliMsgId || cliMsgId === '0') && recentDotSentAt.has(eventId) && (Date.now() - recentDotSentAt.get(eventId)) < 6000) {
        const deadline = Date.now() + 2000;
        while ((!cliMsgId || cliMsgId === '0') && Date.now() < deadline) {
          await new Promise(r => setTimeout(r, 150));
          const cached = recentRawByEvent.get(eventId)?.cliMsgId;
          if (cached && cached !== '0') {
            cliMsgId = String(cached);
            break;
          }
          try {
            const retryRes = await fetch(`http://127.0.0.1:${INBOX_PORT}/events/lookup-recall`, {
              method: 'POST',
              redirect: 'error',
              signal: AbortSignal.timeout(3000),
              headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
              body: JSON.stringify({kind: target.kind, thread: target.thread, event_id: eventId})
            });
            if (retryRes.ok) {
              const retryTarget = await retryRes.json().catch(() => null);
              if (retryTarget?.cli_msg_id && retryTarget.cli_msg_id !== '0') {
                cliMsgId = String(retryTarget.cli_msg_id);
                break;
              }
            }
          } catch {}
        }
      }

      if (!eventId || !cliMsgId || cliMsgId === '0') {
        res.writeHead(409, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({
          error: 'Cannot recall message: Zalo cliMsgId is unavailable (older message synced before cliMsgId capture).',
          code: 'cli_msg_id_unavailable',
          event_id: eventId
        }));
        return;
      }

      const threadType = target.kind === 'group' ? ThreadType.Group : ThreadType.User;
      const cleanReason = String(body.reason || '').trim().slice(0, 200);
      const finalReason = cleanReason || (isDotSent ? 'dot_mistake' : 'user_requested');
      let undoRes = null;
      try {
        recentDotRecallMeta.set(eventId, {actor: 'dot', reason: finalReason, exp: Date.now() + 15000});
        undoRes = await activeApi.undo({msgId: eventId, cliMsgId}, target.thread, threadType);
      } catch (undoErr) {
        res.writeHead(422, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({
          recalled: false,
          code: 'zalo_undo_failed',
          error: String(undoErr?.message || undoErr),
          event_id: eventId,
          kind: target.kind,
          thread: target.thread
        }));
        return;
      }

      try {
        await fetch(`http://127.0.0.1:${INBOX_PORT}/events/recalled`, {
          method: 'POST',
          redirect: 'error',
          signal: AbortSignal.timeout(5000),
          headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
          body: JSON.stringify({
            kind: target.kind,
            thread: target.thread,
            event_id: eventId,
            cli_msg_id: cliMsgId,
            actor: 'dot',
            reason: finalReason,
            idempotency_key: String(target.idempotency_key || body.idempotency_key || '').trim()
          })
        });
      } catch {}

      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({
        recalled: true,
        already_recalled: false,
        message_id: target.id,
        event_id: eventId,
        cli_msg_id: cliMsgId,
        kind: target.kind,
        thread: target.thread,
        origin: target.origin,
        reason: finalReason,
        result: undoRes
      }));
      return;
    }

    // --- Outbound Send Text, Media & Reactions (governed by policy.send_enabled kill switch) ---
    if (req.method === 'POST' && (pathname === '/send/text' || pathname === '/send/media' || pathname === '/send/reaction')) {
      if (!OUTBOUND_ENABLED || !(await isSendEnabled())) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Sending is currently paused (send_enabled=false on portal).'}));
        return;
      }
      if (!activeApi) {
        res.writeHead(503, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Zalo not connected'}));
        return;
      }
      const body = await readJson(req, 30 * 1024 * 1024);
      if (pathname !== '/send/reaction' &&
          (!Number.isSafeInteger(body.draft_id) || body.draft_id < 1 ||
           !Number.isSafeInteger(body.expected_version) || body.expected_version < 1 ||
           !/^[A-Za-z0-9._:-]{4,128}$/.test(String(body.idempotency_key || '')))) {
        res.writeHead(400, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Sending requires an approved draft version and an idempotency key'}));
        return;
      }
      const kind = body.kind;
      const thread = String(body.thread || '').trim();
      if (!['direct', 'group'].includes(kind) || !thread) {
        res.writeHead(400, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Invalid kind or thread'}));
        return;
      }
      const threadType = kind === 'group' ? ThreadType.Group : ThreadType.User;
      const permission = await fetch(`http://127.0.0.1:${INBOX_PORT}/thread-permission/${kind}/${encodeURIComponent(thread)}`, {
        headers: {Authorization: `Bearer ${INBOX_REVIEW_TOKEN}`},
        redirect: 'error',
        signal: AbortSignal.timeout(5000),
      });
      if (!permission.ok || (await permission.json()).permitted !== true) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Thread is not approved for sending'}));
        return;
      }

      if (pathname === '/send/reaction') {
        if (process.env.ZALO_ENABLE_REACTIONS !== '1') {
          res.writeHead(403, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({error: 'Outbound reactions are disabled'}));
          return;
        }
        const reactMap = {
          heart: Reactions.HEART, like: Reactions.LIKE, haha: Reactions.HAHA,
          wow: Reactions.WOW, cry: Reactions.CRY, angry: Reactions.ANGRY
        };
        const rName = String(body.reaction || 'like').toLowerCase();
        const icon = reactMap[rName];
        if (!icon) {
          res.writeHead(400, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({error: 'Invalid reaction (use: heart, like, haha, wow, cry, angry)'}));
          return;
        }
        const evId = String(body.event_id || '').trim();
        const cached = recentRawByEvent.get(evId);
        const msgId = cached?.msgId || evId;
        const cliMsgId = String(body.cli_msg_id || cached?.cliMsgId || '0');
        if (!msgId) {
          res.writeHead(400, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({error: 'event_id is required'}));
          return;
        }
        const reacted = await activeApi.addReaction(icon, {data: {msgId, cliMsgId}, threadId: thread, type: threadType});
        res.writeHead(200, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({reacted: true, reaction: rName, kind, thread, event_id: msgId, result: reacted}));
        return;
      }

      if (pathname === '/send/text') {
        const text = String(body.text || '').trim();
        if (!text || text.length > 8000) {
          res.writeHead(400, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({error: 'Invalid text'}));
          return;
        }
        const qId = String(body.quote_event_id || '').trim();
        let quoteObj = null;
        if (qId) {
          quoteObj = await resolveQuoteTarget(kind, thread, qId, Boolean(body.auto_mention_quoted_sender || body.mentions?.length));
          if (!quoteObj) {
            res.writeHead(409, {'Content-Type': 'application/json'});
            res.end(JSON.stringify({
              error: 'Quote target could not be resolved; refusing to silently drop quote.',
              code: 'quote_unavailable',
              can_quote: false,
              quote_event_id: qId
            }));
            return;
          }
        }

        let mentionPlan;
        try {
          mentionPlan = planGroupMentions({kind, text, auto: body.auto_mention_quoted_sender,
            mentions: body.mentions, quote: quoteObj, ownId: state.verified_account_id});
          await verifyGroupMentionMembers(activeApi, thread, mentionPlan.entries, quoteObj);
          if (mentionPlan.text.length > 8000) throw new Error('Text exceeds limit after mention');
        } catch (err) {
          res.writeHead(400, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({error: 'Structured mention validation failed', code: 'invalid_mentions', detail: String(err.message || err).slice(0, 200)}));
          return;
        }
        const sigRes = appendSignatureWithStyles(mentionPlan.text, body.signature, body.signature_style || 'black_bold');
        const mentionedUids = mentionPlan.entries.map(e => e.uid);

        const idemKey = String(body.idempotency_key || '').trim();
        const draftId = body.draft_id !== undefined && body.draft_id !== null ? Number(body.draft_id) : null;
        const expectedVer = body.expected_version !== undefined && body.expected_version !== null ? Number(body.expected_version) : null;
        const checkLiveId = body.context_last_live_id !== undefined && body.context_last_live_id !== null ? Number(body.context_last_live_id) : null;
        const requireAuto = Boolean(body.require_auto_reply_allowed);
        const effectiveIdem = idemKey;

        if (effectiveIdem) {
          // Keep the legacy hash for plain sends, but bind every actual mention
          // UID/label/span and auto flag on structured sends.
          const baseHashInput = `${kind}|${thread}|${qId}|${sigRes.msg}`;
          const mentionsHashInput = mentionPlan.entries.length
            ? JSON.stringify({kind, thread, qId, text: sigRes.msg, auto: mentionPlan.auto,
                mentions: mentionPlan.entries, spans: mentionPlan.sdkMentions}) : baseHashInput;
          const payloadHash = crypto.createHash('sha256').update(mentionsHashInput).digest('hex').slice(0, 32);
          const claim = await claimSendReceipt({
            idempotency_key: effectiveIdem,
            draft_id: draftId,
            expected_version: expectedVer,
            context_last_live_id: checkLiveId,
            require_auto_reply_allowed: requireAuto,
            draft_body: sigRes.msg,
            auto_mention_quoted_sender: mentionPlan.auto,
            mentions: mentionPlan.entries,
            kind,
            thread,
            quote_event_id: qId,
            payload_hash: payloadHash
          });
          if (!claim.ok) {
            res.writeHead(claim.status, {'Content-Type': 'application/json'});
            res.end(JSON.stringify(claim.data));
            return;
          }
          if (claim.data?.action === 'already_sent') {
            res.writeHead(200, {'Content-Type': 'application/json'});
            res.end(JSON.stringify({
              sent: true,
              deduplicated: true,
              idempotency_key: effectiveIdem,
              kind,
              thread,
              zalo_msg_id: claim.data.receipt?.zalo_msg_id,
              quoted: Boolean(claim.data.receipt?.quoted_event_id),
              quoted_event_id: claim.data.receipt?.quoted_event_id || '',
              mentioned_uids: claim.data.receipt?.mentioned_uids || [],
              receipt: claim.data.receipt
            }));
            return;
          }
        }

        const msgPayload = {msg: sigRes.msg};
        if (quoteObj) {
          const {sender_name: _sn, direction: _d, recalled: _r, kind: _k, thread: _t, ...cleanQuote} = quoteObj;
          msgPayload.quote = cleanQuote;
        }
        if (sigRes.styles) {
          msgPayload.styles = sigRes.styles;
        }
        if (mentionPlan.sdkMentions.length) msgPayload.mentions = mentionPlan.sdkMentions;

        trackDotSendFingerprint(kind, thread, sigRes.msg);
        try {
          const sent = await activeApi.sendMessage(msgPayload, thread, threadType);
          const sentMsgId = String(sent?.message?.msgId || sent?.msgId || sent?.message?.cliMsgId || `dot_${Date.now()}`);
          const sentCliId = String(sent?.message?.cliMsgId || sent?.cliMsgId || '').trim();
          trackDotSentId(sentMsgId);
          if (sentCliId && sentCliId !== '0') {
            trackDotSentId(sentCliId);
            rememberRawMessage(sentMsgId, {msgId: sentMsgId, cliMsgId: sentCliId, uidFrom: state.verified_account_id || ''}, kind, thread);
          }
          if (effectiveIdem) {
            await completeSendReceipt(effectiveIdem, 'SENT', sentMsgId, '', {
              quoted_event_id: quoteObj ? qId : '',
              mentioned_uids: mentionedUids,
              signature_applied: sigRes.signatureApplied
            });
          }
          await ingestDotSentEvent({
            kind,
            thread,
            eventId: sentMsgId,
            format: 'text',
            body: sigRes.msg,
            quoteEventId: quoteObj ? qId : '',
            mentions: mentionPlan.entries,
            attachmentMeta: {
              sent_by: 'dot',
              idempotency_key: effectiveIdem || undefined,
              mentioned_uids: mentionedUids,
              cliMsgId: (sentCliId && sentCliId !== '0') ? sentCliId : undefined
            }
          });
          res.writeHead(200, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({
            sent: true,
            deduplicated: false,
            idempotency_key: effectiveIdem || undefined,
            zalo_msg_id: sentMsgId,
            quoted: Boolean(quoteObj),
            quoted_event_id: quoteObj ? qId : '',
            mentioned_uids: mentionedUids,
            signature_applied: sigRes.signatureApplied,
            signature_styled: sigRes.signatureStyled,
            kind,
            thread,
          }));
        } catch (sendErr) {
          if (effectiveIdem) await completeSendReceipt(effectiveIdem, 'UNKNOWN', '', 'Zalo send outcome not verified');
          throw sendErr;
        }
        return;
      }

      // /send/media
      const caption = String(body.caption || '').trim();
      const rawName = path.basename(String(body.filename || 'attachment.bin')).replace(/[^a-zA-Z0-9._-]/g, '_') || 'attachment.bin';
      let fileBuf = null;
      if (typeof body.data_base64 === 'string' && body.data_base64.length > 0) {
        fileBuf = Buffer.from(body.data_base64, 'base64');
      } else {
        res.writeHead(400, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Provide the attachment bytes as data_base64'}));
        return;
      }
      if (!fileBuf || fileBuf.length === 0 || fileBuf.length > MAX_MEDIA_BYTES) {
        res.writeHead(400, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Attachment empty or exceeds 20MB limit'}));
        return;
      }
      const idemKey = String(body.idempotency_key || '').trim();
      const draftId = body.draft_id !== undefined && body.draft_id !== null ? Number(body.draft_id) : null;
      const expectedVer = body.expected_version !== undefined && body.expected_version !== null ? Number(body.expected_version) : null;
      const checkLiveId = body.context_last_live_id !== undefined && body.context_last_live_id !== null ? Number(body.context_last_live_id) : null;
      const effectiveIdem = idemKey;

      if (effectiveIdem) {
        const payloadHash = crypto.createHash('sha256').update(fileBuf).update(`|${kind}|${thread}|${rawName}|${caption}`).digest('hex').slice(0, 32);
        const claim = await claimSendReceipt({
          idempotency_key: effectiveIdem,
          draft_id: draftId,
          expected_version: expectedVer,
          context_last_live_id: checkLiveId,
          require_auto_reply_allowed: body.require_auto_reply_allowed === true,
          draft_body: caption,
          attachment_hash: crypto.createHash('sha256').update(fileBuf).digest('hex'),
          attachment_name: rawName,
          kind,
          thread,
          quote_event_id: '',
          payload_hash: payloadHash
        });
        if (!claim.ok) {
          res.writeHead(claim.status, {'Content-Type': 'application/json'});
          res.end(JSON.stringify(claim.data));
          return;
        }
        if (claim.data?.action === 'already_sent') {
          res.writeHead(200, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({
            sent: true,
            deduplicated: true,
            idempotency_key: effectiveIdem,
            kind,
            thread,
            filename: rawName,
            receipt: claim.data.receipt
          }));
          return;
        }
      }

      const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'zalo-send-'));
      const tmpFile = path.join(tmpDir, rawName);
      try {
        fs.writeFileSync(tmpFile, fileBuf, {mode: 0o600});
        const sent = await activeApi.sendMessage({msg: caption, attachments: [tmpFile]}, thread, threadType);
        const sentMsgId = String(sent?.message?.msgId || sent?.msgId || sent?.attachment?.[0]?.msgId || `dot_media_${Date.now()}`);
        const sentCliId = String(sent?.message?.cliMsgId || sent?.cliMsgId || sent?.attachment?.[0]?.cliMsgId || '').trim();
        trackDotSentId(sentMsgId);
        if (sentCliId && sentCliId !== '0') {
          trackDotSentId(sentCliId);
          rememberRawMessage(sentMsgId, {msgId: sentMsgId, cliMsgId: sentCliId, uidFrom: state.verified_account_id || ''}, kind, thread);
        }
        if (effectiveIdem) await completeSendReceipt(effectiveIdem, 'SENT', sentMsgId);
        await ingestDotSentEvent({
          kind,
          thread,
          eventId: sentMsgId,
          format: /\.(jpg|jpeg|png|gif|webp)$/i.test(rawName) ? 'image' : 'file',
          body: '',
          quoteEventId: '',
          attachmentMeta: {
            sent_by: 'dot',
            file_name: rawName,
            caption,
            idempotency_key: effectiveIdem || undefined,
            cliMsgId: (sentCliId && sentCliId !== '0') ? sentCliId : undefined
          }
        });
        res.writeHead(200, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({
          sent: true,
          deduplicated: false,
          idempotency_key: effectiveIdem || undefined,
          zalo_msg_id: sentMsgId,
          kind,
          thread,
          filename: rawName,
          size_bytes: fileBuf.length,
        }));
      } catch (sendErr) {
        if (effectiveIdem) await completeSendReceipt(effectiveIdem, 'UNKNOWN', '', 'Zalo send outcome not verified');
        throw sendErr;
      } finally {
        fs.rmSync(tmpDir, {recursive: true, force: true});
      }
      return;
    }

    if (req.method === 'GET' && pathname === '/zca/capabilities') {
      res.writeHead(200, {'Content-Type': 'application/json'});
      res.end(JSON.stringify({
        zca_js_version: '2.4.0',
        read_actions: [...ZCA_READ_ACTIONS],
        write_actions: [...ZCA_ACTION_NAMES],
      }));
      return;
    }

    if (req.method === 'POST' && pathname === '/zca/read') {
      if (!ZALO_ACCESS_ENABLED) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Live Zalo access is disabled (ZALO_BRIDGE_ALLOW_ZALO_ACCESS=0).'}));
        return;
      }
      if (!activeApi) {
        res.writeHead(503, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Zalo not connected'}));
        return;
      }
      const body = await readJson(req, 256 * 1024);
      const action = String(body.action || '').trim();
      const params = body.params && typeof body.params === 'object' ? body.params : {};
      try {
        const result = await handleZcaRead(activeApi, action, params);
        res.writeHead(200, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({ok: true, action, result}));
      } catch (e) {
        if (e?.name === 'ZcaInputError') {
          res.writeHead(e.statusCode || 400, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({error: e.message, action}));
          return;
        }
        throw e;
      }
      return;
    }

    if (req.method === 'POST' && pathname === '/zca/action') {
      if (!ZALO_ACCESS_ENABLED) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Live Zalo access is disabled (ZALO_BRIDGE_ALLOW_ZALO_ACCESS=0).'}));
        return;
      }
      if (!(await isSendEnabled())) {
        res.writeHead(403, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Zalo write/action tools are currently paused (send_enabled=false on portal).'}));
        return;
      }
      if (!activeApi) {
        res.writeHead(503, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({error: 'Zalo not connected'}));
        return;
      }
      const body = await readJson(req, 512 * 1024);
      const action = String(body.action || '').trim();
      const params = body.params && typeof body.params === 'object' ? body.params : {};
      const auditKind = String(params.kind || (params.group_id ? 'group' : (params.user_id ? 'direct' : ''))).trim();
      const auditThread = String(params.thread || params.group_id || params.user_id || (Array.isArray(params.thread_ids) ? params.thread_ids[0] : '') || '').trim();
      const newName = action === 'group_rename' ? String(params.name || '').trim() : (action === 'set_alias' ? String(params.alias || '').trim() : '');
      const logAudit = (status, summary) => {
        fetch(`http://127.0.0.1:${INBOX_PORT}/zca/audit`, {
          method: 'POST',
          redirect: 'error',
          signal: AbortSignal.timeout(3000),
          headers: {Authorization: `Bearer ${INBOX_INGRESS_TOKEN}`, 'Content-Type': 'application/json'},
          body: JSON.stringify({action, kind: auditKind, thread: auditThread, status, summary: String(summary || '').slice(0, 300), actor: 'dot', new_name: newName}),
        }).catch(() => {});
      };
      const RICH_SEND_ACTIONS = new Set([
        'send_link', 'send_sticker', 'send_card', 'send_voice', 'send_video', 'send_bank_card', 'forward'
      ]);
      const richFpText = String(params.msg || params.text || params.message || params.link || params.url || '').trim();
      if (RICH_SEND_ACTIONS.has(action) && ['direct', 'group'].includes(auditKind) && auditThread && richFpText) {
        trackDotSendFingerprint(auditKind, auditThread, richFpText);
      }
      try {
        const result = await handleZcaAction(activeApi, action, params);
        if (RICH_SEND_ACTIONS.has(action) && result && typeof result === 'object') {
          const candidates = [];
          const pushCand = (obj, fallbackThread) => {
            if (!obj || typeof obj !== 'object') return;
            const mid = String(obj.msgId ?? obj.message?.msgId ?? '').trim();
            const cmid = String(obj.cliMsgId ?? obj.message?.cliMsgId ?? '').trim();
            const th = String(obj.threadId ?? fallbackThread ?? auditThread ?? '').trim();
            if (mid) trackDotSentId(mid);
            if (cmid && cmid !== '0') trackDotSentId(cmid);
            if ((mid || cmid) && th) candidates.push({mid: mid || cmid, cmid, th});
          };
          pushCand(result, auditThread);
          if (Array.isArray(result.success)) {
            for (const s of result.success) pushCand(s, s?.threadId || auditThread);
          }
          const fmtMap = {
            send_link: 'text', send_sticker: 'sticker', send_card: 'unknown',
            send_voice: 'voice', send_video: 'video', send_bank_card: 'unknown', forward: 'text',
          };
          for (const c of candidates) {
            const fmt = fmtMap[action] || 'unknown';
            const bodyVal = fmt === 'text' ? (richFpText || `[${action}]`) : '';
            await ingestDotSentEvent({
              kind: auditKind === 'group' ? 'group' : 'direct',
              thread: c.th,
              eventId: c.mid,
              format: fmt,
              body: bodyVal,
              quoteEventId: '',
              attachmentMeta: {
                sent_by: 'dot',
                rich_action: action,
                cliMsgId: (c.cmid && c.cmid !== '0') ? c.cmid : undefined,
                link: params.link || params.url || undefined,
              },
            }).catch(() => {});
          }
        }
        logAudit('ok', newName ? `new_name=${newName}` : 'completed');
        res.writeHead(200, {'Content-Type': 'application/json'});
        res.end(JSON.stringify({ok: true, action, result}));
      } catch (e) {
        if (e?.name === 'ZcaInputError') {
          logAudit('rejected', e.message);
          res.writeHead(e.statusCode || 400, {'Content-Type': 'application/json'});
          res.end(JSON.stringify({error: e.message, action}));
          return;
        }
        logAudit('error', 'bridge_error');
        throw e;
      }
      return;
    }

    res.writeHead(404, {'Content-Type': 'application/json'});
    res.end(JSON.stringify({error: 'Not found'}));
  } catch (err) {
    res.writeHead(500, {'Content-Type': 'application/json'});
    res.end(JSON.stringify({error: 'Bridge operation failed'}));
  }
});

for (const sig of ['SIGINT', 'SIGTERM']) {
  process.on(sig, () => {
    clearQr();
    stopListener('disconnected', 'Shutdown');
    server.close(() => process.exit(0));
  });
}

server.listen(CONTROL_PORT, '127.0.0.1', () => {
  console.log(`zalo-bridge listening on http://127.0.0.1:${CONTROL_PORT}`);
  if (ZALO_ACCESS_ENABLED) tryRestoreSession();
});
