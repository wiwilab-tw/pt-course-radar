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


class AiCareSource(BaseSource):
    """生生優動學院 (www.aicareacademy.com) — 台灣物理治療體系徒手、淋巴引流、孕產婦與自費特訓課程."""

    source_id = "aicare"
    source_name = "生生優動學院"
    source_type = "academy"
    home_url = "https://www.aicareacademy.com/courses"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        candidates: List[Tuple[str, str]] = []
        for a in soup.select('a[href*="/courses/"]'):
            href = urljoin(self.home_url, a["href"]).split("?")[0]
            if href.rstrip("/").endswith("/courses") or href in seen:
                continue
            txt = clean_text(a.parent.get_text(" ", strip=True))
            if not txt or len(txt) < 6:
                txt = clean_text(a.get_text(" ", strip=True))
            if len(txt) >= 6:
                seen.add(href)
                candidates.append((href, txt))

        for url, fallback_title in candidates[:18]:
            # Skip already-closed past reading groups when clearly marked
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                page_title = clean_text(dsoup.title.get_text(" ", strip=True)) if dsoup.title else ""
                title = re.sub(r"\s*-\s*生生優動學院\s*$", "", page_title).strip() or fallback_title

                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                raw = "\n".join(lines)
                idx = raw.find("課程簡介")
                body = raw[max(0, idx - 260):] if idx >= 0 else raw
                flat = clean_text(body)

                # Date
                m_dt = re.search(r"(?:實體課程日期|上課日期|活動日期|課程日期)\s*[:：]\s*(.{4,80}?)(?:\s*(?:實體課程地點|上課地點|課程地點|物理治療)|$)", flat)
                date_raw = clean_text(m_dt.group(1)) if m_dt else ""
                event_date, event_end_date = parse_date_range(title)
                if not event_date:
                    event_date, event_end_date = parse_date_range(date_raw or flat[:600])

                # Location
                m_loc = re.search(r"(?:實體課程地點|上課地點|活動地點|課程地點)\s*[:：]\s*([^\n]{2,90})", body)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ""
                if not loc_raw:
                    m_city = re.search(r"_(台北|台中|台南|高雄|新北|桃園)場", title)
                    if m_city:
                        loc_raw = f"{m_city.group(1)}市"

                # Cut off generic FAQ section before credit extraction so "若有申請，會在簡章說明" doesn't create false credit tags
                faq_cut = body.find("常見問題")
                body_no_faq = body[:faq_cut] if faq_cut > 0 else body
                flat_no_faq = clean_text(body_no_faq)

                # Credits
                credit_raw = ""
                m_cred = re.search(r"物理治療師?繼續教育(?:學分|積分)\s*[:：]\s*([^\n]{2,50})", body_no_faq)
                if m_cred and "若有申請" not in m_cred.group(1):
                    credit_raw = clean_text(m_cred.group(0))[:65]

                # Price
                price_raw = ""
                if "免費" in title:
                    price_raw = "免費"
                else:
                    m_early = re.search(r"(?:早鳥優惠價|早鳥價|優惠價|原價)\s*([1-9][0-9,]{2,6})\s*元", flat)
                    if m_early:
                        nums = [
                            int(n.replace(",", ""))
                            for n in re.findall(r"(?:早鳥優惠價|早鳥價|優惠價|原價|課程費用)\s*[:：]?\s*(?:NT\$?)?\s*([1-9][0-9,]{2,6})\s*元?", flat[:900])
                        ]
                        if nums:
                            lo, hi = min(nums), max(nums)
                            price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"
                    if not price_raw:
                        m_nt = re.search(r"NT\$\s*([1-9][0-9,]{2,6})", raw)
                        if m_nt:
                            price_raw = f"NT$ {m_nt.group(1)}"

                reg_status = "closed" if "已截止" in title else ("full" if "已額滿" in title else "open")

                summary = ""
                m_intro = re.search(r"課程簡介\s*(.{20,220})", flat)
                if m_intro:
                    summary = clean_text(m_intro.group(1))[:190]

                loc_tags = extract_location_tags(loc_raw, title, flat_no_faq[:600])
                credits = extract_credits(title, credit_raw, flat_no_faq[:2200], self.source_type, loc_tags)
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
                        date_text=f"{event_date} ~ {event_end_date}" if event_end_date and event_end_date != event_date else (date_raw[:40] or event_date),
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
