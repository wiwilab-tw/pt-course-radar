from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple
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


class TaipeiPTSource(BaseSource):
    """社團法人台北市物理治療師公會 (www.taipeipt.org.tw)."""

    source_id = "taipeipt"
    source_name = "台北市物理治療師公會"
    source_type = "association"
    home_url = "https://www.taipeipt.org.tw/articles.php?cid=7"

    def _enrich_course_detail(self, url: str) -> Dict[str, Any]:
        info: Dict[str, Any] = {}
        try:
            soup = self.get_html(url)
            for tag in soup(["script", "style", "nav", "header", "footer"]):
                tag.decompose()
            lines = [l.strip() for l in soup.get_text("\n").splitlines() if l.strip()]
            raw_text = "\n".join(lines)
            # Slice after site navbar so sidebar items ("居家復能") don't cause false LTC tags
            idx = raw_text.find("簡章/附件")
            if idx == -1:
                idx = raw_text.find("課程代號")
            text = raw_text[idx:] if idx >= 0 else raw_text
            # Stop before enrollee name list ("正取")
            end_idx = text.find("\n正取\n")
            if end_idx > 0:
                text = text[:end_idx]

            m_code = re.search(r"課程代號\s*[:：]\s*([A-Za-z0-9_-]+)", text)
            if m_code:
                info["code"] = m_code.group(1)

            m_limit = re.search(r"名額限制\s*[:：]\s*共?\s*(\d+)\s*名", text)
            m_enrolled = re.search(r"目前錄取人數\s*[:：]\s*(\d+)\s*名", text)
            if m_limit and m_enrolled:
                lim, cur = int(m_limit.group(1)), int(m_enrolled.group(1))
                if cur >= lim:
                    info["reg_status"] = "full"
                elif cur >= lim * 0.85:
                    info["reg_status"] = "almost_full"
                else:
                    info["reg_status"] = "open"

            # Price lines
            price_parts = []
            m_mem = re.search(r"本會會員\s*[:：]\s*([0-9,]+)\s*元", text)
            m_oth = re.search(r"(?:其他身分|非會員)\s*[:：]\s*([0-9,]+)\s*元", text)
            if m_mem:
                price_parts.append(f"本會會員 {m_mem.group(1)} 元")
            if m_oth:
                price_parts.append(f"其他身分 {m_oth.group(1)} 元")
            if price_parts:
                info["price_raw"] = "／".join(price_parts)

            m_reg_end = re.search(r"結束報名\s*[:：]\s*至?\s*(20\d{2}-\d{2}-\d{2})", text)
            if m_reg_end:
                info["reg_end_date"] = m_reg_end.group(1)

            m_note = re.search(r"注意事項\s*[:：]\s*(.{10,240}?)(?:報名時間|正取|$)", text, re.S)
            if m_note:
                info["summary"] = clean_text(m_note.group(1))[:200]

            info["body_text"] = text[:2000]
        except Exception:
            pass
        return info

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        now_iso = now_taipei_iso()

        soup = self.get_html(self.home_url)
        pane = soup.select_one(".tab-content .tab-pane")
        if not pane:
            return items, 0
        msgs = pane.select_one(".msgs") or pane

        # Group nodes between <hr class="hr-dot"> separators
        blocks: List[List[Any]] = [[]]
        for node in msgs.children:
            if getattr(node, "name", None) == "hr":
                if blocks[-1]:
                    blocks.append([])
            else:
                blocks[-1].append(node)

        seen_keys = set()
        for nodes in blocks:
            if not nodes:
                continue
            raw_parts = []
            brochure_url = ""
            reg_url = ""
            date_text = ""
            pub_date = ""
            tag_label = ""

            for n in nodes:
                if isinstance(n, str):
                    txt = clean_text(n)
                    if txt:
                        raw_parts.append(txt)
                else:
                    txt = clean_text(n.get_text(" ", strip=True))
                    if "上課日期" in txt:
                        date_text = re.sub(r"^上課日期\s*[:：]\s*", "", txt)
                    elif re.search(r"20\d{2}-\d{2}-\d{2}\s+\d{2}:\d{2}", txt):
                        pm = re.search(r"(20\d{2}-\d{2}-\d{2})", txt)
                        if pm:
                            pub_date = pm.group(1)
                        tm = re.search(r"【\s*([^】]+)\s*】", txt)
                        if tm:
                            tag_label = clean_text(tm.group(1))
                    for a in n.find_all("a", href=True):
                        label = clean_text(a.get_text(" ", strip=True))
                        href = urljoin(self.home_url, a["href"])
                        if "簡章" in label or href.lower().endswith(".pdf"):
                            brochure_url = href
                        elif "報名" in label or "course.php" in href:
                            reg_url = href

            title = clean_text(" ".join(p for p in raw_parts if p not in ("[頂]",)))
            if not title or len(title) < 4:
                continue

            url = reg_url or brochure_url or self.home_url
            dedup_key = f"{title}::{date_text}"
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            detail: Dict[str, Any] = {}
            if "taipeipt.org.tw/course.php" in url:
                detail = self._enrich_course_detail(url)
                self.sleep()

            event_date, event_end_date = parse_date_range(date_text or title)
            body = detail.get("body_text", "")
            loc_raw = "網路繼續教育（線上）" if "網路繼續教育" in title else ("台北市" if tag_label == "主辦" else "")
            loc_tags = extract_location_tags(loc_raw, title, body)
            price_raw = detail.get("price_raw", "")
            price_min, member_free, is_free = normalize_price(price_raw, title, body)

            credits = extract_credits(
                title=title,
                credit_raw="物理治療師繼續教育積分（網路繼續教育）" if "網路繼續教育" in title else "",
                body_text=body,
                source_type=self.source_type,
                location_tags=loc_tags,
            )
            if tag_label == "主辦":
                credits.has_pt_credit = True

            elig = extract_eligibility(title, body)
            if elig.doctor_only:
                doctor_only_count += 1

            domains, methods = classify_course(title, body)
            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, f"{url}::{title}"),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=url,
                    course_code=detail.get("code", ""),
                    brochure_url=brochure_url,
                    event_date=event_date,
                    event_end_date=event_end_date,
                    date_text=date_text or event_date,
                    reg_end_date=detail.get("reg_end_date", ""),
                    reg_status=detail.get("reg_status", "open" if reg_url else "unknown"),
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
                    organizer=self.source_name if tag_label == "主辦" else f"{self.source_name}（轉知）",
                    summary=detail.get("summary") or (f"台北市物理治療師公會{tag_label or '公告'}課程"),
                    published_at=pub_date,
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
            if len(items) >= 20:
                break

        return items, doctor_only_count
