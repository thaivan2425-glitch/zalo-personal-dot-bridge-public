/**
 * Sync Engine v2 — Resilient, delta-smart, adaptive-batch, pausable Zalo history sync.
 *
 * Key upgrades over stock zca-js syncMessages():
 * 1. Per-conversation watermark store (sync-watermarks.json, auto-migrated from sync-checkpoint.json):
 *    - Skips conversations already synced up to conv.lastTs (0 ms).
 *    - Performs delta-only pulls (from: max_ts + 1) when an already-synced conversation has new messages.
 * 2. Adaptive batch sizing (10 -> 5 -> 2) with gentle pacing & automatic 1006/Busy recovery (up to 4 retries).
 * 3. Immediate per-batch SQLite flush (zero data loss if interrupted at any point).
 * 4. Instant Pause/Cancel support (preserving all completed watermarks for seamless resume).
 * 5. Live telemetry: speed (msgs/sec), ETA (seconds), skipped/delta counts, retry count.
 */
import fs from 'node:fs';
import path from 'node:path';
import {ThreadType} from 'zca-js';
import {decodeConversationChunk, decodeMessageChunk, SyncConversationType} from '../node_modules/zca-js/dist/sync/proto.js';
import {runSyncSession, SyncTaskPriority} from '../node_modules/zca-js/dist/sync/session.js';
import {loadZProto} from '../node_modules/zca-js/dist/sync/zproto.js';

const UNLIMITED = 2147483647;
const DEFAULT_BATCH_SIZE = 10;
const PACE_DELAY_MS = 1200;
const GID_DECRYPT_CHUNK = 50;

const sleep = ms => new Promise(r => setTimeout(r, ms));
const partitionOf = conv => `${conv.convType == SyncConversationType.Group ? 'group' : 'oneone'}/${conv.convId}`;

export function loadWatermarks(watermarksPath, legacyCheckpointPath) {
  try {
    if (fs.existsSync(watermarksPath)) {
      const d = JSON.parse(fs.readFileSync(watermarksPath, 'utf8'));
      if (d && d.version === 2 && d.partitions && typeof d.partitions === 'object') {
        return d;
      }
    }
  } catch {}

  const store = {version: 2, updated_at: null, partitions: {}};
  // Auto-migrate legacy sync-checkpoint.json so existing synced conversations are never repeated
  try {
    if (legacyCheckpointPath && fs.existsSync(legacyCheckpointPath)) {
      const leg = JSON.parse(fs.readFileSync(legacyCheckpointPath, 'utf8'));
      const legFrom = Number(leg?.from ?? 0);
      const legTs = leg?.updated_at ? Date.parse(leg.updated_at) : Date.now();
      for (const p of (leg?.done_partitions || [])) {
        store.partitions[String(p)] = {
          min_from: legFrom,
          max_ts: Number.isFinite(legTs) ? legTs : Date.now(),
          msg_count: 0,
          updated_at: leg?.updated_at || new Date().toISOString()
        };
      }
      if (Object.keys(store.partitions).length > 0) {
        saveWatermarks(watermarksPath, store);
      }
    }
  } catch {}
  return store;
}

export function saveWatermarks(watermarksPath, store) {
  try {
    store.updated_at = new Date().toISOString();
    fs.mkdirSync(path.dirname(watermarksPath), {recursive: true, mode: 0o700});
    const tmp = watermarksPath + '.tmp';
    fs.writeFileSync(tmp, JSON.stringify(store), {mode: 0o600});
    fs.renameSync(tmp, watermarksPath);
  } catch {}
}

export function resetWatermarks(watermarksPath, legacyCheckpointPath) {
  try { fs.rmSync(watermarksPath, {force: true}); } catch {}
  try { fs.rmSync(legacyCheckpointPath, {force: true}); } catch {}
}

async function resolveIds(api, noisedIds) {
  const resolved = new Map();
  const list = [...noisedIds].filter(Boolean);
  for (let i = 0; i < list.length; i += GID_DECRYPT_CHUNK) {
    try {
      const {data: ids} = await api.decryptGlobalID(list.slice(i, i + GID_DECRYPT_CHUNK));
      for (const [k, v] of Object.entries(ids || {})) {
        if (v) resolved.set(k, v);
      }
    } catch {}
  }
  return resolved;
}

export async function runResilientSync({
  getActiveApi,
  waitForReconnect,
  shouldCancel,
  fromTs,
  watermarksPath,
  legacyCheckpointPath,
  onBatchReady,
  onProgress,
  deviceName = 'VPS Dot Sync'
}) {
  const wmStore = loadWatermarks(watermarksPath, legacyCheckpointPath);
  const startClock = Date.now();

  let api = getActiveApi();
  if (!api) throw new Error('Zalo chưa kết nối.');
  let zproto = await loadZProto(api.getContext());
  let identityKey = zproto.generateKeyPair();
  let index = 0;

  const rebuildCrypto = async () => {
    const cur = getActiveApi();
    if (!cur) return false;
    api = cur;
    zproto = await loadZProto(api.getContext());
    identityKey = zproto.generateKeyPair();
    index = 0;
    return true;
  };

  const runSession = (request) => {
    const cur = getActiveApi();
    if (!cur) throw new Error('Listener disconnected');
    return runSyncSession(cur.getContext(), cur.listener, zproto, identityKey, {
      ...request,
      index: index++,
      deviceName,
      confirmTimeout: 180000,
      batchTimeout: 60000,
      onDeviceStatus: (status) => onProgress?.({type: 'device_status', status})
    });
  };

  // Step 1: Fetch conversation list (with Busy/1006 retry)
  let convResult = null;
  for (let attempt = 1; attempt <= 3; attempt++) {
    if (shouldCancel?.()) return {cancelled: true, totalConversations: 0, completedConvs: 0};
    try {
      console.log(`[sync-v2] requesting conversation list (attempt ${attempt}, fromTs=${fromTs})...`);
      convResult = await runSession({
        type: 'conversation',
        priority: SyncTaskPriority.High,
        queries: [{partition: '', from: fromTs, to: Number.MAX_SAFE_INTEGER, limit: UNLIMITED}]
      });
      break;
    } catch (err) {
      const msg = String(err?.message || '');
      if (attempt === 3 || /rejected|cancel|logout/i.test(msg)) throw err;
      const waitMs = /busy/i.test(msg) ? 10000 : 5000;
      onProgress?.({type: 'retry', reason: msg, wait_ms: waitMs});
      await sleep(waitMs);
      await waitForReconnect(20000);
      await rebuildCrypto();
    }
  }

  const protoConversations = new Map();
  for (const chunk of (convResult?.chunks || [])) {
    for (const conv of decodeConversationChunk(chunk).conversations) {
      const p = partitionOf(conv);
      const prev = protoConversations.get(p);
      if (!prev || conv.lastTs > prev.lastTs) protoConversations.set(p, conv);
    }
  }

  // Sort newest conversations first
  const allEntries = [...protoConversations.entries()].sort((a, b) => b[1].lastTs - a[1].lastTs);
  const totalConversations = allEntries.length;

  // Plan per-conversation queries using watermarks (skip up-to-date, delta-only for updated, full for new)
  const todo = [];
  let skippedUpToDate = 0;
  let deltaCount = 0;
  for (const [part, conv] of allEntries) {
    const wm = wmStore.partitions[part];
    if (wm && wm.min_from <= fromTs) {
      if (conv.lastTs <= wm.max_ts) {
        skippedUpToDate++;
        continue;
      }
      // Delta-only pull!
      deltaCount++;
      todo.push({partition: part, conv, queryFrom: wm.max_ts + 1, isDelta: true});
    } else {
      todo.push({partition: part, conv, queryFrom: fromTs, isDelta: false});
    }
  }

  console.log(`[sync-v2] total=${totalConversations}, skipped_up_to_date=${skippedUpToDate}, delta=${deltaCount}, full_todo=${todo.length - deltaCount}`);
  onProgress?.({
    type: 'conversations',
    total: totalConversations,
    already_done: skippedUpToDate,
    skipped_up_to_date: skippedUpToDate,
    delta_conversations: deltaCount
  });

  let completedConvs = skippedUpToDate;
  let sessionProcessedConvs = 0;
  let totalMsgsReceived = 0;
  let totalErrors = (convResult?.errors || []).length;
  let totalRetries = 0;
  let batchSize = DEFAULT_BATCH_SIZE;
  let cursor = 0;
  const syncBodyStart = Date.now();

  while (cursor < todo.length) {
    if (shouldCancel?.()) {
      return {cancelled: true, totalConversations, completedConvs, totalMsgsReceived, totalErrors};
    }

    let curBatchSize = Math.min(batchSize, todo.length - cursor);
    let slice = todo.slice(cursor, cursor + curBatchSize);
    let batchResp = null;

    for (let attempt = 1; attempt <= 4; attempt++) {
      if (shouldCancel?.()) {
        return {cancelled: true, totalConversations, completedConvs, totalMsgsReceived, totalErrors};
      }
      const queries = slice.map(item => ({
        partition: item.partition,
        from: item.queryFrom,
        to: item.conv.lastTs,
        limit: UNLIMITED
      }));
      try {
        if (!getActiveApi()) {
          const ok = await waitForReconnect(25000);
          if (!ok) throw new Error('Zalo chưa tự kết nối lại được sau khi rớt mạng.');
          await rebuildCrypto();
        }
        batchResp = await runSession({
          type: 'message',
          priority: SyncTaskPriority.Low,
          queries
        });
        // Gradually recover batch size back up to 10 on clean success
        if (batchSize < DEFAULT_BATCH_SIZE) batchSize = Math.min(DEFAULT_BATCH_SIZE, batchSize + 2);
        break;
      } catch (err) {
        const msg = String(err?.message || '');
        if (/rejected|logout/i.test(msg)) throw err;
        totalRetries++;
        // Shrink batch size on 1006 / timeout so mega-conversations succeed reliably
        if (curBatchSize > 2) {
          curBatchSize = Math.max(2, Math.floor(curBatchSize / 2));
          batchSize = curBatchSize;
          slice = todo.slice(cursor, cursor + curBatchSize);
        }
        if (attempt === 4) {
          totalErrors++;
          console.error(`[sync-v2] batch at cursor=${cursor} failed after 4 attempts: ${msg}`);
          break;
        }
        const waitMs = /busy/i.test(msg) ? 10000 : 4500;
        onProgress?.({type: 'retry', reason: msg, wait_ms: waitMs, retries: totalRetries, batch_size: curBatchSize});
        await sleep(waitMs);
        await waitForReconnect(25000);
        await rebuildCrypto();
      }
    }

    if (batchResp) {
      totalErrors += (batchResp.errors || []).length;
      const protoMessages = new Map();
      for (const chunk of batchResp.chunks) {
        for (const part of decodeMessageChunk(chunk).partitions) {
          let map = protoMessages.get(part.id);
          if (!map) protoMessages.set(part.id, (map = new Map()));
          for (const m of part.messages) {
            const k = m.globalId !== '0' ? m.globalId : `c${m.clientId}`;
            map.set(k, m);
          }
        }
      }

      const noisedIds = new Set();
      for (const item of slice) noisedIds.add(item.conv.convId);
      for (const msgs of protoMessages.values()) {
        for (const m of msgs.values()) {
          if (m.senderId) noisedIds.add(m.senderId);
        }
      }
      const curApi = getActiveApi();
      const idMap = curApi ? await resolveIds(curApi, noisedIds) : new Map();

      const batchConversations = [];
      for (const item of slice) {
        const msgs = [...(protoMessages.get(item.partition)?.values() || [])]
          .sort((a, b) => a.timestamp - b.timestamp)
          .map(m => ({
            msgId: m.globalId,
            cliMsgId: m.clientId,
            uidFrom: idMap.get(m.senderId) ?? null,
            ts: m.timestamp,
            msgType: m.msgType,
            status: m.msgStatus,
            content: m.content,
            meta: m.meta
          }));
        totalMsgsReceived += msgs.length;
        batchConversations.push({
          threadId: idMap.get(item.conv.convId) ?? null,
          type: item.conv.convType == SyncConversationType.Group ? ThreadType.Group : ThreadType.User,
          partition: item.partition,
          messages: msgs
        });

        // Update per-conversation watermark
        const prevWm = wmStore.partitions[item.partition];
        wmStore.partitions[item.partition] = {
          min_from: prevWm ? Math.min(prevWm.min_from, fromTs) : fromTs,
          max_ts: Math.max(prevWm?.max_ts || 0, item.conv.lastTs || 0),
          msg_count: (prevWm?.msg_count || 0) + msgs.length,
          updated_at: new Date().toISOString()
        };
      }

      // Immediately flush to SQLite + persist watermark!
      await onBatchReady(batchConversations);
      saveWatermarks(watermarksPath, wmStore);
    }

    cursor += slice.length;
    completedConvs = Math.min(completedConvs + slice.length, totalConversations);
    sessionProcessedConvs += slice.length;

    const elapsedSec = Math.max((Date.now() - syncBodyStart) / 1000, 0.5);
    const speedMsgsPerSec = Math.round(totalMsgsReceived / elapsedSec);
    const convsPerSec = sessionProcessedConvs / elapsedSec;
    const remainingConvs = Math.max(todo.length - cursor, 0);
    const etaSeconds = convsPerSec > 0 ? Math.round(remainingConvs / convsPerSec) : null;

    onProgress?.({
      type: 'messages',
      conversations: completedConvs,
      totalConversations,
      messages: totalMsgsReceived,
      errors: totalErrors,
      retries: totalRetries,
      batch_size: curBatchSize,
      speed_msgs_per_sec: speedMsgsPerSec,
      eta_seconds: etaSeconds,
      skipped_up_to_date: skippedUpToDate,
      delta_conversations: deltaCount
    });

    if (cursor < todo.length && !shouldCancel?.()) {
      await sleep(PACE_DELAY_MS);
    }
  }

  return {
    cancelled: false,
    totalConversations,
    completedConvs,
    totalMsgsReceived,
    totalErrors,
    elapsedSec: Math.round((Date.now() - startClock) / 1000)
  };
}
