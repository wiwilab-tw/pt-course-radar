from __future__ import annotations

import re
from typing import List, Tuple
from urllib.parse import urljoin

from ..schema import CourseItem
from ..taxonomy import (
    classify_course,
    clean_text,
    extract_credits,
    extract_eligibility,
    extract_location_tags,
    make_item_id,
    now_taipei_iso,
    parse_date_range,
)
from .base import BaseSource


class TAGGSource(BaseSource):
    """台灣老年學暨老年醫學會 TAGG (www.tagg.org.tw) — 高齡衰弱、肌少症、在宅急症與整合照護課程."""

    source_id = "tagg"
    source_name = "老年醫學會 TAGG"
    source_type = "association"
    home_url = "https://www.tagg.org.tw/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        for a in soup.select('a[href*="show_news.aspx"]'):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            if href in seen or len(title) < 8:
                continue
            if not any(k in title for k in ("研討會", "課程", "季會", "年會", "講座", "照護")):
                continue
            if any(k in title for k in ("致詞", "花絮", "摘要", "錄取", "徵稿")):
                continue
            seen.add(href)

            ev_start, ev_end = parse_date_range(title)
            loc_tags = extract_location_tags("線上" if ("線上" in title or "視訊" in title or "影音" in title) else "", title)
            credits = extract_credits(title, "", "", self.source_type, loc_tags)
            elig = extract_eligibility(title, "")
            domains, methods = classify_course(title, "高齡 長照 衰弱 整合照護")
            if "ltc" not in domains:
                domains = ["ltc"] + domains[:1]

            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, href),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=href,
                    event_date=ev_start,
                    event_end_date=ev_end,
                    date_text=ev_start,
                    reg_status="open",
                    location_raw="線上／視訊" if "online" in loc_tags else "詳見公告",
                    location_tags=loc_tags,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer="台灣老年學暨老年醫學會",
                    summary="高齡醫療、肌少衰弱與整合照護學術研討會與季會課程。",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            if len(items) >= 10:
                break

        return items, 0
