from __future__ import annotations

import re
from typing import List, Optional, Tuple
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


class TPTASource(BaseSource):
    """社團法人臺灣物理治療學會 (www.tpta.org.tw)."""

    source_id = "tpta"
    source_name = "臺灣物理治療學會 TPTA"
    source_type = "association"
    home_url = "https://www.tpta.org.tw/articles.php?type=courses"

    def _extract_field(self, lines: List[str], label: str) -> str:
        for i, line in enumerate(lines):
            if line.startswith(label):
                rest = re.sub(rf"^{re.escape(label)}\s*[:：]?\s*", "", line).strip()
                if rest and rest not in (":", "："):
                    return rest
                # Sometimes label, colon, and value are on consecutive lines
                vals = []
                for j in range(i + 1, min(i + 4, len(lines))):
                    nxt = lines[j].strip()
                    if nxt in (":", "："):
                        continue
                    if any(nxt.startswith(k) for k in ("課程代碼", "上課時間", "上課地點", "主辦單位", "課程簡介")):
                        break
                    vals.append(nxt)
                    if len(vals) >= 1:
                        break
                if vals:
                    return " ".join(vals)
        return ""

    def _parse_detail(self, url: str, fallback_title: str, kind: str) -> Optional[CourseItem]:
        soup = self.get_html(url)
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()
        lines = [l.strip() for l in soup.get_text("\n").splitlines() if l.strip()]
        raw_text = "\n".join(lines)

        # Published timestamp e.g. 2026-11-30 14:39:02
        pub_m = re.search(r"(20\d{2}-\d{2}-\d{2})\s+\d{2}:\d{2}:\d{2}", raw_text)
        published_at = pub_m.group(1) if pub_m else ""
        default_year = int(published_at[:4]) if published_at else 2026

        # Slice away site navigation so nav labels ("課程及學分", "主辦課程") don't pollute regexes
        cut_idx = pub_m.end() if pub_m else 0
        full_text = raw_text[cut_idx:].strip() or raw_text
        content_lines = [l.strip() for l in full_text.splitlines() if l.strip()]

        # Always trust listing page title (detail page h1 is often section heading "課程教育 / 主辦課程")
        title = fallback_title

        code = self._extract_field(content_lines, "課程代碼")
        if not code:
            cm = re.search(r"\(([A-Z]{2,4}\d{4,6})\)", title)
            if cm:
                code = cm.group(1)

        date_raw = self._extract_field(content_lines, "上課時間")
        loc_raw = self._extract_field(content_lines, "上課地點")
        organizer = self._extract_field(content_lines, "主辦單位") or self.source_name

        # Fallback: scan body for 日期與時間 / 繼續教育積分 / 費用
        if not date_raw:
            dm = re.search(r"(?:日期與時間|活動日期|課程日期|時間)\s*[:：]\s*([^\n]{4,60})", full_text)
            if dm:
                date_raw = clean_text(dm.group(1))
        event_date, event_end_date = parse_date_range(date_raw or title, default_year=default_year)
        if not event_date:
            event_date, event_end_date = parse_date_range(title, default_year=default_year)

        # Credits — strictly match explicit CE credit declarations in body
        credit_raw = ""
        cm = re.search(r"(?:繼續教育積分點數|繼續教育積分|積分點數|物理治療師繼續教育學分)\s*[:：]\s*([^\n]{2,80})", full_text)
        if cm:
            credit_raw = clean_text(cm.group(1))
        elif kind == "courses":
            credit_raw = "TPTA 主辦物理治療繼續教育課程"

        # Fee section snippet
        price_raw = ""
        fm = re.search(r"(?:課程費用|報名費用|費用)\s*[:：]?(.{0,320})", full_text, re.S)
        if fm:
            fee_block = clean_text(fm.group(1))
            nums = [int(n.replace(",", "")) for n in re.findall(r"\b([1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]{2,5})\b", fee_block) if int(n.replace(",", "")) not in (2025, 2026, 2027, 2028) and int(n.replace(",", "")) <= 100000]
            if nums:
                lo, hi = min(nums), max(nums)
                price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"
            elif "免費" in fee_block:
                price_raw = "免費"
        if not price_raw and "免費" in title:
            price_raw = "免費"

        # Brochure / attachment PDF if present
        brochure_url = ""
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.lower().endswith(".pdf") or "簡章" in a.get_text():
                brochure_url = urljoin(url, href)
                break

        # Summary snippet
        summary = ""
        sm = re.search(r"(?:一、課程簡介|課程簡介)\s*[:：]?\s*(.{20,260})", full_text, re.S)
        if sm:
            summary = clean_text(sm.group(1))[:200]
        elif kind == "forwarded":
            summary = "TPTA 協辦／轉知物理治療進修活動"

        loc_tags = extract_location_tags(loc_raw, title, full_text[:800])
        credits = extract_credits(
            title=title,
            credit_raw=credit_raw,
            body_text=full_text[:2500],
            source_type=self.source_type,
            location_tags=loc_tags,
        )
        price_min, member_free, is_free = normalize_price(price_raw, title, full_text[:1500])
        elig = extract_eligibility(title, full_text[:2500])
        domains, methods = classify_course(title, full_text[:1500])

        now_iso = now_taipei_iso()
        return CourseItem(
            id=make_item_id(self.source_id, url),
            source_id=self.source_id,
            source_name=self.source_name,
            source_type=self.source_type,
            kind="course",
            title=title,
            url=url,
            course_code=code,
            brochure_url=brochure_url,
            event_date=event_date,
            event_end_date=event_end_date,
            date_text=date_raw[:80] if date_raw else (f"{event_date} ~ {event_end_date}" if event_end_date and event_end_date != event_date else event_date),
            location_raw=loc_raw[:120],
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
            published_at=published_at,
            first_seen_at=now_iso,
            last_seen_at=now_iso,
        )

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        seen_urls = set()

        # 1) TPTA 主辦課程 (pages 1~2)
        course_links: List[Tuple[str, str, str]] = []
        for page in (1, 2):
            list_url = f"https://www.tpta.org.tw/articles.php?type=courses&page={page}"
            soup = self.get_html(list_url)
            found_this_page = 0
            for a in soup.select('a[href*="type=courses&pid="]'):
                href = urljoin(list_url, a["href"])
                title = clean_text(a.get_text(" ", strip=True))
                if href not in seen_urls and title:
                    seen_urls.add(href)
                    course_links.append((href, title, "courses"))
                    found_this_page += 1
            if found_this_page == 0:
                break
            self.sleep()

        # 2) TPTA 協辦／轉知課程 (page 1, top 10 most recent)
        fwd_url = "https://www.tpta.org.tw/articles.php?type=forwarded"
        try:
            soup_fwd = self.get_html(fwd_url)
            fwd_added = 0
            for a in soup_fwd.select('a[href*="type=forwarded&pid="]'):
                href = urljoin(fwd_url, a["href"])
                title = clean_text(a.get_text(" ", strip=True))
                if href not in seen_urls and title:
                    seen_urls.add(href)
                    course_links.append((href, title, "forwarded"))
                    fwd_added += 1
                    if fwd_added >= 10:
                        break
        except Exception:
            pass

        for url, title, subtype in course_links[:25]:
            try:
                item = self._parse_detail(url, title, subtype)
                if item:
                    if item.eligibility.doctor_only:
                        doctor_only_count += 1
                    items.append(item)
            except Exception:
                continue
            self.sleep()

        return items, doctor_only_count
