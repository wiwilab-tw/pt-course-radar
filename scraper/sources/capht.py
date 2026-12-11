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


class CAPHTSource(BaseSource):
    """中華健體技術教育推廣學會 CAPHT (www.capht.org) — 關鍵點筋膜療法、SFMA 官方認證（皆申請 PT 專業積分）."""

    source_id = "capht"
    source_name = "健體技術學會 CAPHT"
    source_type = "association"
    home_url = "https://www.capht.org/2027activities"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        # Collect registration form links in document order so each block maps to its registration URL
        reg_links = [
            a["href"]
            for a in soup.find_all("a", href=True)
            if "報名連結" in a.get_text() or "forms.gle" in a["href"] or "docs.google.com/forms" in a["href"]
        ]

        lines = [l.strip().replace("\u200b", "") for l in soup.get_text("\n").splitlines()]
        lines = [l for l in lines if l]
        start = next((i for i, l in enumerate(lines) if "學會主辦課程" in l), 0)
        body_lines = lines[start + 1:]

        # Split into course chunks starting with a "2027年M月" or "2026年M月" date line
        chunks: List[List[str]] = []
        for l in body_lines:
            if re.match(r"^202[6-8]\s*年\s*\d{1,2}\s*月", l):
                chunks.append([l])
            elif chunks:
                chunks[-1].append(l)
                if "報名連結" in l:
                    # Wait for next date header
                    pass

        for idx, chunk in enumerate(chunks):
            joined = " ".join(chunk)
            # Re-glue split lines like "(Key Point M" + "ethod®)" or "2027年1月9-10" + "日及1月16-17日"
            joined = re.sub(r"([A-Za-z])\s+([a-z]{2,})", r"\1\2", joined)
            joined = re.sub(r"(\d)\s+(日)", r"\1\2", joined)
            joined = re.sub(r"\s*-\s*", "-", joined)

            # Extract date expression
            m_date = re.search(r"(202[6-8]\s*年\s*\d{1,2}\s*月\s*\d{1,2}(?:-\d{1,2})?\s*日(?:\s*及\s*\d{1,2}\s*月\s*\d{1,2}(?:-\d{1,2})?\s*日)?)", joined)
            date_text = clean_text(m_date.group(1)) if m_date else ""
            # Compute full start -> final end across multi-weekend dates like "2027年1月9-10日及1月16-17日"
            ev_start, ev_end = parse_date_range(date_text)
            m_second = re.search(r"及\s*(\d{1,2})\s*月\s*\d{1,2}-(\d{1,2})\s*日", date_text)
            if ev_start and m_second:
                yr = ev_start[:4]
                ev_end = f"{yr}-{int(m_second.group(1)):02d}-{int(m_second.group(2)):02d}"

            # Extract venue city ("高雄場", "台中場", "台北場", "台南場")
            m_city = re.search(r"(台北|新北|桃園|台中|台南|高雄)場", joined)
            city_raw = m_city.group(0) if m_city else ""

            # Extract clean course title between date_text and city_raw
            after_date = joined[m_date.end():] if m_date else joined
            if m_city:
                raw_title = after_date.split(city_raw)[0].strip()
            else:
                raw_title = after_date.split("※")[0].split("報名連結")[0].strip()
            raw_title = clean_text(raw_title)
            if not raw_title or len(raw_title) < 4:
                continue
            title = f"{raw_title}【{city_raw}】" if city_raw else raw_title

            # Credits
            has_pt = "物理治療" in joined
            credit_raw = "申請物理治療繼續教育專業積分" if has_pt else ""

            url = reg_links[idx] if idx < len(reg_links) else f"{self.home_url}#{ev_start or idx}"
            loc_tags = extract_location_tags(city_raw, title)
            credits = extract_credits(title, credit_raw, joined, self.source_type, loc_tags)
            if has_pt:
                credits.has_pt_credit = True
            elig = extract_eligibility(title, joined)
            if elig.doctor_only:
                doctor_only_count += 1
            domains, methods = classify_course(title, joined)

            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, f"{ev_start}:{title}"),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=url,
                    event_date=ev_start,
                    event_end_date=ev_end,
                    date_text=date_text or ev_start,
                    reg_status="open",
                    location_raw=city_raw,
                    location_tags=loc_tags,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer="中華健體技術教育推廣學會",
                    summary="中華健體技術學會主辦之物理治療相關認證工作坊（詳見簡章與報名連結）。",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )

        return items, doctor_only_count
