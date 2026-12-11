from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT_DIR / "site"
COURSES_JSON = SITE_DIR / "data" / "courses.json"
INDEX_HTML = SITE_DIR / "index.html"
ITEMS_DIR = SITE_DIR / "i"


def _esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def _replace_marker(content: str, marker: str, replacement: str) -> str:
    pattern = rf"(<!--{marker}:START-->).*?(<!--{marker}:END-->)"
    if not re.search(pattern, content, flags=re.S):
        return content
    return re.sub(pattern, lambda m: f"{m.group(1)}{replacement}{m.group(2)}", content, flags=re.S)


def _build_json_ld(payload: Dict[str, Any], site_url: str) -> str:
    today = payload.get("today", "")
    upcoming = [
        it for it in payload.get("items", [])
        if it.get("kind") == "course"
        and not (it.get("eligibility") or {}).get("doctor_only")
        and (not it.get("event_date") or (it.get("event_end_date") or it.get("event_date")) >= today)
    ]
    upcoming.sort(key=lambda x: x.get("event_date") or "9999-99-99")

    event_list = []
    for idx, it in enumerate(upcoming[:30], start=1):
        loc_tags = it.get("location_tags") or []
        is_online = "online" in loc_tags and len(loc_tags) == 1
        ev: Dict[str, Any] = {
            "@type": "Event",
            "name": it["title"],
            "url": f"{site_url}/i/{it['id']}.html",
            "organizer": {"@type": "Organization", "name": it.get("organizer") or it["source_name"]},
            "eventAttendanceMode": (
                "https://schema.org/OnlineEventAttendanceMode"
                if is_online
                else "https://schema.org/OfflineEventAttendanceMode"
            ),
        }
        if it.get("event_date"):
            ev["startDate"] = it["event_date"]
        if it.get("event_end_date"):
            ev["endDate"] = it["event_end_date"]
        if it.get("price_min") is not None:
            ev["offers"] = {
                "@type": "Offer",
                "price": str(it["price_min"]),
                "priceCurrency": "TWD",
                "url": it["url"],
            }
        event_list.append({"@type": "ListItem", "position": idx, "item": ev})

    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "name": "物理治療師進修雷達（PT 進修雷達）",
                "url": site_url,
                "inLanguage": "zh-Hant-TW",
                "description": "專為台灣物理治療師打造的繼續教育課程與學分總表，自動彙整全聯會、TPTA、各縣市公會與專業機構課程。",
            },
            {
                "@type": "ItemList",
                "name": "近期物理治療師繼續教育課程",
                "itemListElement": event_list,
            },
        ],
    }
    return f'<script type="application/ld+json">{json.dumps(graph, ensure_ascii=False)}</script>'


def _build_prerender_list(payload: Dict[str, Any]) -> str:
    today = payload.get("today", "")
    upcoming = [
        it for it in payload.get("items", [])
        if it.get("kind") == "course"
        and not (it.get("eligibility") or {}).get("doctor_only")
        and (not it.get("event_date") or (it.get("event_end_date") or it.get("event_date")) >= today)
    ]
    upcoming.sort(key=lambda x: x.get("event_date") or "9999-99-99")

    lis = []
    for it in upcoming[:25]:
        d = it.get("date_text") or it.get("event_date") or "日期待定"
        cred = (it.get("credits") or {}).get("credit_text")
        cred_txt = f"・{cred}" if cred else ""
        lis.append(
            f'<li><a href="i/{_esc(it["id"])}.html">{_esc(it["title"])}</a>'
            f' — {_esc(it["source_name"])}（{_esc(d)}）{_esc(cred_txt)}</li>'
        )
    return (
        '<div class="ssr-fallback">'
        "<h2>近期物理治療繼續教育課程與工作坊</h2>"
        f'<ul>{"".join(lis)}</ul>'
        "</div>"
    )


def _write_share_pages(payload: Dict[str, Any], site_url: str) -> int:
    """Generate static /i/<id>.html pages with clean LINE/FB OG preview cards."""
    ITEMS_DIR.mkdir(parents=True, exist_ok=True)
    # Clean stale pages
    for old in ITEMS_DIR.glob("*.html"):
        old.unlink()

    loc_map = {t["id"]: t["label"] for t in (payload.get("taxonomy", {}).get("location_tags") or [])}
    dom_map = {t["id"]: t["label"] for t in (payload.get("taxonomy", {}).get("domains") or [])}
    met_map = {t["id"]: t["label"] for t in (payload.get("taxonomy", {}).get("methods") or [])}
    icon_map = {s["id"]: s.get("icon", "") for s in (payload.get("sources") or [])}

    count = 0
    for it in payload.get("items", []):
        iid = it["id"]
        title = it["title"]
        src_name = it["source_name"]
        src_icon = icon_map.get(it.get("source_id", ""), "")
        src_icon_html = f'<img class="src-icon" src="../{_esc(src_icon)}" alt="" width="15" height="15">' if src_icon else ""
        date_disp = it.get("date_text") or it.get("event_date") or "詳見原公告"
        locs = " / ".join(loc_map.get(x, x) for x in (it.get("location_tags") or []))
        cred = (it.get("credits") or {}).get("credit_text") or "詳見主辦公告"
        price = it.get("price_raw") or ("免費" if it.get("is_free") else "詳見簡章")
        doms = "・".join(dom_map.get(x, x) for x in (it.get("domains") or []))
        mets = "・".join(met_map.get(x, x) for x in (it.get("methods") or []))

        og_desc = f"{src_name}｜日期：{date_disp}｜地點：{locs}｜積分：{cred}｜費用：{price}"
        brochure_btn = (
            f'<a class="btn-outline" href="{_esc(it["brochure_url"])}" target="_blank" rel="noopener">下載簡章 PDF</a>'
            if it.get("brochure_url")
            else ""
        )
        summary_html = f'<p class="share-summary">{_esc(it.get("summary") or "")}</p>' if it.get("summary") else ""

        page_html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}｜物理治療進修雷達</title>
<meta name="description" content="{_esc(og_desc)}">
<link rel="icon" href="../favicon.svg" type="image/svg+xml">
<link rel="canonical" href="{_esc(site_url)}/i/{_esc(iid)}.html">
<meta property="og:type" content="article">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(og_desc)}">
<meta property="og:url" content="{_esc(site_url)}/i/{_esc(iid)}.html">
<meta property="og:site_name" content="物理治療進修雷達 · WIWILAB">
<meta property="og:locale" content="zh_TW">
<meta property="og:image" content="{_esc(site_url)}/og-cover.png?v=1">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{_esc(site_url)}/og-cover.png?v=1">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700;9..144,900&family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;700&family=Noto+Sans+TC:wght@400;500;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../style.css?v=9">
<script>(function(){{try{{var t=localStorage.getItem('pt_radar_theme');if(t==='dark'||(!t&&matchMedia('(prefers-color-scheme: dark)').matches))document.documentElement.setAttribute('data-theme','dark');}}catch(e){{}}}})();</script>
</head>
<body class="share-page">
  <header class="site-head">
    <div class="wrap head-row">
      <div class="brand-lockup">
        <a class="wiwi-wordmark" href="https://wiwilab.com">WIWI<b>LAB</b></a>
        <span class="brand-sep" aria-hidden="true">/</span>
        <a class="brand-back" href="../index.html">← 返回物理治療進修雷達</a>
      </div>
      <div class="head-nav">
        <a class="nav-link" href="../credits.html">換照指南</a>
        <div id="hdr-theme" title="拖曳或點一下，切換深色／淺色">
          <div data-ld-part="toggle-daylight" lang="zh-Hant">
            <canvas class="scene" aria-hidden="true"></canvas>
            <button class="hit" type="button" role="switch" aria-checked="false" aria-label="日夜主題切換"></button>
            <span class="vh" role="status" aria-live="polite" data-status></span>
            <span class="probe" aria-hidden="true"></span>
          </div>
        </div>
      </div>
    </div>
  </header>
  <main class="wrap share-main">
    <article class="share-card">
      <div class="row-eyebrow">
        <span class="eyebrow-src-wrap">{src_icon_html}<span class="eyebrow-src">{_esc(src_name)}</span></span>
        {f'<span class="eyebrow-sep">·</span><span class="eyebrow-code">{_esc(it["course_code"])}</span>' if it.get("course_code") else ''}
        {f'<span class="eyebrow-sep">·</span><span>{_esc(doms)}</span>' if doms else ''}
        {f'<span class="eyebrow-sep">·</span><span>{_esc(mets)}</span>' if mets else ''}
      </div>
      <h1 class="share-title">{_esc(title)}</h1>
      <dl class="share-meta">
        <div><dt>開課日期</dt><dd>{_esc(date_disp)}</dd></div>
        <div><dt>上課地點</dt><dd>{_esc(it.get("location_raw") or locs)}</dd></div>
        <div><dt>繼續教育積分</dt><dd>{_esc(cred)}</dd></div>
        <div><dt>課程費用</dt><dd>{_esc(price)}</dd></div>
        {f'<div><dt>主辦單位</dt><dd>{_esc(it["organizer"])}</dd></div>' if it.get("organizer") else ''}
        {f'<div><dt>講師</dt><dd>{_esc(it["lecturer"])}</dd></div>' if it.get("lecturer") else ''}
      </dl>
      {summary_html}
      <div class="share-actions">
        <a class="btn-solid" href="{_esc(it["url"])}" target="_blank" rel="noopener">前往原公告／報名頁</a>
        {brochure_btn}
        <a class="btn-outline" href="../index.html">瀏覽更多課程</a>
      </div>
      <p class="share-disclaimer">本頁彙整自公開公告，實際積分採認、費用與報名名額請以主辦單位官方頁面為準。</p>
    </article>
  </main>
  <footer class="site-foot">
    <div class="wrap">
      <div class="foot-row">
        <div class="brand-lockup">
          <a class="wiwi-wordmark wiwi-wordmark-inv" href="https://wiwilab.com">WIWI<b>LAB</b></a>
          <span class="foot-sep" aria-hidden="true">/</span>
          <span class="foot-sub">物理治療進修雷達</span>
        </div>
        <div class="foot-links">
          <a href="../index.html">← 返回課程總表</a>
          <a href="https://gka.wiwilab.com/" target="_blank" rel="noopener">國考助手</a>
          <a href="https://gka.wiwilab.com/tests/" target="_blank" rel="noopener">Special test 速查</a>
          <a href="https://brain.wiwilab.com/" target="_blank" rel="noopener">Retella</a>
        </div>
      </div>
    </div>
  </footer>
  <script src="../daylight-toggle.js?v=8"></script>
</body>
</html>
"""
        (ITEMS_DIR / f"{iid}.html").write_text(page_html, encoding="utf-8")
        count += 1
    return count


def _write_sitemap(payload: Dict[str, Any], site_url: str) -> None:
    base = site_url.rstrip("/")
    today = payload.get("today", "")
    urls = [
        f"  <url><loc>{_esc(base)}/</loc><lastmod>{_esc(today)}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>",
        f"  <url><loc>{_esc(base)}/credits.html</loc><lastmod>{_esc(today)}</lastmod><changefreq>monthly</changefreq><priority>0.8</priority></url>",
    ]
    for it in payload.get("items", []):
        if (it.get("eligibility") or {}).get("doctor_only"):
            continue
        lastmod = (it.get("last_seen_at") or today)[:10]
        urls.append(
            f"  <url><loc>{_esc(base)}/i/{_esc(it['id'])}.html</loc><lastmod>{_esc(lastmod)}</lastmod><priority>0.6</priority></url>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    (SITE_DIR / "sitemap.xml").write_text(xml, encoding="utf-8")


def build_site(site_url: str = "https://pt.wiwilab.com") -> None:
    if not COURSES_JSON.exists():
        raise FileNotFoundError(f"Missing {COURSES_JSON}; run scraper.pipeline first.")
    payload = json.loads(COURSES_JSON.read_text(encoding="utf-8"))

    if INDEX_HTML.exists():
        raw = INDEX_HTML.read_text(encoding="utf-8")
        raw = _replace_marker(raw, "LD", _build_json_ld(payload, site_url))
        raw = _replace_marker(raw, "PR", _build_prerender_list(payload))
        stats = payload.get("stats", {})
        intro_html = (
            f"<h2>物理治療師進修雷達是什麼？</h2>"
            f"<p>專為台灣物理治療師打造的繼續教育課程彙整站。每 6 小時自動巡查（台灣時間 00:15、06:15、12:15、18:15）<strong>{stats.get('sources_count', 0)}</strong> 個物理治療核心公會、學會與專業機構，"
            f"目前已收錄 <strong>{stats.get('total_courses', 0)}</strong> 堂 PT 相關課程（其中 <strong>{stats.get('upcoming_courses', 0)}</strong> 場尚未舉行），"
            f"並自動標記<strong>物理治療積分</strong>、<strong>品質／倫理／法規（感控、性別）</strong>、<strong>長照積分</strong>、<strong>會員免費</strong>與<strong>學生可報</strong>，"
            f"同時自動幫你過濾「限醫師」課程。</p>"
            f"<p>所有資料均來自各單位公開公告，報名前請務必以主辦單位原始連結為準。</p>"
        )
        raw = _replace_marker(raw, "INTRO", intro_html)
        INDEX_HTML.write_text(raw, encoding="utf-8")

    n_pages = _write_share_pages(payload, site_url)
    _write_sitemap(payload, site_url)
    print(f"[build_site] Updated index.html markers, sitemap.xml, and generated {n_pages} share pages in site/i/", flush=True)


if __name__ == "__main__":
    build_site(site_url=os.environ.get("SITE_URL", "https://pt.wiwilab.com"))
