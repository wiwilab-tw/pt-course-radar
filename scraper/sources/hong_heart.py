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
    normalize_price,
    now_taipei_iso,
    parse_date_range,
)
from .base import BaseSource


class HongHeartSource(BaseSource):
    """谹心國際學院 (hong-heart.com) — BE 身體工程、FSM 特定頻率微電流療法與六筋經點穴專業人員班."""

    source_id = "hong_heart"
    source_name = "谹心國際學院"
    source_type = "academy"
    home_url = "https://hong-heart.com/shop/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url, verify=False)
        candidates: List[Tuple[str, str]] = []
        seen = set()
        for a in soup.select('a[href*="/shop/class-"]'):
            href = a["href"].split("?")[0]
            title = clean_text(a.get_text(" ", strip=True))
            if href in seen or len(title) < 5 or "超商取貨" in title or "/book-" in href:
                continue
            seen.add(href)
            candidates.append((href, title))

        for url, list_title in candidates[:12]:
            try:
                dsoup = self.get_html(url, verify=False)
                for tag in dsoup(["script", "style", "nav", "footer"]):
                    tag.decompose()
                h1 = dsoup.select_one("h1.product_title, h1")
                title = clean_text(h1.get_text(" ", strip=True)) if h1 else list_title
                # Trim long promotional pricing tail from title if needed
                title = re.sub(r"\s*/\s*原價.*$", "", title).strip()

                body = "\n".join(clean_text(l) for l in dsoup.get_text("\n").splitlines() if clean_text(l))
                # Cut after "描述" or product title to avoid cart NT$ 0 header
                if "描述" in body:
                    desc_body = body.split("描述", 1)[1].strip()
                elif title in body:
                    desc_body = body.split(title, 1)[1].strip()
                else:
                    desc_body = body
                flat = clean_text(desc_body)

                # Dates: e.g. "2027年 1/30(六)-31(日)" or "2027年 4/3-6"
                m_time = re.search(r"(?:課程時間|上課時間|日期)\s*[:：]\s*([^\n]{4,100})", desc_body)
                date_probe = m_time.group(1) if m_time else flat[:600]
                # Normalize "2027年 1/30(六)-31(日)" -> "2027/1/30-31"
                date_norm = re.sub(r"(202\d)\s*年\s*(\d{1,2})\s*/\s*(\d{1,2})", r"\1/\2/\3", date_probe)
                date_norm = re.sub(r"[（(][一二三四五六日][）)]", "", date_norm)
                ev_start, ev_end = parse_date_range(date_norm)
                if not ev_start:
                    ev_start, ev_end = parse_date_range(flat[:1200])

                m_loc = re.search(r"(?:課程地點|上課地點|地點)\s*[:：]\s*([^\n]{2,100})", desc_body)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else "詳見課程頁"

                # Extract real WooCommerce price (not header cart NT$ 0)
                price_raw = ""
                price_el = dsoup.select_one(".summary .price, p.price")
                if price_el:
                    p_txt = clean_text(price_el.get_text(" ", strip=True))
                    nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})", p_txt)]
                    nums = [n for n in nums if n >= 1000]
                    if nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                loc_tags = extract_location_tags(loc_raw, title)
                credits = extract_credits(title, "", flat[:2000], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1000])
                elig = extract_eligibility(title, flat[:1500])
                domains, methods = classify_course(title, f"{flat[:1500]} 徒手治療 物理治療")

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, url),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=url,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else (ev_start or "詳見課程頁"),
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
                        organizer="谹心國際學院",
                        summary=flat[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, 0
