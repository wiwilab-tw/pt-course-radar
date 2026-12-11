from __future__ import annotations

import json
import re
from datetime import datetime
from typing import List, Tuple
from urllib.parse import urlsplit, urlunsplit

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

_ALLEVENTS_LTA_URL = (
    "https://allevents.in/org/"
    "%E9%82%8F%E8%BC%AF%E6%80%9D%E8%80%83%E7%AD%96%E7%95%A5logical-thinking-approach-%EF%BC%88lta%EF%BC%89/20540690"
)
_KKTIX_EMPOWER_JSON = "https://empowerptclinic.kktix.cc/events.json"

_PUBLIC_GROUP_NOISE = re.compile(r"公益講座|體驗課|小團課|主動長壽營|嬋柔|GYROKINESIS|筋膜動作訓練團體", re.I)


def _clean_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


class LTAEmpowerSource(BaseSource):
    """LTA 邏輯思考策略 / 癒健物理治療所 (LTA BASE CAMP & KKTIX 官方頻道)."""

    source_id = "lta_empower"
    source_name = "LTA 邏輯思考策略／癒健"
    source_type = "academy"
    home_url = "https://empowerphysioclinic.com/"

    def _parse_en_card_date(self, txt: str) -> str:
        # e.g. "Sat, 21 Nov 2026" or "Thu, 28 Jan"
        m = re.search(
            r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),?\s+(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(?:\s+(202\d))?",
            txt,
            re.I,
        )
        if not m:
            return ""
        d = int(m.group(1))
        mon = m.group(2).title()
        now = datetime.now()
        if m.group(3):
            yr = int(m.group(3))
        else:
            mon_num = datetime.strptime(mon, "%b").month
            yr = now.year + 1 if mon_num < now.month - 2 else now.year
        try:
            return datetime.strptime(f"{yr}-{mon}-{d}", "%Y-%b-%d").strftime("%Y-%m-%d")
        except ValueError:
            return ""

    def _fetch_allevents_detail(self, url: str) -> Tuple[str, str]:
        """Return (description_text, lecturer_hint) from an AllEvents detail page."""
        try:
            dsoup = self.get_html(url)
            node = dsoup.select_one(".event-description-html, #event-description, .description")
            if not node:
                return "", ""
            raw = node.get_text("\n", strip=True)
            # Strip AllEvents footer boilerplate
            raw = re.split(r"Also check out other", raw, maxsplit=1)[0].strip()
            lines = [clean_text(l) for l in raw.splitlines() if clean_text(l)]
            desc = " ".join(lines)
            lecturer = ""
            for idx, ln in enumerate(lines):
                if re.search(r"講師簡介|授課講師|主講人", ln):
                    if idx + 1 < len(lines):
                        cand = lines[idx + 1]
                        if 3 <= len(cand) <= 80:
                            lecturer = cand
                    break
            return desc, lecturer
        except Exception:
            return "", ""

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen_urls = set()

        # 1) LTA official organizer feed on AllEvents (mirrors LTA Facebook Events including CRAFTA & LTA I/II modules)
        try:
            soup = self.get_html(_ALLEVENTS_LTA_URL)
            ld_by_url = {}
            for sc in soup.find_all("script", type="application/ld+json"):
                try:
                    raw = json.loads(sc.string or "{}")
                    objs = raw if isinstance(raw, list) else [raw]
                    for o in objs:
                        if isinstance(o, dict) and o.get("@type") == "Event" and o.get("url"):
                            ld_by_url[_clean_url(o["url"])] = o
                except Exception:
                    continue

            for card in soup.select("li.event-card, .event-card, [data-link]"):
                raw_link = card.get("data-link") or ""
                if not raw_link or not raw_link.startswith("http") or "/org/" in raw_link:
                    continue
                link = _clean_url(raw_link)
                if link in seen_urls:
                    continue
                txt = clean_text(card.get_text(" | ", strip=True))
                parts = [p.strip() for p in txt.split("|") if p.strip()]
                if len(parts) < 2:
                    continue

                ld = ld_by_url.get(link) or {}
                title = clean_text(ld.get("name") or parts[1])
                if not title or len(title) < 5:
                    continue
                seen_urls.add(link)

                ev_start = str(ld.get("startDate") or "")[:10]
                ev_end = str(ld.get("endDate") or "")[:10] or ev_start
                if not ev_start:
                    ev_start = self._parse_en_card_date(parts[0])
                    ev_end = ev_start

                loc_raw = ""
                if isinstance(ld.get("location"), dict):
                    loc_raw = clean_text(ld["location"].get("name") or "")
                if not loc_raw and len(parts) >= 3:
                    loc_raw = parts[2]
                if not loc_raw:
                    loc_raw = "LTA 大腦極限基地（台北市大同區承德路一段8號4樓）"

                # Fetch real description & lecturer for top/upcoming events
                detail_desc = ""
                lecturer = "楊宛青物理治療師／LTA 講師群"
                if len(items) < 6:
                    d_text, d_lec = self._fetch_allevents_detail(link)
                    if d_text:
                        detail_desc = d_text
                    if d_lec:
                        lecturer = d_lec
                    self.sleep()

                price_raw = ""
                if detail_desc:
                    m_fee = re.search(r"(?:費用|學費|早鳥價?|定價)\s*[:：]?\s*(.{2,80})", detail_desc)
                    if m_fee:
                        nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", m_fee.group(1))]
                        if nums:
                            lo, hi = min(nums), max(nums)
                            price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                loc_tags = extract_location_tags(loc_raw, f"{title} 台北")
                credits = extract_credits(
                    title,
                    "",
                    detail_desc or "LTA 物理治療專業培訓課程",
                    self.source_type,
                    loc_tags,
                )
                price_min, member_free, is_free = normalize_price(price_raw, title, detail_desc[:1000])
                elig = extract_eligibility(title, detail_desc[:1500])
                domains, methods = classify_course(title, detail_desc[:1500] or "物理治療 臨床推理 鑑別診斷 徒手治療 運動治療")
                if "manual" not in methods:
                    methods = ["manual"] + methods[:1]

                summary = (
                    detail_desc[:190]
                    if detail_desc
                    else "由癒健物理治療所楊宛青院長創辦之 LTA® 臨床推理、鑑別診斷與國際認證課程（LTA 大腦極限基地）。"
                )

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, link),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=link,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                        reg_status="open",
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
                        lecturer=lecturer[:80],
                        organizer="邏輯思考策略 LTA®／癒健物理治療所",
                        summary=summary,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
                if len(items) >= 12:
                    break
        except Exception:
            pass

        # 2) Official Empower PT Clinic KKTIX JSON feed (ISST Schroth, LTA, clinical PT courses)
        try:
            r = self.session.get(_KKTIX_EMPOWER_JSON, timeout=self.timeout)
            r.raise_for_status()
            entries = r.json().get("entry") or []
            for e in entries[:25]:
                url = str(e.get("url") or "").strip()
                title = clean_text(e.get("title") or "")
                if not url or not title or url in seen_urls:
                    continue
                if _PUBLIC_GROUP_NOISE.search(title):
                    continue
                # Keep strictly PT professional courses (LTA, ISST, Schroth, CRAFTA, 國際認證, 物理治療)
                if not re.search(r"LTA|Logical|ISST|Schroth|CRAFTA|認證|物理治療|脊椎側彎|疼痛|讀書會", title, re.I):
                    continue
                seen_urls.add(url)

                content = str(e.get("content") or "")
                summary = clean_text(e.get("summary") or "")
                m_time = re.search(r"時間\s*[:：]\s*([^\n]+)", content)
                m_loc = re.search(r"地點\s*[:：]\s*([^\n]+)", content)
                date_str = m_time.group(1) if m_time else str(e.get("published") or "")
                ev_start, ev_end = parse_date_range(date_str)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else "LTA 大腦極限基地（台北市）"

                loc_tags = extract_location_tags(loc_raw, title)
                credits = extract_credits(title, "", f"{summary} {content}", self.source_type, loc_tags)
                elig = extract_eligibility(title, summary)
                domains, methods = classify_course(title, summary)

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
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                        reg_status="open",
                        location_raw=loc_raw[:100],
                        location_tags=loc_tags,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        organizer="癒健物理治療所／LTA®",
                        summary=summary[:190],
                        published_at=str(e.get("published") or "")[:10],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
        except Exception:
            pass

        return items, 0
