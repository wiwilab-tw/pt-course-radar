-- WIWILAB PT Course Radar — Cloudflare D1 Schema (Group-Buy Matching, Zero-Escrow)

CREATE TABLE IF NOT EXISTS groups (
  id TEXT PRIMARY KEY,
  course_id TEXT NOT NULL,
  course_title TEXT NOT NULL,
  course_date TEXT NOT NULL DEFAULT '',
  course_url TEXT NOT NULL DEFAULT '',
  source_name TEXT NOT NULL DEFAULT '',
  target_size INTEGER NOT NULL DEFAULT 3,
  discount_note TEXT NOT NULL DEFAULT '',
  payment_mode TEXT NOT NULL DEFAULT 'self_pay', -- 'self_pay' | 'leader_pay'
  deadline TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'recruiting',     -- 'recruiting' | 'matched' | 'completed' | 'cancelled'
  leader_token_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  matched_at TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_groups_course ON groups(course_id, status);
CREATE INDEX IF NOT EXISTS idx_groups_status_created ON groups(status, created_at DESC);

CREATE TABLE IF NOT EXISTS group_members (
  id TEXT PRIMARY KEY,
  group_id TEXT NOT NULL,
  nickname TEXT NOT NULL,
  contact TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL DEFAULT 'member',           -- 'leader' | 'member' | 'waitlist'
  confirmed INTEGER NOT NULL DEFAULT 0,
  token_hash TEXT NOT NULL,
  joined_at TEXT NOT NULL,
  confirmed_at TEXT NOT NULL DEFAULT '',
  FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_members_group ON group_members(group_id, role, joined_at);
CREATE INDEX IF NOT EXISTS idx_members_token ON group_members(token_hash);

CREATE TABLE IF NOT EXISTS rate_limits (
  ip_hash TEXT NOT NULL,
  window_key TEXT NOT NULL,
  hits INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (ip_hash, window_key)
);

CREATE TABLE IF NOT EXISTS course_bookmarks (
  course_id TEXT NOT NULL,
  client_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (course_id, client_hash)
);

CREATE INDEX IF NOT EXISTS idx_bookmarks_course ON course_bookmarks(course_id);
