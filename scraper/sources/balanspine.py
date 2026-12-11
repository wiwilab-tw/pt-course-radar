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
    now_taipei_iso,
    parse_date_range,
)
from .base import BaseSource


class BalanSpineSource(BaseSource):
    """脊力恆側彎專科治療中心 BalanSpine (balanspine.com) — BSPTS Rigo Concept 脊柱側彎國際認證課程."""

    source_id = "balanspine"
    source_name = "脊力恆 BSPTS 側彎"
    source_type = "academy"
    home_url = "https://www.balanspine.com/news/training/"

    def _get(self, url: str):
        import requests
        from bs4 import BeautifulSoup

        last_err = None
        for _ in range(2):
            try:
                r = requests.get(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36", "Connection": "close"},
                    timeout=self.timeout,
                    verify=False,
                )
                r.raise_for_status()
                r.encoding = "utf-8"
                return BeautifulSoup(r.text, "lxml")
            except Exception as exc:
                last_err = exc
        raise last_err

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self._get(self.home_url)
        seen = set()
        candidates: List[Tuple[str, str]] = []
        for a in soup.select('a[href*="news-detail"]'):
            href = urljoin(self.home_url, a["href"])
            title = clean_text(a.get_text(" ", strip=True))
            if href in seen or len(title) < 6:
                continue
            # Keep 2025/2026/2027 & undated current courses; skip old 2020-2024 archives
            if re.search(r"\b202[0-4]\b", f"{title} {href}"):
                continue
            seen.add(href)
            candidates.append((href, title))

        for url, title in candidates[:6]:
            try:
                dsoup = self._get(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                lines = [clean_text(l) for l in dsoup.get_text("\n").splitlines() if clean_text(l)]
                # Extract published date at top (e.g. "2026/07/22") then skip it when searching event date
                pub_date = ""
                body_lines = []
                for ln in lines:
                    if not pub_date and re.match(r"^202\d/\d{2}/\d{2}$", ln):
                        pub_date = ln.replace("/", "-")
                        continue
                    body_lines.append(ln)
                body = " ".join(body_lines)

                ev_start, ev_end = parse_date_range(body[:1600])
                # If 2027 course brochure is in external PDF and page doesn't repeat exact date, keep date_text clear
                date_text = (
                    f"{ev_start} ~ {ev_end}"
                    if ev_start and ev_end and ev_end != ev_start
                    else (ev_start or ("2027（詳見簡章）" if "2027" in title else "詳見簡章"))
                )
                if not ev_start and "2027" in title:
                    ev_start = "2027-01-01"
                    ev_end = "2027-01-01"

                loc_raw = "脊力恆側彎專科治療中心（台北市）"
                loc_tags = extract_location_tags(loc_raw, f"{title} {body[:400]}")
                credits = extract_credits(title, "", body[:1800], self.source_type, loc_tags)
                elig = extract_eligibility(title, body[:1500])
                domains, methods = classify_course(title, f"{body[:1500]} 脊椎側彎 物理治療 運動治療")
                if "ortho" not in domains:
                    domains = ["ortho"] + domains[:1]

                # Trim leading page title noise from summary
                summary = body
                if title in summary:
                    summary = summary.split(title, 1)[1].strip()
                summary = clean_text(summary)[:190] or "巴塞隆納脊柱側彎治療學院 BSPTS-Rigo Concept 台灣官方物理治療師認證課程。"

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
                        date_text=date_text,
                        reg_status="open",
                        location_raw=loc_raw,
                        location_tags=loc_tags,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        lecturer="丁于旻主任（BSPTS 官方認證講師）",
                        organizer="脊力恆側彎專科治療中心 BalanSpine",
                        summary=summary,
                        published_at=pub_date,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, 0
