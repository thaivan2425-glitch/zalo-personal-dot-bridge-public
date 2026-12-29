// Structured group mentions. Identity and visibility are part of the approved
// draft; never infer UID from a name or allow @All/self as a side effect.
const MAX_MENTIONS = 20;
const UID = /^[0-9]{1,32}$/;
const END = /^[\s,.;:!?…，。！？、)\]}”’]$/u;

function normalizeEntry(item) {
  if (!item || typeof item !== 'object' || Array.isArray(item) ||
      Object.keys(item).some(k => !['uid', 'name'].includes(k)) ||
      typeof item.uid !== 'string' || typeof item.name !== 'string') {
    throw new Error('mentions must contain {uid,name} objects');
  }
  const uid = item.uid.trim(), name = item.name.trim();
  if (!UID.test(uid) || !name || [...name].length > 128 || /[@\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/u.test(name)) {
    throw new Error('Invalid mention UID/name; @All is not supported');
  }
  return {uid, name};
}

function markerPositions(text, name) {
  const marker = '@' + name;
  const positions = [];
  for (let from = 0; from <= text.length;) {
    const pos = text.indexOf(marker, from);
    if (pos < 0) break;
    const after = pos + marker.length;
    if ((pos === 0 || /\s/u.test(text[pos - 1])) &&
        (after === text.length || END.test(text[after]))) positions.push(pos);
    from = pos + marker.length;
  }
  return positions;
}

export function planGroupMentions({kind, text, auto, mentions, quote, ownId}) {
  auto = auto ?? false;
  mentions = mentions ?? [];
  if (typeof auto !== 'boolean' || !Array.isArray(mentions) || mentions.length > MAX_MENTIONS) {
    throw new Error('Invalid structured mention plan');
  }
  if (!auto && mentions.length === 0) {
    return {text, auto, entries: [], sdkMentions: []};
  }
  if (kind !== 'group') throw new Error('Structured mentions require a group chat');
  const entries = new Map();
  function register(item) {
    const e = normalizeEntry(item);
    if (e.uid === String(ownId || '')) throw new Error('Cannot mention the sending account');
    if (entries.has(e.uid) && entries.get(e.uid).name !== e.name) {
      throw new Error('Conflicting names for a mention UID');
    }
    entries.set(e.uid, e);
    return e;
  }
  for (const item of mentions) register(item);
  if (auto) {
    if (!quote || quote.direction !== 'inbound' || quote.recalled) {
      throw new Error('Auto-mention requires a verified inbound quote in this group');
    }
    const e = register({uid: String(quote.uidFrom || ''), name: quote.sender_name || ''});
    if (!markerPositions(text, e.name).length) text = '@' + e.name + ' ' + text;
  }
  if (entries.size > MAX_MENTIONS) throw new Error('Too many mentions');
  const ordered = [...entries.values()].sort((a,b) => a.uid < b.uid ? -1 : a.uid > b.uid ? 1 : 0);
  if (new Set(ordered.map(e => e.name)).size !== ordered.length) {
    throw new Error('Two different UIDs share a mention label; use distinct verified names');
  }
  const sdkMentions = ordered.map(e => {
    const hits = markerPositions(text, e.name);
    if (hits.length !== 1) throw new Error('Each approved @name must occur exactly once in text');
    // JS string offsets are UTF-16 code units, matching zca-js Message.mentions.
    return {uid: e.uid, pos: hits[0], len: e.name.length + 1};
  }).sort((a,b) => a.pos - b.pos);
  for (let i=1; i<sdkMentions.length; i++) {
    if (sdkMentions[i].pos < sdkMentions[i-1].pos + sdkMentions[i-1].len) {
      throw new Error('Overlapping mention spans');
    }
  }
  return {text, auto, entries: ordered, sdkMentions};
}

export async function verifyGroupMentionMembers(api, thread, entries, quote) {
  if (!entries.length) return;
  if (typeof api?.getGroupInfo !== 'function' || typeof api?.getGroupMembersInfo !== 'function') {
    throw new Error('Cannot verify group membership/profile');
  }
  const info = await api.getGroupInfo([thread]);
  const group = info?.gridInfoMap?.[thread];
  if (!group || (group.groupId != null && String(group.groupId) !== thread)) {
    throw new Error('Group could not be verified');
  }
  const ids = new Set([
    ...(Array.isArray(group.memVerList) ? group.memVerList.map(x => String(x).split('_')[0]) : []),
    ...(Array.isArray(group.memberIds) ? group.memberIds.map(String) : []),
    ...(Array.isArray(group.currentMems) ? group.currentMems.map(x => String(x?.id || '')) : []),
  ]);
  if (entries.some(e => !ids.has(e.uid))) throw new Error('Mention UID is not a verified member of this group');
  const result = await api.getGroupMembersInfo(entries.map(e => e.uid));
  for (const e of entries) {
    const profile = result?.profiles?.[e.uid] || result?.profiles?.[e.uid + "_0"];
    if (!profile || (profile.id != null && String(profile.id) !== e.uid)) {
      throw new Error('Mention profile could not be verified');
    }
    const names = [profile.displayName, profile.zaloName].filter(x => typeof x === 'string').map(x => x.trim());
    // A quoted sender can have a locally recorded alias. It is bound to the
    // exact group event in the DB (never to the request's guessed name).
    const exactQuoteAlias = quote?.direction === 'inbound' && String(quote.uidFrom) === e.uid &&
      String(quote.sender_name || '').trim() === e.name;
    if (!names.includes(e.name) && !exactQuoteAlias) throw new Error('Mention name does not match verified UID');
  }
}
