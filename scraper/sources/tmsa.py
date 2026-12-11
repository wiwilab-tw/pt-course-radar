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


class TMSASource(BaseSource):
    """TMSA 台灣動作專家協會 (www.tmsa-taiwan.com) — 步態分析、BAK 肌動學、PNF、TMJ、產後骨盆等."""

    source_id = "tmsa"
    source_name = "動作專家協會 TMSA"
    source_type = "academy"
    home_url = "https://www.tmsa-taiwan.com/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen_urls = set()
        links: List[Tuple[str, str]] = []
        for a in soup.select('a[href*="class_page.php?id="]'):
            href = urljoin(self.home_url, a["href"])
            txt = clean_text(a.get_text(" ", strip=True))
            if href not in seen_urls:
                seen_urls.add(href)
                links.append((href, txt))

        for url, card_text in links[:25]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                # Drop brand header line
                if lines and "TMSA" in lines[0]:
                    lines = lines[1:]
                full_text = "\n".join(lines)
                flat = clean_text(full_text)

                # Extract title: first non-empty meaningful line before 講師/開課時間
                title = ""
                for l in lines[:5]:
                    if not any(k in l for k in ("講師", "開課時間", "報名連結", "課程說明")):
                        if len(l) >= 4:
                            title = clean_text(l)
                            break
                if not title:
                    title = card_text.split("講師")[0].strip() if card_text else ""
                if not title:
                    continue

                m_lec = re.search(r"講師\s*[:：]\s*([^\n]{2,45})", full_text)
                lecturer = clean_text(m_lec.group(1)) if m_lec else ""

                m_dt = re.search(r"開課(?:時間|日期)\s*[:：]\s*([^\n]{4,50})", full_text)
                date_raw = clean_text(m_dt.group(1)) if m_dt else ""
                event_date, event_end_date = parse_date_range(date_raw or card_text or title)

                m_loc = re.search(r"(?:上課地點|活動地點|地點)\s*[:：]\s*([^\n]{2,80})", full_text)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ""
                if not loc_raw:
                    m_city = re.search(r"【([^】]{2,8}場)】", title)
                    if m_city:
                        loc_raw = m_city.group(1)

                # Fee
                price_raw = ""
                m_fee = re.search(r"(?:課程費用|報名費用|費用|早鳥價?|原價)\s*[:：]?(.{0,160})", flat)
                if m_fee:
                    nums = [
                        int(n.replace(",", ""))
                        for n in re.findall(r"(?:NT\$?|\$)?\s*([1-9][0-9]{0,2},[0-9]{3}|[1-9][0-9]{3,5})\s*元?", m_fee.group(1))
                        if int(n.replace(",", "")) not in (2025, 2026, 2027, 2028) and int(n.replace(",", "")) <= 100000
                    ]
                    if nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                # Credits
                credit_raw = ""
                m_cred = re.search(r"(?:物理治療師?(?:繼續教育)?(?:學分|積分)[^\n]{0,30})", full_text)
                if m_cred:
                    credit_raw = clean_text(m_cred.group(0))[:60]

                # Summary
                summary = ""
                m_intro = re.search(r"(?:「課程說明與大綱」|課程說明|課程簡介)\s*[:：]?\s*(.{20,240})", flat)
                if m_intro:
                    summary = clean_text(m_intro.group(1))[:200]

                loc_tags = extract_location_tags(loc_raw, title, flat[:600])
                credits = extract_credits(title, credit_raw, flat[:2200], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1200])
                elig = extract_eligibility(title, flat[:2200])
                if elig.doctor_only:
                    doctor_only_count += 1
                domains, methods = classify_course(title, flat[:1500])

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, url),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=url,
                        event_date=event_date,
                        event_end_date=event_end_date,
                        date_text=date_raw or event_date,
                        reg_status="open",
                        location_raw=loc_raw[:100],
                        location_tags=loc_tags,
                        price_raw=price_raw,
                        price_min=price_min,
                        price_member_free=member_free,
                        is_free=is_free,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        lecturer=lecturer[:45],
                        organizer=self.source_name,
                        summary=summary,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, doctor_only_count
