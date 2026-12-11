from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

import requests
from bs4 import BeautifulSoup

from ..schema import CourseItem
from ..taxonomy import (
    classify_course,
    clean_text,
    extract_credits,
    extract_eligibility,
    extract_location_tags,
    make_item_id,
    normalize_price,
    now_taipei_iso,
    parse_date_range,
)
from .base import BaseSource
from .lta_empower import LTAEmpowerSource, _strip_status_prefix

_COMMUNITY_JSON_PATH = Path(__file__).resolve().parent.parent / "data" / "community_courses.json"
_GITHUB_REPO = os.environ.get("PT_RADAR_GITHUB_REPO", "wiwilab-tw/pt-course-radar")
_GITHUB_ISSUES_API = f"https://api.github.com/repos/{_GITHUB_REPO}/issues"


def _parse_issue_form_fields(body: str) -> Dict[str, str]:
    """Parse GitHub Issue Form markdown sections ('### Label\\n\\nValue') into a dict."""
    fields: Dict[str, str] = {}
    if not body:
        return fields
    chunks = re.split(r"^###\s+", body, flags=re.M)
    for ch in chunks[1:]:
        lines = ch.splitlines()
        if not lines:
            continue
        key = clean_text(lines[0])
        val = clean_text("\n".join(lines[1:]))
        if val and val != "_No response_":
            fields[key] = val
    return fields


def _find_first_url(text: str) -> str:
    m = re.search(r"https?://[^\s<>)\"']+", text or "")
    return m.group(0).rstrip(".,;)") if m else ""


class CommunitySubmittedSource(BaseSource):
    """社群投稿精選 — 自動讀取 GitHub Issues（標記 `approved`）與本地投稿設定，並即時同步 Google 表單／課程網頁."""

    source_id = "community"
    source_name = "社群投稿精選"
    source_type = "academy"
    home_url = f"https://github.com/{_GITHUB_REPO}/issues"
    allow_empty = True

    def _enrich_url(self, url: str) -> Dict[str, object]:
        """Fetch live details from either a Google Form or any normal course webpage."""
        if re.search(r"(?:forms\.gle/|docs\.google\.com/forms)", url, re.I):
            helper = LTAEmpowerSource(timeout=self.timeout, polite_delay=0)
            return helper._fetch_google_form(url)

        out: Dict[str, object] = {
            "ok": False,
            "title": "",
            "desc": "",
            "sections": {},
            "reg_status": "open",
            "fee_raw": "",
        }
        try:
            r = requests.get(
                url,
                headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip, deflate"},
                timeout=self.timeout,
            )
            if r.status_code != 200:
                return out
            if not r.encoding or r.encoding.lower() == "iso-8859-1":
                r.encoding = r.apparent_encoding or "utf-8"
            sp = BeautifulSoup(r.text, "lxml")
            title = ""
            og_t = sp.find("meta", attrs={"property": "og:title"})
            if og_t and og_t.get("content"):
                title = clean_text(html.unescape(og_t["content"]))
            elif sp.title:
                title = clean_text(sp.title.get_text(" ", strip=True))
            desc = ""
            og_d = sp.find("meta", attrs={"property": "og:description"})
            if og_d and og_d.get("content"):
                desc = clean_text(html.unescape(og_d["content"]))
            for tag in sp(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            body = clean_text(sp.get_text(" ", strip=True))[:2000]
            out["ok"] = True
            out["title"] = title
            out["desc"] = desc or body[:300]
            out["sections"] = {"body": body}
            return out
        except Exception:
            return out

    def _collect_entries(self) -> List[Dict[str, str]]:
        entries: List[Dict[str, str]] = []

        # 1) Local curated community_courses.json
        if _COMMUNITY_JSON_PATH.exists():
            try:
                raw = json.loads(_COMMUNITY_JSON_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    for item in raw:
                        if isinstance(item, dict) and item.get("url"):
                            entries.append({k: str(v or "") for k, v in item.items()})
            except Exception:
                pass

        # 2) Public GitHub Issues with label `approved` (zero-secret public read API!)
        try:
            headers = {"Accept": "application/vnd.github+json", "User-Agent": "pt-course-radar-bot"}
            token = os.environ.get("GITHUB_TOKEN")
            if token:
                headers["Authorization"] = f"Bearer {token}"
            r = requests.get(
                _GITHUB_ISSUES_API,
                params={"labels": "approved", "state": "open", "per_page": 50},
                headers=headers,
                timeout=12,
            )
            if r.status_code == 200:
                for iss in r.json():
                    if "pull_request" in iss:
                        continue
                    fields = _parse_issue_form_fields(iss.get("body") or "")
                    kind_val = ""
                    url_val = ""
                    title_val = ""
                    org_val = ""
                    date_val = ""
                    notes_val = ""
                    for k, v in fields.items():
                        if "類型" in k:
                            kind_val = v
                        elif "網址" in k or "連結" in k:
                            url_val = _find_first_url(v)
                        elif "課程名稱" in k:
                            title_val = v
                        elif "單位" in k or "講師" in k:
                            org_val = v
                        elif "日期" in k:
                            date_val = v
                        elif "補充" in k or "備註" in k:
                            notes_val = v
                    if "推薦開課單位" in kind_val:
                        continue
                    if not url_val:
                        url_val = _find_first_url(iss.get("body") or "")
                    if not url_val:
                        continue
                    if not title_val:
                        title_val = re.sub(r"^\[投稿\]\s*", "", clean_text(iss.get("title") or ""))
                    entries.append(
                        {
                            "url": url_val,
                            "title": title_val,
                            "organizer": org_val,
                            "event_date": date_val,
                            "notes": notes_val,
                            "published_at": str(iss.get("created_at") or "")[:10],
                        }
                    )
        except Exception:
            pass

        return entries

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen_urls: Set[str] = set()

        for entry in self._collect_entries():
            url = entry.get("url", "").strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)

            live = self._enrich_url(url)
            sections: Dict[str, str] = live.get("sections") or {}  # type: ignore[assignment]
            sec_text = " ".join(f"{k} {v}" for k, v in sections.items())
            live_desc = str(live.get("desc") or "")
            notes = entry.get("notes", "")

            title = clean_text(entry.get("title") or _strip_status_prefix(str(live.get("title") or "")))
            if not title or len(title) < 4:
                continue

            date_probe = f"{entry.get('event_date', '')} {notes} {live_desc} {sec_text[:1200]}"
            ev_start, ev_end = parse_date_range(date_probe)
            date_text = f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else (ev_start or "詳見課程頁")

            loc_raw = entry.get("location_raw", "")
            if not loc_raw:
                m_loc = re.search(r"(?:上課地點|課程地點|活動地點|地點)\s*[:：]\s*([^\n。]{2,80})", f"{notes}\n{sec_text}")
                loc_raw = clean_text(m_loc.group(1)) if m_loc else "詳見課程頁"
            loc_tags = extract_location_tags(loc_raw, f"{title} {notes}")

            price_raw = entry.get("price_raw") or str(live.get("fee_raw") or "")
            price_min, member_free, is_free = normalize_price(price_raw, f"{title} {notes}", sec_text[:1000])
            credits = extract_credits(title, notes[:120], f"{notes} {live_desc} {sec_text[:2000]}", self.source_type, loc_tags)
            elig = extract_eligibility(title, f"{notes} {live_desc} {sec_text[:1500]}")
            domains, methods = classify_course(title, f"{notes} {live_desc} {sec_text[:1500]}")

            organizer = clean_text(entry.get("organizer") or "社群熱心投稿")
            summary = clean_text(notes or live_desc or sec_text)[:190] or f"由物理治療師社群投稿之課程（{organizer}）。"

            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, url),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=url,
                    event_date=ev_start,
                    event_end_date=ev_end,
                    date_text=date_text,
                    reg_status=str(live.get("reg_status") or "open"),
                    location_raw=loc_raw[:100],
                    location_tags=loc_tags,
                    price_raw=price_raw,
                    price_min=price_min,
                    price_member_free=member_free,
                    is_free=is_free,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer=organizer[:80],
                    summary=summary,
                    published_at=entry.get("published_at", ""),
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            self.sleep()

        return items, 0
