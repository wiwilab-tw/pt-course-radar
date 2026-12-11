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


class TMDSSource(BaseSource):
    """台灣動作障礙學會 TMDS (www.tmds.org.tw/class/class_list.asp) — 巴金森氏症與動作障礙研討會."""

    source_id = "tmds"
    source_name = "動作障礙學會 TMDS"
    source_type = "association"
    home_url = "https://www.tmds.org.tw/class/class_list.asp"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        for a in soup.select('a[href*="class_info.asp"]'):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            if href in seen or len(title) < 6:
                continue
            seen.add(href)

            if re.search(r"住院醫師|Residents", title, re.I):
                doctor_only_count += 1
                continue

            row = a.find_parent("tr") or a.parent.parent
            row_txt = clean_text(row.get_text(" ", strip=True)) if row else title
            ev_start, ev_end = parse_date_range(row_txt)
            loc_raw = ""
            if "北部場" in title:
                loc_raw = "台北（北部場）"
            elif "中部場" in title:
                loc_raw = "台中（中部場）"
            elif "南部場" in title:
                loc_raw = "高雄／台南（南部場）"

            loc_tags = extract_location_tags(loc_raw, title)
            credits = extract_credits(title, "", row_txt, self.source_type, loc_tags)
            elig = extract_eligibility(title, row_txt)
            domains, methods = classify_course(title, "巴金森 動作障礙 神經復健")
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
                    location_raw=loc_raw or "詳見公告",
                    location_tags=loc_tags,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer="台灣動作障礙學會",
                    summary="台灣動作障礙學會巴金森氏症與神經動作障礙跨專業臨床案例與研討會。",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            if len(items) >= 10:
                break

        return items, doctor_only_count
