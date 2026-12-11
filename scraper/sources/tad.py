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


class TADTaiwanSource(BaseSource):
    """台灣咀嚼吞嚥障礙醫學學會 (tadtaiwan.org.tw) — 長照機構與跨專業復能課程."""

    source_id = "tad"
    source_name = "咀嚼吞嚥障礙學會"
    source_type = "association"
    home_url = "https://tadtaiwan.org.tw/category/%e5%ad%b8%e6%9c%83%e5%85%ac%e5%91%8a"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        candidates: List[Tuple[str, str]] = []
        for a in soup.select("article a[href], h2 a[href], h3 a[href]"):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            # Strip decorative emojis from raw post titles
            title = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+", "", title).strip()
            if href in seen or len(title) < 8 or "/category/" in href:
                continue
            if not any(k in title for k in ("課程", "工作坊", "培訓", "年會", "研討會", "講座", "報名")):
                continue
            seen.add(href)
            candidates.append((href, title))

        for url, title in candidates[:12]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                content_el = dsoup.select_one(".entry-content, article, main") or dsoup.body
                body = "\n".join(l.strip() for l in content_el.get_text("\n").splitlines() if l.strip())
                flat = clean_text(body)

                event_date, event_end_date = parse_date_range(title)
                if not event_date:
                    m_dt = re.search(r"(?:活動日期|課程日期|上課日期|時間|日期)\s*[:：]\s*(.{4,60})", flat)
                    if m_dt:
                        event_date, event_end_date = parse_date_range(m_dt.group(1))
                if not event_date:
                    event_date, event_end_date = parse_date_range(flat[:500])

                m_loc = re.search(r"(?:活動地點|上課地點|地點)\s*[:：]\s*([^\n]{2,80})", body)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ""

                credit_raw = ""
                m_cred = re.search(r"(?:物理治療師?[^\n。]{0,24}(?:積分|學分)|長照[^\n。]{0,20}(?:積分|時數))", flat)
                if m_cred:
                    credit_raw = clean_text(m_cred.group(0))[:65]

                price_raw = ""
                m_fee = re.search(r"(?:報名費用|課程費用|費用)\s*[:：]\s*(.{2,100})", flat)
                if m_fee:
                    nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", m_fee.group(1))]
                    if "免費" in m_fee.group(1) and not nums:
                        price_raw = "免費"
                    elif nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                loc_tags = extract_location_tags(loc_raw, title, flat[:600])
                credits = extract_credits(title, credit_raw, flat[:2200], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1000])
                elig = extract_eligibility(title, flat[:2000])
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
                        date_text=f"{event_date} ~ {event_end_date}" if event_end_date and event_end_date != event_date else event_date,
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
                        organizer=self.source_name,
                        summary=flat[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, doctor_only_count
