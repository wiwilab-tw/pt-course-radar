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

# Keep PT-relevant kinesiology / anatomy / taping / myofascial / orthopedic screening courses; skip pure kettlebell fitness cert
_SKIP_KEYWORDS = ("壺鈴",)


class TATHASource(BaseSource):
    """社團法人台灣運動保健協會 (tatha.org.tw) — AAK 應用解剖與肌肉動力學、MIT 肌肉骨骼理學篩查、FTT 功能性貼紮、PPT 傷後恢復等."""

    source_id = "tatha"
    source_name = "台灣運動保健協會 AAK"
    source_type = "academy"
    home_url = "https://tatha.org.tw/course"

    def _parse_course_page(self, url: str) -> List[CourseItem]:
        soup = self.get_html(url)
        for tag in soup(["script", "style", "header", "footer", "nav"]):
            tag.decompose()
        lines = [clean_text(l) for l in soup.get_text("\n").splitlines() if clean_text(l)]
        raw = "\n".join(lines)

        base_title = ""
        if soup.title and soup.title.string:
            base_title = clean_text(soup.title.string.split("｜")[0].split("|")[0])
        if not base_title or len(base_title) < 4 or base_title == "課程與證照":
            base_title = lines[0].split("｜")[0].strip() if lines else ""
        if not base_title or any(k in base_title for k in _SKIP_KEYWORDS):
            return []

        # Extract sessions like "2027-01-16、17 北部場" followed by 費用 / 剩餘名額 / 報名截止日 / 教室地址
        pattern = re.compile(
            r"(202[5-9]-\d{1,2}-\d{1,2}(?:[、,~～-]\d{1,2}(?:-\d{1,2})?)?)\s*([^\n]{0,20}?場)?\s*\n"
            r"(?:費用[:：]\s*\n?\s*([0-9,]+)\s*/?\s*\n?)?"
            r"(?:剩餘名額[:：]\s*\n?\s*(\d+)\s*\n?)?"
            r"(?:報名截止日[:：]\s*\n?\s*(202[5-9]-\d{1,2}-\d{1,2})\s*\n?)?",
            re.M,
        )

        # Find summary paragraph
        summary_base = ""
        m_sum = re.search(r"(?:課程簡介|課程特色|本課程|此研習課程)(.{20,220})", clean_text(raw))
        if m_sum:
            summary_base = clean_text(m_sum.group(0))[:180]

        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen = set()

        for m in pattern.finditer(raw):
            date_str = clean_text(m.group(1))
            region = clean_text(m.group(2) or "")
            fee_str = clean_text(m.group(3) or "")
            seats_str = clean_text(m.group(4) or "")
            deadline = clean_text(m.group(5) or "")

            # Parse date range ("2027-01-16、17" -> start=2027-01-16, end=2027-01-17)
            m_d2 = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})[、,](\d{1,2})$", date_str)
            if m_d2:
                y, mo, d1, d2 = map(int, m_d2.groups())
                event_date = f"{y:04d}-{mo:02d}-{d1:02d}"
                event_end_date = f"{y:04d}-{mo:02d}-{d2:02d}"
            else:
                event_date, event_end_date = parse_date_range(date_str)

            if not event_date:
                continue

            # Look ahead ~250 chars for 教室地址
            tail = raw[m.end() : m.end() + 260]
            m_addr = re.search(r"教室地址[:：]\s*([^\n]{4,120})", tail)
            loc_raw = clean_text(m_addr.group(1)) if m_addr else region

            title = f"{base_title}（{region}）" if region and region not in base_title else base_title
            dedup_key = (title, event_date)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            price_raw = f"NT$ {int(fee_str.replace(',', '')):,}" if fee_str else ""
            price_min, member_free, is_free = normalize_price(price_raw, title, raw[:1200])

            reg_status = "open"
            if seats_str:
                seats = int(seats_str)
                if seats == 0:
                    reg_status = "full"
                elif seats <= 5:
                    reg_status = "almost_full"

            loc_tags = extract_location_tags(loc_raw, region, title)
            credits = extract_credits(title, "", raw[:1500], self.source_type, loc_tags)
            elig = extract_eligibility(title, raw[:1500])
            domains, methods = classify_course(title, f"{base_title} {summary_base}")

            date_text = event_date if event_date == event_end_date else f"{event_date} ~ {event_end_date}"
            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, f"{url}#{event_date}#{region}"),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=url,
                    event_date=event_date,
                    event_end_date=event_end_date,
                    date_text=date_text,
                    reg_end_date=deadline,
                    reg_status=reg_status,
                    location_raw=loc_raw[:110],
                    location_tags=loc_tags,
                    price_raw=price_raw,
                    price_min=price_min,
                    price_member_free=member_free,
                    is_free=is_free,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer="社團法人台灣運動保健協會",
                    summary=summary_base,
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
        return items

    def fetch(self) -> Tuple[List[CourseItem], int]:
        soup = self.get_html(self.home_url)
        urls: List[str] = []
        seen = set()
        for a in soup.select('a[href*="/course/detail/"]'):
            href = urljoin(self.home_url, a["href"])
            if href not in seen:
                seen.add(href)
                urls.append(href)

        items: List[CourseItem] = []
        doctor_only_count = 0
        for u in urls[:16]:
            try:
                parsed = self._parse_course_page(u)
                for it in parsed:
                    if it.eligibility.doctor_only:
                        doctor_only_count += 1
                    items.append(it)
            except Exception:
                continue
            self.sleep()
        return items, doctor_only_count
