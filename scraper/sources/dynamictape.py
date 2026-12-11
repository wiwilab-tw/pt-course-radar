from __future__ import annotations

import json
import re
from typing import List, Tuple
from urllib.parse import urljoin

import requests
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
)
from .base import BaseSource

_TW_HINTS = ("taiwan", "taipei", "taichung", "kaohsiung", "tainan", "台灣", "臺灣", "台北", "臺北", "新北", "台中", "臺中", "台南", "臺南", "高雄")


def _iso_date_from_ld(val: str) -> str:
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", (val or "").strip())
    if not m:
        return ""
    return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


class DynamicTapeSource(BaseSource):
    """Dynamic Tape 動態貼布國際認證課程 (dynamictape.com/events/) — 僅篩選台灣實體場次."""

    source_id = "dynamictape"
    source_name = "Dynamic Tape 動態貼布"
    source_type = "academy"
    home_url = "https://dynamictape.com/events/"

    def _get_soup_retry(self, url: str) -> BeautifulSoup:
        hdrs = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
            "Accept-Encoding": "gzip, deflate",
        }
        last_err = None
        for _ in range(3):
            try:
                r = requests.get(url, headers=hdrs, timeout=self.timeout)
                r.raise_for_status()
                r.encoding = "utf-8"
                return BeautifulSoup(r.text, "lxml")
            except Exception as e:
                last_err = e
                self.sleep()
        raise last_err

    def _enrich_event(self, url: str) -> Tuple[str, str, str, str]:
        """Fetch Taiwan event detail page to grab Chinese intro, BeClass signup URL, fee, and credits."""
        try:
            soup = self._get_soup_retry(url)
        except Exception:
            return "", "", "", ""
        ev = soup.select_one(".eventon_list_event, .evcal_eventcard, main") or soup
        flat = clean_text(ev.get_text(" ", strip=True))

        beclass_url = ""
        for a in ev.find_all("a", href=True):
            if "beclass.com" in a["href"].lower() or "forms.gle" in a["href"].lower():
                beclass_url = a["href"]
                break

        price_raw = ""
        m_fee = re.search(r"(?:報名費|費用|原價|早鳥)(.{0,120})", flat)
        if m_fee:
            nums = [
                int(n.replace(",", ""))
                for n in re.findall(r"(?:NT\$?|\$)?\s*([1-9][0-9]{0,2},[0-9]{3}|[1-9][0-9]{3,4})\s*元?", m_fee.group(1))
                if 1000 <= int(n.replace(",", "")) <= 60000 and int(n.replace(",", "")) not in (2025, 2026, 2027, 2028)
            ]
            if nums:
                lo, hi = min(nums), max(nums)
                price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

        credit_raw = ""
        m_cred = re.search(r"(?:繼續教育積分|物理治療師?[^\n。]{0,30}(?:積分|學分))", flat)
        if m_cred:
            credit_raw = clean_text(m_cred.group(0))[:70]

        summary = ""
        m_intro = re.search(r"(?:研習會簡介|課程簡介)\s*(.{20,240})", flat)
        if m_intro:
            summary = clean_text(m_intro.group(1))[:190]
        elif flat:
            summary = flat[:190]

        return summary, price_raw, credit_raw, beclass_url

    def fetch(self) -> Tuple[List[CourseItem], int]:
        soup = self._get_soup_retry(self.home_url)
        items: List[CourseItem] = []
        doctor_only_count = 0
        seen = set()
        now_iso = now_taipei_iso()

        for ev in soup.select(".eventon_list_event"):
            ev_text = ev.get_text(" ", strip=True)
            if not any(k in ev_text.lower() for k in _TW_HINTS):
                continue

            sc = ev.select_one('script[type="application/ld+json"]')
            ld = {}
            if sc and sc.string:
                try:
                    ld = json.loads(sc.string)
                    if isinstance(ld, list) and ld:
                        ld = ld[0]
                except Exception:
                    ld = {}

            title_el = ev.select_one(".evcal_event_title")
            title = clean_text(ld.get("name") or (title_el.get_text(strip=True) if title_el else ""))
            if not title:
                continue

            link_el = ev.select_one("a.evcal_list_a, a[href*='/events/']")
            url = ld.get("url") or (urljoin(self.home_url, link_el["href"]) if link_el else self.home_url)
            event_date = _iso_date_from_ld(ld.get("startDate", ""))
            event_end_date = _iso_date_from_ld(ld.get("endDate", "")) or event_date

            dedup_key = (url, event_date)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            # Venue from JSON-LD Place
            loc_raw = ""
            loc_obj = ld.get("location")
            if isinstance(loc_obj, list) and loc_obj:
                loc_obj = loc_obj[0]
            if isinstance(loc_obj, dict):
                addr = loc_obj.get("address")
                street = addr.get("streetAddress", "") if isinstance(addr, dict) else (addr if isinstance(addr, str) else "")
                name = loc_obj.get("name", "")
                loc_raw = clean_text(f"{name} {street}")

            summary, price_raw, credit_raw, beclass_url = self._enrich_event(url)
            self.sleep()

            # Append city to title for easy scanning when identical Part A titles exist
            loc_tags = extract_location_tags(loc_raw, ev_text, title)
            city_hint = ""
            if "台北" in loc_raw or "新北" in loc_raw or "taipei" in ev_text.lower():
                city_hint = "（台北場）"
            elif "台中" in loc_raw or "臺中" in loc_raw or "taichung" in ev_text.lower():
                city_hint = "（台中場）"
            elif "高雄" in loc_raw or "kaohsiung" in ev_text.lower():
                city_hint = "（高雄場）"
            elif "台南" in loc_raw or "臺南" in loc_raw or "tainan" in ev_text.lower():
                city_hint = "（台南場）"
            if city_hint and city_hint[1:3] not in title:
                title = f"{title}{city_hint}"

            credits = extract_credits(title, credit_raw, f"{summary} {ev_text}", self.source_type, loc_tags)
            price_min, member_free, is_free = normalize_price(price_raw, title, summary)
            elig = extract_eligibility(title, summary)
            domains, methods = classify_course(title, f"{summary} 動態貼布 生物力學貼紮 運動防護")
            if "taping" not in methods:
                methods.append("taping")

            if elig.doctor_only:
                doctor_only_count += 1

            date_text = event_date if event_date == event_end_date else f"{event_date} ~ {event_end_date}"
            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, f"{url}#{event_date}"),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=url,
                    brochure_url=beclass_url,
                    event_date=event_date,
                    event_end_date=event_end_date,
                    date_text=date_text,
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
                    organizer="Dynamic Tape Taiwan／凱鑫國際",
                    summary=summary,
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
        return items, doctor_only_count
