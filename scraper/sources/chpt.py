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


class ChanghuaPTSource(BaseSource):
    """社團法人彰化縣物理治療師公會 (www.chpt.org.tw/sign_up.php?id=4)."""

    source_id = "chpt"
    source_name = "彰化縣物理治療師公會"
    source_type = "association"
    home_url = "https://www.chpt.org.tw/sign_up.php?id=4"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        candidates: List[Tuple[str, str]] = []
        for a in soup.select('a[href*="sign_up_step_1.php?id="]'):
            href = urljoin(self.home_url, a["href"])
            if href in seen:
                continue
            seen.add(href)
            parent = a.parent.parent if a.parent and a.parent.parent else a.parent
            # Prefer heading inside card
            heading = parent.find(["h2", "h3", "h4", "strong"]) if parent else None
            title = clean_text(heading.get_text(" ", strip=True)) if heading else ""
            if not title and parent:
                lines = [l.strip() for l in parent.get_text("\n").splitlines() if l.strip()]
                title = lines[0] if lines else ""
            candidates.append((href, title))

        for url, fallback_title in candidates[:15]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                raw = "\n".join(lines)
                # Slice away cart/login chrome ("總計 NT$ 0" etc.)
                cut = raw.find("繼續教育課程")
                if cut == -1:
                    cut = raw.find("活動日期")
                body = raw[cut:] if cut >= 0 else raw
                flat = clean_text(body)

                title = fallback_title
                if not title or len(title) < 4:
                    m_t = re.search(r"活動日期[^\n]+\n([^\n]{4,90})", body)
                    if m_t:
                        title = clean_text(m_t.group(1))
                if not title:
                    continue

                # Prefer actual class time ("二、上課時間：...116年2月1日至2月28日") over registration date
                m_ct = re.search(r"上課時間\s*[:：]\s*(.{4,90}?)(?:三、|上課方式|上課地點|$)", flat)
                date_src = clean_text(m_ct.group(1)) if m_ct else ""
                event_date, event_end_date = parse_date_range(date_src)
                if not event_date:
                    event_date, event_end_date = parse_date_range(title)
                if not event_date:
                    m_ad = re.search(r"活動日期\s*[:：]\s*([^\n]{4,40})", body)
                    if m_ad:
                        event_date, event_end_date = parse_date_range(m_ad.group(1))

                # Location
                m_loc = re.search(r"(?:上課地點|活動地點)\s*[:：]\s*(.{2,90}?)(?:[一二三四五六七八九十]+、|$)", flat)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ("網路繼續教育（線上）" if "網路繼續教育" in title else "彰化縣")

                # Credits
                credit_raw = ""
                m_cred = re.search(r"(?:繼續教育積分|學分認證)\s*[:：]?\s*(.{2,90}?)(?:[一二三四五六七八九十]+、|報名|費用|$)", flat)
                if m_cred:
                    credit_raw = clean_text(m_cred.group(1))[:75]

                # Fee
                price_raw = ""
                m_fee = re.search(r"(?:課程費用|報名費用|研習費用|費用)\s*[:：]\s*(.{2,140}?)(?:[一二三四五六七八九十]+、|報名|繳費|$)", flat)
                if m_fee:
                    fee_seg = clean_text(m_fee.group(1))
                    mem_free = bool(re.search(r"(有效)?會員[^。]{0,18}(免費|全額補助|0\s*元)", fee_seg))
                    nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", fee_seg)]
                    if mem_free and nums:
                        price_raw = f"本會會員免費／其他身分 NT$ {min(nums):,}"
                    elif mem_free:
                        price_raw = "本會會員免費"
                    elif nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"
                    elif "免費" in fee_seg:
                        price_raw = "免費"

                summary = ""
                m_intro = re.search(r"(?:課程簡介|活動簡介)\s*[:：]\s*(.{20,230})", flat)
                if m_intro:
                    summary = clean_text(m_intro.group(1))[:195]

                loc_tags = extract_location_tags(loc_raw, title, flat[:600])
                credits = extract_credits(title, credit_raw, flat[:2200], self.source_type, loc_tags)
                credits.has_pt_credit = True
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1200])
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
