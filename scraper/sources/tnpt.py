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


class TainanPTSource(BaseSource):
    """社團法人台南市物理治療師公會 (tnpt.apponl.com/pages/ce/)."""

    source_id = "tnpt"
    source_name = "台南市物理治療師公會"
    source_type = "association"
    home_url = "https://tnpt.apponl.com/pages/ce/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        urls: List[str] = []
        for a in soup.select('a[href*="detail.php?id="]'):
            href = urljoin(self.home_url, a["href"])
            if href not in seen:
                seen.add(href)
                urls.append(href)

        for url in urls[:22]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                raw = "\n".join(lines)

                h1 = dsoup.find("h1")
                title = clean_text(h1.get_text(" ", strip=True)) if h1 else ""
                title = re.sub(r"[：:]+$", "", title).strip()
                if not title or len(title) < 4:
                    continue

                def _after(label: str) -> str:
                    for i, l in enumerate(lines):
                        if label in l:
                            rest = re.sub(rf"^.*{re.escape(label)}\s*[:：]?\s*", "", l).strip()
                            if rest:
                                return rest
                            if i + 1 < len(lines):
                                return lines[i + 1].strip()
                    return ""

                date_raw = _after("課程日期")
                loc_raw = _after("地點")
                organizer = _after("主辦") or self.source_name

                event_date, event_end_date = parse_date_range(date_raw)
                # Check body for multi-day range like "2027/2/27-28"
                body_start, body_end = parse_date_range(raw)
                if not event_date and body_start:
                    event_date, event_end_date = body_start, body_end
                elif event_date and body_start == event_date and body_end > event_end_date:
                    event_end_date = body_end

                # Price & credits
                flat = clean_text(raw)
                price_raw = ""
                m_fee = re.search(r"(?:課程費用|報名費用|研習費用|費用)\s*[:：]?\s*(.{2,140}?)(?:報名|繳費|積分|$)", flat)
                if m_fee:
                    fee_seg = clean_text(m_fee.group(1))
                    mem_free = bool(re.search(r"會員[^。]{0,16}(免費|全額補助|0\s*元)", fee_seg))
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

                credit_raw = ""
                m_cred = re.search(r"(?:繼續教育積分|物理治療師?(?:繼續教育)?(?:積分|學分))\s*[:：]?\s*([^\n。]{2,60})", raw)
                if m_cred:
                    credit_raw = clean_text(m_cred.group(0))[:70]

                brochure_url = ""
                for a in dsoup.find_all("a", href=True):
                    if a["href"].lower().endswith(".pdf"):
                        brochure_url = urljoin(url, a["href"])
                        break

                summary = ""
                m_desc = re.search(r"(?:課程簡介|活動簡介|課程內容)\s*[:：]?\s*(.{20,220})", flat)
                if m_desc:
                    summary = clean_text(m_desc.group(1))[:190]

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
                        brochure_url=brochure_url,
                        event_date=event_date,
                        event_end_date=event_end_date,
                        date_text=f"{event_date} ~ {event_end_date}" if event_end_date and event_end_date != event_date else (date_raw or event_date),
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
