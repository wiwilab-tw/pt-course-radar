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
from .lta_empower import LTAEmpowerSource, _strip_status_prefix


class MovementPilatesSource(BaseSource):
    """木蔓體感 Movement Pilates Studio (movementpilates.studio) — STOTT PILATES® 國際培訓與 Kinetic Control® 動作控制認證."""

    source_id = "movement_pilates"
    source_name = "木蔓體感 KC／STOTT"
    source_type = "academy"
    home_url = "https://movementpilates.studio/2027%e5%b9%b4%e5%ba%a6%e8%aa%b2%e7%a8%8b/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen = set()

        # 1) 2027 STOTT PILATES® official training schedule
        try:
            soup = self.get_html(self.home_url, verify=False)
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            lines = [clean_text(l) for l in soup.get_text("\n").splitlines() if clean_text(l)]
            for text in lines:
                if not text or len(text) < 12 or len(text) > 160:
                    continue
                if "STOTT" not in text.upper() or not re.search(r"\d{1,2}\s*月\s*\d{1,2}", text):
                    continue
                m_start = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})", text)
                if not m_start:
                    continue
                mon, day = int(m_start.group(1)), int(m_start.group(2))
                ev_start = f"2027-{mon:02d}-{day:02d}"
                m_end_md = re.search(r"[-–~～,，]\s*(\d{1,2})\s*月\s*(\d{1,2})", text[m_start.end() :])
                if m_end_md:
                    ev_end = f"2027-{int(m_end_md.group(1)):02d}-{int(m_end_md.group(2)):02d}"
                else:
                    nums = [int(n) for n in re.findall(r"\d{1,2}", text[m_start.end() : m_start.end() + 18])]
                    end_d = max(nums) if nums and max(nums) <= 31 else day
                    ev_end = f"2027-{mon:02d}-{end_d:02d}"

                title_part = re.sub(r"^.*?號\s*", "", text).strip()
                title_part = re.sub(r"點我報名.*$", "", title_part).strip()
                if not title_part or len(title_part) < 6:
                    continue

                uid_key = f"stott|{ev_start}|{title_part[:24]}"
                if uid_key in seen:
                    continue
                seen.add(uid_key)

                signup_url = self.home_url
                m_lec = re.search(r"[｜|]\s*([^｜|]{2,40}講師)", title_part)
                lecturer = clean_text(m_lec.group(1)) if m_lec else ""
                loc_raw = "木蔓體感 Movement Pilates Studio（台北市）"
                loc_tags = ["taipei"]
                credits = extract_credits(title_part, "", "", self.source_type, loc_tags)
                elig = extract_eligibility(title_part, "")
                domains, methods = classify_course(title_part, "皮拉提斯 動作控制 運動治療 復健 骨質疏鬆 乳癌")
                if "pilates_movement" not in methods:
                    methods = ["pilates_movement"] + methods[:1]

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, uid_key),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=f"2027 {title_part}" if "2027" not in title_part else title_part,
                        url=signup_url,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end != ev_start else ev_start,
                        reg_status="open",
                        location_raw=loc_raw,
                        location_tags=loc_tags,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        lecturer=lecturer,
                        organizer="木蔓體感 Movement Pilates Studio",
                        summary=f"2027 STOTT PILATES® 國際培訓課程（{text}）。"[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
        except Exception:
            pass

        # 2) Kinetic Control® international certification Google Form linked on /kinetic-control/
        try:
            ksoup = self.get_html("https://movementpilates.studio/kinetic-control/", verify=False)
            kc_urls = []
            for a in ksoup.find_all("a", href=True):
                if "forms.gle" in a["href"] or "docs.google.com/forms" in a["href"]:
                    if a["href"] not in kc_urls:
                        kc_urls.append(a["href"])
            helper = LTAEmpowerSource(timeout=self.timeout, polite_delay=0)
            for fu in kc_urls[:3]:
                live = helper._fetch_google_form(fu)
                if not live.get("ok"):
                    continue
                raw_t = _strip_status_prefix(str(live.get("title") or "")) or "Comera Movement Science (CMS) Kinetic Control® 國際證照課程"
                sections = live.get("sections") or {}  # type: ignore[assignment]
                blob = f"{raw_t} {live.get('desc') or ''} {' '.join(sections.values())}"
                ev_start, ev_end = parse_date_range(blob[:1800])
                price_raw = str(live.get("fee_raw") or "")
                loc_tags = extract_location_tags("台北", blob[:600])
                credits = extract_credits(raw_t, "", blob[:2000], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, raw_t, blob[:1000])
                domains, methods = classify_course(raw_t, f"{blob[:1500]} 動作控制 物理治療 運動治療")
                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, fu),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=raw_t,
                        url=fu,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=f"{ev_start} ~ {ev_end}" if ev_start and ev_end and ev_end != ev_start else (ev_start or "詳見報名表單"),
                        reg_status=str(live.get("reg_status") or "open"),
                        location_raw="木蔓體感／台北（詳見表單）",
                        location_tags=loc_tags,
                        price_raw=price_raw,
                        price_min=price_min,
                        price_member_free=member_free,
                        is_free=is_free,
                        credits=credits,
                        eligibility=extract_eligibility(raw_t, blob[:1500]),
                        domains=domains,
                        methods=methods,
                        organizer="木蔓體感 Movement Pilates Studio（CMS Kinetic Control®）",
                        summary=clean_text(str(live.get("desc") or "Comera Movement Science (CMS) Kinetic Control 動作控制國際證照課。"))[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
        except Exception:
            pass

        return items, 0
