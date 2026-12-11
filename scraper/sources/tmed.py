from __future__ import annotations

import re
from datetime import datetime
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
)
from .base import BaseSource

_TMED_MASTER_URL = "https://www.tmed.com.tw/site_item_content_2.php?arg=bEJIg1sxhIFgQpJ5t%252BgvfH0gsYrDOr/g9mM"
_SKIP_OTHER_PROFESSIONS = re.compile(r"護理人員|居服督導|職能治療人員|語言治療人員|社會工作|芳香療法|護理師主講|語言治療師主講|音樂治療師主講")
_KEEP_PT_TOPICS = re.compile(r"物理治療|整合課程\s*\(level\s*3\)|品質.*感控.*性別|原住民.*多元族群|長者肌力訓練|骨科.*肌筋膜|兒童瑜珈|特殊幼兒", re.I)


class TMEDSource(BaseSource):
    """臺灣醫事繼續教育學會 TMED (tmed.com.tw) — 物理治療人員長照 Level II／III、品質感控性別與 PT 臨床專題直播."""

    source_id = "tmed"
    source_name = "臺灣醫事繼續教育學會"
    source_type = "association"
    home_url = "https://www.tmed.com.tw/activity/event_news_calendar.php"

    def _infer_year(self, month: int, explicit_year: int) -> int:
        if explicit_year:
            return explicit_year
        now = datetime.now()
        return now.year + 1 if month < now.month - 1 else now.year

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self.get_html(_TMED_MASTER_URL, verify=False)
        # Walk raw HTML split by course bullets ★ and ☀
        content_html = str(soup)
        sections = re.split(r"(?=[★☀])", content_html)

        seen_keys = set()
        for sec_html in sections[1:]:
            from bs4 import BeautifulSoup

            frag = BeautifulSoup(sec_html, "lxml")
            sec_text = clean_text(frag.get_text(" ", strip=True))
            if not sec_text or len(sec_text) < 8:
                continue

            # Extract section heading before first date/year/link
            head = re.split(r"(?:202\d\s*年度?|\d{1,2}\s*/\s*\d{1,2})", sec_text, maxsplit=1)[0]
            head = clean_text(head.lstrip("★☀").strip())
            if not head or len(head) < 4:
                continue
            if _SKIP_OTHER_PROFESSIONS.search(head):
                continue
            if not _KEEP_PT_TOPICS.search(head):
                continue

            is_webinar = sec_text.startswith("☀")
            m_lec = re.search(r"[（(]([^）)]{2,30}主講)[）)]", head)
            lecturer = clean_text(m_lec.group(1).replace("主講", "")) if m_lec else ""

            # Collect distinct BeClass links inside this section along with their date/city tokens
            cur_year = 0
            # Detect year marker before each link inside raw sec_html
            for a in frag.select('a[href*="beclass.com"]'):
                href = a["href"].strip()
                if href.startswith("http://"):
                    href = "https://" + href[len("http://") :]
                atxt = clean_text(a.get_text(" ", strip=True))
                if not atxt:
                    continue

                # Check if "2027" appears before this link in the section
                idx_pos = sec_text.find(atxt)
                prefix = sec_text[:idx_pos] if idx_pos != -1 else ""
                yrs = re.findall(r"(202\d)", prefix)
                if yrs:
                    cur_year = int(yrs[-1])

                # Normalize spaced digits like "0 1/17" -> "01/17"
                norm_a = re.sub(r"(\d)\s+(\d)\s*/", r"\1\2/", atxt)
                norm_a = re.sub(r"/\s*(\d)\s+(\d)", r"/\1\2", norm_a)
                norm_a = norm_a.replace("台 中", "台中")

                # Parse all MM/DD tokens in this link
                mds = re.findall(r"(\d{1,2})/(\d{1,2})", norm_a)
                if not mds:
                    continue

                # For multi-session webinar links ("01/17直播, 02/21直播, ..."), group as 1 upcoming series card starting at the next session
                dates_iso = []
                for m_str, d_str in mds:
                    mo, da = int(m_str), int(d_str)
                    if 1 <= mo <= 12 and 1 <= da <= 31:
                        yr = self._infer_year(mo, cur_year)
                        dates_iso.append(f"{yr}-{mo:02d}-{da:02d}")
                if not dates_iso:
                    continue

                ev_start = min(dates_iso)
                ev_end = max(dates_iso)

                # Determine city / online label
                loc_label = "線上直播" if (is_webinar or "直播" in norm_a) else ""
                for city in ("台北", "台中", "台南", "高雄"):
                    if city in norm_a:
                        loc_label = f"{city}場"
                        break

                title = f"{head}【{loc_label}】" if loc_label and loc_label not in head else head
                uid_key = f"{head[:24]}|{loc_label}|{ev_start}|{href}"
                if uid_key in seen_keys:
                    continue
                seen_keys.add(uid_key)

                loc_tags = ["online"] if "直播" in (loc_label + norm_a) else extract_location_tags(loc_label, title)
                credits = extract_credits(title, "", f"{head} 物理治療 長照人員 繼續教育積分", self.source_type, loc_tags)
                credits.has_ltc_credit = True
                if "物理治療" in head or "品質" in head or "肌筋膜" in head or "兒童瑜珈" in head or "Level" in head:
                    credits.has_pt_credit = True
                if "品質" in head or "感控" in head or "性別" in head:
                    credits.has_mandatory_category = True
                    credits.has_infection_control = "感控" in head
                    credits.has_gender_issue = "性別" in head

                elig = extract_eligibility(title, head)
                domains, methods = classify_course(title, f"{head} 長照 物理治療")
                if "Level" in head or "長照" in head or "長者" in head or "原住民" in head:
                    if "ltc" not in domains:
                        domains = ["ltc"] + domains[:1]

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, uid_key),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=href,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=f"{norm_a[:55]}" if len(dates_iso) > 2 else (f"{ev_start} ~ {ev_end}" if ev_end != ev_start else ev_start),
                        reg_status="open",
                        location_raw=loc_label or "詳見 BeClass 簡章",
                        location_tags=loc_tags,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        lecturer=lecturer[:60],
                        organizer="臺灣醫事繼續教育學會",
                        summary=f"臺灣醫事繼續教育學會 {head}（場次：{norm_a[:80]}）。"[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )

        return items, 0
