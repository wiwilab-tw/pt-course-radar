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


class NewTaipeiPTSource(BaseSource):
    """社團法人新北市物理治療師公會 (newtaipeipt.org.tw) — 主辦課程與外部單位轉知課程."""

    source_id = "newtaipeipt"
    source_name = "新北市物理治療師公會"
    source_type = "association"
    home_url = "https://www.newtaipeipt.org.tw/article.php?func=courses"

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen_urls = set()
        candidates: List[Tuple[str, str, bool]] = []

        # 1) Currently active / open listing (/article.php?func=courses) includes both main & other
        for list_url, limit in [
            ("https://www.newtaipeipt.org.tw/article.php?func=courses", 12),
            ("https://www.newtaipeipt.org.tw/article.php?func=courses&p=main", 6),
        ]:
            try:
                soup = self.get_html(list_url, verify=False)
                count = 0
                for a in soup.select('a[href*="func=courses"][href*="pid="]'):
                    href = urljoin(self.home_url, a["href"])
                    title = clean_text(a.get_text(" ", strip=True))
                    if href in seen_urls or len(title) < 5:
                        continue
                    seen_urls.add(href)
                    is_other = "p=other" in href
                    candidates.append((href, title, is_other))
                    count += 1
                    if count >= limit:
                        break
            except Exception:
                continue

        for url, title, is_other in candidates[:12]:
            try:
                dsoup = self.get_html(url, verify=False)
                for tag in dsoup(["script", "style"]):
                    tag.decompose()
                raw_lines = [clean_text(l) for l in dsoup.get_text("\n").splitlines() if clean_text(l)]
                full_text = "\n".join(raw_lines)
                # Slice after navigation ("課程一覽")
                if "課程一覽" in full_text:
                    body = full_text.split("課程一覽", 1)[1].strip()
                else:
                    body = full_text
                # Slice before payment instructions boilerplate if repeated
                body_main = body.split("繳費方式說明", 1)[0] if "繳費方式說明" in body else body
                flat = clean_text(body_main)

                # Extract structured key-value lines
                m_date = re.search(r"上課日期\s*[:：]\s*([^\n]+)", body_main)
                date_probe = m_date.group(1) if m_date else flat[:500]
                ev_start, ev_end = parse_date_range(date_probe)
                if not ev_start:
                    ev_start, ev_end = parse_date_range(flat[:1200])

                m_loc = re.search(r"(?:上課地點|課程地點|活動地點)\s*[:：]\s*([^\n]{2,100})", body_main)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else ("線上課程" if "線上" in title or "直播" in title else "新北市")

                m_pt = re.search(r"學分\s*[:：]\s*([0-9.]+)", body_main)
                m_cert = re.search(r"認證單位\s*[:：]\s*([^\n]{2,40})", body_main)
                credit_raw = ""
                if m_pt:
                    credit_raw = f"物理治療繼續教育 {m_pt.group(1)} 點"
                    if m_cert:
                        credit_raw += f"（{clean_text(m_cert.group(1))}）"
                elif m_cert:
                    credit_raw = clean_text(m_cert.group(1))

                m_org = re.search(r"【主辦單位】\s*([^\n【]{2,60})", body_main)
                organizer = clean_text(m_org.group(1)) if m_org else self.source_name

                price_raw = ""
                m_fee = re.search(r"【(?:報名費用|課程費用|費用)】\s*([^【]{2,180})", body_main)
                if m_fee:
                    fee_seg = clean_text(m_fee.group(1))
                    nums = [int(n.replace(",", "")) for n in re.findall(r"([1-9][0-9]{2,5}|[1-9][0-9]{0,2},[0-9]{3})\s*元", fee_seg)]
                    if "免費" in fee_seg and not nums:
                        price_raw = "會員免費"
                    elif "免費" in fee_seg and nums:
                        price_raw = f"會員免費／其他 NT$ {min(nums):,}"
                    elif nums:
                        lo, hi = min(nums), max(nums)
                        price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

                loc_tags = extract_location_tags(loc_raw, title)
                credits = extract_credits(title, credit_raw, flat[:2000], self.source_type, loc_tags)
                credits.has_pt_credit = True
                if m_pt and not credits.pt_total:
                    try:
                        val = float(m_pt.group(1))
                        if 0 < val <= 80:
                            credits.pt_total = val
                    except ValueError:
                        pass

                price_min, member_free, is_free = normalize_price(price_raw, title, flat[:1000])
                elig = extract_eligibility(title, flat[:1600])
                domains, methods = classify_course(title, flat[:1600])

                # Clean summary starting from 主辦單位 or title body
                sum_src = body_main
                if "【主辦單位】" in sum_src:
                    sum_src = sum_src[sum_src.find("【主辦單位】") :]
                summary = clean_text(sum_src)[:190]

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
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else (ev_start or "詳見簡章"),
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
                        organizer=organizer[:80],
                        summary=summary,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
            except Exception:
                continue
            self.sleep()

        return items, 0
