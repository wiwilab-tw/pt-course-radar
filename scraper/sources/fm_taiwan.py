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

_STAGE_META = {
    "FM0": ("FM0 義大利筋膜手法前導與複訓班", "FM1 實體課前 8 大節段定位前導與課後複訓實作班。"),
    "FM1": ("FM1 義大利筋膜手法初階 Level 1 混合課程班", "3 天線上＋3 天實體操作，學習 Stecco 筋膜解剖、6 條肌筋膜序列與 CC 點觸診邏輯。"),
    "FM2": ("FM2 義大利筋膜手法進階 Level 2 混合課程班", "3 天線上＋3 天實體操作，延伸學習 4 條對角線、螺旋鏈與筋膜支持帶進階臨床推理。"),
    "FM3": ("FM3 義大利筋膜手法第三階 Level 3（內臟筋膜）", "學習內臟筋膜解剖、器官－筋膜單元與三大內臟筋膜懸鏈線臨床介入。"),
    "FM4": ("FM4 義大利筋膜手法第四階 Level 4 混合課程班", "義大利 Stecco 筋膜手法第四階進階整合課程。"),
    "FM-MASTER": ("FM1+2 Master Class 義大利筋膜手法專家課程", "從熟悉技術進階到複雜肌骨案例之獨立臨床推理與進階治療策略。"),
}


class FMTaiwanSource(BaseSource):
    """FM 義大利筋膜手法台灣總部 (fascialmanipulationtw.com) — Stecco Fascial Manipulation® 官方認證課程."""

    source_id = "fm_taiwan"
    source_name = "FM 義大利筋膜手法台灣"
    source_type = "academy"
    home_url = "https://fascialmanipulationtw.com/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url, verify=False)
        for tag in soup(["script", "style"]):
            tag.decompose()
        lines = [clean_text(l) for l in soup.get_text("\n").splitlines() if clean_text(l)]

        # Match live schedule lines such as:
        #   FM1 2027/3/20-22 台中場(Sunday morning bar)
        #   FM-Master class專家課 2027/4/1-4/3 台北場(南京三民站)
        pat = re.compile(
            r"^(FM(?:0|1|2|3|4|-Master(?:\s*class)?(?:專家課)?))\s+"
            r"(202\d/\d{1,2}/\d{1,2}(?:\s*[-~～]\s*(?:\d{1,2}/)?\d{1,2})?)\s*(.*)$",
            re.I,
        )
        seen = set()
        for ln in lines:
            m = pat.match(ln)
            if not m:
                continue
            code_raw = m.group(1).strip()
            date_raw = m.group(2).strip()
            loc_tail = clean_text(m.group(3))

            stage_key = "FM-MASTER" if "master" in code_raw.lower() else code_raw.upper()
            stage_title, stage_desc = _STAGE_META.get(stage_key, (code_raw, "義大利 Stecco 筋膜手法官方認證課程。"))

            ev_start, ev_end = parse_date_range(date_raw)
            if not ev_start:
                continue

            city_label = ""
            if "台北" in loc_tail:
                city_label = "台北場"
            elif "台中" in loc_tail:
                city_label = "台中場"
            elif "高雄" in loc_tail:
                city_label = "高雄場"

            title = f"{stage_title}【{city_label}】" if city_label else stage_title
            uid_key = f"{stage_key}|{ev_start}|{city_label}"
            if uid_key in seen:
                continue
            seen.add(uid_key)

            loc_raw = loc_tail or (city_label or "台灣")
            loc_tags = extract_location_tags(loc_raw, title)
            if stage_key in ("FM1", "FM2", "FM3", "FM4") and "online" not in loc_tags:
                loc_tags = sorted(set(loc_tags + ["online"]))

            credits = extract_credits(title, "", stage_desc, self.source_type, loc_tags)
            elig = extract_eligibility(title, stage_desc)
            domains, methods = classify_course(title, f"{stage_desc} 筋膜 徒手治療 肌肉骨骼")
            if "manual" not in methods:
                methods = ["manual"] + methods[:1]

            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, uid_key),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=self.home_url,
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
                    organizer="FM 義大利筋膜手法台灣總部",
                    summary=stage_desc[:190],
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )

        return items, 0
