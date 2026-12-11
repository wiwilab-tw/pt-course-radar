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


class TIFARSource(BaseSource):
    """宏甫顧問 TIFAR (www.fascia.com.tw) — DNS、SCS、Redcord、Mulligan、Schroth 等國際認證課程."""

    source_id = "tifar"
    source_name = "宏甫 TIFAR"
    source_type = "academy"
    home_url = "https://www.fascia.com.tw/register.php"

    def _parse_detail(self, url: str, fallback_title: str) -> CourseItem:
        soup = self.get_html(url)
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()

        brochure_url = ""
        for a in soup.find_all("a", href=True):
            href = a["href"]
            txt = a.get_text(strip=True)
            if ".pdf" in href.lower() or "簡章" in txt or "Download Flyer" in txt:
                brochure_url = urljoin(url, href)
                break

        lines = [l.strip() for l in soup.get_text("\n").splitlines() if l.strip()]
        raw = "\n".join(lines)
        start = raw.find("【主辦/協辦單位】")
        if start == -1:
            start = raw.find("【上課日期")
        body = raw[start:] if start >= 0 else raw
        flat = clean_text(body)

        title = fallback_title

        # Date & Venue (inherit explicit year from title if date_raw omits year, e.g. "2.27-3.1")
        m_date = re.search(r"日期\s*Date\s*[:：]\s*(.{4,80}?)(?:\s*地點\s*Venue|【|$)", flat, re.I)
        date_raw = clean_text(m_date.group(1)) if m_date else ""
        date_for_parse = date_raw
        if date_raw and not re.search(r"202[0-9]|11[0-9]年", date_raw):
            m_yr = re.search(r"(202[4-9])", title)
            if m_yr:
                date_for_parse = f"{m_yr.group(1)}/{date_raw}"
        event_date, event_end_date = parse_date_range(date_for_parse or title)
        if not event_date:
            event_date, event_end_date = parse_date_range(title)

        m_loc = re.search(r"地點\s*Venue\s*[:：]\s*(.{2,100}?)(?:\s*【|$)", flat, re.I)
        loc_raw = clean_text(m_loc.group(1)) if m_loc else ""

        m_org = re.search(r"主辦單位\s*[:：]\s*(.{2,60}?)(?:\s*協辦單位|簡章下載|【|$)", flat)
        organizer = clean_text(m_org.group(1)) if m_org else self.source_name

        # Lecturer (first line after 【講師介紹】)
        lecturer = ""
        m_lec = re.search(r"【講師介紹】\s*(?:Instructor)?\s*([^\n►]{2,45})", body)
        if m_lec:
            lecturer = clean_text(m_lec.group(1))

        # Fee extraction
        price_raw = ""
        m_fee_sec = re.search(r"(?:【課程費用】|【報名費用】|課程費用|報名費用)(.{0,220})", flat)
        if m_fee_sec:
            nums = [
                int(n.replace(",", ""))
                for n in re.findall(r"(?:NT\$?|新台幣|\$)?\s*([1-9][0-9]{0,2},[0-9]{3}|[1-9][0-9]{3,5})\s*元?", m_fee_sec.group(1))
                if int(n.replace(",", "")) not in (2025, 2026, 2027, 2028) and int(n.replace(",", "")) <= 150000
            ]
            if nums:
                lo, hi = min(nums), max(nums)
                price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

        # Credits
        credit_raw = ""
        m_cred = re.search(r"(?:繼續教育積分|物理治療師?[^\n。]{0,24}(?:積分|學分)[^\n。]{0,30})", flat)
        if m_cred:
            credit_raw = clean_text(m_cred.group(0))[:70]

        # Registration status from title cues
        reg_status = "open"
        if "額滿" in title and "釋出" not in title and "候補" not in title:
            reg_status = "full"
        elif "釋出" in title or "候補" in title or "最後" in title:
            reg_status = "almost_full"

        # Summary
        summary = ""
        m_intro = re.search(r"【課程簡介】\s*(?:Introduction)?\s*(.{20,240})", flat)
        if m_intro:
            summary = clean_text(m_intro.group(1))[:200]

        loc_tags = extract_location_tags(loc_raw, title, flat[:600])
        credits = extract_credits(title, credit_raw, flat[:2500], self.source_type, loc_tags)
        price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1200])
        elig = extract_eligibility(title, flat[:2500])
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
            brochure_url=brochure_url,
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
            organizer=organizer[:60],
            summary=summary,
            first_seen_at=now_iso,
            last_seen_at=now_iso,
        )

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        seen = set()
        candidates: List[Tuple[str, str]] = []

        # Pages 1..3 + dedicated PAK (Professional Applied Kinesiology) category CNo=10
        list_urls = [
            "https://www.fascia.com.tw/register.php?CNo=10",
            "https://www.fascia.com.tw/register.php?page=1",
            "https://www.fascia.com.tw/register.php?page=2",
            "https://www.fascia.com.tw/register.php?page=3",
        ]
        for list_url in list_urls:
            try:
                soup = self.get_html(list_url)
            except Exception:
                continue
            found = 0
            for a in soup.select('a[href*="register_detail.php?nwno="]'):
                href = urljoin(list_url, a["href"])
                title = clean_text(a.get_text(" ", strip=True))
                if href not in seen and len(title) > 5:
                    seen.add(href)
                    candidates.append((href, title))
                    found += 1
            if "page=" in list_url and found == 0:
                break
            self.sleep()

        for url, title in candidates[:48]:
            try:
                it = self._parse_detail(url, title)
                if it.eligibility.doctor_only:
                    doctor_only_count += 1
                items.append(it)
            except Exception:
                continue
            self.sleep()

        return items, doctor_only_count
