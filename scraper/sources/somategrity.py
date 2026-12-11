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


class SomategritySource(BaseSource):
    """全衡教育體系 / 中華全衡學會 (www.somategrity.com) — NDS 神經動力學、骨病醫學、內臟操作學、Schroth 等."""

    source_id = "somategrity"
    source_name = "全衡教育體系"
    source_type = "academy"
    home_url = "https://www.somategrity.com/products/all/1.htm"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()
        seen_urls = set()
        candidates: List[Tuple[str, str]] = []

        for page in (1, 2):
            list_url = f"https://www.somategrity.com/products/all/{page}.htm"
            soup = self.get_html(list_url)
            found = 0
            for a in soup.select('a[href*="products_detail/"]'):
                href = urljoin(list_url, a["href"])
                txt = clean_text(a.get_text(" ", strip=True))
                if href not in seen_urls and len(txt) > 6:
                    seen_urls.add(href)
                    candidates.append((href, txt))
                    found += 1
            if found == 0:
                break
            self.sleep()

        for url, list_txt in candidates[:24]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                page_title = clean_text(dsoup.title.get_text(" ", strip=True)) if dsoup.title else ""
                # Strip site suffix " - 報名簡章 - 中華全衡學會..."
                title = re.split(r"\s*-\s*報名簡章", page_title)[0].strip() if page_title else list_txt
                if not title or len(title) < 4:
                    title = list_txt.split("日期")[0].strip()

                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                raw = "\n".join(lines)
                idx = raw.find("DETAIL")
                body = raw[idx + 6:] if idx >= 0 else raw
                flat = clean_text(body)

                # Date from title e.g. 【2027.01.04-07】 or 日期：2027/01/04-07
                m_dt = re.search(r"日期\s*[:：]?\s*([^\n]{4,40})", raw)
                date_raw = clean_text(m_dt.group(1)) if m_dt else ""
                event_date, event_end_date = parse_date_range(date_raw or title)
                if not event_date:
                    event_date, event_end_date = parse_date_range(title)

                # Location
                m_loc = re.search(r"(?:上課地點|研習地點|地點)\s*[:：]\s*([^\n]{2,90})", body)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ("線上講座" if "線上" in title else "")

                # Price
                price_raw = ""
                m_fee = re.search(r"(?:課程費用|研習費用|報名費用|費用|早鳥價?|原價)\s*[:：]?(.{0,220})", flat)
                if m_fee:
                    nums = [
                        int(n.replace(",", ""))
                        for n in re.findall(r"(?:NT\$?|\$)?\s*([1-9][0-9]{0,2},[0-9]{3}|[1-9][0-9]{3,5})\s*元?", m_fee.group(1))
                        if int(n.replace(",", "")) not in (2025, 2026, 2027, 2028) and int(n.replace(",", "")) <= 150000
                    ]
                    if nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                # Credits
                credit_raw = ""
                m_cred = re.search(r"(?:物理治療師?(?:繼續教育)?(?:積分|學分)[^\n。]{0,35})", flat)
                if m_cred:
                    credit_raw = clean_text(m_cred.group(0))[:70]

                # Summary
                summary = ""
                m_intro = re.search(r"(?:研習會說明|課程簡介|課程說明)\s*[:：]?\s*(.{20,240})", flat)
                if m_intro:
                    summary = clean_text(m_intro.group(1))[:200]

                loc_tags = extract_location_tags(loc_raw, title, flat[:800])
                credits = extract_credits(title, credit_raw, flat[:2500], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1200])
                elig = extract_eligibility(title, flat[:2500])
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
                        reg_status="full" if "額滿" in title else "open",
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
