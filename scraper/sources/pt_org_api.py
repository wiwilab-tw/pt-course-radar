from __future__ import annotations

import re
from typing import List, Tuple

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


class PtOrgApiSource(BaseSource):
    """Shared JSON API scraper for county PT associations hosted on *.pt.org.tw."""

    source_type = "association"
    subdomain: str = ""
    default_city_tag: str = "unknown"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        base = f"https://{self.subdomain}.pt.org.tw"
        r = self.session.get(f"{base}/api/course/search", timeout=self.timeout)
        r.raise_for_status()
        payload = r.json()
        course_list = (payload.get("response") or {}).get("course_list") or []

        for c in course_list[:20]:
            cid = str(c.get("course_id") or "").strip()
            title = clean_text(str(c.get("name") or ""))
            if not cid or not title:
                continue
            url = f"{base}/course/detail/{cid}"

            ev_start = str(c.get("course_start_datetime") or "")[:10]
            ev_end = str(c.get("course_end_datetime") or "")[:10] or ev_start
            reg_end = str(c.get("registration_end_date") or "")[:10]
            date_text = f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start

            # Intro HTML -> clean text
            intro_html = str(c.get("intro") or "")
            intro_text = clean_text(BeautifulSoup(intro_html, "lxml").get_text(" ", strip=True)) if intro_html else ""
            remark = clean_text(str(c.get("remark") or ""))
            cat_name = clean_text(str(c.get("category_name") or ""))
            full_addr = clean_text(str(c.get("full_address") or c.get("address") or c.get("city") or ""))
            is_online_type = (
                "網路" in title
                or "線上" in title
                or "視訊" in title
                or str(c.get("course_type") or "").lower() in ("online", "webinar")
            )
            loc_raw = "網路繼續教育（線上）" if is_online_type else (full_addr or self.source_name)
            loc_tags = ["online"] if is_online_type else extract_location_tags(loc_raw, title)
            if not is_online_type and loc_tags == ["unknown"] and self.default_city_tag != "unknown":
                loc_tags = [self.default_city_tag]

            # Registration status from API limit / counts
            reg_status = "open"
            limit_n = c.get("member_limit") or 0
            join_n = c.get("join_member") or c.get("success_member") or 0
            if isinstance(limit_n, (int, float)) and isinstance(join_n, (int, float)) and limit_n > 0:
                if join_n >= limit_n:
                    reg_status = "full"
                elif join_n >= limit_n * 0.85:
                    reg_status = "almost_full"

            # Credits from structured fields + intro text
            cert_pt = clean_text(str(c.get("certification_point") or ""))
            pro_pt = float(c.get("professional_point") or 0)
            qual_pt = float(c.get("quality_point") or 0)
            credit_raw = cert_pt
            if not credit_raw and (pro_pt > 0 or qual_pt > 0):
                parts = []
                if pro_pt > 0:
                    parts.append(f"專業 {pro_pt:g} 點")
                if qual_pt > 0:
                    parts.append(f"品質/倫理/法規 {qual_pt:g} 點")
                credit_raw = "、".join(parts)

            credits = extract_credits(title, credit_raw, f"{intro_text} {remark}"[:2200], self.source_type, loc_tags)
            credits.has_pt_credit = True
            if pro_pt > 0 and not credits.pt_pro:
                credits.pt_pro = pro_pt
            if qual_pt > 0 and not credits.pt_quality:
                credits.pt_quality = qual_pt
                credits.has_mandatory_category = True
            if not credits.pt_total and (pro_pt > 0 or qual_pt > 0):
                credits.pt_total = round(pro_pt + qual_pt, 1)

            # Price & member-free
            raw_price_val = c.get("price")
            price_raw = ""
            if isinstance(raw_price_val, (int, float)) and raw_price_val > 0:
                price_raw = f"NT$ {int(raw_price_val):,}"
            elif "免費" in cat_name or "全額補助" in title:
                price_raw = "本會會員免費／全額補助"
            price_min, member_free, is_free = normalize_price(price_raw, f"{title} {cat_name}", intro_text[:800])
            if "全額補助" in title or "免費課程" in cat_name:
                member_free = True

            elig = extract_eligibility(title, intro_text[:1500])
            domains, methods = classify_course(title, intro_text[:1500])

            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, url),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=url,
                    course_code=clean_text(str(c.get("code") or "")),
                    event_date=ev_start,
                    event_end_date=ev_end,
                    date_text=date_text,
                    reg_end_date=reg_end,
                    reg_status=reg_status,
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
                    lecturer=clean_text(str(c.get("lecturer") or ""))[:80],
                    organizer=clean_text(str(c.get("organizer") or self.source_name))[:80],
                    summary=(intro_text or remark or f"{self.source_name} 繼續教育認證課程")[:190],
                    published_at=str(c.get("release_date") or "")[:10],
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
        return items, 0


class KaohsiungPTSource(PtOrgApiSource):
    source_id = "kaohsiungpt"
    source_name = "高雄市物理治療師公會"
    home_url = "https://kaohsiung.pt.org.tw/"
    subdomain = "kaohsiung"
    default_city_tag = "kaohsiung"


class YilanPTSource(PtOrgApiSource):
    source_id = "yilanpt"
    source_name = "宜蘭縣物理治療師公會"
    home_url = "https://yilan.pt.org.tw/"
    subdomain = "yilan"
    default_city_tag = "yilan"


class HualienPTSource(PtOrgApiSource):
    source_id = "hualienpt"
    source_name = "花蓮縣物理治療師公會"
    home_url = "https://hualien.pt.org.tw/"
    subdomain = "hualien"
    default_city_tag = "hualien"
