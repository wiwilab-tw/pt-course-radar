from __future__ import annotations

import re
from typing import List, Tuple
from urllib.parse import urljoin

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


class CMTATSource(BaseSource):
    """台灣臨床徒手治療協會 CMTAT (cmtat.com) — 骨科徒手、周邊關節、CMT 脊椎與 CKT 軟組織認證系列."""

    source_id = "cmtat"
    source_name = "臨床徒手治療協會 CMTAT"
    source_type = "association"
    home_url = "http://cmtat.com/"

    def _get_big5(self, url: str) -> BeautifulSoup:
        r = self.session.get(url, timeout=self.timeout)
        r.raise_for_status()
        r.encoding = "big5"
        return BeautifulSoup(r.text, "lxml")

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self._get_big5(self.home_url)
        seen = set()
        candidates: List[Tuple[str, str]] = []
        for a in soup.select('a[href*="classsignup"]'):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            if href not in seen and len(title) >= 4:
                seen.add(href)
                candidates.append((href, title))

        for url, list_title in candidates[:12]:
            try:
                dsoup = self._get_big5(url)
                for tag in dsoup(["script", "style"]):
                    tag.decompose()
                lines = [clean_text(l) for l in dsoup.get_text("\n").splitlines() if clean_text(l)]
                body = "\n".join(lines)

                def _field(label: str) -> str:
                    for idx, ln in enumerate(lines):
                        if ln.startswith(label) and idx + 1 < len(lines):
                            rest = ln[len(label) :].lstrip("：:").strip()
                            return rest or lines[idx + 1]
                    return ""

                title = _field("課程名稱") or list_title
                date_raw = _field("上課時間")
                credit_raw = _field("積分點數")
                loc_raw = _field("上課地點") or "展嘉物理治療所（桃園市）"
                intro = _field("課程簡介")

                ev_start, ev_end = parse_date_range(date_raw or body[:1000])
                if "展嘉" in loc_raw and "桃園" not in loc_raw:
                    loc_raw = f"{loc_raw}（桃園市）"
                loc_tags = extract_location_tags(loc_raw, f"{title} 桃園")

                credits = extract_credits(title, credit_raw, f"{credit_raw} {intro}", self.source_type, loc_tags)
                credits.has_pt_credit = True
                m_pts = re.search(r"(\d+(?:\.\d+)?)\s*(?:學分|點)", credit_raw)
                if m_pts and not credits.pt_total:
                    credits.pt_total = float(m_pts.group(1))
                    credits.pt_pro = credits.pt_total

                price_min, member_free, is_free = normalize_price("", title, intro)
                elig = extract_eligibility(title, intro)
                domains, methods = classify_course(title, f"{intro} 徒手治療 骨科 物理治療")
                if "manual" not in methods:
                    methods = ["manual"] + methods[:1]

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
                        date_text=date_raw or (f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start),
                        reg_status="open",
                        location_raw=loc_raw[:100],
                        location_tags=loc_tags,
                        price_min=price_min,
                        price_member_free=member_free,
                        is_free=is_free,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        organizer="台灣臨床徒手治療協會 CMTAT",
                        summary=(intro or "台灣臨床徒手治療協會骨科與脊椎徒手治療繼續教育認證課程。")[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, 0
