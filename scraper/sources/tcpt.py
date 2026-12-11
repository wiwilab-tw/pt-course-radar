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


class TaichungPTSource(BaseSource):
    """社團法人台中市物理治療師公會 (www.tcpt.org.tw)."""

    source_id = "tcpt"
    source_name = "台中市物理治療師公會"
    source_type = "association"
    home_url = "https://www.tcpt.org.tw/struct.php?page=course&code=41"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        rows = soup.select("table tr")
        for tr in rows[:18]:
            tds = tr.find_all("td")
            if len(tds) < 2:
                continue
            date_cell = clean_text(tds[0].get_text(" ", strip=True))
            a = tds[1].find("a", href=True)
            title = clean_text(tds[1].get_text(" ", strip=True))
            if not a or not title:
                continue
            url = urljoin(self.home_url, a["href"])
            event_date, event_end_date = parse_date_range(date_cell or title)

            # Fetch detail page for rich venue, organizer, credits, fee, and summary
            loc_raw = ""
            price_raw = ""
            credit_raw = ""
            summary = ""
            organizer = self.source_name
            body_text = ""
            brochure_url = ""
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                raw_body = "\n".join(lines)
                idx = raw_body.find("主辦單位")
                body_text = raw_body[max(0, idx - 60):] if idx >= 0 else raw_body

                # Join inline spans cleanly by collapsing runs inside a single flat text block
                flat_body = clean_text(body_text)

                m_loc = re.search(r"上課地點\s*[:：]\s*(.{2,100}?)(?:\s+[一二三四五六七八九十]+\s*[.、]|$)", flat_body)
                if m_loc:
                    loc_raw = clean_text(m_loc.group(1))
                elif "網路繼續教育" in title:
                    loc_raw = "網路繼續教育（線上）"
                else:
                    loc_raw = "台中市"

                m_org = re.search(r"主辦單位\s*[:：]\s*([^\s。]{2,40})", flat_body)
                if m_org:
                    organizer = clean_text(m_org.group(1))

                m_cred = re.search(
                    r"繼續教育積分\s*[:：]?\s*(.{2,90}?)(?:\s+(?:[一二三四五六七八九十]+\s*[.、]|參加對象|報名|費用)|$)",
                    flat_body,
                )
                if m_cred:
                    credit_raw = re.sub(r"\s+", " ", m_cred.group(1)).strip()[:80]

                # Match explicit fee block: "【報名費用】..." or "八、費用：..."
                m_fee = re.search(
                    r"(?:【\s*(?:報名|課程|研習)費用\s*】|(?:[一二三四五六七八九十]+\s*[.、]\s*)?(?:報名|課程|研習)?費用\s*[:：])\s*(.{4,160}?)(?:【|[一二三四五六七八九十]+\s*[.、]|繳費方式|報名期間|$)",
                    flat_body,
                )
                if m_fee:
                    fee_clean = clean_text(m_fee.group(1))
                    mem_free_hit = bool(re.search(r"有效會員[^。]{0,22}(全額補助|免費|0\s*元)", fee_clean))
                    nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", fee_clean)]
                    if mem_free_hit and nums:
                        price_raw = f"本會會員全額補助／其他身分 NT$ {min(nums):,}"
                    elif mem_free_hit:
                        price_raw = "本會會員免費"
                    elif nums:
                        price_raw = f"NT$ {min(nums):,}" if len(set(nums)) == 1 else f"NT$ {min(nums):,} ~ {max(nums):,}"
                    elif "免費" in fee_clean:
                        price_raw = "免費"
                    else:
                        price_raw = fee_clean[:80]

                m_intro = re.search(r"(?:課程簡介|課程目的)\s*[:：]?\s*(.{20,240})", flat_body)
                if m_intro:
                    summary = clean_text(m_intro.group(1))[:200]
                body_text = flat_body

                for link in dsoup.find_all("a", href=True):
                    if link["href"].lower().endswith(".pdf"):
                        brochure_url = urljoin(url, link["href"])
                        break
            except Exception:
                loc_raw = "網路繼續教育（線上）" if "網路繼續教育" in title else "台中市"

            loc_tags = extract_location_tags(loc_raw, title, body_text[:800])
            credits = extract_credits(
                title=title,
                credit_raw=credit_raw,
                body_text=body_text[:2200],
                source_type=self.source_type,
                location_tags=loc_tags,
            )
            credits.has_pt_credit = True  # All courses hosted by Taichung PT Association are PT CE courses

            price_min, member_free, is_free = normalize_price(price_raw, title, body_text[:1500])
            elig = extract_eligibility(title, body_text[:2200])
            if elig.doctor_only:
                doctor_only_count += 1

            domains, methods = classify_course(title, body_text[:1200])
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
                    date_text=date_cell or event_date,
                    reg_status="open",
                    location_raw=loc_raw[:120],
                    location_tags=loc_tags,
                    price_raw=price_raw[:80],
                    price_min=price_min,
                    price_member_free=member_free,
                    is_free=is_free,
                    credits=credits,
                    eligibility=elig,
                    domains=domains,
                    methods=methods,
                    organizer=organizer[:60],
                    summary=summary or "台中市物理治療師公會主辦課程",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            self.sleep()

        return items, doctor_only_count
