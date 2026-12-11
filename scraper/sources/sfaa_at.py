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


class SFAAAssistiveSource(BaseSource):
    """衛福部社家署 輔具資源入口網 (newrepat.sfaa.gov.tw) — 甲類／丙類／戊類輔具評估人員官方培訓課程."""

    source_id = "sfaa_at"
    source_name = "衛福部輔具資源網"
    source_type = "association"
    home_url = "https://newrepat.sfaa.gov.tw/home/activity-register"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        for a in soup.select('a[href*="activity-register/detail/"]'):
            href = urljoin(self.home_url, a["href"])
            if href in seen:
                continue
            seen.add(href)

            row = a.find_parent("tr") or a.parent.parent
            row_text = clean_text(row.get_text(" | ", strip=True)) if row else clean_text(a.get_text(" ", strip=True))
            title = clean_text(a.get_text(" ", strip=True))
            if not title or len(title) < 4:
                continue

            # Parse course date range from row text (e.g. "2026/04/16 ~ 2026/09/29")
            ev_start, ev_end = parse_date_range(row_text)
            loc_tags = extract_location_tags("全台各區／線上" if "培訓" in title else "", title)
            credits = extract_credits(title, "輔具評估人員培訓（物理治療師可取得甲類資格）" if "甲類" in title else "", row_text, self.source_type, loc_tags)
            elig = extract_eligibility(title, row_text)
            domains, methods = classify_course(title, "輔具評估 長照 物理治療")
            if "ltc" not in domains:
                domains = ["ltc"] + domains[:1]
            if "assistive" not in methods:
                methods = ["assistive"] + methods[:1]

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
                    date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                    reg_status="open",
                    location_raw="全台各區／詳見簡章",
                    location_tags=loc_tags,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer="衛生福利部社會及家庭署",
                    summary="衛福部官方輔具評估人員資格培訓課程（物理治療師為甲類輔具評估人員主要適用對象）。",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )

        return items, 0
