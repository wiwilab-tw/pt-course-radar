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


class STRHealthSource(BaseSource):
    """STR 運動癒防平台 / 中華肌內效協會 (str-health.com/course) — 肌內效 C/B 級認證、BLACKROLL、運動醫療實作課."""

    source_id = "str_health"
    source_name = "STR 運動癒防／肌內效"
    source_type = "academy"
    home_url = "https://str-health.com/course"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        seen_pages = set()
        course_pages: List[str] = []
        for page in (1, 2, 3, 4):
            list_url = self.home_url if page == 1 else f"{self.home_url}?page={page}"
            try:
                soup = self.get_html(list_url)
            except Exception:
                break
            found = 0
            for a in soup.find_all("a", href=re.compile(r"/course/[^/?#]+")):
                href = urljoin(list_url, a["href"]).split("?")[0]
                if href not in seen_pages and not href.endswith("/course/"):
                    seen_pages.add(href)
                    course_pages.append(href)
                    found += 1
            if found == 0:
                break
            self.sleep()

        for url in course_pages[:18]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()

                h1 = dsoup.find("h1")
                raw_title = clean_text(h1.get_text(" ", strip=True)) if h1 else ""
                if not raw_title and dsoup.title:
                    raw_title = re.split(r"\s*-\s*STR", dsoup.title.get_text())[0].strip()
                if not raw_title or len(raw_title) < 3:
                    continue

                lines = [l.strip() for l in dsoup.get_text("\n").splitlines() if l.strip()]
                body = "\n".join(lines)
                flat = clean_text(body)

                # Extract price if present
                price_raw = ""
                m_p = re.search(r"(?:NT\$|原價|早鳥價?|優惠價?|費用)\s*[:：]?\s*\$?\s*([1-9][0-9]{0,2},[0-9]{3}|[1-9][0-9]{3,5})", flat)
                if m_p:
                    price_raw = f"NT$ {int(m_p.group(1).replace(',', '')):,}"
                elif "免費" in raw_title:
                    price_raw = "免費"

                # Extract summary (first descriptive paragraph > 25 chars)
                summary = ""
                for l in lines:
                    if len(l) >= 28 and raw_title not in l and not re.match(r"^202[6-8]/", l):
                        summary = l[:190]
                        break

                # Parse individual upcoming session lines like:
                # "2027/01/09-10 (台中) 08:30-17:30 台中市中區民族路23號3樓 (B教室)"
                session_lines = [
                    l for l in lines
                    if re.match(r"^202[6-8]/\d{1,2}/\d{1,2}", l)
                ]

                if session_lines:
                    # Keep up to 4 nearest upcoming sessions per course so list stays balanced and super informative
                    seen_sess = set()
                    for sl in session_lines:
                        ev_start, ev_end = parse_date_range(sl)
                        if not ev_start:
                            continue
                        m_city = re.search(r"[（(]\s*(台北|新北|桃園|新竹|台中|彰化|嘉義|台南|高雄|花蓮|線上)[^)）]{0,6}[)）]", sl)
                        city_label = m_city.group(1) if m_city else ""
                        skey = f"{ev_start}:{city_label}"
                        if skey in seen_sess:
                            continue
                        seen_sess.add(skey)

                        # Extract venue address after time range
                        m_addr = re.search(r"\d{2}:\d{2}\s*-\s*\d{2}:\d{2}\s*(.+)$", sl)
                        loc_raw = clean_text(m_addr.group(1)) if m_addr else (f"{city_label}場" if city_label else "")
                        full_title = f"{raw_title}【{city_label}場】" if city_label and city_label not in raw_title else raw_title

                        loc_tags = extract_location_tags(loc_raw, full_title)
                        credits = extract_credits(full_title, "", flat[:2000], self.source_type, loc_tags)
                        price_min, member_free, is_free = normalize_price(price_raw, full_title, flat[:1000])
                        elig = extract_eligibility(full_title, flat[:2000])
                        domains, methods = classify_course(full_title, flat[:1200])

                        items.append(
                            CourseItem(
                                id=make_item_id(self.source_id, f"{url}::{skey}"),
                                source_id=self.source_id,
                                source_name=self.source_name,
                                source_type=self.source_type,
                                kind="course",
                                title=full_title,
                                url=url,
                                event_date=ev_start,
                                event_end_date=ev_end,
                                date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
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
                                organizer="STR 運動癒防／中華肌內效協會",
                                summary=summary,
                                first_seen_at=now_iso,
                                last_seen_at=now_iso,
                            )
                        )
                        if len(seen_sess) >= 4:
                            break
                else:
                    # Course without explicit session lines yet (e.g. online/on-demand or upcoming schedule)
                    ev_start, ev_end = parse_date_range(flat[:800])
                    loc_tags = extract_location_tags("線上" if "線上" in raw_title else "", raw_title)
                    credits = extract_credits(raw_title, "", flat[:1800], self.source_type, loc_tags)
                    price_min, member_free, is_free = normalize_price(price_raw, raw_title, flat[:1000])
                    elig = extract_eligibility(raw_title, flat[:1800])
                    domains, methods = classify_course(raw_title, flat[:1200])
                    items.append(
                        CourseItem(
                            id=make_item_id(self.source_id, url),
                            source_id=self.source_id,
                            source_name=self.source_name,
                            source_type=self.source_type,
                            kind="course",
                            title=raw_title,
                            url=url,
                            event_date=ev_start,
                            event_end_date=ev_end,
                            date_text=ev_start or "詳見最新梯次",
                            reg_status="open",
                            location_tags=loc_tags,
                            price_raw=price_raw,
                            price_min=price_min,
                            price_member_free=member_free,
                            is_free=is_free,
                            credits=credits,
                            eligibility=elig,
                            domains=domains,
                            methods=methods,
                            organizer="STR 運動癒防／中華肌內效協會",
                            summary=summary,
                            first_seen_at=now_iso,
                            last_seen_at=now_iso,
                        )
                    )
            except Exception:
                continue
            self.sleep()

        return items, 0
