from __future__ import annotations

import html
import re
from typing import List, Tuple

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

_NON_COURSE_RE = re.compile(r"徵才|招募|賀報|賀喜|聲明|會員大會通知|得獎名單|捐款|理監事")


class TASPTSource(BaseSource):
    """社團法人臺灣運動物理治療學會 TASPT (taiwansportspt.org.tw) — 運動物理治療、超音波與生物力學認證課程."""

    source_id = "taspt"
    source_name = "臺灣運動物治學會 TASPT"
    source_type = "association"
    home_url = "https://www.taiwansportspt.org.tw/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        r = self.session.get(
            "https://www.taiwansportspt.org.tw/wp-json/wp/v2/posts?per_page=15",
            timeout=self.timeout,
            verify=False,
        )
        r.raise_for_status()
        posts = r.json()

        for p in posts:
            url = str(p.get("link") or "").strip()
            title = clean_text(html.unescape((p.get("title") or {}).get("rendered") or ""))
            if not url or not title or _NON_COURSE_RE.search(title):
                continue

            content_html = (p.get("content") or {}).get("rendered") or ""
            body = clean_text(BeautifulSoup(content_html, "lxml").get_text(" ", strip=True))
            if not re.search(r"課程|研習|工作坊|超音波|生物力學|運動|實作|物理治療|報名", f"{title} {body[:300]}"):
                continue

            ev_start, ev_end = parse_date_range(f"{title} {body[:1200]}")
            m_loc = re.search(r"(?:上課地點|活動地點|地點)\s*[:：]\s*([^\n。]{2,80})", body)
            loc_raw = clean_text(m_loc.group(1)) if m_loc else "詳見課程頁"

            price_raw = ""
            m_fee = re.search(r"(?:課程費用|報名費用|費用)\s*[:：]\s*(.{2,120})", body)
            if m_fee:
                nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", m_fee.group(1))]
                if nums:
                    lo, hi = min(nums), max(nums)
                    price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

            loc_tags = extract_location_tags(loc_raw, title, body[:400])
            credits = extract_credits(title, "", body[:2200], self.source_type, loc_tags)
            credits.has_pt_credit = True
            price_min, member_free, is_free = normalize_price(price_raw, title, body[:1000])
            elig = extract_eligibility(title, body[:1600])
            domains, methods = classify_course(title, body[:1600])
            if "sports" not in domains:
                domains = ["sports"] + domains[:1]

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
                    date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else (ev_start or "詳見課程頁"),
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
                    organizer="社團法人臺灣運動物理治療學會",
                    summary=body[:190],
                    published_at=str(p.get("date") or "")[:10],
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            if len(items) >= 10:
                break

        return items, 0
