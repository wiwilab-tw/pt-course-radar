/**
 * WIWILAB PT Course Radar — Cloudflare Worker + D1 Group-Buy Pool API
 *
 * Design principles:
 * - Zero-escrow: never collects or holds tuition funds.
 * - Privacy-first: member LINE ID / Email is strictly hidden from non-members
 *   and only unlocked to authenticated members once the group is matched/completed.
 * - Anti-flaking: automatic waitlist promotion on leave + registration confirmation checklist.
 * - Self-bootstrapping D1 schema via CREATE TABLE IF NOT EXISTS (cached per isolate).
 */

const SCHEMA_STATEMENTS = [
  `CREATE TABLE IF NOT EXISTS groups (
    id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL,
    course_title TEXT NOT NULL,
    course_date TEXT NOT NULL DEFAULT '',
    course_url TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    target_size INTEGER NOT NULL DEFAULT 3,
    discount_note TEXT NOT NULL DEFAULT '',
    payment_mode TEXT NOT NULL DEFAULT 'self_pay',
    deadline TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'recruiting',
    leader_token_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    matched_at TEXT NOT NULL DEFAULT ''
  )`,
  `CREATE INDEX IF NOT EXISTS idx_groups_course ON groups(course_id, status)`,
  `CREATE INDEX IF NOT EXISTS idx_groups_status_created ON groups(status, created_at DESC)`,
  `CREATE TABLE IF NOT EXISTS group_members (
    id TEXT PRIMARY KEY,
    group_id TEXT NOT NULL,
    nickname TEXT NOT NULL,
    contact TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'member',
    confirmed INTEGER NOT NULL DEFAULT 0,
    token_hash TEXT NOT NULL,
    joined_at TEXT NOT NULL,
    confirmed_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE
  )`,
  `CREATE INDEX IF NOT EXISTS idx_members_group ON group_members(group_id, role, joined_at)`,
  `CREATE INDEX IF NOT EXISTS idx_members_token ON group_members(token_hash)`,
  `CREATE TABLE IF NOT EXISTS rate_limits (
    ip_hash TEXT NOT NULL,
    window_key TEXT NOT NULL,
    hits INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (ip_hash, window_key)
  )`,
];

let schemaReady = false;

async function ensureSchema(db) {
  if (schemaReady) return;
  await db.batch(SCHEMA_STATEMENTS.map((sql) => db.prepare(sql)));
  schemaReady = true;
}

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

function errResponse(message, status = 400, extra = {}) {
  return jsonResponse({ error: message, ...extra }, status);
}

function cleanStr(v, maxLen) {
  return String(v || "")
    .replace(/[\u0000-\u001f\u007f]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, maxLen);
}

function randomHex(bytes = 16) {
  const buf = new Uint8Array(bytes);
  crypto.getRandomValues(buf);
  return Array.from(buf, (b) => b.toString(16).padStart(2, "0")).join("");
}

function makeShortId(prefix) {
  const alphabet = "23456789abcdefghjkmnpqrstuvwxyz";
  const buf = new Uint8Array(8);
  crypto.getRandomValues(buf);
  let s = prefix;
  for (let i = 0; i < buf.length; i++) s += alphabet[buf[i] % alphabet.length];
  return s;
}

async function sha256Hex(input) {
  const data = new TextEncoder().encode(input);
  const digest = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

function nowIso() {
  return new Date().toISOString();
}

function todayTaipei() {
  return new Date(Date.now() + 8 * 3600 * 1000).toISOString().slice(0, 10);
}

async function checkRateLimit(db, request, limit = 12) {
  const ip =
    request.headers.get("CF-Connecting-IP") ||
    request.headers.get("X-Forwarded-For") ||
    "local";
  const ipHash = (await sha256Hex(`pt-radar-rl:${ip}`)).slice(0, 24);
  const bucket = Math.floor(Date.now() / (10 * 60 * 1000)); // 10-minute window
  const windowKey = String(bucket);

  await db
    .prepare(
      `INSERT INTO rate_limits (ip_hash, window_key, hits) VALUES (?, ?, 1)
       ON CONFLICT(ip_hash, window_key) DO UPDATE SET hits = hits + 1`
    )
    .bind(ipHash, windowKey)
    .run();

  const row = await db
    .prepare(`SELECT hits FROM rate_limits WHERE ip_hash = ? AND window_key = ?`)
    .bind(ipHash, windowKey)
    .first();

  // Occasional cleanup of old rate-limit buckets
  if (Math.random() < 0.08) {
    await db
      .prepare(`DELETE FROM rate_limits WHERE CAST(window_key AS INTEGER) < ?`)
      .bind(bucket - 6)
      .run();
  }

  return (row?.hits || 0) <= limit;
}

async function parseTokenHashes(request, body = null) {
  const rawTokens = new Set();
  const hdr = request.headers.get("X-Member-Tokens") || request.headers.get("X-Member-Token") || "";
  for (const t of hdr.split(",")) {
    const clean = t.trim();
    if (clean.length >= 16 && clean.length <= 128) rawTokens.add(clean);
  }
  const url = new URL(request.url);
  const qTok = (url.searchParams.get("token") || "").trim();
  if (qTok.length >= 16 && qTok.length <= 128) rawTokens.add(qTok);
  if (body && typeof body.token === "string") {
    const bTok = body.token.trim();
    if (bTok.length >= 16 && bTok.length <= 128) rawTokens.add(bTok);
  }
  const hashes = new Set();
  for (const t of rawTokens) {
    hashes.add(await sha256Hex(t));
  }
  return hashes;
}

function serializeGroup(groupRow, memberRows, viewerTokenHashes) {
  const activeMembers = memberRows.filter((m) => m.role !== "waitlist");
  const waitlistMembers = memberRows.filter((m) => m.role === "waitlist");

  const viewerMember = memberRows.find((m) => viewerTokenHashes.has(m.token_hash)) || null;
  const isActiveViewer = !!viewerMember && viewerMember.role !== "waitlist";
  const isLeaderViewer = !!viewerMember && viewerMember.role === "leader";
  const contactsUnlocked =
    isActiveViewer && (groupRow.status === "matched" || groupRow.status === "completed");

  const today = todayTaipei();
  const isExpired =
    groupRow.status === "recruiting" &&
    !!groupRow.deadline &&
    groupRow.deadline < today;

  const formatMember = (m) => {
    const isSelf = viewerTokenHashes.has(m.token_hash);
    const canSeeContact = isSelf || (contactsUnlocked && m.role !== "waitlist");
    return {
      id: m.id,
      nickname: m.nickname,
      role: m.role,
      note: m.note,
      confirmed: !!m.confirmed,
      joined_at: m.joined_at,
      confirmed_at: m.confirmed_at,
      is_self: isSelf,
      contact: canSeeContact ? m.contact : null,
    };
  };

  const confirmedCount = activeMembers.filter((m) => m.confirmed).length;

  return {
    id: groupRow.id,
    course_id: groupRow.course_id,
    course_title: groupRow.course_title,
    course_date: groupRow.course_date,
    course_url: groupRow.course_url,
    source_name: groupRow.source_name,
    target_size: groupRow.target_size,
    filled_count: activeMembers.length,
    needed_count: Math.max(0, groupRow.target_size - activeMembers.length),
    waitlist_count: waitlistMembers.length,
    confirmed_count: confirmedCount,
    discount_note: groupRow.discount_note,
    payment_mode: groupRow.payment_mode,
    deadline: groupRow.deadline,
    status: isExpired ? "expired" : groupRow.status,
    created_at: groupRow.created_at,
    matched_at: groupRow.matched_at,
    contacts_unlocked: contactsUnlocked,
    viewer: viewerMember
      ? {
          member_id: viewerMember.id,
          role: viewerMember.role,
          is_leader: isLeaderViewer,
          confirmed: !!viewerMember.confirmed,
        }
      : null,
    members: activeMembers.map(formatMember),
    waitlist: waitlistMembers.map(formatMember),
  };
}

async function fetchGroupBundle(db, groupId, viewerTokenHashes) {
  const groupRow = await db
    .prepare(`SELECT * FROM groups WHERE id = ?`)
    .bind(groupId)
    .first();
  if (!groupRow) return null;
  const { results: memberRows } = await db
    .prepare(`SELECT * FROM group_members WHERE group_id = ? ORDER BY CASE role WHEN 'leader' THEN 0 WHEN 'member' THEN 1 ELSE 2 END, joined_at ASC`)
    .bind(groupId)
    .all();
  return serializeGroup(groupRow, memberRows || [], viewerTokenHashes);
}

async function handleListGroups(db, request) {
  const url = new URL(request.url);
  const courseId = cleanStr(url.searchParams.get("course_id") || "", 32);
  const groupId = cleanStr(url.searchParams.get("id") || "", 32);
  const includeClosed = url.searchParams.get("include_closed") === "1";
  const viewerTokenHashes = await parseTokenHashes(request);

  if (groupId) {
    const bundle = await fetchGroupBundle(db, groupId, viewerTokenHashes);
    if (!bundle) return errResponse("找不到這個團報", 404);
    return jsonResponse({ group: bundle });
  }

  let sql = `SELECT * FROM groups WHERE status != 'cancelled'`;
  const binds = [];
  if (courseId) {
    sql += ` AND course_id = ?`;
    binds.push(courseId);
  } else if (!includeClosed) {
    sql += ` AND status IN ('recruiting', 'matched', 'completed')`;
  }
  sql += ` ORDER BY CASE status WHEN 'recruiting' THEN 0 WHEN 'matched' THEN 1 ELSE 2 END, created_at DESC LIMIT 120`;

  const { results: groupRows } = await db.prepare(sql).bind(...binds).all();
  const rows = groupRows || [];
  if (rows.length === 0) {
    return jsonResponse({ groups: [], counts_by_course: {}, active_count: 0 });
  }

  const placeholders = rows.map(() => "?").join(",");
  const { results: allMembers } = await db
    .prepare(
      `SELECT * FROM group_members WHERE group_id IN (${placeholders})
       ORDER BY CASE role WHEN 'leader' THEN 0 WHEN 'member' THEN 1 ELSE 2 END, joined_at ASC`
    )
    .bind(...rows.map((r) => r.id))
    .all();

  const membersByGroup = new Map();
  for (const m of allMembers || []) {
    if (!membersByGroup.has(m.group_id)) membersByGroup.set(m.group_id, []);
    membersByGroup.get(m.group_id).push(m);
  }

  const today = todayTaipei();
  const serialized = [];
  const countsByCourse = {};
  let activeCount = 0;

  for (const g of rows) {
    // Auto-skip past-course groups from global wall unless viewer is a member or querying specific course
    const bundle = serializeGroup(g, membersByGroup.get(g.id) || [], viewerTokenHashes);
    const courseEnded = !!bundle.course_date && bundle.course_date < today;
    if (!courseId && !includeClosed && !bundle.viewer && (bundle.status === "expired" || courseEnded)) {
      continue;
    }
    serialized.push(bundle);

    if (bundle.status === "recruiting" || bundle.status === "matched") {
      activeCount++;
      const cur = countsByCourse[bundle.course_id] || {
        recruiting: 0,
        matched: 0,
        min_needed: 99,
        best_filled: 0,
        best_target: bundle.target_size,
      };
      if (bundle.status === "recruiting") {
        cur.recruiting++;
        if (bundle.needed_count < cur.min_needed) {
          cur.min_needed = bundle.needed_count;
          cur.best_filled = bundle.filled_count;
          cur.best_target = bundle.target_size;
        }
      } else {
        cur.matched++;
      }
      countsByCourse[bundle.course_id] = cur;
    }
  }

  // Sort global wall: recruiting closest to full first, then matched, then newest
  serialized.sort((a, b) => {
    const rank = (s) => (s === "recruiting" ? 0 : s === "matched" ? 1 : 2);
    if (rank(a.status) !== rank(b.status)) return rank(a.status) - rank(b.status);
    if (a.status === "recruiting" && a.needed_count !== b.needed_count) {
      return a.needed_count - b.needed_count;
    }
    return b.created_at.localeCompare(a.created_at);
  });

  return jsonResponse({
    groups: serialized,
    counts_by_course: countsByCourse,
    active_count: activeCount,
  });
}

async function handleCreateGroup(db, request) {
  if (!(await checkRateLimit(db, request, 10))) {
    return errResponse("操作過於頻繁，請稍候幾分鐘再試。", 429);
  }
  let body;
  try {
    body = await request.json();
  } catch {
    return errResponse("無效的 JSON 請求格式", 400);
  }

  const courseId = cleanStr(body.course_id, 32);
  const courseTitle = cleanStr(body.course_title, 180);
  const courseDate = cleanStr(body.course_date, 20);
  const courseUrl = cleanStr(body.course_url, 500);
  const sourceName = cleanStr(body.source_name, 80);
  const nickname = cleanStr(body.nickname, 32);
  const contact = cleanStr(body.contact, 90);
  const discountNote = cleanStr(body.discount_note, 90);
  const note = cleanStr(body.note, 200);
  const deadline = cleanStr(body.deadline, 16);
  const paymentMode = body.payment_mode === "leader_pay" ? "leader_pay" : "self_pay";
  const targetSize = Number.parseInt(body.target_size, 10);

  if (!/^[a-zA-Z0-9_-]{4,32}$/.test(courseId)) return errResponse("課程代碼格式不正確", 400);
  if (!courseTitle || courseTitle.length < 2) return errResponse("缺少課程名稱", 400);
  if (!nickname || nickname.length < 1) return errResponse("請填寫您的暱稱或稱呼", 400);
  if (!contact || contact.length < 3) return errResponse("請填寫 LINE ID 或 Email（成團後才對同團顯示）", 400);
  if (!Number.isFinite(targetSize) || targetSize < 2 || targetSize > 10) {
    return errResponse("目標成團人數須介於 2 至 10 人", 400);
  }
  if (deadline && !/^\d{4}-\d{2}-\d{2}$/.test(deadline)) {
    return errResponse("截止日期格式需為 YYYY-MM-DD", 400);
  }
  if (courseUrl && !/^https?:\/\//i.test(courseUrl)) {
    return errResponse("課程連結格式無效", 400);
  }

  const groupId = makeShortId("g_");
  const memberId = makeShortId("m_");
  const memberToken = randomHex(20);
  const tokenHash = await sha256Hex(memberToken);
  const ts = nowIso();

  await db.batch([
    db
      .prepare(
        `INSERT INTO groups (id, course_id, course_title, course_date, course_url, source_name, target_size, discount_note, payment_mode, deadline, status, leader_token_hash, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'recruiting', ?, ?)`
      )
      .bind(
        groupId,
        courseId,
        courseTitle,
        courseDate,
        courseUrl,
        sourceName,
        targetSize,
        discountNote,
        paymentMode,
        deadline,
        tokenHash,
        ts
      ),
    db
      .prepare(
        `INSERT INTO group_members (id, group_id, nickname, contact, note, role, confirmed, token_hash, joined_at)
         VALUES (?, ?, ?, ?, ?, 'leader', 0, ?, ?)`
      )
      .bind(memberId, groupId, nickname, contact, note, tokenHash, ts),
  ]);

  const bundle = await fetchGroupBundle(db, groupId, new Set([tokenHash]));
  const origin = new URL(request.url).origin;
  return jsonResponse(
    {
      group: bundle,
      member_token: memberToken,
      magic_url: `${origin}/?g=${encodeURIComponent(groupId)}&k=${encodeURIComponent(memberToken)}`,
    },
    201
  );
}

async function handleJoinGroup(db, request, groupId) {
  if (!(await checkRateLimit(db, request, 12))) {
    return errResponse("操作過於頻繁，請稍候幾分鐘再試。", 429);
  }
  let body;
  try {
    body = await request.json();
  } catch {
    return errResponse("無效的 JSON 請求格式", 400);
  }

  const nickname = cleanStr(body.nickname, 32);
  const contact = cleanStr(body.contact, 90);
  const note = cleanStr(body.note, 200);
  if (!nickname) return errResponse("請填寫您的暱稱或稱呼", 400);
  if (!contact || contact.length < 3) return errResponse("請填寫 LINE ID 或 Email（成團後才對同團顯示）", 400);

  const groupRow = await db.prepare(`SELECT * FROM groups WHERE id = ?`).bind(groupId).first();
  if (!groupRow) return errResponse("找不到這個團報", 404);
  if (groupRow.status === "cancelled" || groupRow.status === "completed") {
    return errResponse("此團報已結束或取消，無法加入", 409);
  }

  const today = todayTaipei();
  if (groupRow.status === "recruiting" && groupRow.deadline && groupRow.deadline < today) {
    return errResponse("此團報已超過截止日，您可以直接發起新的一團", 409);
  }

  // Prevent duplicate join by same browser token
  const existingHashes = await parseTokenHashes(request, body);
  const { results: currentMembers } = await db
    .prepare(`SELECT * FROM group_members WHERE group_id = ? ORDER BY joined_at ASC`)
    .bind(groupId)
    .all();
  const members = currentMembers || [];
  if (members.some((m) => existingHashes.has(m.token_hash))) {
    return errResponse("您已經在這個團報裡了", 409);
  }

  const activeCount = members.filter((m) => m.role !== "waitlist").length;
  const waitlistCount = members.filter((m) => m.role === "waitlist").length;

  let role = "member";
  if (activeCount >= groupRow.target_size || groupRow.status === "matched") {
    if (waitlistCount >= 3) {
      return errResponse("此團正取與候補名額皆已滿，建議直接幫這堂課再開新的一團！", 409);
    }
    role = "waitlist";
  }

  const memberId = makeShortId("m_");
  const memberToken = randomHex(20);
  const tokenHash = await sha256Hex(memberToken);
  const ts = nowIso();

  const stmts = [
    db
      .prepare(
        `INSERT INTO group_members (id, group_id, nickname, contact, note, role, confirmed, token_hash, joined_at)
         VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)`
      )
      .bind(memberId, groupId, nickname, contact, note, role, tokenHash, ts),
  ];

  // Auto-match once active seats reach target_size
  const nowMatched = role === "member" && activeCount + 1 >= groupRow.target_size && groupRow.status === "recruiting";
  if (nowMatched) {
    stmts.push(
      db
        .prepare(`UPDATE groups SET status = 'matched', matched_at = ? WHERE id = ?`)
        .bind(ts, groupId)
    );
  }

  await db.batch(stmts);

  const bundle = await fetchGroupBundle(db, groupId, new Set([tokenHash]));
  const origin = new URL(request.url).origin;
  return jsonResponse(
    {
      group: bundle,
      role,
      just_matched: nowMatched,
      member_token: memberToken,
      magic_url: `${origin}/?g=${encodeURIComponent(groupId)}&k=${encodeURIComponent(memberToken)}`,
    },
    201
  );
}

async function handleConfirmMember(db, request, groupId) {
  let body = {};
  try {
    body = await request.json();
  } catch {
    body = {};
  }
  const tokenHashes = await parseTokenHashes(request, body);
  if (tokenHashes.size === 0) return errResponse("缺少成員驗證金鑰", 401);

  const groupRow = await db.prepare(`SELECT * FROM groups WHERE id = ?`).bind(groupId).first();
  if (!groupRow) return errResponse("找不到這個團報", 404);
  if (groupRow.status !== "matched" && groupRow.status !== "completed") {
    return errResponse("成團後才可標記已完成向主辦單位報名", 409);
  }

  const { results: members } = await db
    .prepare(`SELECT * FROM group_members WHERE group_id = ?`)
    .bind(groupId)
    .all();
  const me = (members || []).find((m) => tokenHashes.has(m.token_hash) && m.role !== "waitlist");
  if (!me) return errResponse("僅正取同團成員可標記報名狀態", 403);

  const nextConfirmed = body.confirmed === false ? 0 : 1;
  const ts = nextConfirmed ? nowIso() : "";
  await db
    .prepare(`UPDATE group_members SET confirmed = ?, confirmed_at = ? WHERE id = ?`)
    .bind(nextConfirmed, ts, me.id)
    .run();

  // Check if all active members confirmed -> completed (or revert to matched)
  const { results: updatedMembers } = await db
    .prepare(`SELECT role, confirmed FROM group_members WHERE group_id = ?`)
    .bind(groupId)
    .all();
  const active = (updatedMembers || []).filter((m) => m.role !== "waitlist");
  const allConfirmed = active.length > 0 && active.every((m) => m.confirmed === 1);
  const nextStatus = allConfirmed ? "completed" : "matched";
  if (nextStatus !== groupRow.status) {
    await db.prepare(`UPDATE groups SET status = ? WHERE id = ?`).bind(nextStatus, groupId).run();
  }

  const bundle = await fetchGroupBundle(db, groupId, tokenHashes);
  return jsonResponse({ group: bundle });
}

async function handleLeaveGroup(db, request, groupId) {
  let body = {};
  try {
    body = await request.json();
  } catch {
    body = {};
  }
  const tokenHashes = await parseTokenHashes(request, body);
  if (tokenHashes.size === 0) return errResponse("缺少成員驗證金鑰", 401);

  const groupRow = await db.prepare(`SELECT * FROM groups WHERE id = ?`).bind(groupId).first();
  if (!groupRow) return errResponse("找不到這個團報", 404);

  const { results: members } = await db
    .prepare(`SELECT * FROM group_members WHERE group_id = ? ORDER BY joined_at ASC`)
    .bind(groupId)
    .all();
  const me = (members || []).find((m) => tokenHashes.has(m.token_hash));
  if (!me) return errResponse("您不在此團報名單中", 403);

  await db.prepare(`DELETE FROM group_members WHERE id = ?`).bind(me.id).run();

  const remaining = (members || []).filter((m) => m.id !== me.id);
  let promotedNickname = "";

  if (remaining.length === 0) {
    await db.prepare(`UPDATE groups SET status = 'cancelled' WHERE id = ?`).bind(groupId).run();
    return jsonResponse({ cancelled: true, promoted_nickname: "" });
  }

  const stmts = [];
  let activeRem = remaining.filter((m) => m.role !== "waitlist");
  const waitlistRem = remaining.filter((m) => m.role === "waitlist");

  // Promote earliest waitlist member if an active seat opened up
  if (me.role !== "waitlist" && activeRem.length < groupRow.target_size && waitlistRem.length > 0) {
    const nextInLine = waitlistRem[0];
    promotedNickname = nextInLine.nickname;
    stmts.push(
      db.prepare(`UPDATE group_members SET role = 'member' WHERE id = ?`).bind(nextInLine.id)
    );
    activeRem = [...activeRem, { ...nextInLine, role: "member" }];
  }

  // Transfer leader role if leader left
  if (me.role === "leader") {
    const newLeader = activeRem[0] || remaining[0];
    stmts.push(
      db.prepare(`UPDATE group_members SET role = 'leader' WHERE id = ?`).bind(newLeader.id),
      db.prepare(`UPDATE groups SET leader_token_hash = ? WHERE id = ?`).bind(newLeader.token_hash, groupId)
    );
  }

  // Recompute status (if dropped below target_size and wasn't manually locked? reopen recruiting!)
  if (activeRem.length < groupRow.target_size && groupRow.status !== "cancelled") {
    stmts.push(db.prepare(`UPDATE groups SET status = 'recruiting', matched_at = '' WHERE id = ?`).bind(groupId));
  }

  if (stmts.length > 0) await db.batch(stmts);

  const bundle = await fetchGroupBundle(db, groupId, new Set());
  return jsonResponse({ group: bundle, cancelled: false, promoted_nickname: promotedNickname });
}

async function handleLockGroup(db, request, groupId) {
  let body = {};
  try {
    body = await request.json();
  } catch {
    body = {};
  }
  const tokenHashes = await parseTokenHashes(request, body);
  if (tokenHashes.size === 0) return errResponse("缺少團主驗證金鑰", 401);

  const groupRow = await db.prepare(`SELECT * FROM groups WHERE id = ?`).bind(groupId).first();
  if (!groupRow) return errResponse("找不到這個團報", 404);
  if (!tokenHashes.has(groupRow.leader_token_hash)) {
    return errResponse("僅開團團主可提前結團", 403);
  }

  const { results: members } = await db
    .prepare(`SELECT * FROM group_members WHERE group_id = ? AND role != 'waitlist'`)
    .bind(groupId)
    .all();
  const activeCount = (members || []).length;
  if (activeCount < 2) {
    return errResponse("至少需 2 人以上才可提前結團解鎖聯絡方式", 409);
  }

  await db
    .prepare(`UPDATE groups SET status = 'matched', target_size = ?, matched_at = ? WHERE id = ?`)
    .bind(activeCount, nowIso(), groupId)
    .run();

  const bundle = await fetchGroupBundle(db, groupId, tokenHashes);
  return jsonResponse({ group: bundle });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname.startsWith("/api/")) {
      if (url.pathname === "/api/health") {
        let dbReady = false;
        if (env.DB) {
          try {
            await ensureSchema(env.DB);
            dbReady = true;
          } catch {
            dbReady = false;
          }
        }
        return jsonResponse({ ok: true, db_bound: !!env.DB, groups_enabled: dbReady });
      }

      if (!env.DB) {
        return errResponse(
          "團報資料庫（Cloudflare D1）尚未綁定完成，請站長於 Cloudflare 綁定 DB 後即可啟用。",
          503,
          { code: "DB_NOT_BOUND" }
        );
      }

      try {
        await ensureSchema(env.DB);

        if (url.pathname === "/api/groups" && request.method === "GET") {
          return await handleListGroups(env.DB, request);
        }
        if (url.pathname === "/api/groups" && request.method === "POST") {
          return await handleCreateGroup(env.DB, request);
        }

        const m = url.pathname.match(/^\/api\/groups\/([a-zA-Z0-9_-]+)\/(join|confirm|leave|lock)$/);
        if (m && request.method === "POST") {
          const [, gid, action] = m;
          if (action === "join") return await handleJoinGroup(env.DB, request, gid);
          if (action === "confirm") return await handleConfirmMember(env.DB, request, gid);
          if (action === "leave") return await handleLeaveGroup(env.DB, request, gid);
          if (action === "lock") return await handleLockGroup(env.DB, request, gid);
        }

        return errResponse("找不到此 API 端點", 404);
      } catch (err) {
        console.error("[pt-radar-api]", err);
        return errResponse("伺服器暫時忙碌，請稍後再試", 500);
      }
    }

    // Serve static assets from ./site
    return env.ASSETS.fetch(request);
  },
};
