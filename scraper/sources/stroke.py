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

_SKIP_STROKE = re.compile(r"動脈取栓|EVT|晨跑|炎上|選舉|住院醫師|神經監測超音波認證", re.I)


class StrokeSocietySource(BaseSource):
    """台灣腦中風學會 (www.stroke.org.tw/news/knowledge_list.asp) — 神經物理治療相關研討會與跨專業照護課程."""

    source_id = "stroke"
    source_name = "台灣腦中風學會"
    source_type = "association"
    home_url = "https://www.stroke.org.tw/news/knowledge_list.asp"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        for a in soup.select('a[href*="knowledge_info.asp"]'):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            if href in seen or len(title) < 6:
                continue
            seen.add(href)

            if _SKIP_STROKE.search(title):
                doctor_only_count += 1
                continue

            row = a.find_parent("tr") or a.parent.parent
            row_txt = clean_text(row.get_text(" ", strip=True)) if row else title
            ev_start, ev_end = parse_date_range(row_txt)
            loc_tags = extract_location_tags("線上" if "線上" in title else "", title)
            credits = extract_credits(title, "", row_txt, self.source_type, loc_tags)
            elig = extract_eligibility(title, row_txt)
            domains, methods = classify_course(title, "腦中風 神經復健")
            if "neuro" not in domains:
                domains = ["neuro"] + domains[:1]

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
                    location_raw="線上研討會" if "線上" in title else "詳見公告",
                    location_tags=loc_tags,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer="社團法人台灣腦中風學會",
                    summary="台灣腦中風學會跨專業學術研討會與臨床照護活動。",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            if len(items) >= 10:
                break

        return items, doctor_only_count
