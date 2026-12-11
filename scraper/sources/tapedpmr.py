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


class TAPEDPMRSource(BaseSource):
    """台灣兒童復健醫學會 (www.tapedpmr.org.tw/activity/) — 小兒物理治療、M.A.E.S. 與早療課程."""

    source_id = "tapedpmr"
    source_name = "兒童復健醫學會"
    source_type = "association"
    home_url = "https://www.tapedpmr.org.tw/activity/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        candidates: List[Tuple[str, str]] = []
        for a in soup.select('a[href*="info.asp?/"]'):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            if href not in seen and len(title) >= 5:
                seen.add(href)
                candidates.append((href, title))

        for url, title in candidates[:20]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                raw = "\n".join(lines)
                idx = raw.find("活動日期：")
                body = raw[max(0, idx - 80):] if idx >= 0 else raw
                flat = clean_text(body)

                m_dt = re.search(r"活動日期\s*[:：]\s*([^\n]{4,40})", body)
                date_raw = clean_text(m_dt.group(1)) if m_dt else ""
                event_date, event_end_date = parse_date_range(date_raw or title)

                m_loc = re.search(r"活動地點\s*[:：]\s*([^\n]{2,90})", body)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ""

                m_org = re.search(r"主辦單位\s*[:：]\s*([^\n]{2,60})", body)
                organizer = clean_text(m_org.group(1)) if m_org else self.source_name

                # Credits — only mark PT credit if PT continuing ed is explicitly mentioned!
                credit_raw = ""
                m_pt = re.search(r"物理治療師?[^\n。]{0,24}(?:繼續教育)?(?:積分|學分)[^\n。]{0,20}", flat)
                if m_pt:
                    credit_raw = clean_text(m_pt.group(0))[:65]

                # Fee
                price_raw = ""
                m_fee = re.search(r"(?:報名費用|課程費用|研習費用|費用)\s*[:：]\s*(.{2,120}?)(?:[一二三四五六七八九十]+、|報名方式|$)", flat)
                if m_fee:
                    seg = clean_text(m_fee.group(1))
                    nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", seg)]
                    if "免費" in seg and not nums:
                        price_raw = "免費"
                    elif nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                summary = ""
                m_intro = re.search(r"(?:課程簡介|活動簡介|課程目的)\s*[:：]?\s*(.{20,230})", flat)
                if m_intro:
                    summary = clean_text(m_intro.group(1))[:195]

                reg_status = "full" if "額滿" in title else "open"
                loc_tags = extract_location_tags(loc_raw, title, flat[:600])
                credits = extract_credits(title, credit_raw, flat[:2200], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1000])
                elig = extract_eligibility(title, flat[:2200])
                if elig.doctor_only:
                    doctor_only_count += 1
                domains, methods = classify_course(title, flat[:1500])
                if "pediatric" not in domains:
                    domains = ["pediatric"] + domains[:1]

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
                        reg_status=reg_status,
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
                        organizer=organizer[:60],
                        summary=summary,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, doctor_only_count
