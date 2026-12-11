from __future__ import annotations

import html
import json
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
)
from .base import BaseSource


class NKTTaiwanSource(BaseSource):
    """NKT Taiwan — NeuroKinetic Therapy official Taiwan seminars (neurokinetictherapy.com)."""

    source_id = "nkt"
    source_name = "NKT Taiwan"
    source_type = "academy"
    home_url = "https://neurokinetictherapy.com/seminars/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        seen = set()
        tw_urls: List[str] = []
        for a in soup.find_all("a", href=True):
            href = urljoin(self.home_url, a["href"]).split("#")[0]
            if "/seminar/" not in href or href in seen:
                continue
            txt = clean_text(a.get_text(" ", strip=True))
            if re.search(r"taiwan|taipei|taichung|kaohsiung|tainan", href + " " + txt, re.I):
                seen.add(href)
                tw_urls.append(href)

        for url in tw_urls[:12]:
            try:
                dsoup = self.get_html(url)
                # Prefer Schema.org JSON-LD Event metadata (including @graph wrapper used by Tribe Events)
                ev_data = None
                for sc in dsoup.find_all("script", type="application/ld+json"):
                    try:
                        parsed = json.loads(sc.string or "{}")
                        objs = parsed if isinstance(parsed, list) else [parsed]
                        expanded = []
                        for o in objs:
                            if isinstance(o, dict) and isinstance(o.get("@graph"), list):
                                expanded.extend(o["@graph"])
                            else:
                                expanded.append(o)
                        for o in expanded:
                            if isinstance(o, dict) and o.get("@type") == "Event":
                                ev_data = o
                                break
                    except Exception:
                        continue
                    if ev_data:
                        break

                h1 = dsoup.find("h1")
                raw_title = html.unescape((ev_data.get("name") if ev_data else "") or (clean_text(h1.get_text(" ", strip=True)) if h1 else ""))
                if not raw_title:
                    continue
                title = f"NKT {raw_title}" if "NKT" not in raw_title.upper() else raw_title

                ev_start = str((ev_data or {}).get("startDate") or "")[:10]
                ev_end = str((ev_data or {}).get("endDate") or "")[:10] or ev_start
                if not ev_start:
                    # Fallback parse English Tribe Events date e.g. "April 22, 2027" or "Apr 22 - Apr 23, 2027"
                    from datetime import datetime
                    txt_dt = clean_text(dsoup.get_text(" ", strip=True))
                    m_en = re.search(r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{1,2})(?:\s*[-–]\s*(?:[A-Za-z]+\s+)?(\d{1,2}))?,?\s*(202[6-8])", txt_dt)
                    if m_en:
                        mon = m_en.group(1)[:3].title()
                        d1 = int(m_en.group(2))
                        d2 = int(m_en.group(3)) if m_en.group(3) else d1
                        yr = int(m_en.group(4))
                        try:
                            ev_start = datetime.strptime(f"{yr}-{mon}-{d1}", "%Y-%b-%d").strftime("%Y-%m-%d")
                            ev_end = datetime.strptime(f"{yr}-{mon}-{d2}", "%Y-%b-%d").strftime("%Y-%m-%d")
                        except ValueError:
                            pass

                loc_raw = "台北 Taipei, Taiwan"
                if ev_data and isinstance(ev_data.get("location"), dict):
                    loc_name = ev_data["location"].get("name") or ""
                    addr = ev_data["location"].get("address")
                    if isinstance(addr, dict):
                        city = addr.get("addressLocality") or ""
                        street = addr.get("streetAddress") or ""
                        loc_raw = clean_text(f"{loc_name} {street} {city}") or loc_raw
                    elif loc_name:
                        loc_raw = clean_text(loc_name)

                price_raw = ""
                if ev_data and ev_data.get("offers"):
                    offers = ev_data["offers"]
                    if isinstance(offers, list) and offers:
                        offers = offers[0]
                    if isinstance(offers, dict) and offers.get("price"):
                        cur = offers.get("priceCurrency") or "USD"
                        price_raw = f"{cur} {offers['price']}"

                loc_tags = extract_location_tags(
                    loc_raw.replace("Taipei", "台北").replace("Taichung", "台中").replace("Kaohsiung", "高雄"),
                    title.replace("Taipei", "台北"),
                )
                credits = extract_credits(title, "", "", self.source_type, loc_tags)
                elig = extract_eligibility(title, "")
                domains, methods = classify_course(title, "神經動能療法 動作控制 徒手評估 肌肉測試")
                if "ortho" not in domains:
                    domains = ["ortho"] + domains[:1]
                if "manual" not in methods:
                    methods = ["manual", "exercise"]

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
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                        reg_status="open",
                        location_raw=loc_raw[:100],
                        location_tags=loc_tags,
                        price_raw=price_raw,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        organizer="NeuroKinetic Therapy (NKT Taiwan)",
                        summary="NeuroKinetic Therapy 神經動能療法官方國際認證課程，透過精準肌力測試找出動作代償與神經控制根源。",
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, 0
