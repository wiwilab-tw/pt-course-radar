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

# Skip purely general-public fitness drop-ins so the radar stays sharply PT-focused
_NON_PT_NOISE = re.compile(
    r"單堂體驗|路跑季|寵物|瑜珈療癒|一起動一動|輕流動|強力皮拉提斯|做伙追健康|居家保健",
    re.I,
)


class HNLSource(BaseSource):
    """藍海學苑 / 藍海曙光集團 (www.hnl.com.tw) — 篩選物理治療專業、貼紮、實戰與學生專案課程."""

    source_id = "hnl"
    source_name = "藍海學苑"
    source_type = "academy"
    home_url = "https://www.hnl.com.tw/academy.php"

    def _enrich_detail(self, url: str) -> dict:
        out = {}
        try:
            soup = self.get_html(url)
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            lines = [l.strip() for l in soup.get_text("\n").splitlines() if l.strip()]
            raw_text = "\n".join(lines)
            # Slice after header/menu ("我的選課單 NT$ 0" & "學生專案" menu item)
            start_idx = raw_text.find("活動日期：")
            if start_idx == -1:
                start_idx = raw_text.find("【課程簡介】")
            text = raw_text[start_idx:] if start_idx >= 0 else raw_text
            out["body"] = text

            m_loc = re.search(r"活動地點\s*[:：]\s*([^\n]{2,120})", text)
            if m_loc:
                out["location_raw"] = clean_text(m_loc.group(1))

            # Look specifically in 學分認證 or explicit PT credit text
            m_cred = re.search(
                r"(?:物理治療師?(?:公會[^\n]{0,12})?(?:繼續教育)?(?:積分|學分)[^\n]{0,45}|繼續教育積分[^\n]{0,45})",
                text,
            )
            if m_cred:
                out["credit_raw"] = clean_text(m_cred.group(0))

            # Extract real prices (excluding cart NT$ 0 which was already sliced away)
            prices = [
                int(p.replace(",", ""))
                for p in re.findall(r"(?:NT\$?|新台幣)\s*([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})", text, re.I)
            ]
            if not prices:
                prices = [
                    int(p.replace(",", ""))
                    for p in re.findall(r"(?:費用|早鳥價?|一般價?|會員價?|原價|優惠價|學生價)[^\n]{0,18}?([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元?", text)
                ]
            if prices:
                lo, hi = min(prices), max(prices)
                out["price_raw"] = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

            m_desc = re.search(r"(?:【課程簡介】|課程簡介|課程特色|活動簡介)\s*[:：]?\s*(.{20,260})", text, re.S)
            if m_desc:
                out["summary"] = clean_text(m_desc.group(1))[:200]
        except Exception:
            pass
        return out

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()
        seen_pids = set()

        # Pull up to 3 pages of all courses (catalog=999999) and keep PT-clinical courses
        for page in (1, 2, 3):
            resp = self.session.post(
                "https://www.hnl.com.tw/course_load.php",
                data={"page": page, "catalog": "999999", "orders": "id", "o": "0"},
                headers={
                    "Referer": "https://www.hnl.com.tw/course.php?cid=999999",
                    "X-Requested-With": "XMLHttpRequest",
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            resp.encoding = "utf-8"
            if not resp.text.strip():
                break

            soup = BeautifulSoup(resp.text, "lxml")
            cards = soup.select(".product_result")
            if not cards:
                break

            for card in cards:
                onclick = card.get("onclick", "")
                m_pid = re.search(r"course_detail\.php\?pid=(\d+)", onclick)
                if not m_pid:
                    continue
                pid = m_pid.group(1)
                if pid in seen_pids:
                    continue
                seen_pids.add(pid)

                title_el = card.select_one(".course_title")
                title = clean_text(title_el.get_text(" ", strip=True) if title_el else "")
                if not title or _NON_PT_NOISE.search(title):
                    continue

                area_el = card.select_one(".course_area")
                date_el = card.select_one(".course_dates")
                status_el = card.select_one(".apply_people")
                area = clean_text(area_el.get_text(" ", strip=True) if area_el else "")
                date_text = clean_text(date_el.get_text(" ", strip=True) if date_el else "")
                status_txt = clean_text(status_el.get_text(" ", strip=True) if status_el else "")

                reg_status = "unknown"
                if "已額滿" in status_txt or "額滿" in status_txt and "即將" not in status_txt:
                    reg_status = "full"
                elif "即將額滿" in status_txt:
                    reg_status = "almost_full"
                elif "可以報名" in status_txt:
                    reg_status = "open"
                elif "截止" in status_txt:
                    reg_status = "closed"

                url = urljoin("https://www.hnl.com.tw/", f"course_detail.php?pid={pid}")
                event_date, event_end_date = parse_date_range(date_text or title)

                detail = self._enrich_detail(url)
                self.sleep()

                body = detail.get("body", "")
                loc_raw = detail.get("location_raw") or area
                loc_tags = extract_location_tags(loc_raw, f"{title} {area}", body[:800])
                price_raw = detail.get("price_raw", "")
                price_min, member_free, is_free = normalize_price(price_raw, title, body[:1200])

                credits = extract_credits(
                    title=title,
                    credit_raw=detail.get("credit_raw", ""),
                    body_text=body[:2500],
                    source_type=self.source_type,
                    location_tags=loc_tags,
                )
                elig = extract_eligibility(title, body[:2000])
                if elig.doctor_only:
                    doctor_only_count += 1

                domains, methods = classify_course(title, body[:1200])
                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, pid),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=url,
                        event_date=event_date,
                        event_end_date=event_end_date,
                        date_text=date_text or event_date,
                        reg_status=reg_status,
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
                        organizer=self.source_name,
                        summary=detail.get("summary") or f"藍海學苑專業實務課程（{area or '詳見簡章'}）",
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
                if len(items) >= 20:
                    return items, doctor_only_count

            self.sleep()

        return items, doctor_only_count
