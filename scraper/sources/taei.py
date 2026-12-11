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


class TAEISource(BaseSource):
    """臺灣早期療育學會 (taei.org.tw/education.aspx) — 小兒早療運動處方與跨專業課程."""

    source_id = "taei"
    source_name = "臺灣早期療育學會"
    source_type = "association"
    home_url = "https://taei.org.tw/education.aspx"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        candidates: List[Tuple[str, str, str]] = []
        for a in soup.select('a[href*="showeducation.aspx"]'):
            href = urljoin(self.home_url, a["href"])
            raw_lbl = clean_text(a.get_text(" ", strip=True))
            m_d = re.search(r"(20\d{2}-\d{2}-\d{2})", raw_lbl)
            list_date = m_d.group(1) if m_d else ""
            title = raw_lbl[:m_d.start()].strip() if m_d else raw_lbl
            if href not in seen and len(title) >= 4:
                seen.add(href)
                candidates.append((href, title, list_date))

        for url, title, list_date in candidates[:12]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                raw = "\n".join(lines)
                idx = raw.find(title[:8])
                body = raw[idx:] if idx >= 0 else raw
                flat = clean_text(body)

                event_date, event_end_date = parse_date_range(list_date or flat[:500])
                m_loc = re.search(r"(?:活動地點|上課地點|地點)\s*[:：]\s*([^\n]{2,80})", body)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ""

                credit_raw = ""
                m_cred = re.search(r"物理治療師?[^\n。]{0,24}(?:繼續教育)?(?:積分|學分)[^\n。]{0,20}", flat)
                if m_cred:
                    credit_raw = clean_text(m_cred.group(0))[:65]

                price_raw = "免費" if re.search(r"費用\s*[:：]\s*免費|免費報名|免費參加", flat[:1000]) else ""
                loc_tags = extract_location_tags(loc_raw, title, flat[:600])
                credits = extract_credits(title, credit_raw, flat[:2000], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1000])
                elig = extract_eligibility(title, flat[:2000])
                if elig.doctor_only:
                    doctor_only_count += 1
                domains, methods = classify_course(title, flat[:1200])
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
                        date_text=event_date,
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
                        summary=flat[len(title):len(title) + 180].strip(),
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, doctor_only_count
