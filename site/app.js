'use strict';

(function () {
  const LS_FILTERS = 'pt_radar_filters_v2';
  const LS_STARS = 'pt_radar_stars_v1';
  const LS_VISIT = 'pt_radar_visit_v1';
  const LS_TRACKER = 'pt_radar_tracker_v1';
  const LS_THEME = 'pt_radar_theme';
  const LS_GUIDE = 'pt_radar_guide_seen_v1';
  const LS_CID = 'pt_radar_cid_v1';
  const LS_BM_SYNCED = 'pt_radar_bm_synced_v1';

  const SVG = {
    star: '<svg class="ico ico-sm" viewBox="0 0 24 24" aria-hidden="true"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
    cal: '<svg class="ico ico-sm" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
    link: '<svg class="ico ico-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>',
    doc: '<svg class="ico ico-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
    ext: '<svg class="ico ico-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>',
    users: '<svg class="ico ico-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  };

  let DATA = null;
  let HEALTH = null;
  let BOOKMARKS = {}; // { [course_id]: number }

  const DEMO_COURSE = {
    id: 'demo-group-try',
    kind: 'course',
    is_demo: true,
    source_id: 'demo',
    source_name: 'WIWILAB 體驗沙盒',
    title: '【團報功能體驗課・非真實開課】進階脊椎徒手評估工作坊（示範沙盒）',
    url: 'https://pt.wiwilab.com/#demo-group-try',
    event_date: '2099-12-31',
    location_tags: ['online'],
    location_raw: '隨時可試・不收費・可一鍵重置恢復 2/3',
    domains: ['ortho'],
    credits: { has_pt_credit: true, credit_text: '示範積分 12 點' },
    eligibility: { doctor_only: false, student_ok: true },
    is_free: false,
    price_member_free: false,
    price_min: 9500,
    price_raw: '原價 $14,500・2/3/6 人多階團報（體驗示範）',
  };

  function isDemoHidden() {
    try { return sessionStorage.getItem('pt_radar_hide_demo') === '1'; } catch (_) { return false; }
  }

  function renderDemoSection() {
    if (isDemoHidden()) return '';
    if (state.tab !== 'courses' || state.q.trim() || state.starredOnly || state.calDay) return '';
    const hasFilter =
      state.quickPtCredit || state.quickMandatory || state.quickLtc ||
      state.quickOnline || state.quickFree || state.quickStudent ||
      state.sources.size || state.domains.size || state.methods.size ||
      state.locations.size || state.months.size;
    if (hasFilter) return '';

    const starred = state.stars.has(DEMO_COURSE.id);
    const bmCount = getBookmarkCount(DEMO_COURSE.id);
    const grpStat = window.PTGroups ? window.PTGroups.getCourseCount(DEMO_COURSE.id) : null;
    const totalPools = grpStat ? (grpStat.recruiting + grpStat.matched) : 3;
    const grpBtnLabel = totalPools >= 2
      ? `揪團（${totalPools} 團）`
      : grpStat && grpStat.recruiting > 0
      ? `揪團 ${grpStat.best_filled}/${grpStat.best_target}`
      : '已成團（可重置）';
    const grpPillHtml = grpStat
      ? grpStat.recruiting > 0
        ? totalPools >= 2
          ? `<button type="button" class="tag tag-group" data-group-course="demo-group-try">${totalPools} 團進行中・最快差 ${grpStat.min_needed} 人成團</button>`
          : `<button type="button" class="tag tag-group" data-group-course="demo-group-try">揪團 ${grpStat.best_filled}/${grpStat.best_target}・差 ${grpStat.min_needed} 人即成團</button>`
        : `<button type="button" class="tag tag-group-matched" data-group-course="demo-group-try">${totalPools} 團皆已成團・點我體驗候補或重置</button>`
      : '<button type="button" class="tag tag-group" data-group-course="demo-group-try">3 團進行中・最快差 1 人成團</button>';
    const starTip = bmCount > 0
      ? `已有 ${bmCount} 人測試收藏・點擊${starred ? '取消' : '試用收藏'}`
      : '試點星號收藏，立即看全站熱門度計數變化';

    return `
      <section class="month-group demo-section" aria-label="功能體驗沙盒">
        <div class="month-head demo-head">
          <h2>功能體驗課（歡迎試用同課多團湊人與收藏熱度）</h2>
          <button type="button" class="link-btn" id="hideDemoBtn">暫時隱藏</button>
        </div>
        <div class="list-sheet demo-sheet">
          <article class="row-item is-demo" data-id="demo-group-try">
            <div class="row-date">
              <div class="date-main">DEMO</div>
              <div class="date-sub">隨時可試</div>
              <span class="date-loc">體驗沙盒</span>
            </div>
            <div class="row-body">
              <div class="row-eyebrow">
                <span class="tag tag-demo">DEMO 試用</span>
                <span class="eyebrow-sep">·</span>
                <span class="eyebrow-src">WIWILAB 體驗沙盒</span>
                <span class="eyebrow-sep">·</span>
                <span>非真實開課</span>
              </div>
              <h3 class="row-title">
                <button type="button" class="demo-title-btn" data-group-course="demo-group-try">${escHtml(DEMO_COURSE.title)}</button>
              </h3>
              <div class="row-meta">
                <span class="tag tag-credit">PT 12 點（示範）</span>
                <span class="meta-item">原價 $14,500・2/3/6 人多階團報</span>
                ${grpPillHtml}
              </div>
              <p class="row-summary" style="white-space:normal">模擬真實 PT 社團「同課多團並存」情境：點右側「揪團（${totalPools} 團）」可分別試用 2/3（立即成團解鎖）、4/6（未滿團隱私保護）、2/2（滿團候補）與自開新團，隨時可一鍵重置。</p>
            </div>
            <div class="row-actions">
              <button type="button" class="act-group has-group" data-group-course="demo-group-try" data-tip="點我查看本課 3 種體驗團並試用" aria-label="體驗團報湊人">${SVG.users}<span>${escHtml(grpBtnLabel)}</span></button>
              <button type="button" class="act-icon act-star ${starred ? 'starred' : ''} ${bmCount > 0 ? 'has-count' : ''}" data-star="demo-group-try" data-tip="${escHtml(starTip)}" aria-label="試用收藏課程">${SVG.star}${bmCount > 0 ? `<span class="star-cnt">${bmCount}</span>` : ''}<span class="act-lbl">${starred ? '已收藏' : '收藏'}</span></button>
            </div>
          </article>
        </div>
      </section>
    `;
  }

  function getClientId() {
    try {
      let cid = localStorage.getItem(LS_CID);
      if (cid && /^[a-zA-Z0-9_-]{16,96}$/.test(cid)) return cid;
      const buf = new Uint8Array(16);
      if (window.crypto && crypto.getRandomValues) {
        crypto.getRandomValues(buf);
        cid = Array.from(buf, b => b.toString(16).padStart(2, '0')).join('');
      } else {
        cid = `${Date.now().toString(36)}_${Math.random().toString(36).slice(2)}_${Math.random().toString(36).slice(2)}`;
      }
      localStorage.setItem(LS_CID, cid);
      return cid;
    } catch (_) {
      return '';
    }
  }

  function getBookmarkCount(courseId) {
    return Number(BOOKMARKS[courseId]) || 0;
  }

  function getPopularityScore(it) {
    const bm = getBookmarkCount(it.id);
    const grp = window.PTGroups ? window.PTGroups.getCourseCount(it.id) : null;
    const grpInterest = grp ? (grp.members_count || grp.best_filled || 1) : 0;
    return bm + grpInterest * 2;
  }

  async function loadBookmarkCounts() {
    const cid = getClientId();
    const headers = cid ? { 'X-Client-Id': cid } : {};
    try {
      const hasLocalStars = state.stars.size > 0;
      let synced = false;
      try { synced = Boolean(localStorage.getItem(LS_BM_SYNCED)); } catch (_) {}

      let res;
      if (hasLocalStars && !synced) {
        res = await fetch('/api/bookmarks/sync', {
          method: 'POST',
          headers: Object.assign({ 'Content-Type': 'application/json' }, headers),
          body: JSON.stringify({ course_ids: [...state.stars] }),
          cache: 'no-store',
        });
        if (res.ok) {
          try { localStorage.setItem(LS_BM_SYNCED, '1'); } catch (_) {}
        }
      } else {
        res = await fetch('/api/bookmarks', { method: 'GET', headers, cache: 'no-store' });
      }
      if (!res.ok) return;
      const data = await res.json();
      if (data && data.counts && typeof data.counts === 'object') {
        BOOKMARKS = data.counts;
        renderAll();
      }
    } catch (_) {
      // Graceful degradation on offline / static preview
    }
  }

  async function syncStarToggle(courseId, saved) {
    const prev = getBookmarkCount(courseId);
    const optimistic = Math.max(0, prev + (saved ? 1 : -1));
    if (optimistic > 0) BOOKMARKS[courseId] = optimistic;
    else delete BOOKMARKS[courseId];
    renderAll();

    const cid = getClientId();
    try {
      const res = await fetch('/api/bookmarks', {
        method: 'POST',
        headers: Object.assign(
          { 'Content-Type': 'application/json' },
          cid ? { 'X-Client-Id': cid } : {}
        ),
        body: JSON.stringify({ course_id: courseId, saved }),
        cache: 'no-store',
      });
      if (!res.ok) return;
      const data = await res.json();
      if (typeof data.count === 'number') {
        if (data.count > 0) BOOKMARKS[courseId] = data.count;
        else delete BOOKMARKS[courseId];
        renderAll();
      }
    } catch (_) {}
  }

  const state = {
    tab: 'courses',
    q: '',
    sort: 'event',
    quickPtCredit: false,
    quickMandatory: false,
    quickLtc: false,
    quickOnline: false,
    quickFree: false,
    quickStudent: false,
    sources: new Set(),
    domains: new Set(),
    methods: new Set(),
    locations: new Set(),
    months: new Set(),
    hidePast: true,
    hideDoctorOnly: true,
    starredOnly: false,
    stars: new Set(),
    prevVisitTs: '',
    calMonth: null,
    calDay: null,
  };

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const DOW = ['週日', '週一', '週二', '週三', '週四', '週五', '週六'];

  function fmtDateLocal(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  function todayStr() {
    return (DATA && DATA.today) || fmtDateLocal(new Date());
  }

  function isPastCourse(it) {
    const end = it.event_end_date || it.event_date;
    return Boolean(end && end < todayStr());
  }

  function daysUntil(dateStr) {
    if (!dateStr) return null;
    const t = new Date(`${todayStr()}T00:00:00`);
    const target = new Date(`${dateStr}T00:00:00`);
    if (isNaN(target.getTime())) return null;
    return Math.round((target - t) / 86400000);
  }

  function escHtml(s) {
    return String(s || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  let toastTimer = null;
  function showToast(msg) {
    const t = $('#toast');
    if (!t) return;
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 2200);
  }

  /* ---------- Clean Display Formatters ---------- */
  function formatDateCell(it) {
    if (!it.event_date) return { main: '日期待定', sub: '' };
    const start = it.event_date;
    const end = it.event_end_date || start;
    const mmdd = s => s.slice(5).replace('-', '/');
    const dt = new Date(`${start}T00:00:00`);
    const dow = isNaN(dt.getTime()) ? '' : DOW[dt.getDay()];

    if (end !== start) {
      return { main: mmdd(start), sub: `至 ${mmdd(end)}` };
    }
    return { main: mmdd(start), sub: dow };
  }

  function formatPtCreditShort(c) {
    if (!c || !c.has_pt_credit) return '';
    const raw = c.credit_text || '';
    const pending = raw.includes('申請中') ? '（申請中）' : '';
    if (c.pt_total) {
      return `PT ${c.pt_total} 點${pending}`;
    }
    const m = raw.match(/(\d+(?:\.\d+)?)\s*(?:點|學分|積分)/);
    if (m) {
      return `PT ${m[1]} 點${pending}`;
    }
    return `PT 積分${pending}`;
  }

  function formatMandatoryLabel(it) {
    const hay = `${it.title || ''} ${it.credits?.credit_text || ''}`;
    const tags = [];
    if (/感控|感染管制|手部衛生|clean\s*hands/i.test(hay)) tags.push('感控');
    if (/性別|性平/.test(hay)) tags.push('性別');
    if (/職安法|法規/.test(hay)) tags.push('法規');
    if (/倫理/.test(hay)) tags.push('倫理');
    if (!tags.length) return '品質／倫理／法規';
    return tags.slice(0, 2).join('・');
  }

  function formatPriceShort(it) {
    if (it.is_free) return { text: '免費', highlight: true };
    if (it.price_member_free) {
      if (it.price_min && it.price_min > 0) {
        return { text: `會員免費 / 他員 $${it.price_min.toLocaleString()}`, highlight: true };
      }
      return { text: '會員免費', highlight: true };
    }
    if (it.price_raw) {
      const cleaned = it.price_raw.replace(/NT\$\s*/gi, '$').replace(/\s*~\s*/g, '–');
      return { text: cleaned, highlight: false };
    }
    if (it.price_min != null && it.price_min > 0) {
      return { text: `$${it.price_min.toLocaleString()}`, highlight: false };
    }
    return null;
  }

  function cleanSummary(raw) {
    if (!raw) return '';
    let s = raw.replace(/https?:\/\/\S+/g, '').replace(/\s+/g, ' ').trim();
    // Skip pure platform boilerplate
    if (/^(台北市物理治療師公會|台中市物理治療師公會|TPTA 協辦|藍海學苑專業實務課程)/.test(s)) return '';
    return s;
  }

  /* ---------- Theme ---------- */
  function initTheme() {
    const saved = localStorage.getItem(LS_THEME);
    if (saved) document.documentElement.setAttribute('data-theme', saved);
    else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      document.documentElement.setAttribute('data-theme', 'dark');
    }
  }

  /* ---------- Persistence ---------- */
  function loadState() {
    try {
      const raw = JSON.parse(localStorage.getItem(LS_FILTERS) || '{}');
      if (raw.sort) state.sort = raw.sort;
      if (typeof raw.hidePast === 'boolean') state.hidePast = raw.hidePast;
      if (typeof raw.hideDoctorOnly === 'boolean') state.hideDoctorOnly = raw.hideDoctorOnly;
      if (typeof raw.quickPtCredit === 'boolean') state.quickPtCredit = raw.quickPtCredit;
      if (typeof raw.quickMandatory === 'boolean') state.quickMandatory = raw.quickMandatory;
      if (typeof raw.quickLtc === 'boolean') state.quickLtc = raw.quickLtc;
      if (typeof raw.quickOnline === 'boolean') state.quickOnline = raw.quickOnline;
      if (typeof raw.quickFree === 'boolean') state.quickFree = raw.quickFree;
      if (typeof raw.quickStudent === 'boolean') state.quickStudent = raw.quickStudent;
      ['sources', 'domains', 'methods', 'locations', 'months'].forEach(k => {
        if (Array.isArray(raw[k])) state[k] = new Set(raw[k]);
      });
    } catch (_) {}

    try {
      const stars = JSON.parse(localStorage.getItem(LS_STARS) || '[]');
      if (Array.isArray(stars)) state.stars = new Set(stars);
    } catch (_) {}

    try {
      const prev = localStorage.getItem(LS_VISIT) || '';
      state.prevVisitTs = prev;
      localStorage.setItem(LS_VISIT, new Date().toISOString());
    } catch (_) {}

    const hash = (window.location.hash || '').replace('#', '');
    if (hash === 'mandatory') { clearAllFilters(false); state.quickMandatory = true; }
    else if (hash === 'pt_credit') { clearAllFilters(false); state.quickPtCredit = true; }
    else if (hash === 'ltc') { clearAllFilters(false); state.quickLtc = true; }
  }

  function saveState() {
    try {
      localStorage.setItem(LS_FILTERS, JSON.stringify({
        sort: state.sort,
        hidePast: state.hidePast,
        hideDoctorOnly: state.hideDoctorOnly,
        quickPtCredit: state.quickPtCredit,
        quickMandatory: state.quickMandatory,
        quickLtc: state.quickLtc,
        quickOnline: state.quickOnline,
        quickFree: state.quickFree,
        quickStudent: state.quickStudent,
        sources: [...state.sources],
        domains: [...state.domains],
        methods: [...state.methods],
        locations: [...state.locations],
        months: [...state.months],
      }));
    } catch (_) {}
  }

  function saveStars() {
    try { localStorage.setItem(LS_STARS, JSON.stringify([...state.stars])); } catch (_) {}
  }

  function clearAllFilters(rerender = true) {
    state.q = '';
    state.quickPtCredit = false;
    state.quickMandatory = false;
    state.quickLtc = false;
    state.quickOnline = false;
    state.quickFree = false;
    state.quickStudent = false;
    state.sources.clear();
    state.domains.clear();
    state.methods.clear();
    state.locations.clear();
    state.months.clear();
    state.starredOnly = false;
    state.calDay = null;
    if ($('#searchInput')) $('#searchInput').value = '';
    if ($('#chkStarredOnly')) $('#chkStarredOnly').checked = false;
    saveState();
    if (rerender) renderAll();
  }

  /* ---------- Taxonomy Helpers ---------- */
  function taxMap(key) {
    const m = {};
    ((DATA && DATA.taxonomy && DATA.taxonomy[key]) || []).forEach(x => { m[x.id] = x.label; });
    return m;
  }

  function upcomingMonths() {
    const base = new Date(`${todayStr()}T00:00:00`);
    const out = [];
    for (let i = 0; i < 6; i++) {
      const d = new Date(base.getFullYear(), base.getMonth() + i, 1);
      const ym = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
      out.push({ id: ym, label: `${d.getFullYear()}/${d.getMonth() + 1}月` });
    }
    return out;
  }

  /* ---------- Filtering & Sorting ---------- */
  function baseCourses() {
    return (DATA?.items || []).filter(it => it.kind === 'course');
  }

  function filteredCourses() {
    const q = state.q.trim().toLowerCase();
    const list = baseCourses().filter(it => {
      if (state.hidePast && isPastCourse(it)) return false;
      if (state.hideDoctorOnly && it.eligibility?.doctor_only) return false;
      if (state.starredOnly && !state.stars.has(it.id)) return false;

      if (state.quickPtCredit && !it.credits?.has_pt_credit) return false;
      if (state.quickMandatory && !it.credits?.has_mandatory_category) return false;
      if (state.quickLtc && !it.credits?.has_ltc_credit) return false;
      if (state.quickOnline && !(it.location_tags || []).includes('online')) return false;
      if (state.quickFree && !(it.is_free || it.price_member_free)) return false;
      if (state.quickStudent && !it.eligibility?.student_ok) return false;

      if (state.sources.size && !state.sources.has(it.source_id)) return false;
      if (state.domains.size && !(it.domains || []).some(d => state.domains.has(d))) return false;
      if (state.methods.size && !(it.methods || []).some(m => state.methods.has(m))) return false;
      if (state.locations.size && !(it.location_tags || []).some(l => state.locations.has(l))) return false;
      if (state.months.size && !(it.event_date && state.months.has(it.event_date.slice(0, 7)))) return false;

      if (state.tab === 'calendar' && state.calDay) {
        const s = it.event_date || '';
        const e = it.event_end_date || s;
        if (!s || state.calDay < s || state.calDay > e) return false;
      }

      if (q) {
        const hay = [
          it.title, it.course_code, it.source_name, it.organizer,
          it.lecturer, it.location_raw, it.summary, it.credits?.credit_text,
        ].join(' ').toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    list.sort((a, b) => {
      if (state.sort === 'popular') {
        const sa = getPopularityScore(a);
        const sb = getPopularityScore(b);
        if (sa !== sb) return sb - sa;
        const ba = getBookmarkCount(a.id);
        const bb = getBookmarkCount(b.id);
        if (ba !== bb) return bb - ba;
        const da = a.event_date || '9999-99-99';
        const db = b.event_date || '9999-99-99';
        if (da !== db) return da < db ? -1 : 1;
        return (a.title || '').localeCompare(b.title || '', 'zh-Hant');
      }
      if (state.sort === 'event') {
        const da = a.event_date || '9999-99-99';
        const db = b.event_date || '9999-99-99';
        if (da !== db) return da < db ? -1 : 1;
        return (a.title || '').localeCompare(b.title || '', 'zh-Hant');
      }
      if (state.sort === 'price') {
        const pa = a.is_free ? 0 : (a.price_member_free ? 1 : (a.price_min != null ? a.price_min : 999999));
        const pb = b.is_free ? 0 : (b.price_member_free ? 1 : (b.price_min != null ? b.price_min : 999999));
        if (pa !== pb) return pa - pb;
        return (a.event_date || '9999-99-99').localeCompare(b.event_date || '9999-99-99');
      }
      const ra = a.published_at || (a.first_seen_at || '').slice(0, 10);
      const rb = b.published_at || (b.first_seen_at || '').slice(0, 10);
      if (ra !== rb) return ra > rb ? -1 : 1;
      return (a.event_date || '9999-99-99').localeCompare(b.event_date || '9999-99-99');
    });

    return list;
  }

  function filteredNotices() {
    const q = state.q.trim().toLowerCase();
    return (DATA?.items || [])
      .filter(it => it.kind === 'notice')
      .filter(it => !q || `${it.title} ${it.source_name} ${it.summary}`.toLowerCase().includes(q))
      .sort((a, b) => (b.published_at || '').localeCompare(a.published_at || ''));
  }

  /* ---------- Calendar Export ---------- */
  function downloadIcs(it) {
    if (!it.event_date) return;
    const d1 = it.event_date.replace(/-/g, '');
    const endRaw = it.event_end_date || it.event_date;
    const endDate = new Date(`${endRaw}T00:00:00`);
    endDate.setDate(endDate.getDate() + 1);
    const d2 = fmtDateLocal(endDate).replace(/-/g, '');
    const esc = s => String(s || '').replace(/([,;\\])/g, '\\$1').replace(/\n/g, '\\n');
    const lines = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'PRODID:-//PT Course Radar TW//ZH',
      'BEGIN:VEVENT',
      `UID:pt-radar-${it.id}@pt-radar`,
      `DTSTART;VALUE=DATE:${d1}`,
      `DTEND;VALUE=DATE:${d2}`,
      `SUMMARY:${esc(`[PT] ${it.title}`)}`,
      `LOCATION:${esc(it.location_raw || '')}`,
      `DESCRIPTION:${esc(`來源：${it.source_name}\n報名頁：${it.url}`)}`,
      `URL:${it.url}`,
      'END:VEVENT',
      'END:VCALENDAR',
    ];
    const blob = new Blob([lines.join('\r\n')], { type: 'text/calendar;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `pt-course-${it.id}.ics`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    showToast('已下載行事曆檔（.ics）');
  }

  /* ---------- UI Rendering ---------- */
  function renderQuickChips() {
    const wrap = $('#quickChips');
    if (!wrap || !DATA) return;
    const pool = baseCourses().filter(it => (!state.hidePast || !isPastCourse(it)) && (!state.hideDoctorOnly || !it.eligibility?.doctor_only));
    const defs = [
      { key: 'quickPtCredit', label: 'PT 積分', count: pool.filter(x => x.credits?.has_pt_credit).length },
      { key: 'quickMandatory', label: '品質／倫理／法規', count: pool.filter(x => x.credits?.has_mandatory_category).length },
      { key: 'quickLtc', label: '長照積分', count: pool.filter(x => x.credits?.has_ltc_credit).length },
      { key: 'quickOnline', label: '線上課', count: pool.filter(x => (x.location_tags || []).includes('online')).length },
      { key: 'quickFree', label: '免費／會員免費', count: pool.filter(x => x.is_free || x.price_member_free).length },
      { key: 'quickStudent', label: '學生可報', count: pool.filter(x => x.eligibility?.student_ok).length },
    ];
    wrap.innerHTML = defs.map(d => `
      <button type="button" class="chip ${state[d.key] ? 'active' : ''}" data-quick="${d.key}" aria-pressed="${state[d.key]}">
        ${d.label} <span class="chip-n">${d.count}</span>
      </button>
    `).join('');
  }

  function sourceIconHtml(sourceId, sourceName) {
    const src = (DATA?.sources || []).find(s => s.id === sourceId);
    const icon = src && src.icon;
    if (!icon) return '';
    return `<img class="src-icon" src="${escHtml(icon)}" alt="" width="15" height="15" loading="lazy" decoding="async">`;
  }

  function renderFilterChips() {
    if (!DATA) return;
    const pool = baseCourses().filter(it => (!state.hidePast || !isPastCourse(it)) && (!state.hideDoctorOnly || !it.eligibility?.doctor_only));

    const fill = (containerId, rows, setObj, countFn, groupKey, withIcon = false) => {
      const box = $(containerId);
      if (!box) return;
      box.innerHTML = rows.map(r => {
        const cnt = countFn(r.id);
        const active = setObj.has(r.id);
        const ico = withIcon && r.icon ? `<img class="src-icon" src="${escHtml(r.icon)}" alt="" width="14" height="14" loading="lazy">` : '';
        return `<button type="button" class="chip ${active ? 'active' : ''}" data-fgroup="${groupKey}" data-fid="${escHtml(r.id)}">${ico}${escHtml(r.label)} <span class="chip-n">${cnt}</span></button>`;
      }).join('');
      const hintEl = $(`[data-hint="${groupKey}"]`);
      if (hintEl) hintEl.textContent = setObj.size ? `已選 ${setObj.size}` : '';
    };

    const visibleSources = (DATA.sources || []).filter(
      s => s.id !== 'community' || (DATA.items || []).some(x => x.source_id === 'community')
    );
    fill('#chipsSources', visibleSources.map(s => ({ id: s.id, label: s.name, icon: s.icon })), state.sources,
      id => pool.filter(x => x.source_id === id).length, 'sources', true);
    fill('#chipsDomains', DATA.taxonomy?.domains || [], state.domains,
      id => pool.filter(x => (x.domains || []).includes(id)).length, 'domains');
    fill('#chipsMethods', DATA.taxonomy?.methods || [], state.methods,
      id => pool.filter(x => (x.methods || []).includes(id)).length, 'methods');
    const locs = (DATA.taxonomy?.location_tags || []).filter(t =>
      pool.some(x => (x.location_tags || []).includes(t.id)) || state.locations.has(t.id)
    );
    fill('#chipsLocations', locs, state.locations,
      id => pool.filter(x => (x.location_tags || []).includes(id)).length, 'locations');
    fill('#chipsMonths', upcomingMonths(), state.months,
      id => pool.filter(x => (x.event_date || '').startsWith(id)).length, 'months');

    $$('#sortSeg button').forEach(b => b.classList.toggle('active', b.dataset.sort === state.sort));
    $$('#quickSortSeg button').forEach(b => b.classList.toggle('active', b.dataset.sort === state.sort));
    if ($('#chkHidePast')) $('#chkHidePast').checked = state.hidePast;
    if ($('#chkHideDoctorOnly')) $('#chkHideDoctorOnly').checked = state.hideDoctorOnly;
    if ($('#chkStarredOnly')) $('#chkStarredOnly').checked = state.starredOnly;
    const docCnt = DATA.stats?.doctor_only_count || 0;
    if ($('#docFilteredHint')) $('#docFilteredHint').textContent = docCnt > 0 ? `（${docCnt}）` : '';

    const activeCnt =
      state.sources.size + state.domains.size + state.methods.size + state.locations.size + state.months.size +
      (state.starredOnly ? 1 : 0) + (!state.hidePast ? 1 : 0);
    const badge = $('#filterCount');
    if (badge) {
      badge.textContent = String(activeCnt);
      badge.hidden = activeCnt === 0;
    }
    $('#filterBtn')?.classList.toggle('is-active', activeCnt > 0);
  }

  function renderActiveBar() {
    const bar = $('#activeBar');
    if (!bar) return;
    const pills = [];
    const push = (label, onRemove) => pills.push({ label, onRemove });

    if (state.q.trim()) push(`搜尋：${state.q.trim()}`, () => { state.q = ''; $('#searchInput').value = ''; });
    if (state.quickPtCredit) push('PT 積分', () => { state.quickPtCredit = false; });
    if (state.quickMandatory) push('品質／倫理／法規', () => { state.quickMandatory = false; });
    if (state.quickLtc) push('長照積分', () => { state.quickLtc = false; });
    if (state.quickOnline) push('線上課', () => { state.quickOnline = false; });
    if (state.quickFree) push('免費／會員免費', () => { state.quickFree = false; });
    if (state.quickStudent) push('學生可報', () => { state.quickStudent = false; });
    if (state.starredOnly) push('我的收藏', () => { state.starredOnly = false; });
    if (state.calDay && state.tab === 'calendar') push(`日期：${state.calDay}`, () => { state.calDay = null; });

    const srcMap = {};
    (DATA?.sources || []).forEach(s => { srcMap[s.id] = s.name; });
    const domMap = taxMap('domains');
    const metMap = taxMap('methods');
    const locMap = taxMap('location_tags');

    state.sources.forEach(id => push(srcMap[id] || id, () => state.sources.delete(id)));
    state.domains.forEach(id => push(domMap[id] || id, () => state.domains.delete(id)));
    state.methods.forEach(id => push(metMap[id] || id, () => state.methods.delete(id)));
    state.locations.forEach(id => push(locMap[id] || id, () => state.locations.delete(id)));
    state.months.forEach(id => push(id, () => state.months.delete(id)));

    if (!pills.length) {
      bar.hidden = true;
      bar.innerHTML = '';
      return;
    }

    bar.hidden = false;
    bar.innerHTML = '';
    pills.forEach(p => {
      const span = document.createElement('span');
      span.className = 'active-pill';
      span.innerHTML = `${escHtml(p.label)} `;
      const x = document.createElement('button');
      x.type = 'button';
      x.textContent = '×';
      x.setAttribute('aria-label', `移除 ${p.label}`);
      x.addEventListener('click', () => { p.onRemove(); saveState(); renderAll(); });
      span.appendChild(x);
      bar.appendChild(span);
    });
    const clr = document.createElement('button');
    clr.type = 'button';
    clr.className = 'link-btn';
    clr.textContent = '清除全部';
    clr.addEventListener('click', () => clearAllFilters(true));
    bar.appendChild(clr);
  }

  function renderCourseRow(it, locMap, domMap) {
    const past = isPastCourse(it);
    const starred = state.stars.has(it.id);
    const isNew = Boolean(state.prevVisitTs && it.first_seen_at && it.first_seen_at > state.prevVisitTs);
    const c = it.credits || {};
    const elig = it.eligibility || {};

    const dcell = formatDateCell(it);
    const locShort = (it.location_tags || [])
      .filter(x => x !== 'unknown')
      .map(id => id === 'online' ? '線上' : (locMap[id] || id))
      .slice(0, 2)
      .join(' · ') || '待公告';

    // Eyebrow: Official Source Icon + Source · Code · Domain · Notable status only
    const srcIco = sourceIconHtml(it.source_id, it.source_name);
    const eyebrowParts = [`<span class="eyebrow-src-wrap">${srcIco}<span class="eyebrow-src">${escHtml(it.source_name)}</span></span>`];
    if (it.course_code) eyebrowParts.push(`<span class="eyebrow-code">${escHtml(it.course_code)}</span>`);
    const primaryDomain = (it.domains || []).find(d => d !== 'general');
    if (primaryDomain && domMap[primaryDomain]) {
      eyebrowParts.push(`<span>${escHtml(domMap[primaryDomain])}</span>`);
    }
    const bmCount = getBookmarkCount(it.id);
    const popScore = getPopularityScore(it);
    if (bmCount >= 3 || popScore >= 4) {
      eyebrowParts.push(`<span class="tag tag-hot" title="依全站 PT 收藏與團報人數統計">${bmCount >= 3 ? `熱門・${bmCount} 人收藏` : '熱門關注'}</span>`);
    }
    if (isNew) eyebrowParts.push('<span class="tag tag-new">NEW</span>');
    if (it.reg_status === 'almost_full') eyebrowParts.push('<span class="tag tag-warn">即將額滿</span>');
    else if (it.reg_status === 'full') eyebrowParts.push('<span class="tag tag-danger">已額滿</span>');
    else if (it.reg_status === 'closed') eyebrowParts.push('<span class="tag tag-danger">報名截止</span>');
    if (elig.doctor_only) eyebrowParts.push('<span class="tag tag-danger">限醫師</span>');

    // Clean single-line metadata strip (max 2 subtle tags + crisp text items)
    const metaNodes = [];
    const ptCred = formatPtCreditShort(c);
    if (ptCred) {
      metaNodes.push(`<span class="tag tag-credit" title="${escHtml(c.credit_text || ptCred)}">${escHtml(ptCred)}</span>`);
    }
    if (c.has_mandatory_category) {
      metaNodes.push(`<span class="tag tag-mand">${escHtml(formatMandatoryLabel(it))}</span>`);
    }
    if (c.has_ltc_credit) {
      metaNodes.push(`<span class="tag tag-neutral">${c.ltc_points ? `長照 ${c.ltc_points} 點` : '長照積分'}</span>`);
    }
    const priceObj = formatPriceShort(it);
    if (priceObj) {
      metaNodes.push(
        priceObj.highlight
          ? `<span class="tag tag-free">${escHtml(priceObj.text)}</span>`
          : `<span class="meta-item">${escHtml(priceObj.text)}</span>`
      );
    }
    if (elig.student_ok) {
      metaNodes.push('<span class="meta-item">學生可報</span>');
    }
    if (c.is_online_ce) {
      metaNodes.push('<span class="meta-item" title="網路繼續教育 6 年採認上限 80 點" style="color:var(--ink-3)">網路 CE</span>');
    }
    if (it.reg_end_date) {
      const rem = daysUntil(it.reg_end_date);
      const urgent = rem !== null && rem >= 0 && rem <= 7;
      const lbl = `截止 ${it.reg_end_date.slice(5).replace('-', '/')}${urgent ? `（剩 ${rem} 天）` : ''}`;
      metaNodes.push(`<span class="meta-item" style="${urgent ? 'color:var(--danger-ink);font-weight:600' : 'color:var(--ink-3)'}">${escHtml(lbl)}</span>`);
    }

    const grpStat = window.PTGroups ? window.PTGroups.getCourseCount(it.id) : null;
    const totalPools = grpStat ? (grpStat.recruiting + grpStat.matched) : 0;
    if (grpStat) {
      if (grpStat.recruiting > 0) {
        const pillTxt = totalPools >= 2
          ? `${totalPools} 團進行中・最快差 ${grpStat.min_needed} 人`
          : `揪團 ${grpStat.best_filled}/${grpStat.best_target}・差 ${grpStat.min_needed} 人`;
        metaNodes.push(`<button type="button" class="tag tag-group" data-group-course="${escHtml(it.id)}">${pillTxt}</button>`);
      } else if (grpStat.matched > 0) {
        const pillTxt = totalPools >= 2 ? `${totalPools} 團皆已成團（可候補／開新團）` : '團報已成團（可候補）';
        metaNodes.push(`<button type="button" class="tag tag-group-matched" data-group-course="${escHtml(it.id)}">${pillTxt}</button>`);
      }
    }

    const canGroup = !past && !it.is_free && !elig.doctor_only;
    const grpBtnLabel = grpStat
      ? totalPools >= 2
        ? `揪團（${totalPools} 團）`
        : grpStat.recruiting > 0
        ? `揪團 ${grpStat.best_filled}/${grpStat.best_target}`
        : '已成團'
      : '揪團';
    const starTip = bmCount > 0
      ? `全站 ${bmCount} 人收藏・點擊${starred ? '取消收藏' : '加入收藏'}`
      : (starred ? '取消收藏' : '加入收藏（同步計入全站熱門度）');

    // Subline: venue detail / co-hosted association / lecturer (only if useful)
    const subParts = [];
    if (it.location_raw && it.location_raw !== '線上課程' && !it.location_raw.startsWith('網路繼續教育') && it.location_raw.length > 3) {
      subParts.push(`<span>${escHtml(it.location_raw)}</span>`);
    }
    if (it.related_sources && it.related_sources.length) {
      const links = it.related_sources.map(s => `<a href="${escHtml(s.url)}" target="_blank" rel="noopener">${escHtml(s.source_name)}</a>`).join('、');
      subParts.push(`<span>同課亦見 ${links}（該會會員可省費用）</span>`);
    }

    const summary = cleanSummary(it.summary);

    return `
      <article class="row-item ${past ? 'is-past' : ''} ${elig.doctor_only ? 'is-doctor-only' : ''}" data-id="${escHtml(it.id)}">
        <div class="row-date">
          <div class="date-main">${escHtml(dcell.main)}</div>
          ${dcell.sub ? `<div class="date-sub">${escHtml(dcell.sub)}</div>` : ''}
          <span class="date-loc">${escHtml(locShort)}</span>
        </div>

        <div class="row-body">
          <div class="row-eyebrow">${eyebrowParts.join('<span class="eyebrow-sep">·</span>')}</div>
          <h3 class="row-title">
            <a href="${escHtml(it.url)}" target="_blank" rel="noopener">${escHtml(it.title)}</a>
          </h3>
          ${metaNodes.length ? `<div class="row-meta">${metaNodes.join('')}</div>` : ''}
          ${subParts.length ? `<div class="row-subline">${subParts.join('<span class="eyebrow-sep">·</span>')}</div>` : ''}
          ${summary ? `<p class="row-summary" data-expand title="點擊展開完整簡介">${escHtml(summary)}</p>` : ''}
        </div>

        <div class="row-actions">
          ${canGroup ? `<button type="button" class="act-group ${grpStat ? 'has-group' : ''}" data-group-course="${escHtml(it.id)}" data-tip="${grpStat ? '查看進行中團報或上車' : '發起團報・湊人享優惠'}" aria-label="團報湊人">${SVG.users}<span>${escHtml(grpBtnLabel)}</span></button>` : ''}
          ${it.brochure_url ? `<a class="act-icon" href="${escHtml(it.brochure_url)}" target="_blank" rel="noopener" data-tip="下載簡章 PDF" aria-label="下載簡章 PDF">${SVG.doc}<span>簡章</span></a>` : ''}
          ${it.event_date ? `<button type="button" class="act-icon" data-ics="${escHtml(it.id)}" data-tip="下載 .ics 行事曆" aria-label="加入行事曆">${SVG.cal}<span class="act-lbl">日曆</span></button>` : ''}
          <button type="button" class="act-icon" data-share="${escHtml(it.id)}" data-tip="複製 LINE 分享連結" aria-label="複製分享連結">${SVG.link}<span class="act-lbl">分享</span></button>
          <button type="button" class="act-icon act-star ${starred ? 'starred' : ''} ${bmCount > 0 ? 'has-count' : ''}" data-star="${escHtml(it.id)}" data-tip="${escHtml(starTip)}" aria-label="收藏課程">${SVG.star}${bmCount > 0 ? `<span class="star-cnt">${bmCount}</span>` : ''}<span class="act-lbl">${starred ? '已收藏' : '收藏'}</span></button>
        </div>
      </article>
    `;
  }

  function renderNoticeRow(it) {
    const pub = it.published_at ? it.published_at.slice(5).replace('-', '/') : '公告';
    const srcIco = sourceIconHtml(it.source_id, it.source_name);
    return `
      <article class="row-item">
        <div class="row-date">
          <div class="date-main">${escHtml(pub)}</div>
          <div class="date-sub">${it.published_at ? escHtml(it.published_at.slice(0, 4)) : ''}</div>
        </div>
        <div class="row-body">
          <div class="row-eyebrow"><span class="eyebrow-src-wrap">${srcIco}<span class="eyebrow-src">${escHtml(it.source_name)}</span></span><span class="eyebrow-sep">·</span><span>${escHtml(it.summary || '公告')}</span></div>
          <h3 class="row-title"><a href="${escHtml(it.url)}" target="_blank" rel="noopener">${escHtml(it.title)}</a></h3>
        </div>
        <div class="row-actions">
          <a class="act-icon" href="${escHtml(it.url)}" target="_blank" rel="noopener" title="開啟原公告">${SVG.ext}</a>
        </div>
      </article>
    `;
  }

  function renderCalendar(pool) {
    const mount = $('#calendarMount');
    if (!mount) return;
    if (state.tab !== 'calendar') { mount.hidden = true; return; }
    mount.hidden = false;
    if (!state.calMonth) state.calMonth = todayStr().slice(0, 7);

    const [y, m] = state.calMonth.split('-').map(Number);
    const firstDow = new Date(y, m - 1, 1).getDay();
    const daysInMonth = new Date(y, m, 0).getDate();

    const counts = {};
    pool.forEach(it => {
      if (!it.event_date) return;
      const s = it.event_date;
      const e = it.event_end_date || s;
      for (let d = 1; d <= daysInMonth; d++) {
        const ds = `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
        if (ds >= s && ds <= e) counts[ds] = (counts[ds] || 0) + 1;
      }
    });

    const shift = delta => {
      const nd = new Date(y, m - 1 + delta, 1);
      state.calMonth = `${nd.getFullYear()}-${String(nd.getMonth() + 1).padStart(2, '0')}`;
      state.calDay = null;
      renderAll();
    };

    const dows = ['日', '一', '二', '三', '四', '五', '六'];
    let cells = dows.map(d => `<div class="cal-dow">${d}</div>`).join('');
    for (let i = 0; i < firstDow; i++) cells += '<div class="cal-cell empty"></div>';
    const today = todayStr();
    for (let d = 1; d <= daysInMonth; d++) {
      const ds = `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
      const cnt = counts[ds] || 0;
      const cls = ['cal-cell', ds === today ? 'today' : '', cnt > 0 ? 'has-ev' : '', state.calDay === ds ? 'selected' : ''].filter(Boolean).join(' ');
      cells += `<button type="button" class="${cls}" data-calday="${ds}"><span>${d}</span>${cnt > 0 ? `<span class="cal-dot-count">${cnt} 堂</span>` : '<span></span>'}</button>`;
    }

    mount.innerHTML = `
      <div class="cal-box">
        <div class="cal-head">
          <button type="button" class="tool-btn" id="calPrev">‹ 上個月</button>
          <div class="cal-title">${y} 年 ${m} 月</div>
          <button type="button" class="tool-btn" id="calNext">下個月 ›</button>
        </div>
        <div class="cal-grid">${cells}</div>
      </div>
    `;
    $('#calPrev')?.addEventListener('click', () => shift(-1));
    $('#calNext')?.addEventListener('click', () => shift(1));
    $$('[data-calday]', mount).forEach(btn => {
      btn.addEventListener('click', () => {
        state.calDay = state.calDay === btn.dataset.calday ? null : btn.dataset.calday;
        renderAll();
      });
    });
  }

  function renderHealthPanel() {
    const panel = $('#healthPanel');
    if (!panel || !HEALTH) return;
    const sources = HEALTH.sources || [];
    $('#healthDot')?.classList.toggle('warn', sources.some(s => s.status !== 'ok'));
    panel.innerHTML = sources.map(s => {
      const ico = s.icon ? `<img class="src-icon" src="${escHtml(s.icon)}" alt="" width="15" height="15" loading="lazy">` : '';
      return `
      <div class="health-item">
        <span class="eyebrow-src-wrap"><span class="status-dot ${s.status === 'ok' ? '' : 'warn'}" style="margin-right:0"></span>${ico}<a href="${escHtml(s.home_url)}" target="_blank" rel="noopener">${escHtml(s.source_name)}</a></span>
        <span class="health-cnt">${s.course_count} 課${s.notice_count ? ` · ${s.notice_count} 公告` : ''}</span>
      </div>`;
    }).join('');
  }

  function renderAll() {
    if (!DATA) return;
    const locMap = taxMap('location_tags');
    const domMap = taxMap('domains');

    $$('#tabs button').forEach(b => {
      const act = b.dataset.tab === state.tab;
      b.classList.toggle('active', act);
      b.setAttribute('aria-selected', String(act));
    });

    renderQuickChips();
    renderFilterChips();
    renderActiveBar();

    const listMount = $('#listMount');
    const notices = filteredNotices();

    const savedCalDay = state.calDay;
    state.calDay = null;
    const coursesWithoutDay = filteredCourses();
    state.calDay = savedCalDay;
    const courses = filteredCourses();

    if ($('#cntCourses')) $('#cntCourses').textContent = String(coursesWithoutDay.length);
    if ($('#cntNotices')) $('#cntNotices').textContent = String(notices.length);
    const quickSortSeg = $('#quickSortSeg');
    if (quickSortSeg) quickSortSeg.hidden = state.tab !== 'courses' && state.tab !== 'calendar';

    if (state.tab === 'groups') {
      $('#calendarMount').hidden = true;
      listMount.hidden = true;
      const actCnt = window.PTGroups ? window.PTGroups.getActiveCount() : 0;
      $('#resultSummary').textContent = `目前 ${actCnt} 團進行中（免金流陌生人湊團媒合）`;
      if (window.PTGroups) window.PTGroups.renderWall(DATA, state.q);
      return;
    }

    const groupsMount = $('#groupsMount');
    if (groupsMount) groupsMount.hidden = true;
    listMount.hidden = false;

    if (state.tab === 'calendar') renderCalendar(coursesWithoutDay);
    else $('#calendarMount').hidden = true;

    if (state.tab === 'notices') {
      $('#resultSummary').textContent = `${notices.length} 則公會最新公告`;
      listMount.innerHTML = notices.length
        ? `<div class="list-sheet">${notices.map(renderNoticeRow).join('')}</div>`
        : '<div class="empty-box">目前沒有符合搜尋條件的公告。</div>';
      return;
    }

    const totalUpcoming = DATA.stats?.upcoming_courses ?? 0;
    const sortNote = state.sort === 'popular' ? ' · 依全站收藏與團報熱度' : '';
    $('#resultSummary').textContent = state.calDay
      ? `${state.calDay} · ${courses.length} 堂課程`
      : `顯示 ${courses.length} 堂（全站近期 ${totalUpcoming} 堂）${sortNote}`;

    if (!courses.length) {
      listMount.innerHTML = `
        <div class="empty-box">
          <p style="margin:0 0 12px;color:var(--ink-2)">找不到符合目前條件的課程</p>
          <div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap">
            <button type="button" class="btn-solid" id="emptyClearBtn">重設篩選條件</button>
            <button type="button" class="btn-outline" id="emptySubmitBtn">投稿漏網課程</button>
          </div>
        </div>
      `;
      $('#emptyClearBtn')?.addEventListener('click', () => clearAllFilters(true));
      $('#emptySubmitBtn')?.addEventListener('click', () => {
        const m = $('#submitModal');
        if (m) m.hidden = false;
      });
      return;
    }

    // Group cleanly by month when sorting by event date (and not filtered to a single calendar day)
    const demoHtml = renderDemoSection();
    if (state.sort === 'event' && !state.calDay) {
      const groups = new Map();
      courses.forEach(it => {
        const key = it.event_date ? it.event_date.slice(0, 7) : 'TBD';
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(it);
      });
      const htmlBlocks = [];
      groups.forEach((items, key) => {
        const label = key === 'TBD' ? '日期待公告' : `${key.slice(0, 4)} 年 ${parseInt(key.slice(5, 7), 10)} 月`;
        htmlBlocks.push(`
          <section class="month-group">
            <div class="month-head">
              <h2>${escHtml(label)}</h2>
              <span>${items.length} 堂</span>
            </div>
            <div class="list-sheet">${items.map(it => renderCourseRow(it, locMap, domMap)).join('')}</div>
          </section>
        `);
      });
      listMount.innerHTML = demoHtml + htmlBlocks.join('');
    } else {
      listMount.innerHTML = `${demoHtml}<div class="list-sheet">${courses.map(it => renderCourseRow(it, locMap, domMap)).join('')}</div>`;
    }
  }

  /* ---------- 120-pt PT Credit Tracker ---------- */
  function initTracker() {
    const modal = $('#trackerModal');
    const inOff = $('#inProOffline');
    const inOn = $('#inProOnline');
    const inMand = $('#inMandatory');
    const inExp = $('#inExpiry');
    const chkInf = $('#chkInfCtrl');
    const chkGen = $('#chkGender');

    function loadTracker() {
      try {
        const d = JSON.parse(localStorage.getItem(LS_TRACKER) || '{}');
        if (d.proOffline != null) inOff.value = d.proOffline;
        if (d.proOnline != null) inOn.value = d.proOnline;
        if (d.mandatory != null) inMand.value = d.mandatory;
        if (d.expiry) inExp.value = d.expiry;
        chkInf.checked = Boolean(d.infCtrl);
        chkGen.checked = Boolean(d.gender);
      } catch (_) {}
    }

    function updateTracker() {
      const off = Math.max(0, parseFloat(inOff.value) || 0);
      const onRaw = Math.max(0, parseFloat(inOn.value) || 0);
      const onCounted = Math.min(80, onRaw);
      const mandRaw = Math.max(0, parseFloat(inMand.value) || 0);
      const mandCounted = Math.min(24, mandRaw);
      const total = Math.round((off + onCounted + mandCounted) * 10) / 10;

      $('#trkTotalTxt').textContent = `${total} / 120 點`;
      $('#trkTotalBar').style.width = `${Math.min(100, (total / 120) * 100)}%`;

      $('#trkMandTxt').textContent = `${mandRaw} 點（計入 ${mandCounted}）`;
      $('#trkMandBar').style.width = `${Math.min(100, (mandCounted / 12) * 100)}%`;

      $('#trkOnlineTxt').textContent = `${onRaw} / 80 點`;
      const onBar = $('#trkOnlineBar');
      onBar.style.width = `${Math.min(100, (onRaw / 80) * 100)}%`;
      onBar.classList.toggle('warn', onRaw >= 70);

      const alerts = [];
      if (total >= 120 && mandCounted >= 12 && chkInf.checked && chkGen.checked) {
        alerts.push({ ok: true, text: '依試算已達 6 年 120 點換照門檻（請仍以衛福部系統為準）。' });
      } else {
        const gap = Math.max(0, Math.round((120 - total) * 10) / 10);
        if (gap > 0) alerts.push({ ok: false, text: `距 120 點總目標尚差 ${gap} 點` });
        if (mandRaw < 12) alerts.push({ ok: false, text: `品質／倫理／法規至少需 12 點（尚差 ${Math.round((12 - mandRaw) * 10) / 10} 點）` });
        if (mandRaw > 24) alerts.push({ ok: false, text: `品質／倫理／法規超過 24 點部分不予採計` });
        if (onRaw > 80) alerts.push({ ok: false, text: `網路繼續教育超過 80 點上限部分不予採計` });
        if (!chkInf.checked || !chkGen.checked) {
          const miss = [!chkInf.checked ? '感染管制' : '', !chkGen.checked ? '性別議題' : ''].filter(Boolean).join('、');
          alerts.push({ ok: false, text: `尚未勾選法定必修：${miss}` });
        }
      }

      if (inExp.value) {
        const remDays = daysUntil(inExp.value);
        if (remDays !== null && remDays > 0) {
          const yrs = Math.floor(remDays / 365);
          const mos = Math.floor((remDays % 365) / 30);
          const gap = Math.max(0, 120 - total);
          const perYear = gap > 0 ? (gap / Math.max(0.25, remDays / 365)).toFixed(1) : '0';
          alerts.push({ ok: true, text: `距離換照約剩 ${yrs} 年 ${mos} 個月${gap > 0 ? `，建議每年補強 ${perYear} 點` : ''}` });
        } else if (remDays !== null && remDays <= 0) {
          alerts.push({ ok: false, text: '執照到期日已過或為今日，請儘速向所屬公會確認。' });
        }
      }

      $('#trackerAlerts').innerHTML = alerts.map(a => `<div class="alert-line ${a.ok ? 'ok' : ''}">${escHtml(a.text)}</div>`).join('');

      try {
        localStorage.setItem(LS_TRACKER, JSON.stringify({
          proOffline: off, proOnline: onRaw, mandatory: mandRaw,
          expiry: inExp.value, infCtrl: chkInf.checked, gender: chkGen.checked,
        }));
      } catch (_) {}
    }

    loadTracker();
    [inOff, inOn, inMand, inExp, chkInf, chkGen].forEach(el => el?.addEventListener('input', updateTracker));
    $('#trackerBtn')?.addEventListener('click', () => { updateTracker(); modal.hidden = false; });
    $('#trackerClose')?.addEventListener('click', () => { modal.hidden = true; });
    modal?.addEventListener('click', e => { if (e.target === modal) modal.hidden = true; });
    $('#findMandatoryBtn')?.addEventListener('click', () => {
      modal.hidden = true;
      clearAllFilters(false);
      state.tab = 'courses';
      state.quickMandatory = true;
      saveState();
      renderAll();
      showToast('已篩選品質／倫理／法規課程');
    });
  }

  /* ---------- Events ---------- */
  function wireEvents() {
    $('#tabs')?.addEventListener('click', e => {
      const btn = e.target.closest('button[data-tab]');
      if (!btn) return;
      state.tab = btn.dataset.tab;
      renderAll();
    });

    $('#filterBtn')?.addEventListener('click', () => {
      const panel = $('#filterPanel');
      const open = panel.hidden;
      panel.hidden = !open;
      $('#filterBtn').setAttribute('aria-expanded', String(open));
    });

    $('#searchInput')?.addEventListener('input', e => {
      state.q = e.target.value;
      renderAll();
    });

    $('#quickChips')?.addEventListener('click', e => {
      const btn = e.target.closest('button[data-quick]');
      if (!btn) return;
      state[btn.dataset.quick] = !state[btn.dataset.quick];
      if (state.tab === 'notices') state.tab = 'courses';
      saveState();
      renderAll();
    });

    $('#filterPanel')?.addEventListener('click', e => {
      const head = e.target.closest('.fp-head');
      if (head) {
        const body = head.nextElementSibling;
        const expanded = head.getAttribute('aria-expanded') === 'true';
        head.setAttribute('aria-expanded', String(!expanded));
        body.hidden = expanded;
        const tri = head.querySelector('.tri');
        if (tri) tri.textContent = expanded ? '+' : '−';
        return;
      }
      const sortBtn = e.target.closest('#sortSeg button[data-sort]');
      if (sortBtn) {
        state.sort = sortBtn.dataset.sort;
        saveState();
        renderAll();
        return;
      }
      const chip = e.target.closest('button[data-fgroup]');
      if (chip) {
        const g = chip.dataset.fgroup;
        const id = chip.dataset.fid;
        if (state[g].has(id)) state[g].delete(id);
        else state[g].add(id);
        saveState();
        renderAll();
      }
    });

    $('#quickSortSeg')?.addEventListener('click', e => {
      const btn = e.target.closest('button[data-sort]');
      if (!btn) return;
      state.sort = btn.dataset.sort;
      saveState();
      renderAll();
    });

    $('#clearFiltersBtn')?.addEventListener('click', () => clearAllFilters(true));
    $('#chkHidePast')?.addEventListener('change', e => { state.hidePast = e.target.checked; saveState(); renderAll(); });
    $('#chkHideDoctorOnly')?.addEventListener('change', e => { state.hideDoctorOnly = e.target.checked; saveState(); renderAll(); });
    $('#chkStarredOnly')?.addEventListener('change', e => { state.starredOnly = e.target.checked; renderAll(); });

    $('#introToggle')?.addEventListener('click', () => {
      const box = $('#introBox');
      const collapsed = box.classList.toggle('collapsed');
      $('#introToggle').textContent = collapsed ? '關於本站' : '收合說明';
    });

    // First-visit onboarding guide strip (auto-shown once, always re-openable via 使用提示)
    const guideBanner = $('#guideBanner');
    try {
      if (guideBanner && !localStorage.getItem(LS_GUIDE)) {
        guideBanner.hidden = false;
      }
    } catch (_) {}
    $('#guideDismissBtn')?.addEventListener('click', () => {
      if (guideBanner) guideBanner.hidden = true;
      try { localStorage.setItem(LS_GUIDE, '1'); } catch (_) {}
    });
    $('#guideToggleBtn')?.addEventListener('click', () => {
      if (!guideBanner) return;
      guideBanner.hidden = !guideBanner.hidden;
    });

    $('#healthToggle')?.addEventListener('click', () => {
      const p = $('#healthPanel');
      p.hidden = !p.hidden;
    });

    $('#listMount')?.addEventListener('click', e => {
      if (e.target.closest('#hideDemoBtn')) {
        try { sessionStorage.setItem('pt_radar_hide_demo', '1'); } catch (_) {}
        renderAll();
        showToast('已暫時隱藏體驗課（重整分頁或至「團報湊人」分頁隨時可再試用）');
        return;
      }
      const grpBtn = e.target.closest('button[data-group-course]');
      if (grpBtn) {
        const cid = grpBtn.dataset.groupCourse;
        const it = cid === DEMO_COURSE.id ? DEMO_COURSE : (DATA?.items || []).find(x => x.id === cid);
        if (it && window.PTGroups) window.PTGroups.openCourseModal(it);
        return;
      }
      const starBtn = e.target.closest('button[data-star]');
      if (starBtn) {
        const id = starBtn.dataset.star;
        const willSave = !state.stars.has(id);
        if (willSave) { state.stars.add(id); showToast('已加入收藏（已計入課程熱門度）'); }
        else { state.stars.delete(id); showToast('已取消收藏'); }
        saveStars();
        syncStarToggle(id, willSave);
        return;
      }
      const icsBtn = e.target.closest('button[data-ics]');
      if (icsBtn) {
        const it = (DATA?.items || []).find(x => x.id === icsBtn.dataset.ics);
        if (it) downloadIcs(it);
        return;
      }
      const shareBtn = e.target.closest('button[data-share]');
      if (shareBtn) {
        const shareUrl = new URL(`i/${shareBtn.dataset.share}.html`, window.location.href).href;
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(shareUrl).then(() => showToast('已複製課程分享連結'));
        } else {
          showToast(shareUrl);
        }
        return;
      }
      const exp = e.target.closest('[data-expand]');
      if (exp) {
        exp.closest('.row-item')?.classList.toggle('expanded');
      }
    });
  }

  /* ---------- Community Submission Modal ---------- */
  function initSubmitModal() {
    const modal = $('#submitModal');
    if (!modal) return;
    let mode = 'course';

    const urlIn = $('#subUrl');
    const urlHint = $('#subUrlHint');
    const titleIn = $('#subTitle');
    const orgIn = $('#subOrg');
    const dateIn = $('#subDate');
    const notesIn = $('#subNotes');
    const titleWrap = $('#subTitleWrap');
    const dateWrap = $('#subDateWrap');
    const urlLabel = $('#subUrlLabel');
    const orgLabel = $('#subOrgLabel');

    const open = () => {
      modal.hidden = false;
      setTimeout(() => urlIn?.focus(), 40);
    };
    const close = () => { modal.hidden = true; };

    $('#submitBtn')?.addEventListener('click', open);
    $('#footerSubmitBtn')?.addEventListener('click', open);
    $('#submitClose')?.addEventListener('click', close);
    modal.addEventListener('click', e => { if (e.target === modal) close(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && !modal.hidden) close(); });

    const setMode = next => {
      mode = next;
      $$('#submitModeSeg button').forEach(b => {
        const act = b.dataset.mode === mode;
        b.classList.toggle('active', act);
        b.setAttribute('aria-selected', String(act));
      });
      const isSource = mode === 'source';
      if (titleWrap) titleWrap.hidden = isSource;
      if (dateWrap) dateWrap.hidden = isSource;
      if (urlLabel) urlLabel.textContent = isSource ? '開課單位官網／課程頁／KKTIX 網址（必填）' : '課程或 Google 報名表單網址（必填）';
      if (orgLabel) orgLabel.textContent = isSource ? '開課單位名稱（必填）' : '開課單位／講師';
      updateUrlHint();
    };

    const updateUrlHint = () => {
      if (!urlHint || !urlIn) return;
      const v = urlIn.value.trim();
      urlHint.className = 'field-hint';
      if (!v) {
        urlHint.textContent = mode === 'source'
          ? '優先支援有公開課程列表頁、RSS、KKTIX 或 WordPress 網站的機構。'
          : '支援學會官網（如 TPTA）、Google 表單（forms.gle）、KKTIX、Accupass 或機構公開頁面。';
        return;
      }
      if (/forms\.gle\/|docs\.google\.com\/forms/i.test(v)) {
        urlHint.classList.add('ok');
        urlHint.textContent = '已偵測到 Google 表單：審核後系統會自動同步標題、費用、PT 積分與額滿狀態。';
      } else if (/instagram\.com|facebook\.com|fb\.me|threads\.net|threads\.com/i.test(v)) {
        urlHint.classList.add('warn');
        urlHint.textContent = '社群貼文需登入才能讀取，建議一併在下方補充 Google 表單或簡章網址會更完整。';
      } else if (/^https?:\/\/.+/i.test(v)) {
        urlHint.classList.add('ok');
        urlHint.textContent = '網址格式正確，送出後將建立結構化投稿。';
      } else {
        urlHint.classList.add('warn');
        urlHint.textContent = '請輸入以 https:// 開頭的完整網址。';
      }
    };

    $('#submitModeSeg')?.addEventListener('click', e => {
      const btn = e.target.closest('button[data-mode]');
      if (btn) setMode(btn.dataset.mode);
    });
    urlIn?.addEventListener('input', updateUrlHint);

    const readPayload = () => {
      const url = (urlIn?.value || '').trim();
      const title = (titleIn?.value || '').trim();
      const org = (orgIn?.value || '').trim();
      const date = (dateIn?.value || '').trim();
      const notes = (notesIn?.value || '').trim();
      if (!url || !/^https?:\/\/.+/i.test(url)) {
        showToast('請先填寫正確的 https:// 網址');
        urlIn?.focus();
        return null;
      }
      if (mode === 'source' && !org) {
        showToast('請填寫推薦的開課單位名稱');
        orgIn?.focus();
        return null;
      }
      return { url, title, org, date, notes };
    };

    $('#subGitHubBtn')?.addEventListener('click', () => {
      const p = readPayload();
      if (!p) return;
      const issueTitle = mode === 'source'
        ? `[推薦來源] ${p.org}`
        : `[投稿] ${p.title || p.org || 'PT 繼續教育課程'}`;
      const qs = new URLSearchParams({
        template: 'submit-course.yml',
        title: issueTitle,
        kind: mode === 'source' ? '推薦開課單位／固定追蹤來源' : '投稿單堂課程',
        url: p.url,
        course_title: p.title,
        organizer: p.org,
        event_date: p.date,
        notes: p.notes,
      });
      window.open(`https://github.com/wiwilab-tw/pt-course-radar/issues/new?${qs.toString()}`, '_blank', 'noopener');
      showToast('已開啟 GitHub 投稿頁，按下 Submit 即可完成');
    });

    $('#subCopyBtn')?.addEventListener('click', () => {
      const p = readPayload();
      if (!p) return;
      const lines = [
        mode === 'source' ? '【PT 進修雷達｜推薦開課單位】' : '【PT 進修雷達｜投稿漏網課程】',
        `網址：${p.url}`,
        p.title ? `課名：${p.title}` : '',
        p.org ? `單位：${p.org}` : '',
        p.date ? `日期：${p.date}` : '',
        p.notes ? `備註：${p.notes}` : '',
      ].filter(Boolean).join('\n');
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(lines).then(() => showToast('已複製投稿內容，可直接貼給站長'));
      } else {
        showToast('請手動複製表單內容');
      }
    });
  }

  /* ---------- Bootstrap ---------- */
  async function boot() {
    initTheme();
    loadState();
    wireEvents();
    initTracker();
    initSubmitModal();

    try {
      const res = await fetch('data/courses.json', { cache: 'no-cache' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      DATA = await res.json();

      const srcTotal = String(DATA.stats?.sources_count ?? (DATA.sources || []).length);
      $('#srcCount').textContent = srcTotal;
      if ($('#kpiSources')) $('#kpiSources').textContent = srcTotal;
      if ($('#kpiUpcoming')) $('#kpiUpcoming').textContent = String(DATA.stats?.upcoming_courses ?? '—');
      if ($('#kpiCredits')) $('#kpiCredits').textContent = String(DATA.stats?.pt_credit_courses ?? '—');
      if (DATA.generated_at) {
        const dt = new Date(DATA.generated_at);
        $('#updatedAt').textContent = isNaN(dt.getTime())
          ? DATA.generated_at.slice(5, 16).replace('T', ' ')
          : `${String(dt.getMonth() + 1).padStart(2, '0')}/${String(dt.getDate()).padStart(2, '0')} ${String(dt.getHours()).padStart(2, '0')}:${String(dt.getMinutes()).padStart(2, '0')}`;
      }
      if (state.prevVisitTs) {
        $('#visitHint').textContent = `上次造訪 ${state.prevVisitTs.slice(5, 10).replace('-', '/')}`;
      }
      renderAll();
      loadBookmarkCounts();
      if (window.PTGroups) {
        window.PTGroups.init(DATA, () => renderAll());
      }
    } catch (err) {
      $('#listMount').innerHTML = `<div class="empty-box">無法載入課程資料（${escHtml(err.message)}）。</div>`;
    }

    try {
      const hres = await fetch('data/health.json', { cache: 'no-cache' });
      if (hres.ok) { HEALTH = await hres.json(); renderHealthPanel(); }
    } catch (_) {}
  }

  boot();
})();
