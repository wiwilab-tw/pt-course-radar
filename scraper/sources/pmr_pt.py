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
    normalize_price,
    now_taipei_iso,
    parse_date_range,
)
from .base import BaseSource

# Strict physician-only filter for TAPMR so only PT-relevant & PT-eligible workshops enter the PT radar
_PHYSICIAN_ONLY_PAT = re.compile(
    r"增生療法|prolotherapy|注射|神經阻斷|肉毒桿菌|BoNT|醫師公會|禁藥諮詢醫師|專科醫師|住院醫師|再生醫學|超音波檢查工作坊|神經骨骼肌肉系統超音波|超音波解剖|乾針|針刀",
    re.I,
)
_PT_FRIENDLY_PAT = re.compile(
    r"物理治療|貼紮|肌能系|肌筋膜|徒手|生物力學|足踝|運動處方|運動醫學|高齡|長照|早療|兒童|中風|神經復健|心肺|骨盆|吞嚥|輔具|疼痛評估|AOCPRM|研討會|工作坊",
    re.I,
)


class TAPMRPTCuratedSource(BaseSource):
    """台灣復健醫學會 — PT 友善精選 (www.pmr.org.tw/active_news/active.asp)，自動濾除醫師限定課程."""

    source_id = "pmr_pt"
    source_name = "復健醫學會（PT精選）"
    source_type = "association"
    home_url = "https://www.pmr.org.tw/active_news/active.asp"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        rows: List[Tuple[str, str, str, str, str]] = []
        for a in soup.select('a[href*="active_info.asp"]'):
            href = urljoin(self.home_url, a["href"])
            if href in seen:
                continue
            seen.add(href)
            title = clean_text(a.get_text(" ", strip=True))
            if not title or len(title) < 6:
                continue
            box = a.parent.parent if a.parent and a.parent.parent else a.parent
            box_txt = clean_text(box.get_text(" | ", strip=True)) if box else title

            m_d = re.search(r"日期\s*[:：]\s*\|\s*(202\d/\d{1,2}/\d{1,2})", box_txt)
            date_s = m_d.group(1) if m_d else ""
            m_org = re.search(r"主辦\s*[:：]\s*([^|]{2,45})", box_txt)
            org = clean_text(m_org.group(1)) if m_org else "台灣復健醫學會"
            m_loc = re.search(r"地點\s*[:：]\s*([^|]{2,65})", box_txt)
            loc = clean_text(m_loc.group(1)) if m_loc else ""
            rows.append((href, title, date_s, org, loc))

        for url, title, date_s, org, loc in rows[:35]:
            combined_head = f"{title} {org}"
            # Skip strictly physician-only events cleanly (count as filtered for transparency)
            if _PHYSICIAN_ONLY_PAT.search(combined_head):
                doctor_only_count += 1
                continue
            if not _PT_FRIENDLY_PAT.search(combined_head):
                continue

            ev_start, ev_end = parse_date_range(date_s or title)
            # Strip trailing ROC date/point noise from title for cleaner readability
            clean_t = re.sub(r"\s*11[456]\.\d{1,2}\.\d{1,2}.*$", "", title).strip() or title
            loc_tags = extract_location_tags(loc, title)
            credits = extract_credits(title, "", f"{org} {loc}", self.source_type, loc_tags)
            # TAPMR's "(3.5點)" is Rehab Physician credit, NOT PT credit unless PT explicitly mentioned
            if "物理治療" not in title and "物理治療" not in org:
                credits.has_pt_credit = False
                credits.pt_total = None
                credits.credit_text = ""

            elig = extract_eligibility(title, org)
            if elig.doctor_only:
                doctor_only_count += 1
                continue

            domains, methods = classify_course(clean_t, f"{org} {loc}")
            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, url),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=clean_t,
                    url=url,
                    event_date=ev_start,
                    event_end_date=ev_end,
                    date_text=ev_start,
                    reg_status="open",
                    location_raw=loc[:100],
                    location_tags=loc_tags,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer=org[:50],
                    summary=f"由 {org} 主辦（收錄自復健醫學會跨專業活動公告，PT 積分認定詳見簡章）。",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            if len(items) >= 15:
                break

        return items, doctor_only_count
