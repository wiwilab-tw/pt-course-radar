'use strict';

(function () {
  const LS_TOKENS = 'pt_radar_group_tokens_v1';
  const LS_PROFILE = 'pt_radar_group_profile_v1';

  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) =>
    String(s == null ? '' : s).replace(/[&<>"']/g, (m) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[m]));

  let DATA_REF = null;
  let ON_UPDATE = null;
  let GROUPS = [];
  let COUNTS_BY_COURSE = {};
  let ACTIVE_COUNT = 0;
  let API_STATE = 'loading'; // 'loading' | 'ready' | 'unconfigured' | 'error'
  let WALL_FILTER = 'all'; // 'all' | 'almost' | 'mine'

  // Modal state
  let modalMode = null; // { type: 'course', course } | { type: 'group', groupId } | { type: 'pick' }
  let showCreateForm = false;
  let joinGroupId = null;
  let recentMagic = null; // { groupId, magicUrl, role, justMatched }

  function loadTokens() {
    try {
      const raw = JSON.parse(localStorage.getItem(LS_TOKENS) || '{}');
      return raw && typeof raw === 'object' ? raw : {};
    } catch (_) {
      return {};
    }
  }

  function saveToken(groupId, token) {
    if (!groupId || !token) return;
    const map = loadTokens();
    map[groupId] = token;
    try {
      localStorage.setItem(LS_TOKENS, JSON.stringify(map));
    } catch (_) {}
  }

  function removeToken(groupId) {
    const map = loadTokens();
    delete map[groupId];
    try {
      localStorage.setItem(LS_TOKENS, JSON.stringify(map));
    } catch (_) {}
  }

  function loadProfile() {
    try {
      const p = JSON.parse(localStorage.getItem(LS_PROFILE) || '{}');
      return { nickname: p.nickname || '', contact: p.contact || '' };
    } catch (_) {
      return { nickname: '', contact: '' };
    }
  }

  function saveProfile(nickname, contact) {
    try {
      localStorage.setItem(LS_PROFILE, JSON.stringify({ nickname, contact }));
    } catch (_) {}
  }

  function tokenHeader() {
    const vals = Object.values(loadTokens()).filter(Boolean).slice(0, 40);
    return vals.length ? { 'X-Member-Tokens': vals.join(',') } : {};
  }

  function toast(msg) {
    const el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, 2600);
  }

  function copyText(text, okMsg) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => toast(okMsg)).catch(() => toast(text));
    } else {
      toast(text);
    }
  }

  function fmtStatusBadge(g) {
    if (g.status === 'completed') return '<span class="tag tag-free">全員已報名</span>';
    if (g.status === 'matched') return '<span class="tag tag-group-matched">已成團・聯絡已解鎖</span>';
    if (g.status === 'expired') return '<span class="tag tag-neutral">已逾截止日</span>';
    if (g.needed_count === 1) return '<span class="tag tag-mand">差 1 人即成團</span>';
    return `<span class="tag tag-group">招募中・差 ${g.needed_count} 人</span>`;
  }

  function fmtPayBadge(mode) {
    return mode === 'leader_pay'
      ? '<span class="tag tag-warn">團主統一彙整</span>'
      : '<span class="tag tag-free">各自匯款（推薦）</span>';
  }

  function courseById(cid) {
    return (DATA_REF?.items || []).find((x) => x.id === cid) || null;
  }

  async function apiFetch(path, opts = {}) {
    const headers = Object.assign(
      { 'Content-Type': 'application/json' },
      tokenHeader(),
      opts.headers || {}
    );
    const res = await fetch(path, { ...opts, headers, cache: 'no-store' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `HTTP ${res.status}`);
      err.status = res.status;
      err.code = data.code || '';
      throw err;
    }
    return data;
  }

  async function refreshGroups(silent = false) {
    try {
      const res = await apiFetch('/api/groups', { method: 'GET' });
      GROUPS = res.groups || [];
      COUNTS_BY_COURSE = res.counts_by_course || {};
      ACTIVE_COUNT = res.active_count || 0;
      API_STATE = 'ready';
    } catch (err) {
      if (err.code === 'DB_NOT_BOUND' || err.status === 503) {
        API_STATE = 'unconfigured';
      } else {
        API_STATE = 'error';
      }
      if (!silent) toast(err.message);
    }
    const cntEl = $('#cntGroups');
    if (cntEl) cntEl.textContent = ACTIVE_COUNT ? String(ACTIVE_COUNT) : '';
    if (ON_UPDATE) ON_UPDATE();
  }

  /* ---------- Render Group-Buy Wall Tab ---------- */
  function renderWall(data, searchQuery = '') {
    DATA_REF = data || DATA_REF;
    const mount = $('#groupsMount');
    if (!mount) return;
    mount.hidden = false;

    const q = (searchQuery || '').trim().toLowerCase();
    const tokens = loadTokens();
    const myGroupIds = new Set(Object.keys(tokens));

    let list = GROUPS.slice();
    if (WALL_FILTER === 'almost') {
      list = list.filter((g) => g.status === 'recruiting' && g.needed_count === 1);
    } else if (WALL_FILTER === 'mine') {
      list = list.filter((g) => !!g.viewer || myGroupIds.has(g.id));
    }
    if (q) {
      list = list.filter((g) =>
        `${g.course_title} ${g.source_name} ${g.discount_note}`.toLowerCase().includes(q)
      );
    }

    const mineCount = GROUPS.filter((g) => !!g.viewer || myGroupIds.has(g.id)).length;
    const almostCount = GROUPS.filter((g) => g.status === 'recruiting' && g.needed_count === 1).length;

    const headHtml = `
      <div class="group-wall-head">
        <div>
          <p class="group-wall-eyebrow">ZERO-ESCROW POOLING · 陌生人團報媒合</p>
          <h2 class="group-wall-title">PT 進修團報湊人牆</h2>
          <p class="group-wall-sub">找同場 PT 湊團報優惠。<strong>聯絡方式平常完全隱藏</strong>，湊滿成團後才向同團成員揭露；本站絕不經手任何學費金流。</p>
        </div>
        <button type="button" class="btn-solid" id="wallNewGroupBtn">＋ 發起新團報</button>
      </div>
      <div class="group-wall-bar">
        <div class="seg" id="wallFilterSeg">
          <button type="button" data-wf="all" class="${WALL_FILTER === 'all' ? 'active' : ''}">全部進行中 (${GROUPS.length})</button>
          <button type="button" data-wf="almost" class="${WALL_FILTER === 'almost' ? 'active' : ''}">差 1 人成團 (${almostCount})</button>
          <button type="button" data-wf="mine" class="${WALL_FILTER === 'mine' ? 'active' : ''}">我的團報 (${mineCount})</button>
        </div>
        <button type="button" class="link-btn" id="wallRefreshBtn">重新整理</button>
      </div>
    `;

    let bodyHtml = '';
    if (API_STATE === 'loading') {
      bodyHtml = '<div class="empty-box">載入團報牆資料中…</div>';
    } else if (API_STATE === 'unconfigured') {
      bodyHtml = `
        <div class="empty-box">
          <p style="margin:0 0 6px;font-weight:700;color:var(--ink)">團報資料庫（Cloudflare D1）正在啟用中</p>
          <p style="margin:0;font-size:13px">站長完成 Cloudflare D1 綁定後，即可立即開放全站 PT 發起與加入團報。</p>
        </div>`;
    } else if (API_STATE === 'error') {
      bodyHtml = `
        <div class="empty-box">
          <p style="margin:0 0 10px">暫時無法連線至團報服務</p>
          <button type="button" class="btn-outline" id="wallRetryBtn">重試連線</button>
        </div>`;
    } else if (!list.length) {
      bodyHtml = `
        <div class="empty-box">
          <p style="margin:0 0 12px;color:var(--ink-2)">${
            WALL_FILTER === 'mine'
              ? '你目前還沒有發起或加入任何團報。'
              : WALL_FILTER === 'almost'
              ? '目前還沒有「差 1 人」的團報，你可以點上方看看全部進行中的團或主動發起一團。'
              : '目前還沒有進行中的團報——來當第一位開團省團報費的 PT 吧！'
          }</p>
          <button type="button" class="btn-solid" id="wallEmptyNewBtn">選擇課程發起團報</button>
        </div>`;
    } else {
      bodyHtml = `<div class="group-grid">${list.map(renderWallCard).join('')}</div>`;
    }

    mount.innerHTML = headHtml + bodyHtml;

    $('#wallNewGroupBtn', mount)?.addEventListener('click', openCoursePickerModal);
    $('#wallEmptyNewBtn', mount)?.addEventListener('click', openCoursePickerModal);
    $('#wallRefreshBtn', mount)?.addEventListener('click', () => refreshGroups(false));
    $('#wallRetryBtn', mount)?.addEventListener('click', () => refreshGroups(false));
    $('#wallFilterSeg', mount)?.addEventListener('click', (e) => {
      const btn = e.target.closest('button[data-wf]');
      if (!btn) return;
      WALL_FILTER = btn.dataset.wf;
      renderWall(DATA_REF, searchQuery);
    });
    mount.querySelectorAll('[data-open-group]').forEach((el) => {
      el.addEventListener('click', () => openGroupDetailModal(el.dataset.openGroup));
    });
  }

  function renderWallCard(g) {
    const pct = Math.min(100, Math.round((g.filled_count / Math.max(1, g.target_size)) * 100));
    const isMine = !!g.viewer;
    const isDemo = !!g.is_demo;
    const actionLabel = isMine
      ? g.contacts_unlocked ? '查看聯絡方式與進度' : '管理我的團報'
      : g.status === 'recruiting'
      ? isDemo
        ? `上車體驗成團（差 ${g.needed_count} 人）`
        : `上車湊團（差 ${g.needed_count} 人）`
      : g.status === 'matched'
      ? isDemo ? '查看體驗成團／重置' : '已成團・排隊候補'
      : '查看詳情';

    return `
      <article class="group-card ${isMine ? 'is-mine' : ''} ${g.status === 'matched' ? 'is-matched' : ''} ${isDemo ? 'is-demo' : ''}">
        <div class="group-card-top">
          <div class="group-seat-box">
            <div class="group-seat-num">${g.filled_count}<span>/${g.target_size}</span></div>
            <div class="group-seat-lbl">${g.status === 'recruiting' ? `差 ${g.needed_count} 人` : g.status === 'completed' ? '全員完成' : '已成團'}</div>
          </div>
          <div class="group-card-meta">
            <div class="row-eyebrow">
              ${isDemo ? '<span class="tag tag-demo">DEMO 試用</span>' : ''}
              <span class="eyebrow-src">${esc(g.source_name || 'PT 進修課程')}</span>
              ${!isDemo && g.course_date ? `<span class="eyebrow-sep">·</span><span class="eyebrow-code">${esc(g.course_date)}</span>` : ''}
              ${isDemo ? '<span class="eyebrow-sep">·</span><span class="eyebrow-code">隨時可試</span>' : ''}
              ${isMine ? '<span class="tag tag-new">已參加</span>' : ''}
            </div>
            <h3 class="group-card-title">${esc(g.course_title)}</h3>
          </div>
        </div>

        <div class="group-prog"><div class="group-prog-fill ${g.status !== 'recruiting' ? 'is-done' : ''}" style="width:${pct}%"></div></div>

        <div class="row-meta" style="margin-top:8px">
          ${fmtStatusBadge(g)}
          ${fmtPayBadge(g.payment_mode)}
          ${g.discount_note ? `<span class="tag tag-credit">${esc(g.discount_note)}</span>` : ''}
          ${g.waitlist_count ? `<span class="meta-item" style="color:var(--ink-3)">候補 ${g.waitlist_count} 人</span>` : ''}
          ${g.deadline ? `<span class="meta-item" style="color:var(--ink-3)">湊團截止 ${esc(g.deadline.slice(5).replace('-', '/'))}</span>` : ''}
        </div>

        <div class="group-card-foot">
          <div class="group-mini-members">
            ${g.members.map((m) => `<span class="group-mini-pill">${esc(m.nickname)}${m.role === 'leader' ? '（團主）' : ''}${m.confirmed ? '・已報' : ''}</span>`).join('')}
          </div>
          <button type="button" class="${isMine || g.status === 'recruiting' ? 'btn-solid' : 'btn-outline'} btn-sm" data-open-group="${esc(g.id)}">${esc(actionLabel)}</button>
        </div>
      </article>
    `;
  }

  /* ---------- Modal Controllers ---------- */
  function openModalShell() {
    const m = $('#groupModal');
    if (m) m.hidden = false;
  }

  function closeModal() {
    const m = $('#groupModal');
    if (m) m.hidden = true;
    modalMode = null;
    showCreateForm = false;
    joinGroupId = null;
    recentMagic = null;
  }

  function openCoursePickerModal() {
    modalMode = { type: 'pick' };
    showCreateForm = false;
    joinGroupId = null;
    recentMagic = null;
    openModalShell();
    renderModal();
  }

  function openCourseModal(course) {
    if (!course) return;
    const existing = GROUPS.filter((g) => g.course_id === course.id && g.status !== 'cancelled');
    modalMode = { type: 'course', course };
    showCreateForm = existing.length === 0;
    joinGroupId = null;
    recentMagic = null;
    openModalShell();
    renderModal();
  }

  async function resetAllDemoPools(btn) {
    if (btn) { btn.disabled = true; btn.textContent = '重置中…'; }
    try {
      await apiFetch('/api/groups/demo/reset', { method: 'POST', body: '{}' });
      // Clear local tokens for all demo pools
      const tokens = loadTokens();
      for (const g of GROUPS) {
        if (g.is_demo) delete tokens[g.id];
      }
      ['grp_demo_sandbox', 'grp_demo_sandbox_6p', 'grp_demo_sandbox_full'].forEach((id) => delete tokens[id]);
      try { localStorage.setItem(LS_TOKENS, JSON.stringify(tokens)); } catch (_) {}
      recentMagic = null;
      await refreshGroups(true);
      if (modalMode?.type === 'group' && !GROUPS.some((x) => x.id === modalMode.groupId)) {
        modalMode = { type: 'group', groupId: 'grp_demo_sandbox' };
      }
      renderModal();
      toast('已重置全部 3 個體驗團（2/3、4/6、2/2 已成團），可重新展示！');
    } catch (err) {
      toast(err.message);
      if (btn) { btn.disabled = false; btn.textContent = '重置體驗團'; }
    }
  }

  async function openGroupDetailModal(groupId) {
    modalMode = { type: 'group', groupId };
    showCreateForm = false;
    joinGroupId = null;
    openModalShell();
    renderModal();
    try {
      const res = await apiFetch(`/api/groups?id=${encodeURIComponent(groupId)}`, { method: 'GET' });
      if (res.group) {
        const idx = GROUPS.findIndex((x) => x.id === res.group.id);
        if (idx >= 0) GROUPS[idx] = res.group;
        else GROUPS.unshift(res.group);
        renderModal();
      }
    } catch (err) {
      toast(err.message);
    }
  }

  function renderModal() {
    const box = $('#groupModalBody');
    const titleEl = $('#groupModalTitle');
    const eyeEl = $('#groupModalEyebrow');
    if (!box || !modalMode) return;

    if (API_STATE === 'unconfigured') {
      if (eyeEl) eyeEl.textContent = 'GROUP BUY · SETUP';
      if (titleEl) titleEl.textContent = '團報湊人功能啟用中';
      box.innerHTML = `
        <div class="group-safety-box">
          團報資料庫（Cloudflare D1）尚未綁定至本 Worker，待站長完成 D1 綁定後即可正式開團與上車。
        </div>`;
      return;
    }

    if (modalMode.type === 'pick') {
      if (eyeEl) eyeEl.textContent = 'START A POOL · 選擇課程';
      if (titleEl) titleEl.textContent = '選擇要發起團報的課程';
      const paidUpcoming = (DATA_REF?.items || [])
        .filter((x) => x.kind === 'course' && !x.eligibility?.doctor_only && !x.is_free)
        .filter((x) => !x.event_date || (x.event_end_date || x.event_date) >= (DATA_REF?.today || ''))
        .sort((a, b) => (a.event_date || '9999').localeCompare(b.event_date || '9999'));

      box.innerHTML = `
        <div class="field" style="margin-bottom:12px">
          <label for="grpPickSearch">搜尋想揪團的課程名稱或開課單位</label>
          <input type="search" id="grpPickSearch" placeholder="例：Movement Links、MASO、LTA、FM、PAK…" autocomplete="off">
        </div>
        <div class="group-pick-list" id="grpPickList"></div>
      `;
      const drawPick = (kw) => {
        const q = (kw || '').trim().toLowerCase();
        const filtered = (q
          ? paidUpcoming.filter((x) => `${x.title} ${x.source_name} ${x.price_raw}`.toLowerCase().includes(q))
          : paidUpcoming
        ).slice(0, 25);
        const listEl = $('#grpPickList', box);
        listEl.innerHTML = filtered.length
          ? filtered
              .map(
                (it) => `
              <button type="button" class="group-pick-row" data-pick-id="${esc(it.id)}">
                <div class="group-pick-meta">${esc(it.event_date || '待定')} · ${esc(it.source_name)}${it.price_raw ? ` · ${esc(it.price_raw)}` : ''}</div>
                <div class="group-pick-title">${esc(it.title)}</div>
              </button>`
              )
              .join('')
          : '<p style="color:var(--ink-3);font-size:13px;text-align:center;padding:16px 0">找不到符合的付費課程</p>';
        listEl.querySelectorAll('[data-pick-id]').forEach((b) => {
          b.addEventListener('click', () => {
            const c = courseById(b.dataset.pickId);
            if (c) openCourseModal(c);
          });
        });
      };
      drawPick('');
      $('#grpPickSearch', box)?.addEventListener('input', (e) => drawPick(e.target.value));
      setTimeout(() => $('#grpPickSearch', box)?.focus(), 40);
      return;
    }

    if (modalMode.type === 'course') {
      const course = modalMode.course;
      const isDemoCourse = !!course.is_demo || course.id === 'demo-group-try';
      const existing = GROUPS.filter((g) => g.course_id === course.id && g.status !== 'cancelled');
      if (eyeEl) eyeEl.textContent = isDemoCourse ? 'DEMO SANDBOX · 同課多團真實情境' : 'GROUP BUY · ZERO-ESCROW';
      if (titleEl) titleEl.textContent = isDemoCourse ? '同課多團湊人體驗' : '團報湊人';

      const courseCard = `
        <div class="group-course-ref">
          <div class="group-course-ref-meta">${isDemoCourse ? 'WIWILAB 體驗沙盒 · 隨時可試' : `${esc(course.source_name)}${course.event_date ? ` · ${esc(course.event_date)}` : ''}`}${course.price_raw ? ` · ${esc(course.price_raw)}` : ''}</div>
          ${
            isDemoCourse
              ? `<div class="group-course-ref-title">${esc(course.title)}</div>`
              : `<a class="group-course-ref-title" href="${esc(course.url)}" target="_blank" rel="noopener">${esc(course.title)}</a>`
          }
        </div>
      `;

      const demoCourseBanner = isDemoCourse
        ? `
          <div class="group-demo-banner">
            <div>
              <strong>真實情境示範：同一堂課可同時有多團在湊</strong>
              <p>下方預置 3 種常見門檻：<strong>2/3 團</strong>（上車瞬間解鎖聯絡）、<strong>4/6 大團</strong>（體驗未滿團隱私鎖定）、<strong>2/2 已成團</strong>（體驗排隊候補），也可點「＋ 另開新團」測試自己開團。</p>
            </div>
            <button type="button" class="btn-outline btn-sm" id="grpCourseResetDemoBtn">重置全部體驗團</button>
          </div>`
        : '';

      const existingHtml = existing.length
        ? `
          <div class="group-section-head">
            <span>這堂課目前有 ${existing.length} 團</span>
            <button type="button" class="link-btn" id="grpToggleCreateBtn">${showCreateForm ? '收合開團表單' : '＋ 另開新團'}</button>
          </div>
          <div class="group-compact-list">
            ${existing
              .map(
                (g) => `
              <div class="group-compact-item">
                <div>
                  <div class="row-meta" style="margin-top:0">
                    <strong>${g.filled_count}/${g.target_size} 人</strong>
                    ${fmtStatusBadge(g)}
                    ${fmtPayBadge(g.payment_mode)}
                  </div>
                  <div class="group-compact-sub">
                    團主：${esc(g.members[0]?.nickname || '—')}${g.discount_note ? ` · ${esc(g.discount_note)}` : ''}${g.deadline ? ` · 截止 ${esc(g.deadline)}` : ''}
                  </div>
                </div>
                <button type="button" class="${g.viewer || g.status === 'recruiting' ? 'btn-solid' : 'btn-outline'} btn-sm" data-open-gid="${esc(g.id)}">
                  ${g.viewer ? '進入團報' : g.status === 'recruiting' ? '上車湊團' : '候補／詳情'}
                </button>
              </div>`
              )
              .join('')}
          </div>`
        : '';

      const profile = loadProfile();
      const defaultDeadline = course.reg_end_date || '';
      const createFormHtml = showCreateForm
        ? `
          <form class="group-form" id="grpCreateForm">
            <div class="group-section-head" style="margin-top:${existing.length ? '14px' : '0'}">
              <span>發起新團報（您將成為團主）</span>
            </div>
            <div class="tracker-grid" style="margin-bottom:0">
              <div class="field">
                <label for="gcNick">您的稱呼／暱稱（公開顯示，必填）</label>
                <input type="text" id="gcNick" maxlength="32" required value="${esc(profile.nickname)}" placeholder="例：台北骨科 PT 小林">
              </div>
              <div class="field">
                <label for="gcTarget">目標成團人數（2–10 人）</label>
                <input type="number" id="gcTarget" min="2" max="10" value="3" required>
              </div>
            </div>
            <div class="field">
              <label for="gcContact">LINE ID 或 Email（成團後才向同團成員顯示，必填）</label>
              <input type="text" id="gcContact" maxlength="90" required value="${esc(profile.contact)}" placeholder="例：LINE ID: pt_lin123 或 email@example.com">
            </div>
            <div class="tracker-grid" style="margin-bottom:0">
              <div class="field">
                <label for="gcDiscount">團報優惠備註（選填）</label>
                <input type="text" id="gcDiscount" maxlength="90" placeholder="例：三人團報每人省 $3,200">
              </div>
              <div class="field">
                <label for="gcDeadline">預計湊團截止日（選填）</label>
                <input type="date" id="gcDeadline" value="${esc(defaultDeadline)}">
              </div>
            </div>
            <div class="field">
              <label>報名與繳費方式</label>
              <div class="group-radio-row">
                <label class="group-radio-card">
                  <input type="radio" name="gcPayMode" value="self_pay" checked>
                  <span><strong>各自報名匯款（推薦）</strong><small>每人各填主辦表單並寫同一個團主姓名，零金流風險</small></span>
                </label>
                <label class="group-radio-card">
                  <input type="radio" name="gcPayMode" value="leader_pay">
                  <span><strong>團主統一彙整</strong><small>主辦單位規定需單一窗口送件，成團後自行於 LINE 核對</small></span>
                </label>
              </div>
            </div>
            <div class="field">
              <label for="gcNote">給團友的一句話（選填）</label>
              <input type="text" id="gcNote" maxlength="200" placeholder="例：已確認有早鳥團報，成團後大家各自匯款填我名字即可">
            </div>
            <div class="group-safety-box">
              免金流聲明：本站僅協助 PT 同仁湊團媒合，<strong>絕不代收任何學費</strong>。您的聯絡方式於招募階段完全隱藏，僅在湊滿成團後對同團成員揭露。
            </div>
            <button type="submit" class="btn-solid" id="gcSubmitBtn" style="width:100%">確認發起團報</button>
          </form>`
        : '';

      box.innerHTML = courseCard + demoCourseBanner + existingHtml + createFormHtml;

      $('#grpCourseResetDemoBtn', box)?.addEventListener('click', (e) => resetAllDemoPools(e.currentTarget));
      $('#grpToggleCreateBtn', box)?.addEventListener('click', () => {
        showCreateForm = !showCreateForm;
        renderModal();
      });
      box.querySelectorAll('[data-open-gid]').forEach((b) => {
        b.addEventListener('click', () => openGroupDetailModal(b.dataset.openGid));
      });
      $('#grpCreateForm', box)?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = $('#gcSubmitBtn', box);
        const nickname = $('#gcNick', box).value.trim();
        const contact = $('#gcContact', box).value.trim();
        const target_size = Number($('#gcTarget', box).value);
        const discount_note = $('#gcDiscount', box).value.trim();
        const deadline = $('#gcDeadline', box).value.trim();
        const note = $('#gcNote', box).value.trim();
        const payment_mode = ($('input[name="gcPayMode"]:checked', box)?.value) || 'self_pay';

        btn.disabled = true;
        btn.textContent = '建立中…';
        try {
          const res = await apiFetch('/api/groups', {
            method: 'POST',
            body: JSON.stringify({
              course_id: course.id,
              course_title: course.title,
              course_date: course.event_date || '',
              course_url: course.url || '',
              source_name: course.source_name || '',
              nickname,
              contact,
              target_size,
              discount_note,
              deadline,
              note,
              payment_mode,
            }),
          });
          saveProfile(nickname, contact);
          saveToken(res.group.id, res.member_token);
          recentMagic = { groupId: res.group.id, magicUrl: res.magic_url, role: 'leader', justMatched: false };
          await refreshGroups(true);
          modalMode = { type: 'group', groupId: res.group.id };
          renderModal();
          toast('開團成功！已自動保存你的團主金鑰');
        } catch (err) {
          toast(err.message);
          btn.disabled = false;
          btn.textContent = '確認發起團報';
        }
      });
      return;
    }

    if (modalMode.type === 'group') {
      const g = GROUPS.find((x) => x.id === modalMode.groupId);
      if (!g) {
        if (eyeEl) eyeEl.textContent = 'GROUP BUY';
        if (titleEl) titleEl.textContent = '載入團報詳情中…';
        box.innerHTML = '<div class="empty-box">讀取中…</div>';
        return;
      }

      const isDemo = !!g.is_demo;
      if (eyeEl) eyeEl.textContent = isDemo ? 'DEMO SANDBOX · 團報體驗沙盒' : `GROUP #${g.id.toUpperCase()} · ZERO-ESCROW`;
      if (titleEl) titleEl.textContent = g.status === 'recruiting' ? `${isDemo ? '體驗團' : '團報'}招募中（${g.filled_count}/${g.target_size} 人）` : g.status === 'completed' ? '全員已完成報名' : '已成團！聯絡方式已解鎖';

      const shareUrl = `${window.location.origin}/?g=${encodeURIComponent(g.id)}`;
      const myToken = loadTokens()[g.id] || '';
      const magicUrl = myToken ? `${window.location.origin}/?g=${encodeURIComponent(g.id)}&k=${encodeURIComponent(myToken)}` : '';
      const pct = Math.min(100, Math.round((g.filled_count / Math.max(1, g.target_size)) * 100));

      const demoGuideBanner = isDemo
        ? `
          <div class="group-demo-banner">
            <div>
              <strong>沙盒體驗模式（非真實課程）</strong>
              <p>隨意填寫暱稱與測試用 LINE ID 上車即可體驗完整流程；隨時可切換本課其他體驗團或一鍵重置全部 3 團。</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn-outline btn-sm" id="grpBackDemoListBtn">← 看同課全部體驗團</button>
              <button type="button" class="btn-outline btn-sm" id="grpResetDemoBtn">重置全部體驗團</button>
            </div>
          </div>`
        : '';

      const justJoinedBanner =
        recentMagic && recentMagic.groupId === g.id
          ? `
          <div class="group-magic-box">
            <strong>${recentMagic.justMatched ? '恭喜成團！已立即解鎖全團聯絡方式' : recentMagic.role === 'waitlist' ? '已排入候補席（若有人退出將自動遞補）' : '已成功加入本團！'}</strong>
            <p>系統已將您的身分金鑰儲存在這台瀏覽器；若想在手機或其他裝置查看成團後的聯絡方式，請妥善保存下方「專屬通行連結」（請勿公開貼到社團）。</p>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
              <button type="button" class="btn-solid btn-sm" id="grpCopyMagicBtn">複製我的專屬通行連結</button>
              <button type="button" class="btn-outline btn-sm" id="grpCopyShareBtnTop">複製公開揪團連結（找下一位）</button>
            </div>
          </div>`
          : '';

      const membersHtml = `
        <div class="group-section-head">
          <span>正取名單（${g.filled_count} / ${g.target_size}）${g.status !== 'recruiting' ? ` · 已完成報名 ${g.confirmed_count}/${g.filled_count}` : ''}</span>
        </div>
        <div class="group-member-list">
          ${g.members
            .map(
              (m) => `
            <div class="group-member-row ${m.is_self ? 'is-self' : ''}">
              <div class="group-member-main">
                <div class="group-member-name">
                  <strong>${esc(m.nickname)}</strong>
                  ${m.role === 'leader' ? '<span class="tag tag-neutral">團主</span>' : ''}
                  ${m.is_self ? '<span class="tag tag-new">我</span>' : ''}
                  ${m.confirmed ? '<span class="tag tag-free">已向主辦報名</span>' : ''}
                </div>
                ${m.note ? `<div class="group-member-note">${esc(m.note)}</div>` : ''}
                ${
                  m.contact
                    ? `<div class="group-contact-line">
                         <span>聯絡方式：<code>${esc(m.contact)}</code></span>
                         <button type="button" class="link-btn" data-copy-contact="${esc(m.contact)}">複製</button>
                       </div>`
                    : `<div class="group-contact-locked">${g.viewer ? '湊滿成團後自動顯示聯絡方式' : '僅對成團後的同團成員顯示'}</div>`
                }
              </div>
            </div>`
            )
            .join('')}
        </div>
      `;

      const waitlistHtml = g.waitlist.length
        ? `
        <div class="group-section-head" style="margin-top:12px">
          <span>候補順位（${g.waitlist.length} 人）— 正取退出時依序自動遞補</span>
        </div>
        <div class="group-mini-members" style="margin-bottom:12px">
          ${g.waitlist.map((w, i) => `<span class="group-mini-pill">#${i + 1} ${esc(w.nickname)}${w.is_self ? '（我）' : ''}</span>`).join('')}
        </div>`
        : '';

      // Action zone depending on viewer membership
      let actionZone = '';
      if (g.viewer) {
        const confirmBtn =
          g.viewer.role !== 'waitlist' && (g.status === 'matched' || g.status === 'completed')
            ? `<button type="button" class="${g.viewer.confirmed ? 'btn-outline' : 'btn-solid'}" id="grpConfirmBtn">${
                g.viewer.confirmed ? '已標記完成報名（點此取消）' : '我已向主辦單位完成報名'
              }</button>`
            : '';
        const lockBtn =
          g.viewer.is_leader && g.status === 'recruiting' && g.filled_count >= 2
            ? `<button type="button" class="btn-outline" id="grpLockBtn">提早結團（${g.filled_count} 人立即解鎖聯絡方式）</button>`
            : '';

        actionZone = `
          <div class="group-actions-stack">
            ${confirmBtn}
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn-outline btn-sm" id="grpCopyShareBtn">複製公開揪團連結（貼 FB／LINE）</button>
              ${magicUrl ? '<button type="button" class="btn-outline btn-sm" id="grpCopyMagicBtn2">複製我的專屬連結</button>' : ''}
              ${lockBtn}
              <button type="button" class="link-btn" id="grpLeaveBtn" style="margin-left:auto;color:var(--danger-ink)">退出本團</button>
            </div>
          </div>`;
      } else if (g.status === 'recruiting' || g.status === 'matched') {
        const isWaitlist = g.status === 'matched' || g.filled_count >= g.target_size;
        const profile = loadProfile();
        actionZone = `
          <form class="group-form" id="grpJoinForm" style="margin-top:14px">
            <div class="group-section-head">
              <span>${isWaitlist ? '加入候補席（若正取退出將自動補上）' : `加入此團（再加你就 ${g.filled_count + 1}/${g.target_size} 人）`}</span>
            </div>
            <div class="tracker-grid" style="margin-bottom:0">
              <div class="field">
                <label for="gjNick">您的稱呼／暱稱（公開顯示，必填）</label>
                <input type="text" id="gjNick" maxlength="32" required value="${esc(profile.nickname)}" placeholder="${isDemo ? '例：體驗測試 PT 小明' : '例：台中診所 PT 小陳'}">
              </div>
              <div class="field">
                <label for="gjContact">LINE ID 或 Email（成團才解鎖，必填）</label>
                <input type="text" id="gjContact" maxlength="90" required value="${esc(profile.contact)}" placeholder="${isDemo ? '例：LINE: demo_test（填假資料即可）' : 'LINE ID 或 Email'}">
              </div>
            </div>
            <div class="field">
              <label for="gjNote">備註（選填）</label>
              <input type="text" id="gjNote" maxlength="200" placeholder="例：已確認時間可以，成團馬上匯款">
            </div>
            <div class="group-safety-box">
              免金流提醒：本站不經手學費，請於成團後自行向主辦單位報名繳費並核對簡章。
            </div>
            <button type="submit" class="btn-solid" id="gjSubmitBtn" style="width:100%">${isWaitlist ? '排隊候補' : '確認上車湊團'}</button>
          </form>`;
      }

      box.innerHTML = `
        <div class="group-course-ref">
          <div class="group-course-ref-meta">${isDemo ? 'WIWILAB 體驗沙盒 · 隨時可試' : `${esc(g.source_name)}${g.course_date ? ` · ${esc(g.course_date)}` : ''}`}</div>
          ${
            isDemo
              ? `<div class="group-course-ref-title">${esc(g.course_title)}</div>`
              : `<a class="group-course-ref-title" href="${esc(g.course_url || '#')}" target="_blank" rel="noopener">${esc(g.course_title)}</a>`
          }
          <div class="row-meta" style="margin-top:6px">
            ${isDemo ? '<span class="tag tag-demo">DEMO 試用</span>' : ''}
            ${fmtStatusBadge(g)}
            ${fmtPayBadge(g.payment_mode)}
            ${g.discount_note ? `<span class="tag tag-credit">${esc(g.discount_note)}</span>` : ''}
            ${g.deadline ? `<span class="meta-item" style="color:var(--ink-3)">截止 ${esc(g.deadline)}</span>` : ''}
          </div>
          <div class="group-prog" style="margin-top:10px"><div class="group-prog-fill ${g.status !== 'recruiting' ? 'is-done' : ''}" style="width:${pct}%"></div></div>
        </div>
        ${demoGuideBanner}
        ${justJoinedBanner}
        ${membersHtml}
        ${waitlistHtml}
        ${actionZone}
      `;

      $('#grpBackDemoListBtn', box)?.addEventListener('click', () => {
        openCourseModal({
          id: 'demo-group-try',
          is_demo: true,
          source_name: 'WIWILAB 體驗沙盒',
          title: g.course_title,
          url: g.course_url || '#',
          event_date: '2099-12-31',
          price_raw: '原價 $14,500・2/3/6 人多階團報（體驗示範）',
        });
      });
      $('#grpResetDemoBtn', box)?.addEventListener('click', (e) => resetAllDemoPools(e.currentTarget));

      box.querySelectorAll('[data-copy-contact]').forEach((b) => {
        b.addEventListener('click', () => copyText(b.dataset.copyContact, '已複製聯絡方式'));
      });
      $('#grpCopyMagicBtn', box)?.addEventListener('click', () => copyText(recentMagic.magicUrl, '已複製專屬通行連結（請妥善保存）'));
      $('#grpCopyMagicBtn2', box)?.addEventListener('click', () => copyText(magicUrl, '已複製專屬通行連結'));
      $('#grpCopyShareBtnTop', box)?.addEventListener('click', () => copyText(shareUrl, '已複製公開揪團連結，可貼到社團找下一位'));
      $('#grpCopyShareBtn', box)?.addEventListener('click', () => copyText(shareUrl, '已複製公開揪團連結，可貼到社團找團友'));

      $('#grpJoinForm', box)?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const btn = $('#gjSubmitBtn', box);
        const nickname = $('#gjNick', box).value.trim();
        const contact = $('#gjContact', box).value.trim();
        const note = $('#gjNote', box).value.trim();
        btn.disabled = true;
        btn.textContent = '加入中…';
        try {
          const res = await apiFetch(`/api/groups/${encodeURIComponent(g.id)}/join`, {
            method: 'POST',
            body: JSON.stringify({ nickname, contact, note }),
          });
          saveProfile(nickname, contact);
          saveToken(g.id, res.member_token);
          recentMagic = { groupId: g.id, magicUrl: res.magic_url, role: res.role, justMatched: !!res.just_matched };
          await refreshGroups(true);
          renderModal();
          toast(res.just_matched ? '恭喜成團！聯絡方式已解鎖' : res.role === 'waitlist' ? '已排入候補名單' : '成功加入團報！');
        } catch (err) {
          toast(err.message);
          btn.disabled = false;
          btn.textContent = '確認上車湊團';
        }
      });

      $('#grpConfirmBtn', box)?.addEventListener('click', async () => {
        try {
          await apiFetch(`/api/groups/${encodeURIComponent(g.id)}/confirm`, {
            method: 'POST',
            body: JSON.stringify({ confirmed: !g.viewer.confirmed }),
          });
          await refreshGroups(true);
          renderModal();
          toast(!g.viewer.confirmed ? '已標記完成報名！' : '已取消完成標記');
        } catch (err) {
          toast(err.message);
        }
      });

      $('#grpLockBtn', box)?.addEventListener('click', async () => {
        if (!window.confirm(`確定以目前 ${g.filled_count} 人提早結團並立即解鎖聯絡方式？`)) return;
        try {
          await apiFetch(`/api/groups/${encodeURIComponent(g.id)}/lock`, { method: 'POST', body: '{}' });
          await refreshGroups(true);
          renderModal();
          toast('已提早結團，聯絡方式已向全團解鎖！');
        } catch (err) {
          toast(err.message);
        }
      });

      $('#grpLeaveBtn', box)?.addEventListener('click', async () => {
        if (!window.confirm('確定要退出這個團報？若有候補成員將會自動遞補您的位子。')) return;
        try {
          const res = await apiFetch(`/api/groups/${encodeURIComponent(g.id)}/leave`, { method: 'POST', body: '{}' });
          removeToken(g.id);
          await refreshGroups(true);
          if (res.cancelled) {
            closeModal();
            toast('已退出並取消空團');
          } else {
            recentMagic = null;
            renderModal();
            toast(res.promoted_nickname ? `已退出，候補「${res.promoted_nickname}」已自動遞補` : '已退出本團');
          }
        } catch (err) {
          toast(err.message);
        }
      });
    }
  }

  function wireModalEvents() {
    const m = $('#groupModal');
    if (!m) return;
    $('#groupModalClose')?.addEventListener('click', closeModal);
    m.addEventListener('click', (e) => { if (e.target === m) closeModal(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !m.hidden) closeModal(); });
  }

  function consumeUrlDeepLink() {
    try {
      const url = new URL(window.location.href);
      const gid = (url.searchParams.get('g') || '').trim();
      const key = (url.searchParams.get('k') || '').trim();
      if (gid && key) {
        saveToken(gid, key);
        url.searchParams.delete('k');
        window.history.replaceState({}, '', url.pathname + (url.search ? url.search : '') + url.hash);
      }
      return gid;
    } catch (_) {
      return '';
    }
  }

  window.PTGroups = {
    async init(data, onUpdate) {
      DATA_REF = data;
      ON_UPDATE = onUpdate;
      wireModalEvents();
      const deepGid = consumeUrlDeepLink();
      await refreshGroups(true);
      if (deepGid) {
        openGroupDetailModal(deepGid);
      }
    },
    getCourseCount(courseId) {
      return COUNTS_BY_COURSE[courseId] || null;
    },
    getActiveCount() {
      return ACTIVE_COUNT;
    },
    renderWall,
    openCourseModal,
    openGroupDetailModal,
    openCoursePickerModal,
    refresh: refreshGroups,
  };
})();
