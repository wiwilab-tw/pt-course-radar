from __future__ import annotations

import re
from typing import List, Tuple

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

_REHAB_META = {
    "RM1": (
        "STOTT PILATES® Rehab RM1：脊椎骨盆及肩胛骨穩定運動（墊上第一級，醫事人員限定）",
        "醫事執業人員（物理治療師等）限定之 STOTT PILATES® Rehab 墊上復健認證第一級課程。",
    ),
    "RM2": (
        "STOTT PILATES® Rehab RM2：四肢關節穩定運動（墊上第二級，醫事人員限定）",
        "醫事執業人員限定之 STOTT PILATES® Rehab 墊上復健認證第二級課程。",
    ),
    "RR1": (
        "STOTT PILATES® Rehab RR1：脊椎骨盆及肩胛骨穩定運動（核心床第一級，醫事人員限定）",
        "醫事執業人員限定之 STOTT PILATES® Rehab Reformer 復健認證第一級課程。",
    ),
    "RR2": (
        "STOTT PILATES® Rehab RR2：四肢關節穩定運動（核心床第二級，醫事人員限定）",
        "醫事執業人員限定之 STOTT PILATES® Rehab Reformer 復健認證第二級課程。",
    ),
}


class SmartCarePilatesSource(BaseSource):
    """群康彼拉提斯 (smartcarepilates.com) — STOTT PILATES® Rehab 醫事人員復健系列官方培訓."""

    source_id = "smartcare_pilates"
    source_name = "群康 STOTT Rehab"
    source_type = "academy"
    home_url = "https://www.smartcarepilates.com/training.php"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url, verify=False)
        for tag in soup(["script", "style"]):
            tag.decompose()
        lines = [clean_text(l) for l in soup.get_text("\n").splitlines() if clean_text(l)]

        cur_year = 2027
        seen = set()
        for ln in lines:
            m_yr = re.search(r"(202\d)\s*年度課程表", ln)
            if m_yr:
                cur_year = int(m_yr.group(1))
                continue

            m = re.match(r"^(RM1|RM2|RR1|RR2)[\s\-－]*(\d{1,2}/\d{1,2}\s*[-~～]\s*(?:\d{1,2}/)?\d{1,2})", ln, re.I)
            if not m:
                continue
            code = m.group(1).upper()
            md_range = m.group(2)
            ev_start, ev_end = parse_date_range(f"{cur_year}/{md_range}")
            if not ev_start:
                continue

            uid_key = f"{code}|{ev_start}"
            if uid_key in seen:
                continue
            seen.add(uid_key)

            title, desc = _REHAB_META[code]
            loc_raw = "群康彼拉提斯（台北市士林區天母總店）"
            loc_tags = ["taipei"]
            credits = extract_credits(title, "", desc, self.source_type, loc_tags)
            elig = extract_eligibility(title, "限物理治療師及執業醫事人員參加")
            domains, methods = classify_course(title, f"{desc} 皮拉提斯 復健 動作控制 運動治療")
            if "pilates_movement" not in methods:
                methods = ["pilates_movement"] + methods[:1]

            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, uid_key),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=self.home_url,
                    course_code=code,
                    event_date=ev_start,
                    event_end_date=ev_end,
                    date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                    reg_status="open",
                    location_raw=loc_raw,
                    location_tags=loc_tags,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer="群康彼拉提斯（STOTT PILATES® 台灣授權訓練中心）",
                    summary=desc[:190],
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )

        return items, 0
