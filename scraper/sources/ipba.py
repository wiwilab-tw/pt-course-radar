from __future__ import annotations

import re
from typing import List, Tuple
from urllib.parse import urljoin

from bs4 import BeautifulSoup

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


class IPBASource(BaseSource):
    """國際體態平衡學會 IPBA (global-ipba.org) — Movement Links (Clare Frank)、SPS 脊椎螺旋運動、IMFT、Dr. Vodder MLD 等台灣主辦."""

    source_id = "ipba"
    source_name = "IPBA 體態平衡／Movement Links"
    source_type = "academy"
    home_url = "https://www.global-ipba.org/portal_b1.php?owner_num=b1_34016&button_num=b1"

    def _get_utf8_soup(self, url: str) -> BeautifulSoup:
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        resp.encoding = "utf-8"
        return BeautifulSoup(resp.text, "lxml")

    def _parse_detail(self, url: str, fallback_title: str) -> CourseItem:
        soup = self._get_utf8_soup(url)
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()
        lines = [clean_text(l) for l in soup.get_text("\n").splitlines() if clean_text(l)]
        raw = "\n".join(lines)
        start = raw.find("課程公告與報名")
        body = raw[start:] if start >= 0 else raw
        flat = clean_text(body)

        title = fallback_title
        # Date
        m_date = re.search(r"上課日期\s*[:：]\s*(.{4,70}?)(?:上課時間|上課地點|▍|$)", flat)
        date_raw = clean_text(m_date.group(1)) if m_date else ""
        date_for_parse = date_raw
        if date_raw and not re.search(r"202[0-9]|11[0-9]年", date_raw):
            m_yr = re.search(r"(202[4-9])", title)
            if m_yr:
                date_for_parse = f"{m_yr.group(1)}/{date_raw}"
        event_date, event_end_date = parse_date_range(date_for_parse or title)
        if not event_date:
            event_date, event_end_date = parse_date_range(title)

        # Venue
        m_loc = re.search(r"上課地點\s*[:：]\s*(.{2,100}?)(?:繼續教育|學分|▍|聽課對象|報名方式|$)", flat)
        loc_raw = clean_text(m_loc.group(1)) if m_loc else ""

        # Credits
        m_cred = re.search(r"(?:繼續教育學分申請|繼續教育積分|學分申請)\s*[:：]\s*(.{2,100}?)(?:▍|聽課對象|報名方式|$)", flat)
        credit_raw = clean_text(m_cred.group(1)) if m_cred else ""

        # Fee (stop before bank account/contact/refund text to avoid grabbing account digits)
        price_raw = ""
        m_fee = re.search(r"(?:課程收費|報名費用|課程費用)(.{0,320})", flat)
        if m_fee:
            fee_txt = re.split(r"匯款|帳號|銀行|退費|取消|聯絡|▍", m_fee.group(1))[0]
            nums = [
                int(n.replace(",", ""))
                for n in re.findall(r"(?:NT\$?|新台幣|\$)\s*([1-9][0-9]{0,2},?[0-9]{3})|([1-9][0-9]{0,2},?[0-9]{3})\s*元", fee_txt)
                for n in [n[0] or n[1]]
                if 500 <= int(n.replace(",", "")) <= 90000 and int(n.replace(",", "")) not in (2025, 2026, 2027, 2028)
            ]
            if nums:
                lo, hi = min(nums), max(nums)
                price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

        # Lecturer
        lecturer = ""
        if "movement links" in title.lower():
            lecturer = "Clare Frank (PT, DPT, MS)"
        else:
            m_lec = re.search(r"(?:授課講師|講師)\s*[:：]\s*([^\n▍]{2,40})", body)
            if m_lec:
                lecturer = clean_text(m_lec.group(1))

        # Status
        reg_status = "open"
        if "已額滿" in title or "額滿" in title and "候補" not in title:
            reg_status = "full"
        elif "已截止" in title or "結束" in title:
            reg_status = "closed"

        # Summary
        summary = ""
        m_intro = re.search(r"課程簡介\s*(.{20,240})", flat)
        if m_intro:
            summary = clean_text(m_intro.group(1))[:190]

        loc_tags = extract_location_tags(loc_raw, title, flat[:800])
        credits = extract_credits(title, credit_raw, flat[:2500], self.source_type, loc_tags)
        if not credits.has_pt_credit and re.search(r"(?:物理治療學會|物理治療師?公會).{0,20}(?:學分|積分)", credit_raw):
            credits.has_pt_credit = True
            if not credits.credit_text:
                credits.credit_text = credit_raw[:70]
        price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1500])
        elig = extract_eligibility(title, flat[:2000])
        domains, methods = classify_course(title, flat[:1500])

        now_iso = now_taipei_iso()
        return CourseItem(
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
            lecturer=lecturer[:50],
            organizer="國際體態平衡學會 IPBA",
            summary=summary,
            first_seen_at=now_iso,
            last_seen_at=now_iso,
        )

    def fetch(self) -> Tuple[List[CourseItem], int]:
        soup = self._get_utf8_soup(self.home_url)
        candidates: List[Tuple[str, str]] = []
        seen = set()
        for a in soup.select('a[href*="portal_b1_page.php"]'):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            if href not in seen and len(title) > 5 and "owner_num=b1_34016" in href:
                seen.add(href)
                candidates.append((href, title))

        items: List[CourseItem] = []
        doctor_only_count = 0
        for url, title in candidates[:16]:
            try:
                it = self._parse_detail(url, title)
                if it.eligibility.doctor_only:
                    doctor_only_count += 1
                items.append(it)
            except Exception:
                continue
            self.sleep()
        return items, doctor_only_count
