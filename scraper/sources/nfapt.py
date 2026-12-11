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


class NFAPTSource(BaseSource):
    """社團法人中華民國物理治療師公會全國聯合會 (www.pt.org.tw)."""

    source_id = "nfapt"
    source_name = "PT 全聯會"
    source_type = "association"
    home_url = "https://www.pt.org.tw/course/list"

    def _get_csrf(self, url: str) -> str:
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        m = re.search(r'var\s+csrfToken\s*=\s*"([^"]+)"', resp.text)
        return m.group(1) if m else ""

    def _strip_html(self, raw_html: str) -> str:
        if not raw_html:
            return ""
        soup = BeautifulSoup(raw_html, "lxml")
        return clean_text(soup.get_text(" ", strip=True))

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        # 1) Courses via official public search endpoint used by /course/list
        token = self._get_csrf("https://www.pt.org.tw/course/list")
        headers = {
            "X-CSRF-Token": token,
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://www.pt.org.tw/course/list",
        }

        page = 1
        max_pages = 5
        while page <= max_pages:
            resp = self.session.get(
                "https://www.pt.org.tw/api/course/search",
                params={"page": page, "limit": 20},
                headers=headers,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            payload = resp.json().get("response") or {}
            rows = payload.get("course_list") or []
            total_page = int(payload.get("total_page") or 1)

            for row in rows:
                cid = str(row.get("course_id") or "").strip()
                title = clean_text(row.get("name") or "")
                if not cid or not title:
                    continue

                url = f"https://www.pt.org.tw/course/detail/{cid}"
                start_dt = str(row.get("course_start_datetime") or "")
                end_dt = str(row.get("course_end_datetime") or "")
                event_date = start_dt[:10] if len(start_dt) >= 10 else ""
                event_end_date = end_dt[:10] if len(end_dt) >= 10 else event_date
                date_text = (
                    f"{event_date} ~ {event_end_date}"
                    if event_date and event_end_date and event_end_date != event_date
                    else event_date
                )

                course_type = str(row.get("course_type") or "")
                if course_type == "online":
                    loc_raw = "線上課程"
                else:
                    loc_raw = clean_text(row.get("full_address") or f"{row.get('city', '')}{row.get('district', '')}")
                    # Clean placeholder "地址" seen in some online/hybrid entries
                    if loc_raw.endswith("地址"):
                        loc_raw = loc_raw[:-2].strip()

                intro_text = self._strip_html(row.get("intro") or "")
                notice_text = self._strip_html(row.get("notice") or "")
                body = f"{intro_text}\n{notice_text}"
                loc_tags = extract_location_tags(loc_raw, title, body)

                # Points from structured JSON fields
                def _parse_f(v) -> float:
                    try:
                        return float(v)
                    except (TypeError, ValueError):
                        return 0.0

                pro_pts = _parse_f(row.get("professional_point"))
                qual_pts = _parse_f(row.get("quality_point"))
                cert_pts = _parse_f(row.get("certification_point"))
                credit_snippets = []
                if pro_pts > 0:
                    credit_snippets.append(f"專業 {pro_pts:g} 點")
                if qual_pts > 0:
                    credit_snippets.append(f"品質 {qual_pts:g} 點")
                if cert_pts > 0 and not credit_snippets:
                    credit_snippets.append(f"物理治療師繼續教育積分 {cert_pts:g} 點")
                credit_raw = "／".join(credit_snippets)

                credits = extract_credits(
                    title=title,
                    credit_raw=credit_raw,
                    body_text=body,
                    source_type=self.source_type,
                    location_tags=loc_tags,
                )
                if pro_pts > 0:
                    credits.pt_pro = pro_pts
                    credits.has_pt_credit = True
                if qual_pts > 0:
                    credits.pt_quality = qual_pts
                    credits.has_pt_credit = True
                    credits.has_mandatory_category = True
                if pro_pts > 0 or qual_pts > 0:
                    credits.pt_total = round(pro_pts + qual_pts, 2)
                elif cert_pts > 0:
                    credits.pt_total = round(cert_pts, 2)
                    credits.has_pt_credit = True
                if str(row.get("category_name") or "") == "長照相關":
                    credits.has_ltc_credit = True

                # Price
                raw_price = row.get("price")
                price_raw = "免費" if raw_price == 0 else (f"NT$ {int(raw_price):,}" if isinstance(raw_price, (int, float)) and raw_price > 0 else "")
                price_min, member_free, is_free = normalize_price(price_raw, title, body)

                # Registration status
                reg_start = str(row.get("registration_start_date") or "")[:10]
                reg_end = str(row.get("registration_end_date") or "")[:10]
                member_limit = int(row.get("member_limit") or 0)
                success_member = int(row.get("success_member") or 0)
                member_bool = str(row.get("member_boolean") or "")
                reg_status = "open"
                if member_bool == "True" and member_limit > 0:
                    if success_member >= member_limit:
                        reg_status = "full"
                    elif success_member >= member_limit * 0.85:
                        reg_status = "almost_full"

                elig = extract_eligibility(title, body)
                if elig.doctor_only:
                    doctor_only_count += 1

                domains, methods = classify_course(title, f"{row.get('category_name', '')} {body}")
                if str(row.get("category_name") or "") == "長照相關" and "ltc" not in domains:
                    domains = ["ltc"] + domains[:1]
                elif str(row.get("category_name") or "") == "運動傷害" and "sports" not in domains:
                    domains = ["sports"] + domains[:1]

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, cid),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=url,
                        course_code=clean_text(row.get("code") or ""),
                        event_date=event_date,
                        event_end_date=event_end_date,
                        date_text=date_text,
                        reg_start_date=reg_start,
                        reg_end_date=reg_end,
                        reg_status=reg_status,
                        location_raw=loc_raw,
                        location_tags=loc_tags,
                        price_raw=price_raw,
                        price_min=price_min,
                        price_member_free=member_free,
                        is_free=is_free,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        lecturer=clean_text(row.get("lecturer") or ""),
                        organizer=clean_text(row.get("organizer") or self.source_name),
                        summary=intro_text[:220] if intro_text else clean_text(row.get("category_name") or ""),
                        published_at=str(row.get("release_date") or "")[:10],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )

            if page >= total_page or not rows:
                break
            page += 1
            self.sleep()

        # 2) Recent announcements / course notices from /news
        try:
            news_token = self._get_csrf("https://www.pt.org.tw/news")
            n_resp = self.session.get(
                "https://www.pt.org.tw/api/article/search",
                params={"page": 1, "limit": 12},
                headers={
                    "X-CSRF-Token": news_token,
                    "X-Requested-With": "XMLHttpRequest",
                    "Referer": "https://www.pt.org.tw/news",
                },
                timeout=self.timeout,
            )
            n_resp.raise_for_status()
            articles = (n_resp.json().get("response") or {}).get("article_list") or []
            for art in articles:
                aid = str(art.get("article_id") or "").strip()
                title = clean_text(art.get("title") or "")
                if not aid or not title:
                    continue
                pub = str(art.get("start_date") or art.get("created") or "")[:10]
                domains, methods = classify_course(title)
                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, f"news:{aid}"),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="notice",
                        title=title,
                        url=f"https://www.pt.org.tw/news/detail/{aid}",
                        location_tags=extract_location_tags("", title),
                        credits=extract_credits(title, source_type=self.source_type),
                        eligibility=extract_eligibility(title),
                        domains=domains,
                        methods=methods,
                        organizer=self.source_name,
                        summary=clean_text(art.get("category_name") or "全聯會公告"),
                        published_at=pub,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
        except Exception:
            # Notices are supplementary; don't fail the source if /news changes
            pass

        return items, doctor_only_count
