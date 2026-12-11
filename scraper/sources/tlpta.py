from __future__ import annotations

import html
import re
import unicodedata
import xml.etree.ElementTree as ET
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

_NOTICE_NOISE = re.compile(r"錄取通知公告|報名成功名單|結果公告")


def _norm(s: str) -> str:
    return clean_text(unicodedata.normalize("NFKC", html.unescape(s or "")))


class TLPTASource(BaseSource):
    """社團法人臺灣長期照顧物理治療學會 TLPTA (www.ltcpta.org.tw) — 長照 Level II、長照 3.0 輔具與 PAC 物理治療課程."""

    source_id = "tlpta"
    source_name = "臺灣長照物治學會 TLPTA"
    source_type = "association"
    home_url = "https://www.ltcpta.org.tw/product.html"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen_urls = set()
        seen_titles = set()

        # 1) Official course catalog (/product.html)
        try:
            soup = self.get_html(self.home_url)
            candidates: List[Tuple[str, str]] = []
            for a in soup.select('a[href*="product_"]'):
                href = urljoin(self.home_url, a["href"])
                title = _norm(a.get_text(" ", strip=True))
                if href not in seen_urls and len(title) >= 5:
                    seen_urls.add(href)
                    candidates.append((href, title))

            for url, title in candidates[:12]:
                if title in seen_titles:
                    continue
                seen_titles.add(title)
                try:
                    dsoup = self.get_html(url)
                    for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                        tag.decompose()
                    body = "\n".join(_norm(l) for l in dsoup.get_text("\n").splitlines() if _norm(l))
                    # Trim navigation breadcrumbs before the actual product details
                    if "Click here" in body:
                        clean_body = body.split("Click here", 1)[1].strip()
                    elif "立即線上報名" in body:
                        clean_body = body.split("立即線上報名", 1)[1].strip()
                    else:
                        clean_body = body
                    flat = _norm(clean_body)

                    ev_start, ev_end = parse_date_range(flat[:1200])
                    m_loc = re.search(r"(?:上課地點|活動地點|地點)\s*[:：]\s*([^\n]{2,80})", clean_body)
                    loc_raw = _norm(m_loc.group(1)) if m_loc else ("線上直播" if "直播" in title or "視訊" in title else "詳見簡章")

                    credit_raw = ""
                    m_cred = re.search(r"(?:物理治療師?[^\n。]{0,24}(?:積分|學分)|長照[^\n。]{0,24}(?:積分|點數))", flat)
                    if m_cred:
                        credit_raw = _norm(m_cred.group(0))[:65]

                    price_raw = ""
                    m_fee = re.search(r"(?:課程費用|報名費用|費用)\s*[:：]\s*(.{2,100})", flat)
                    if m_fee:
                        nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", m_fee.group(1))]
                        if nums:
                            lo, hi = min(nums), max(nums)
                            price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"
                    if not price_raw:
                        m_sale = re.search(r"售價\s*NT\$\s*([0-9,]+)", flat)
                        if m_sale:
                            val = int(m_sale.group(1).replace(",", ""))
                            if val > 0:
                                price_raw = f"NT$ {val:,}"

                    loc_tags = extract_location_tags(loc_raw, title, flat[:600])
                    credits = extract_credits(title, credit_raw, flat[:2200], self.source_type, loc_tags)
                    credits.has_pt_credit = True
                    credits.has_ltc_credit = True
                    price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1000])
                    elig = extract_eligibility(title, flat[:2000])
                    domains, methods = classify_course(title, flat[:1500])
                    if "ltc" not in domains:
                        domains = ["ltc"] + domains[:1]

                    summary = re.sub(r"^售價\s*NT\$\s*[0-9,]+\s*", "", flat).strip()
                    summary = re.sub(r"\s+\d{6,}\s*$", "", summary).strip()[:190]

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
                            date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else (ev_start or "詳見課程頁"),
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
                            organizer="社團法人臺灣長期照顧物理治療學會",
                            summary=summary,
                            first_seen_at=now_iso,
                            last_seen_at=now_iso,
                        )
                    )
                except Exception:
                    continue
                self.sleep()
        except Exception:
            pass

        # 2) Official RSS (/hots.xml) filtered strictly to 『課程訊息』 (excluding admission notice posts)
        try:
            r = self.session.get("https://www.ltcpta.org.tw/hots.xml", timeout=self.timeout)
            r.encoding = "utf-8"
            root = ET.fromstring(r.text)
            for node in root.findall(".//item"):
                raw_title = _norm(node.findtext("title") or "")
                link = clean_text(node.findtext("link") or "")
                desc = _norm(node.findtext("description") or "")
                if not link or link in seen_urls or "課程訊息" not in raw_title:
                    continue
                if _NOTICE_NOISE.search(raw_title) or _NOTICE_NOISE.search(desc[:80]):
                    continue
                title = re.sub(r"^『課程訊息』\s*", "", raw_title)
                if title in seen_titles:
                    continue
                seen_urls.add(link)
                seen_titles.add(title)

                ev_start, ev_end = parse_date_range(f"{title} {desc}")
                loc_tags = extract_location_tags("", f"{title} {desc[:200]}")
                credits = extract_credits(title, "", desc, self.source_type, loc_tags)
                credits.has_pt_credit = True
                credits.has_ltc_credit = True
                domains, methods = classify_course(title, desc)
                if "ltc" not in domains:
                    domains = ["ltc"] + domains[:1]
                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, link),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=link,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=ev_start or "詳見公告",
                        reg_status="open",
                        location_tags=loc_tags,
                        credits=credits,
                        eligibility=extract_eligibility(title, desc),
                        domains=domains,
                        methods=methods,
                        organizer="社團法人臺灣長期照顧物理治療學會",
                        summary=desc[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
        except Exception:
            pass

        return items, 0
