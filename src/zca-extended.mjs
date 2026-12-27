/**
 * Full zca-js 2.4.0 allowlisted dispatchers for Zalo Personal Bridge.
 * - handleZcaRead(api, action, params): 66 strictly read-only operations.
 * - handleZcaAction(api, action, params): 93 write/mutation/presence operations
 *   (caller MUST enforce isSendEnabled() kill switch).
 *
 * Security invariants:
 * - Session-secret internals (getCookie, getContext, login, loginQR, listen, custom)
 *   are NEVER exposed over HTTP/MCP.
 * - Hidden conversation PIN is always redacted in read responses.
 * - Sensitive actions require confirm=true.
 * - Irreversible/high-impact actions require BOTH confirm=true AND exact danger_confirm token.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  ThreadType,
  ReminderRepeatMode,
  MuteDuration,
  MuteAction,
  ChatTTL,
  AutoReplyScope,
  DestType,
  ReportReason,
  UpdateLangAvailableLanguages,
  UpdateSettingsType,
} from 'zca-js';

class ZcaInputError extends Error {
  constructor(message, status = 400) {
    super(message);
    this.name = 'ZcaInputError';
    this.statusCode = status;
  }
}

function reqStr(params, key, altKey) {
  const val = params?.[key] ?? (altKey ? params?.[altKey] : undefined);
  const s = String(val ?? '').trim();
  if (!s) throw new ZcaInputError(`Missing required parameter: ${key}`);
  return s;
}

function reqStrOrList(params, key, altKey) {
  const val = params?.[key] ?? (altKey ? params?.[altKey] : undefined);
  if (Array.isArray(val)) {
    const arr = val.map((x) => String(x ?? '').trim()).filter(Boolean);
    if (!arr.length) throw new ZcaInputError(`Missing required parameter: ${key}`);
    return arr;
  }
  const s = String(val ?? '').trim();
  if (!s) throw new ZcaInputError(`Missing required parameter: ${key}`);
  return s;
}

function reqList(params, key, altKey) {
  const v = reqStrOrList(params, key, altKey);
  return Array.isArray(v) ? v : [v];
}

function reqConfirm(params, action, dangerToken = null) {
  if (params?.confirm !== true) {
    throw new ZcaInputError(
      `Action '${action}' is sensitive/destructive and requires confirm=true after explicit user approval.`
    );
  }
  if (dangerToken && String(params?.danger_confirm || '').trim() !== dangerToken) {
    throw new ZcaInputError(
      `Action '${action}' is irreversible/high-risk and requires BOTH confirm=true AND danger_confirm="${dangerToken}".`
    );
  }
}

function toThreadType(kind) {
  const k = String(kind ?? 'direct').trim().toLowerCase();
  if (k === 'group' || k === '1') return ThreadType.Group;
  return ThreadType.User;
}

function toReminderRepeat(val) {
  if (val === undefined || val === null || val === '') return undefined;
  if (typeof val === 'number') return val;
  const map = {
    none: ReminderRepeatMode.None,
    daily: ReminderRepeatMode.Daily,
    weekly: ReminderRepeatMode.Weekly,
    monthly: ReminderRepeatMode.Monthly,
  };
  const key = String(val).trim().toLowerCase();
  if (key in map) return map[key];
  const n = Number(val);
  if (!Number.isNaN(n)) return n;
  throw new ZcaInputError(`Invalid repeat mode: ${val} (use none|daily|weekly|monthly)`);
}

function toMuteParams(params) {
  const actRaw = String(params?.mute_action ?? params?.mode ?? (params?.muted === false ? 'unmute' : 'mute'))
    .trim()
    .toLowerCase();
  const action = actRaw === 'unmute' || actRaw === '3' ? MuteAction.UNMUTE : MuteAction.MUTE;
  if (action === MuteAction.UNMUTE) return {action: MuteAction.UNMUTE};
  const durRaw = params?.duration;
  let duration = MuteDuration.FOREVER;
  if (durRaw !== undefined && durRaw !== null && durRaw !== '') {
    const key = String(durRaw).trim().toLowerCase();
    if (key === '1h' || key === 'one_hour') duration = MuteDuration.ONE_HOUR;
    else if (key === '4h' || key === 'four_hours') duration = MuteDuration.FOUR_HOURS;
    else if (key === 'forever' || key === '-1') duration = MuteDuration.FOREVER;
    else if (key === 'until8am' || key === 'until_8am') duration = MuteDuration.UNTIL_8AM;
    else {
      const n = Number(durRaw);
      if (Number.isNaN(n)) throw new ZcaInputError(`Invalid mute duration: ${durRaw}`);
      duration = n;
    }
  }
  return {action, duration};
}

function toChatTTL(val) {
  if (typeof val === 'number') return val;
  const key = String(val ?? 'off').trim().toLowerCase();
  const map = {
    off: ChatTTL.NO_DELETE,
    no_delete: ChatTTL.NO_DELETE,
    '0': ChatTTL.NO_DELETE,
    '1d': ChatTTL.ONE_DAY,
    one_day: ChatTTL.ONE_DAY,
    '7d': ChatTTL.SEVEN_DAYS,
    seven_days: ChatTTL.SEVEN_DAYS,
    '14d': ChatTTL.FOURTEEN_DAYS,
    fourteen_days: ChatTTL.FOURTEEN_DAYS,
  };
  if (key in map) return map[key];
  const n = Number(val);
  if (!Number.isNaN(n)) return n;
  throw new ZcaInputError(`Invalid ttl: ${val} (use off|1d|7d|14d)`);
}

function toAutoReplyScope(val) {
  if (typeof val === 'number') return val;
  const key = String(val ?? 'everyone').trim().toLowerCase();
  const map = {
    everyone: AutoReplyScope.Everyone,
    stranger: AutoReplyScope.Stranger,
    specific_friends: AutoReplyScope.SpecificFriends,
    specificfriends: AutoReplyScope.SpecificFriends,
    friends_except: AutoReplyScope.FriendsExcept,
    friendsexcept: AutoReplyScope.FriendsExcept,
  };
  if (key in map) return map[key];
  const n = Number(val);
  if (!Number.isNaN(n)) return n;
  throw new ZcaInputError(`Invalid auto_reply scope: ${val}`);
}

function toReportOptions(params) {
  const raw = String(params?.reason ?? 'other').trim().toLowerCase();
  const map = {
    sensitive: ReportReason.Sensitive,
    '1': ReportReason.Sensitive,
    annoy: ReportReason.Annoy,
    spam: ReportReason.Annoy,
    '2': ReportReason.Annoy,
    fraud: ReportReason.Fraud,
    '3': ReportReason.Fraud,
    other: ReportReason.Other,
    '0': ReportReason.Other,
  };
  if (!(raw in map)) throw new ZcaInputError(`Invalid report reason: ${raw} (use sensitive|annoy|fraud|other)`);
  const reason = map[raw];
  if (reason === ReportReason.Other) {
    return {reason, content: reqStr(params, 'content', 'message')};
  }
  return {reason};
}

function toSettingType(val) {
  const s = String(val ?? '').trim();
  const valid = new Set(Object.values(UpdateSettingsType));
  if (valid.has(s)) return s;
  const byKey = UpdateSettingsType[s];
  if (byKey) return byKey;
  throw new ZcaInputError(`Invalid setting_type: ${s}. Allowed: ${[...valid].join(', ')}`);
}

function parseEpochMs(val) {
  if (val === undefined || val === null || val === '') return undefined;
  if (typeof val === 'number') return val < 1e12 ? Math.round(val * 1000) : Math.round(val);
  const s = String(val).trim();
  if (/^\d+$/.test(s)) {
    const n = Number(s);
    return n < 1e12 ? n * 1000 : n;
  }
  const parsed = Date.parse(s);
  if (Number.isNaN(parsed)) throw new ZcaInputError(`Invalid timestamp: ${val}`);
  return parsed;
}

function assertMethod(api, methodName) {
  if (!api || typeof api[methodName] !== 'function') {
    throw new ZcaInputError(`zca-js method '${methodName}' is unavailable in current runtime`, 501);
  }
}

async function withTempAttachment(params, fn) {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'zca-att-'));
  try {
    const safeName = String(params.filename || 'upload.jpg').replace(/[^a-zA-Z0-9._-]/g, '_').slice(0, 100) || 'upload.jpg';
    const filePath = path.join(tmpDir, safeName);
    if (params.data_base64) {
      const buf = Buffer.from(String(params.data_base64), 'base64');
      if (!buf.length || buf.length > 20 * 1024 * 1024) {
        throw new ZcaInputError('data_base64 must be between 1 byte and 20MB');
      }
      fs.writeFileSync(filePath, buf);
    } else if (params.file_url) {
      const u = new URL(String(params.file_url));
      if (u.protocol !== 'https:') throw new ZcaInputError('file_url must use https://');
      const r = await fetch(u.toString(), {signal: AbortSignal.timeout(20000)});
      if (!r.ok) throw new ZcaInputError(`Failed to download file_url: HTTP ${r.status}`, 502);
      const buf = Buffer.from(await r.arrayBuffer());
      if (!buf.length || buf.length > 20 * 1024 * 1024) {
        throw new ZcaInputError('Downloaded file must be between 1 byte and 20MB');
      }
      fs.writeFileSync(filePath, buf);
    } else {
      throw new ZcaInputError('Provide data_base64 or https file_url');
    }
    return await fn(filePath);
  } finally {
    fs.rmSync(tmpDir, {recursive: true, force: true});
  }
}

export const ZCA_READ_ACTIONS = new Set([
  // User & Account (19)
  'find_by_phone', 'find_by_phones', 'find_by_username', 'user_info', 'extra_friend_info',
  'last_online', 'friend_onlines', 'alias_list', 'close_friends', 'account_info',
  'biz_account', 'devices', 'qr', 'related_groups',
  'full_avatar', 'avatar_urls', 'avatar_list', 'encrypt_global_id', 'decrypt_global_id',
  // Group inspection & cloud history (11)
  'group_info', 'extra_group_info', 'members_info', 'pending_members', 'blocked_members',
  'link_info', 'link_detail', 'invite_boxes', 'invite_box_info', 'chat_history', 'cloud_messages',
  // Boards, Reminders, Polls (6)
  'list_board', 'friend_board', 'list_reminders', 'get_reminder', 'reminder_responses', 'get_poll',
  // Chat org, labels, stickers, Giphy, links, business (30)
  'labels', 'pinned', 'muted', 'archived', 'hidden', 'auto_delete',
  'sent_friend_requests', 'friend_recommendations', 'friend_request_status',
  'quick_messages', 'auto_replies', 'catalogs', 'products', 'banks', 'bank_accounts',
  'parse_link', 'scan_url',
  'stickers', 'search_stickers', 'sticker_detail', 'sticker_categories',
  'sticker_category_detail', 'sticker_category_info', 'sticker_keywords',
  'tenor_sticker_mapping', 'search_gif', 'giphy_categories', 'giphy_dictionaries', 'giphy_trending',
  'settings',
]);

export const ZCA_ACTION_NAMES = new Set([
  // Rich Send & Message Interaction (15)
  'forward', 'send_link', 'send_card', 'send_sticker', 'send_voice', 'send_video', 'send_bank_card',
  'delete_message', 'typing', 'mark_seen', 'mark_delivered', 'mark_unread', 'unmark_unread',
  'upload_attachment', 'send_report',
  // Reminders (3)
  'reminder_create', 'reminder_edit', 'reminder_remove',
  // Polls & Notes (7)
  'poll_create', 'poll_add_options', 'poll_vote', 'poll_lock', 'poll_share', 'note_create', 'note_edit',
  // Chat Organization (15)
  'set_alias', 'remove_alias', 'set_mute', 'set_pinned', 'set_archived', 'set_auto_delete',
  'set_hidden', 'delete_chat', 'update_labels',
  'quick_message_add', 'quick_message_update', 'quick_message_remove',
  'auto_reply_create', 'auto_reply_update', 'auto_reply_delete',
  // Friends (8)
  'friend_send_request', 'friend_accept', 'friend_reject', 'friend_undo_request',
  'friend_block', 'friend_unblock', 'friend_remove', 'friend_block_view_feed',
  // Groups (21)
  'group_create', 'group_rename', 'group_change_avatar', 'group_add_members', 'group_remove_members',
  'group_invite_to_groups', 'group_add_deputy', 'group_remove_deputy', 'group_update_settings',
  'group_enable_link', 'group_disable_link', 'group_join_link',
  'group_join_invite_box', 'group_delete_invite_box', 'group_review_pending',
  'group_block_member', 'group_unblock_member', 'group_leave',
  'group_upgrade_community', 'group_change_owner', 'group_disperse',
  // Business (11)
  'catalog_register', 'catalog_create', 'catalog_update', 'catalog_delete',
  'product_upload_photo', 'product_create', 'product_update', 'product_delete',
  'bank_account_create', 'bank_account_update', 'bank_account_delete',
  // Account & Profile & Settings & Presence (13)
  'account_update_bio', 'account_update_profile', 'account_change_avatar',
  'account_reuse_avatar', 'account_delete_avatar', 'account_update_settings',
  'account_update_lang', 'account_active_status', 'account_keep_alive', 'account_lost_focus',
  'account_update_hidden_pin', 'account_reset_hidden_pin', 'account_logout',
]);

export async function handleZcaRead(api, action, params = {}) {
  const act = String(action || '').trim();
  if (!ZCA_READ_ACTIONS.has(act)) {
    throw new ZcaInputError(`Unknown read action: ${act}`);
  }

  switch (act) {
    // --- User & Account ---
    case 'find_by_phone':
      assertMethod(api, 'findUser');
      return await api.findUser(reqStr(params, 'phone', 'phoneNumber'));
    case 'find_by_phones':
      assertMethod(api, 'getMultiUsersByPhones');
      return await api.getMultiUsersByPhones(reqList(params, 'phones', 'phoneNumbers'));
    case 'find_by_username':
      assertMethod(api, 'findUserByUsername');
      return await api.findUserByUsername(reqStr(params, 'username'));
    case 'user_info':
      assertMethod(api, 'getUserInfo');
      return await api.getUserInfo(reqStrOrList(params, 'user_ids', 'user_id'));
    case 'extra_friend_info':
      assertMethod(api, 'getExtraFriendInfo');
      return await api.getExtraFriendInfo(reqStrOrList(params, 'user_ids', 'user_id'));
    case 'last_online':
      assertMethod(api, 'lastOnline');
      return await api.lastOnline(reqStr(params, 'user_id', 'uid'));
    case 'friend_onlines': {
      assertMethod(api, 'getFriendOnlines');
      try {
        return await api.getFriendOnlines();
      } catch (err) {
        if (String(err?.message || '').includes('404')) {
          return {
            deprecated_upstream: true,
            status: 404,
            hint: "Zalo server deprecated /api/social/friend/onlines (404); use action='last_online' with user_id instead.",
          };
        }
        throw err;
      }
    }
    case 'alias_list':
      assertMethod(api, 'getAliasList');
      return await api.getAliasList(
        Math.min(Math.max(Number(params.count || 100), 1), 500),
        Math.max(Number(params.page || 1), 1)
      );
    case 'close_friends': {
      assertMethod(api, 'getCloseFriends');
      try {
        return await api.getCloseFriends();
      } catch (err) {
        if (String(err?.message || '').includes('404')) {
          return {
            deprecated_upstream: true,
            status: 404,
            friends: [],
            hint: "Zalo server deprecated /api/social/friend/getclosedfriends (404); use zalo_list_threads, thread_profiles, or alias_list instead.",
          };
        }
        throw err;
      }
    }
    case 'account_info':
      assertMethod(api, 'fetchAccountInfo');
      return await api.fetchAccountInfo();
    case 'biz_account':
      assertMethod(api, 'getBizAccount');
      return await api.getBizAccount(String(params.user_id || params.uid || api.getOwnId()).trim());
    case 'devices':
      assertMethod(api, 'getListDevice');
      return await api.getListDevice();
    case 'qr':
      assertMethod(api, 'getQR');
      return await api.getQR(params.user_ids || params.user_id || api.getOwnId());
    case 'related_groups':
      assertMethod(api, 'getRelatedFriendGroup');
      return await api.getRelatedFriendGroup(reqStrOrList(params, 'user_ids', 'user_id'));
    case 'full_avatar':
      assertMethod(api, 'getFullAvatar');
      return await api.getFullAvatar(reqStr(params, 'user_id', 'uid'));
    case 'avatar_urls':
      assertMethod(api, 'getAvatarUrlProfile');
      return await api.getAvatarUrlProfile(reqStrOrList(params, 'user_ids', 'user_id'));
    case 'avatar_list':
      assertMethod(api, 'getAvatarList');
      return await api.getAvatarList(
        Math.min(Math.max(Number(params.count || 20), 1), 100),
        Math.max(Number(params.page || 1), 1)
      );
    case 'encrypt_global_id':
      assertMethod(api, 'encryptGlobalID');
      return await api.encryptGlobalID(reqStrOrList(params, 'user_ids', 'user_id'));
    case 'decrypt_global_id':
      assertMethod(api, 'decryptGlobalID');
      return await api.decryptGlobalID(reqStrOrList(params, 'global_ids', 'global_id'));

    // --- Group inspection & cloud history ---
    case 'group_info':
      assertMethod(api, 'getGroupInfo');
      return await api.getGroupInfo(reqStrOrList(params, 'group_ids', 'group_id'));
    case 'extra_group_info':
      assertMethod(api, 'getExtraGroupInfo');
      return await api.getExtraGroupInfo(reqStrOrList(params, 'group_ids', 'group_id'));
    case 'members_info': {
      assertMethod(api, 'getGroupMembersInfo');
      let ids = params.member_ids || params.user_ids;
      if (!ids && params.group_id) {
        assertMethod(api, 'getGroupInfo');
        const gRes = await api.getGroupInfo([String(params.group_id).trim()]);
        const g = gRes?.gridInfoMap?.[String(params.group_id).trim()];
        const rawMem = Array.isArray(g?.memVerList) ? g.memVerList : [];
        const limit = Math.min(Math.max(Number(params.limit || 100), 1), 300);
        ids = rawMem.map((x) => String(x).split('_')[0]).filter(Boolean).slice(0, limit);
        if (!ids.length) return {group_id: String(params.group_id), total_members: 0, profiles: {}};
      }
      if (!ids) throw new ZcaInputError('Provide member_ids or group_id');
      const arr = Array.isArray(ids) ? ids.map(String) : [String(ids)];
      const profiles = {};
      for (let i = 0; i < arr.length; i += 50) {
        const r = await api.getGroupMembersInfo(arr.slice(i, i + 50));
        Object.assign(profiles, r?.profiles || {});
      }
      return {count: Object.keys(profiles).length, profiles};
    }
    case 'pending_members':
      assertMethod(api, 'getPendingGroupMembers');
      return await api.getPendingGroupMembers(reqStr(params, 'group_id'));
    case 'blocked_members':
      assertMethod(api, 'getGroupBlockedMember');
      return await api.getGroupBlockedMember(
        {page: Math.max(Number(params.page || 1), 1), count: Math.min(Math.max(Number(params.count || 50), 1), 100)},
        reqStr(params, 'group_id')
      );
    case 'link_info':
      assertMethod(api, 'getGroupLinkInfo');
      return await api.getGroupLinkInfo({link: reqStr(params, 'link'), memberPage: Math.max(Number(params.page || 1), 1)});
    case 'link_detail':
      assertMethod(api, 'getGroupLinkDetail');
      return await api.getGroupLinkDetail(reqStr(params, 'group_id'));
    case 'invite_boxes':
      assertMethod(api, 'getGroupInviteBoxList');
      return await api.getGroupInviteBoxList({
        page: Math.max(Number(params.page || 1), 1),
        invPerPage: Math.min(Math.max(Number(params.count || 20), 1), 50),
      });
    case 'invite_box_info':
      assertMethod(api, 'getGroupInviteBoxInfo');
      return await api.getGroupInviteBoxInfo({
        groupId: reqStr(params, 'group_id'),
        mpage: Math.max(Number(params.page || 1), 1),
        mcount: Math.min(Math.max(Number(params.count || 20), 1), 50),
      });
    case 'chat_history': {
      assertMethod(api, 'getGroupChatHistory');
      const gid = reqStr(params, 'group_id', 'thread');
      const cnt = Math.min(Math.max(Number(params.count || 20), 1), 100);
      try {
        return await api.getGroupChatHistory(gid, cnt);
      } catch (err) {
        if (String(err?.message || '').includes('404')) {
          let cloud = null;
          if (typeof api.getCloudMessage === 'function') {
            try {
              const raw = await api.getCloudMessage(gid, undefined, {});
              if (raw && Array.isArray(raw.groupMsgs)) {
                cloud = {...raw, groupMsgs: raw.groupMsgs.slice(0, cnt)};
              } else {
                cloud = raw;
              }
            } catch (_) {
              cloud = null;
            }
          }
          return {
            deprecated_upstream: true,
            status: 404,
            fallback_used: cloud ? 'cloud_messages' : null,
            groupMsgs: cloud?.groupMsgs || [],
            cloud_result: cloud,
            hint: "Zalo server removed /api/group/history (404); fell back to getCloudMessage. For full local history, prefer zalo_get_thread_context.",
          };
        }
        throw err;
      }
    }
    case 'cloud_messages': {
      assertMethod(api, 'getCloudMessage');
      const gid = reqStr(params, 'group_id', 'thread');
      const opts = {};
      if (params.is_old !== undefined) opts.isOld = Boolean(params.is_old);
      if (params.is_oa !== undefined) opts.isOA = Boolean(params.is_oa);
      return params.last_msg_id
        ? await api.getCloudMessage(gid, String(params.last_msg_id), opts)
        : await api.getCloudMessage(gid, undefined, opts);
    }

    // --- Board, Reminders, Polls ---
    case 'list_board':
      assertMethod(api, 'getListBoard');
      return await api.getListBoard(
        {page: Math.max(Number(params.page || 1), 1), count: Math.min(Math.max(Number(params.count || 20), 1), 50)},
        reqStr(params, 'group_id', 'thread')
      );
    case 'friend_board':
      assertMethod(api, 'getFriendBoardList');
      return await api.getFriendBoardList(reqStr(params, 'thread', 'user_id'));
    case 'list_reminders': {
      assertMethod(api, 'getListReminder');
      const count = Math.min(Math.max(Number(params.count || 20), 1), 50);
      try {
        const res = await api.getListReminder(
          {page: Math.max(Number(params.page || 1), 1), count},
          reqStr(params, 'thread', 'group_id'),
          toThreadType(params.kind)
        );
        return Array.isArray(res) ? res.slice(0, count) : (res || []);
      } catch (err) {
        if (err?.code === -1 || String(err?.message || '').toLowerCase() === 'null') {
          return [];
        }
        throw err;
      }
    }
    case 'get_reminder': {
      assertMethod(api, 'getReminder');
      const rid = reqStr(params, 'reminder_id');
      try {
        return await api.getReminder(rid);
      } catch (err) {
        if (err?.code === -1 || String(err?.message || '').toLowerCase() === 'null') {
          return {
            found: false,
            reminder_id: rid,
            note: "Not found in group_board (removed or direct 1-1 reminder); use action='list_reminders' with kind and thread to verify.",
          };
        }
        throw err;
      }
    }
    case 'reminder_responses': {
      assertMethod(api, 'getReminderResponses');
      const rid = reqStr(params, 'reminder_id');
      try {
        return await api.getReminderResponses(rid);
      } catch (err) {
        if (err?.code === -1 || String(err?.message || '').toLowerCase() === 'null') {
          return {found: false, reminder_id: rid, responses: []};
        }
        throw err;
      }
    }
    case 'get_poll': {
      assertMethod(api, 'getPollDetail');
      const pid = Number(params.poll_id);
      if (!pid || Number.isNaN(pid)) throw new ZcaInputError('Missing or invalid poll_id');
      return await api.getPollDetail(pid);
    }

    // --- Chat org, labels, stickers, Giphy, links, business ---
    case 'labels':
      assertMethod(api, 'getLabels');
      return await api.getLabels();
    case 'pinned':
      assertMethod(api, 'getPinConversations');
      return await api.getPinConversations();
    case 'muted':
      assertMethod(api, 'getMute');
      return await api.getMute();
    case 'archived':
      assertMethod(api, 'getArchivedChatList');
      return await api.getArchivedChatList();
    case 'hidden': {
      assertMethod(api, 'getHiddenConversations');
      const res = await api.getHiddenConversations();
      if (res && typeof res === 'object' && 'pin' in res) {
        return {threads: res.threads || [], has_pin: Boolean(res.pin)};
      }
      return res;
    }
    case 'auto_delete':
      assertMethod(api, 'getAutoDeleteChat');
      return await api.getAutoDeleteChat();
    case 'sent_friend_requests':
      assertMethod(api, 'getSentFriendRequest');
      return await api.getSentFriendRequest();
    case 'friend_recommendations':
      assertMethod(api, 'getFriendRecommendations');
      return await api.getFriendRecommendations();
    case 'friend_request_status':
      assertMethod(api, 'getFriendRequestStatus');
      return await api.getFriendRequestStatus(reqStr(params, 'user_id', 'uid'));
    case 'quick_messages':
      assertMethod(api, 'getQuickMessageList');
      return await api.getQuickMessageList();
    case 'auto_replies':
      assertMethod(api, 'getAutoReplyList');
      return await api.getAutoReplyList();
    case 'catalogs':
      assertMethod(api, 'getCatalogList');
      return await api.getCatalogList({
        limit: Math.min(Math.max(Number(params.limit || 20), 1), 100),
        page: Math.max(Number(params.page || 0), 0),
      });
    case 'products':
      assertMethod(api, 'getProductCatalogList');
      return await api.getProductCatalogList({
        catalogId: reqStr(params, 'catalog_id'),
        limit: Math.min(Math.max(Number(params.limit || 50), 1), 100),
        page: Math.max(Number(params.page || 0), 0),
      });
    case 'banks':
      assertMethod(api, 'getListBank');
      return await api.getListBank();
    case 'bank_accounts':
      assertMethod(api, 'getListBankAccount');
      return await api.getListBankAccount(
        Math.max(Number(params.page || 1), 1),
        Math.min(Math.max(Number(params.limit || 20), 1), 100)
      );
    case 'parse_link':
      assertMethod(api, 'parseLink');
      return await api.parseLink(reqStr(params, 'link', 'url'));
    case 'scan_url':
      assertMethod(api, 'scanURL');
      return await api.scanURL(reqStr(params, 'link', 'url'));
    case 'stickers':
      assertMethod(api, 'getStickers');
      return await api.getStickers(reqStr(params, 'keyword', 'query'));
    case 'search_stickers':
      assertMethod(api, 'searchSticker');
      return await api.searchSticker(reqStr(params, 'keyword', 'query'), Math.min(Math.max(Number(params.limit || 20), 1), 50));
    case 'sticker_detail': {
      assertMethod(api, 'getStickersDetail');
      const raw = params.sticker_ids ?? params.sticker_id;
      if (raw === undefined || raw === null) throw new ZcaInputError('Missing sticker_ids or sticker_id');
      return await api.getStickersDetail(Array.isArray(raw) ? raw.map(Number) : Number(raw));
    }
    case 'sticker_categories':
      assertMethod(api, 'getStickerCategories');
      return await api.getStickerCategories();
    case 'sticker_category_detail':
      assertMethod(api, 'getStickerCategoryDetail');
      return await api.getStickerCategoryDetail(Number(reqStr(params, 'cate_id', 'category_id')));
    case 'sticker_category_info':
      assertMethod(api, 'getStickerCategoryInfo');
      return await api.getStickerCategoryInfo(Number(reqStr(params, 'category_id', 'cate_id')));
    case 'sticker_keywords':
      assertMethod(api, 'getStickerSuggestedKeywords');
      return await api.getStickerSuggestedKeywords();
    case 'tenor_sticker_mapping':
      assertMethod(api, 'getTenorStickerMapping');
      return await api.getTenorStickerMapping();
    case 'search_gif': {
      assertMethod(api, 'searchGiphyGif');
      const lim = Math.min(Math.max(Number(params.limit || 20), 1), 50);
      const r = await api.searchGiphyGif(reqStr(params, 'keyword', 'query'), Math.max(Number(params.offset || 0), 0), lim);
      if (r && Array.isArray(r.data_list)) r.data_list = r.data_list.slice(0, lim);
      return r;
    }
    case 'giphy_categories': {
      assertMethod(api, 'getGiphyCategories');
      const lim = Math.min(Math.max(Number(params.limit || 20), 1), 50);
      const r = await api.getGiphyCategories(Math.max(Number(params.offset || 0), 0), lim);
      if (r && Array.isArray(r.data_list)) r.data_list = r.data_list.slice(0, lim);
      return r;
    }
    case 'giphy_dictionaries': {
      assertMethod(api, 'getGiphyGifDictionaries');
      const lim = Math.min(Math.max(Number(params.limit || 20), 1), 50);
      const r = await api.getGiphyGifDictionaries(Math.max(Number(params.offset || 0), 0), lim);
      if (r && Array.isArray(r.data_list)) r.data_list = r.data_list.slice(0, lim);
      return r;
    }
    case 'giphy_trending': {
      assertMethod(api, 'getGiphyGifTrending');
      const lim = Math.min(Math.max(Number(params.limit || 20), 1), 50);
      const r = await api.getGiphyGifTrending(Math.max(Number(params.offset || 0), 0), lim);
      if (r && Array.isArray(r.data_list)) r.data_list = r.data_list.slice(0, lim);
      return r;
    }
    case 'settings':
      assertMethod(api, 'getSettings');
      return await api.getSettings();
    default:
      throw new ZcaInputError(`Unhandled read action: ${act}`);
  }
}

export async function handleZcaAction(api, action, params = {}) {
  const act = String(action || '').trim();
  if (!ZCA_ACTION_NAMES.has(act)) {
    throw new ZcaInputError(`Unknown or disallowed write action: ${act}`);
  }

  switch (act) {
    // --- Rich Send & Message Interaction ---
    case 'forward': {
      assertMethod(api, 'forwardMessage');
      const payload = {message: reqStr(params, 'message', 'text')};
      if (params.ttl !== undefined) payload.ttl = Number(params.ttl);
      if (params.reference && typeof params.reference === 'object') payload.reference = params.reference;
      return await api.forwardMessage(payload, reqList(params, 'thread_ids', 'thread'), toThreadType(params.kind));
    }
    case 'send_link': {
      assertMethod(api, 'sendLink');
      const opts = {link: reqStr(params, 'link', 'url')};
      if (params.msg || params.text) opts.msg = String(params.msg || params.text);
      if (params.ttl !== undefined) opts.ttl = Number(params.ttl);
      return await api.sendLink(opts, reqStr(params, 'thread'), toThreadType(params.kind));
    }
    case 'send_card': {
      assertMethod(api, 'sendCard');
      const opts = {userId: reqStr(params, 'user_id', 'contact_uid')};
      if (params.phone) opts.phoneNumber = String(params.phone).trim();
      if (params.ttl !== undefined) opts.ttl = Number(params.ttl);
      return await api.sendCard(opts, reqStr(params, 'thread'), toThreadType(params.kind));
    }
    case 'send_sticker': {
      assertMethod(api, 'sendSticker');
      const id = Number(params.sticker_id ?? params.id);
      let cateId = params.cate_id !== undefined ? Number(params.cate_id) : undefined;
      let type = params.sticker_type !== undefined ? Number(params.sticker_type) : undefined;
      if (!id || Number.isNaN(id)) throw new ZcaInputError('Missing required parameter: sticker_id');
      if ((cateId === undefined || type === undefined) && typeof api.getStickersDetail === 'function') {
        const det = await api.getStickersDetail(id);
        const first = Array.isArray(det) ? det[0] : det;
        if (first) {
          if (cateId === undefined) cateId = Number(first.cateId);
          if (type === undefined) type = Number(first.type);
        }
      }
      if (cateId === undefined || type === undefined) {
        throw new ZcaInputError('Could not resolve cate_id and sticker_type for sticker_id');
      }
      return await api.sendSticker({id, cateId, type}, reqStr(params, 'thread'), toThreadType(params.kind));
    }
    case 'send_voice': {
      assertMethod(api, 'sendVoice');
      const opts = {voiceUrl: reqStr(params, 'voice_url', 'url')};
      if (params.ttl !== undefined) opts.ttl = Number(params.ttl);
      return await api.sendVoice(opts, reqStr(params, 'thread'), toThreadType(params.kind));
    }
    case 'send_video': {
      assertMethod(api, 'sendVideo');
      const opts = {videoUrl: reqStr(params, 'video_url'), thumbnailUrl: reqStr(params, 'thumbnail_url')};
      if (params.msg || params.caption) opts.msg = String(params.msg || params.caption);
      if (params.duration !== undefined) opts.duration = Number(params.duration);
      if (params.width !== undefined) opts.width = Number(params.width);
      if (params.height !== undefined) opts.height = Number(params.height);
      if (params.ttl !== undefined) opts.ttl = Number(params.ttl);
      return await api.sendVideo(opts, reqStr(params, 'thread'), toThreadType(params.kind));
    }
    case 'send_bank_card': {
      assertMethod(api, 'sendBankCard');
      const payload = {
        binBank: reqStr(params, 'bin_bank'),
        numAccBank: reqStr(params, 'account_number', 'num_acc_bank'),
      };
      if (params.account_name || params.name_acc_bank) {
        payload.nameAccBank = String(params.account_name || params.name_acc_bank).trim();
      }
      return await api.sendBankCard(payload, reqStr(params, 'thread'), toThreadType(params.kind));
    }
    case 'delete_message': {
      reqConfirm(params, act);
      assertMethod(api, 'deleteMessage');
      const dest = {
        data: {
          msgId: reqStr(params, 'msg_id', 'event_id'),
          cliMsgId: reqStr(params, 'cli_msg_id'),
          uidFrom: reqStr(params, 'uid_from'),
        },
        threadId: reqStr(params, 'thread'),
        type: toThreadType(params.kind),
      };
      return await api.deleteMessage(dest, params.only_me !== undefined ? Boolean(params.only_me) : true);
    }
    case 'typing': {
      assertMethod(api, 'sendTypingEvent');
      const tType = toThreadType(params.kind);
      return await api.sendTypingEvent(reqStr(params, 'thread'), tType, tType === ThreadType.Group ? DestType.Group : DestType.User);
    }
    case 'mark_seen':
      assertMethod(api, 'sendSeenEvent');
      if (!params.messages) throw new ZcaInputError('Missing required parameter: messages');
      return await api.sendSeenEvent(params.messages, toThreadType(params.kind));
    case 'mark_delivered':
      assertMethod(api, 'sendDeliveredEvent');
      if (!params.messages) throw new ZcaInputError('Missing required parameter: messages');
      return await api.sendDeliveredEvent(Boolean(params.is_seen ?? false), params.messages, toThreadType(params.kind));
    case 'mark_unread':
      assertMethod(api, 'addUnreadMark');
      return await api.addUnreadMark(reqStr(params, 'thread'), toThreadType(params.kind));
    case 'unmark_unread':
      assertMethod(api, 'removeUnreadMark');
      return await api.removeUnreadMark(reqStr(params, 'thread'), toThreadType(params.kind));
    case 'upload_attachment': {
      assertMethod(api, 'uploadAttachment');
      const thread = reqStr(params, 'thread');
      const tType = toThreadType(params.kind);
      return await withTempAttachment(params, (fp) => api.uploadAttachment([fp], thread, tType));
    }
    case 'send_report':
      reqConfirm(params, act);
      assertMethod(api, 'sendReport');
      return await api.sendReport(toReportOptions(params), reqStr(params, 'thread'), toThreadType(params.kind));

    // --- Reminders ---
    case 'reminder_create': {
      assertMethod(api, 'createReminder');
      const opts = {title: reqStr(params, 'title')};
      if (params.emoji) opts.emoji = String(params.emoji);
      const st = parseEpochMs(params.start_time ?? params.startTime);
      if (st !== undefined) opts.startTime = st;
      const rep = toReminderRepeat(params.repeat);
      if (rep !== undefined) opts.repeat = rep;
      return await api.createReminder(opts, reqStr(params, 'thread', 'group_id'), toThreadType(params.kind));
    }
    case 'reminder_edit': {
      assertMethod(api, 'editReminder');
      const opts = {title: reqStr(params, 'title'), topicId: reqStr(params, 'topic_id', 'reminder_id')};
      if (params.emoji) opts.emoji = String(params.emoji);
      const st = parseEpochMs(params.start_time ?? params.startTime);
      if (st !== undefined) opts.startTime = st;
      const rep = toReminderRepeat(params.repeat);
      if (rep !== undefined) opts.repeat = rep;
      return await api.editReminder(opts, reqStr(params, 'thread', 'group_id'), toThreadType(params.kind));
    }
    case 'reminder_remove':
      reqConfirm(params, act);
      assertMethod(api, 'removeReminder');
      return await api.removeReminder(reqStr(params, 'reminder_id', 'topic_id'), reqStr(params, 'thread', 'group_id'), toThreadType(params.kind));

    // --- Polls & Notes ---
    case 'poll_create': {
      assertMethod(api, 'createPoll');
      const options = Array.isArray(params.options) ? params.options.map(String).filter(Boolean) : [];
      if (options.length < 2) throw new ZcaInputError('createPoll requires at least 2 options');
      const opts = {question: reqStr(params, 'question'), options};
      const exp = parseEpochMs(params.expired_time ?? params.expiredTime);
      if (exp !== undefined) opts.expiredTime = exp;
      if (params.allow_multi_choices !== undefined) opts.allowMultiChoices = Boolean(params.allow_multi_choices);
      if (params.allow_add_new_option !== undefined) opts.allowAddNewOption = Boolean(params.allow_add_new_option);
      if (params.hide_vote_preview !== undefined) opts.hideVotePreview = Boolean(params.hide_vote_preview);
      if (params.is_anonymous !== undefined) opts.isAnonymous = Boolean(params.is_anonymous);
      return await api.createPoll(opts, reqStr(params, 'group_id', 'thread'));
    }
    case 'poll_add_options': {
      assertMethod(api, 'addPollOptions');
      const pollId = Number(params.poll_id);
      if (!pollId || Number.isNaN(pollId)) throw new ZcaInputError('Missing poll_id');
      const opts = Array.isArray(params.options)
        ? params.options.map((o) => (typeof o === 'string' ? {content: o, voted: false} : {content: String(o.content), voted: Boolean(o.voted)}))
        : [];
      if (!opts.length) throw new ZcaInputError('Missing options');
      const votedOptionIds = Array.isArray(params.voted_option_ids) ? params.voted_option_ids.map(Number) : [];
      return await api.addPollOptions({pollId, options: opts, votedOptionIds});
    }
    case 'poll_vote': {
      assertMethod(api, 'votePoll');
      const pollId = Number(params.poll_id);
      const rawOpt = params.option_ids ?? params.option_id;
      if (!pollId || rawOpt === undefined) throw new ZcaInputError('Missing poll_id or option_ids');
      return await api.votePoll(pollId, Array.isArray(rawOpt) ? rawOpt.map(Number) : Number(rawOpt));
    }
    case 'poll_lock':
      reqConfirm(params, act);
      assertMethod(api, 'lockPoll');
      return await api.lockPoll(Number(reqStr(params, 'poll_id')));
    case 'poll_share':
      assertMethod(api, 'sharePoll');
      return await api.sharePoll(Number(reqStr(params, 'poll_id')));
    case 'note_create': {
      assertMethod(api, 'createNote');
      const opts = {title: reqStr(params, 'title')};
      if (params.pin !== undefined) opts.pinAct = Boolean(params.pin);
      return await api.createNote(opts, reqStr(params, 'group_id', 'thread'));
    }
    case 'note_edit': {
      assertMethod(api, 'editNote');
      const opts = {title: reqStr(params, 'title'), topicId: reqStr(params, 'topic_id', 'note_id')};
      if (params.pin !== undefined) opts.pinAct = Boolean(params.pin);
      return await api.editNote(opts, reqStr(params, 'group_id', 'thread'));
    }

    // --- Chat Organization ---
    case 'set_alias':
      assertMethod(api, 'changeFriendAlias');
      return await api.changeFriendAlias(reqStr(params, 'alias'), reqStr(params, 'user_id', 'thread'));
    case 'remove_alias':
      assertMethod(api, 'removeFriendAlias');
      return await api.removeFriendAlias(reqStr(params, 'user_id', 'thread'));
    case 'set_mute':
      assertMethod(api, 'setMute');
      return await api.setMute(toMuteParams(params), reqStr(params, 'thread'), toThreadType(params.kind));
    case 'set_pinned':
      assertMethod(api, 'setPinnedConversations');
      return await api.setPinnedConversations(Boolean(params.pinned ?? true), reqStrOrList(params, 'thread_ids', 'thread'), toThreadType(params.kind));
    case 'set_archived': {
      assertMethod(api, 'updateArchivedChatList');
      const tType = toThreadType(params.kind);
      return await api.updateArchivedChatList(Boolean(params.archived ?? true), reqList(params, 'thread_ids', 'thread').map((id) => ({id, type: tType})));
    }
    case 'set_auto_delete':
      assertMethod(api, 'updateAutoDeleteChat');
      return await api.updateAutoDeleteChat(toChatTTL(params.ttl), reqStr(params, 'thread'), toThreadType(params.kind));
    case 'set_hidden':
      reqConfirm(params, act);
      assertMethod(api, 'setHiddenConversations');
      return await api.setHiddenConversations(Boolean(params.hidden ?? true), reqStrOrList(params, 'thread_ids', 'thread'), toThreadType(params.kind));
    case 'delete_chat':
      reqConfirm(params, act, 'DELETE_CHAT');
      assertMethod(api, 'deleteChat');
      return await api.deleteChat(
        {
          ownerId: reqStr(params, 'owner_id'),
          cliMsgId: reqStr(params, 'cli_msg_id'),
          globalMsgId: reqStr(params, 'global_msg_id', 'msg_id'),
        },
        reqStr(params, 'thread'),
        toThreadType(params.kind)
      );
    case 'update_labels':
      assertMethod(api, 'updateLabels');
      if (!Array.isArray(params.label_data) || params.version === undefined) {
        throw new ZcaInputError('update_labels requires label_data (array) and version (from getLabels)');
      }
      return await api.updateLabels({labelData: params.label_data, version: Number(params.version)});
    case 'quick_message_add':
      assertMethod(api, 'addQuickMessage');
      return await api.addQuickMessage({keyword: reqStr(params, 'keyword'), title: reqStr(params, 'title', 'text')});
    case 'quick_message_update':
      assertMethod(api, 'updateQuickMessage');
      return await api.updateQuickMessage({keyword: reqStr(params, 'keyword'), title: reqStr(params, 'title', 'text')}, Number(reqStr(params, 'item_id')));
    case 'quick_message_remove': {
      reqConfirm(params, act);
      assertMethod(api, 'removeQuickMessage');
      const raw = params.item_ids ?? params.item_id;
      if (raw === undefined) throw new ZcaInputError('Missing item_ids or item_id');
      return await api.removeQuickMessage(Array.isArray(raw) ? raw.map(Number) : Number(raw));
    }
    case 'auto_reply_create':
      assertMethod(api, 'createAutoReply');
      return await api.createAutoReply({
        content: reqStr(params, 'content'),
        isEnable: Boolean(params.is_enable ?? true),
        startTime: Number(params.start_time ?? 0),
        endTime: Number(params.end_time ?? 0),
        scope: toAutoReplyScope(params.scope),
        ...(params.uids ? {uids: params.uids} : {}),
      });
    case 'auto_reply_update':
      assertMethod(api, 'updateAutoReply');
      return await api.updateAutoReply({
        id: Number(reqStr(params, 'id')),
        content: reqStr(params, 'content'),
        isEnable: Boolean(params.is_enable ?? true),
        startTime: Number(params.start_time ?? 0),
        endTime: Number(params.end_time ?? 0),
        scope: toAutoReplyScope(params.scope),
        ...(params.uids ? {uids: params.uids} : {}),
      });
    case 'auto_reply_delete':
      reqConfirm(params, act);
      assertMethod(api, 'deleteAutoReply');
      return await api.deleteAutoReply(Number(reqStr(params, 'id')));

    // --- Friends ---
    case 'friend_send_request':
      assertMethod(api, 'sendFriendRequest');
      return await api.sendFriendRequest(String(params.message || 'Xin chào, kết bạn với mình nhé!'), reqStr(params, 'user_id'));
    case 'friend_accept':
      assertMethod(api, 'acceptFriendRequest');
      return await api.acceptFriendRequest(reqStr(params, 'user_id'));
    case 'friend_reject':
      assertMethod(api, 'rejectFriendRequest');
      return await api.rejectFriendRequest(reqStr(params, 'user_id'));
    case 'friend_undo_request':
      assertMethod(api, 'undoFriendRequest');
      return await api.undoFriendRequest(reqStr(params, 'user_id'));
    case 'friend_block':
      reqConfirm(params, act);
      assertMethod(api, 'blockUser');
      return await api.blockUser(reqStr(params, 'user_id'));
    case 'friend_unblock':
      assertMethod(api, 'unblockUser');
      return await api.unblockUser(reqStr(params, 'user_id'));
    case 'friend_remove':
      reqConfirm(params, act);
      assertMethod(api, 'removeFriend');
      return await api.removeFriend(reqStr(params, 'user_id'));
    case 'friend_block_view_feed':
      reqConfirm(params, act);
      assertMethod(api, 'blockViewFeed');
      return await api.blockViewFeed(Boolean(params.block ?? true), reqStr(params, 'user_id'));

    // --- Groups ---
    case 'group_create': {
      assertMethod(api, 'createGroup');
      const opts = {members: reqList(params, 'member_ids', 'members')};
      if (params.name) opts.name = String(params.name).trim();
      return await api.createGroup(opts);
    }
    case 'group_rename':
      assertMethod(api, 'changeGroupName');
      return await api.changeGroupName(reqStr(params, 'name'), reqStr(params, 'group_id'));
    case 'group_change_avatar': {
      assertMethod(api, 'changeGroupAvatar');
      const gid = reqStr(params, 'group_id');
      return await withTempAttachment(params, (fp) => api.changeGroupAvatar(fp, gid));
    }
    case 'group_add_members':
      assertMethod(api, 'addUserToGroup');
      return await api.addUserToGroup(reqStrOrList(params, 'member_ids', 'members'), reqStr(params, 'group_id'));
    case 'group_remove_members':
      reqConfirm(params, act);
      assertMethod(api, 'removeUserFromGroup');
      return await api.removeUserFromGroup(reqStrOrList(params, 'member_ids', 'members'), reqStr(params, 'group_id'));
    case 'group_invite_to_groups':
      assertMethod(api, 'inviteUserToGroups');
      return await api.inviteUserToGroups(reqStr(params, 'user_id'), reqStrOrList(params, 'group_ids', 'group_id'));
    case 'group_add_deputy':
      assertMethod(api, 'addGroupDeputy');
      return await api.addGroupDeputy(reqStrOrList(params, 'member_ids', 'user_id'), reqStr(params, 'group_id'));
    case 'group_remove_deputy':
      assertMethod(api, 'removeGroupDeputy');
      return await api.removeGroupDeputy(reqStrOrList(params, 'member_ids', 'user_id'), reqStr(params, 'group_id'));
    case 'group_update_settings':
      assertMethod(api, 'updateGroupSettings');
      if (!params.settings || typeof params.settings !== 'object') throw new ZcaInputError('group_update_settings requires settings object');
      return await api.updateGroupSettings(params.settings, reqStr(params, 'group_id'));
    case 'group_enable_link':
      assertMethod(api, 'enableGroupLink');
      return await api.enableGroupLink(reqStr(params, 'group_id'));
    case 'group_disable_link':
      assertMethod(api, 'disableGroupLink');
      return await api.disableGroupLink(reqStr(params, 'group_id'));
    case 'group_join_link':
      assertMethod(api, 'joinGroupLink');
      return await api.joinGroupLink(reqStr(params, 'link'));
    case 'group_join_invite_box':
      assertMethod(api, 'joinGroupInviteBox');
      return await api.joinGroupInviteBox(reqStr(params, 'group_id'));
    case 'group_delete_invite_box':
      assertMethod(api, 'deleteGroupInviteBox');
      return await api.deleteGroupInviteBox(reqStrOrList(params, 'group_ids', 'group_id'), Boolean(params.block_future_invite));
    case 'group_review_pending':
      assertMethod(api, 'reviewPendingMemberRequest');
      return await api.reviewPendingMemberRequest(
        {members: reqStrOrList(params, 'member_ids', 'members'), isApprove: Boolean(params.approve ?? true)},
        reqStr(params, 'group_id')
      );
    case 'group_block_member':
      reqConfirm(params, act);
      assertMethod(api, 'addGroupBlockedMember');
      return await api.addGroupBlockedMember(reqStrOrList(params, 'member_ids', 'user_id'), reqStr(params, 'group_id'));
    case 'group_unblock_member':
      assertMethod(api, 'removeGroupBlockedMember');
      return await api.removeGroupBlockedMember(reqStrOrList(params, 'member_ids', 'user_id'), reqStr(params, 'group_id'));
    case 'group_leave':
      reqConfirm(params, act);
      assertMethod(api, 'leaveGroup');
      return await api.leaveGroup(reqStr(params, 'group_id'), Boolean(params.silent));
    case 'group_upgrade_community':
      reqConfirm(params, act);
      assertMethod(api, 'upgradeGroupToCommunity');
      return await api.upgradeGroupToCommunity(reqStr(params, 'group_id'));
    case 'group_change_owner':
      reqConfirm(params, act, 'CHANGE_OWNER');
      assertMethod(api, 'changeGroupOwner');
      return await api.changeGroupOwner(reqStr(params, 'user_id', 'member_id'), reqStr(params, 'group_id'));
    case 'group_disperse':
      reqConfirm(params, act, 'DISPERSE_GROUP');
      assertMethod(api, 'disperseGroup');
      return await api.disperseGroup(reqStr(params, 'group_id'));

    // --- Business ---
    case 'catalog_register':
      assertMethod(api, 'registerCatalog');
      return await api.registerCatalog(Boolean(params.enable ?? true));
    case 'catalog_create':
      assertMethod(api, 'createCatalog');
      return await api.createCatalog(reqStr(params, 'name', 'catalog_name'));
    case 'catalog_update':
      assertMethod(api, 'updateCatalog');
      return await api.updateCatalog({catalogId: reqStr(params, 'catalog_id'), catalogName: reqStr(params, 'name', 'catalog_name')});
    case 'catalog_delete':
      reqConfirm(params, act);
      assertMethod(api, 'deleteCatalog');
      return await api.deleteCatalog(reqStr(params, 'catalog_id'));
    case 'product_upload_photo':
      assertMethod(api, 'uploadProductPhoto');
      return await withTempAttachment(params, (fp) => api.uploadProductPhoto({file: fp}));
    case 'product_create':
      assertMethod(api, 'createProductCatalog');
      return await api.createProductCatalog({
        catalogId: reqStr(params, 'catalog_id'),
        productName: reqStr(params, 'product_name', 'name'),
        price: String(params.price ?? '0'),
        description: String(params.description ?? ''),
        ...(Array.isArray(params.product_photos) ? {product_photos: params.product_photos} : {}),
      });
    case 'product_update':
      assertMethod(api, 'updateProductCatalog');
      return await api.updateProductCatalog({
        catalogId: reqStr(params, 'catalog_id'),
        productId: reqStr(params, 'product_id'),
        productName: reqStr(params, 'product_name', 'name'),
        price: String(params.price ?? '0'),
        description: String(params.description ?? ''),
        createTime: Number(params.create_time ?? Date.now()),
        ...(Array.isArray(params.product_photos) ? {product_photos: params.product_photos} : {}),
      });
    case 'product_delete':
      reqConfirm(params, act);
      assertMethod(api, 'deleteProductCatalog');
      return await api.deleteProductCatalog({catalogId: reqStr(params, 'catalog_id'), productIds: reqStrOrList(params, 'product_ids', 'product_id')});
    case 'bank_account_create':
      assertMethod(api, 'createBankAccount');
      return await api.createBankAccount({
        binBank: reqStr(params, 'bin_bank'),
        numAccBank: reqStr(params, 'account_number', 'num_acc_bank'),
        nameAccBank: reqStr(params, 'account_name', 'name_acc_bank'),
      });
    case 'bank_account_update':
      assertMethod(api, 'updateBankAccount');
      return await api.updateBankAccount({
        accountId: Number(reqStr(params, 'account_id')),
        binBank: reqStr(params, 'bin_bank'),
        numAccBank: reqStr(params, 'account_number', 'num_acc_bank'),
        nameAccBank: reqStr(params, 'account_name', 'name_acc_bank'),
      });
    case 'bank_account_delete':
      reqConfirm(params, act);
      assertMethod(api, 'deleteBankAccount');
      return await api.deleteBankAccount({accountId: Number(reqStr(params, 'account_id')), isDefault: Boolean(params.is_default)});

    // --- Account, Profile, Settings, Presence ---
    case 'account_update_bio':
      reqConfirm(params, act);
      assertMethod(api, 'updateProfileBio');
      return await api.updateProfileBio(String(params.bio ?? params.status ?? ''));
    case 'account_update_profile':
      reqConfirm(params, act);
      assertMethod(api, 'updateProfile');
      if (!params.profile || typeof params.profile !== 'object') {
        throw new ZcaInputError('account_update_profile requires profile object {name, dob: YYYY-MM-DD, gender}');
      }
      return await api.updateProfile({profile: params.profile, ...(params.biz ? {biz: params.biz} : {})});
    case 'account_change_avatar':
      reqConfirm(params, act);
      assertMethod(api, 'changeAccountAvatar');
      return await withTempAttachment(params, (fp) => api.changeAccountAvatar(fp));
    case 'account_reuse_avatar':
      reqConfirm(params, act);
      assertMethod(api, 'reuseAvatar');
      return await api.reuseAvatar(reqStr(params, 'photo_id'));
    case 'account_delete_avatar':
      reqConfirm(params, act);
      assertMethod(api, 'deleteAvatar');
      return await api.deleteAvatar(reqStrOrList(params, 'photo_ids', 'photo_id'));
    case 'account_update_settings':
      reqConfirm(params, act);
      assertMethod(api, 'updateSettings');
      if (params.value === undefined) throw new ZcaInputError('Missing required parameter: value');
      return await api.updateSettings(toSettingType(params.setting_type), Number(params.value));
    case 'account_update_lang': {
      reqConfirm(params, act);
      assertMethod(api, 'updateLang');
      const lang = String(params.language || 'VI').trim().toUpperCase();
      if (lang !== 'VI' && lang !== 'EN') throw new ZcaInputError('language must be VI or EN');
      return await api.updateLang(UpdateLangAvailableLanguages[lang]);
    }
    case 'account_active_status':
      assertMethod(api, 'updateActiveStatus');
      return await api.updateActiveStatus(Boolean(params.active ?? true));
    case 'account_keep_alive':
      assertMethod(api, 'keepAlive');
      return await api.keepAlive();
    case 'account_lost_focus':
      assertMethod(api, 'lostFocus');
      return await api.lostFocus();
    case 'account_update_hidden_pin':
      reqConfirm(params, act, 'UPDATE_PIN');
      assertMethod(api, 'updateHiddenConversPin');
      return await api.updateHiddenConversPin(reqStr(params, 'pin'));
    case 'account_reset_hidden_pin':
      reqConfirm(params, act, 'RESET_PIN');
      assertMethod(api, 'resetHiddenConversPin');
      return await api.resetHiddenConversPin();
    case 'account_logout':
      reqConfirm(params, act, 'LOGOUT_ZALO');
      assertMethod(api, 'logout');
      return await api.logout();
    default:
      throw new ZcaInputError(`Unhandled write action: ${act}`);
  }
}
