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


class ChanpyonSource(BaseSource):
    """詮邦國際 (chanpyonno1.com/shop/) — Balanced Body 皮拉提斯、CoreAlign、Gray Institute CAFS、EBFA 赤足、ACE 銀髮族."""

    source_id = "chanpyon"
    source_name = "詮邦國際"
    source_type = "academy"
    home_url = "https://chanpyonno1.com/shop/"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen = set()
        candidates: List[Tuple[str, str]] = []

        for page in (1, 2):
            list_url = self.home_url if page == 1 else f"https://chanpyonno1.com/shop/page/{page}/"
            try:
                soup = self.get_html(list_url)
            except Exception:
                break
            prods = soup.select("li.product, .product")
            if not prods:
                break
            for p in prods:
                a = p.select_one(".product-title a[href*='/product/']") or p.select_one("a[href*='/product/']")
                if not a:
                    continue
                href = urljoin(list_url, a["href"])
                h = p.select_one(".product-title, .woocommerce-loop-product__title, h2, h3")
                title = clean_text(h.get_text(" ", strip=True)) if h else clean_text(a.get_text(" ", strip=True))
                if href not in seen and len(title) >= 4:
                    # Keep only training/certification courses, skip pure physical goods if any
                    if any(k in title.lower() for k in ("課程", "認證", "培訓", "訓練", "workshop", "pilates", "balanced", "corealign", "ebfa", "gray", "franklin", "kbc", "stick", "ace")):
                        seen.add(href)
                        candidates.append((href, title))
            self.sleep()

        for url, title in candidates[:18]:
            try:
                dsoup = self.get_html(url)
                for tag in dsoup(["script", "style", "nav", "header", "footer"]):
                    tag.decompose()
                main_el = dsoup.select_one(".product, main, #main") or dsoup.body
                body = "\n".join(l.strip() for l in main_el.get_text("\n").splitlines() if l.strip())
                flat = clean_text(body)

                event_date, event_end_date = parse_date_range(flat[:1200])
                loc_raw = "線上直播" if "線上" in title or "直播" in title else "台北／實體開班（詳見報名表）"

                price_el = dsoup.select_one(".price, .woocommerce-Price-amount")
                price_raw = ""
                if price_el:
                    nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{0,2},[0-9]{3}|[1-9][0-9]{3,5})", price_el.get_text())]
                    if nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                loc_tags = extract_location_tags(loc_raw, title)
                credits = extract_credits(title, "", flat[:1500], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:800])
                elig = extract_eligibility(title, flat[:1500])
                domains, methods = classify_course(title, flat[:1200])
                if "exercise" not in methods:
                    methods = ["exercise"] + methods[:1]

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, url),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=url,
                        event_date=event_date,
                        event_end_date=event_end_date,
                        date_text=event_date or "常態開班／預約梯次",
                        reg_status="open",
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
                        organizer=self.source_name,
                        summary="詮邦國際專業動作與皮拉提斯國際認證培訓課程（梯次日期詳見報名表單）。",
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, 0
