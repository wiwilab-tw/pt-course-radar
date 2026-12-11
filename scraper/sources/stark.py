from __future__ import annotations

import json
import re
from typing import List, Tuple
from urllib.parse import urljoin

import requests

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

_GF_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip, deflate"}
_DEFAULT_FORM_URL = "https://forms.gle/rWvqKcPt4zSusiQv7"


def _collect_strings(obj, out: List[str]) -> None:
    if isinstance(obj, str):
        s = obj.strip()
        if len(s) > 2 and not s.startswith("<") and "<div" not in s and "<span" not in s:
            out.append(s)
    elif isinstance(obj, list):
        for x in obj:
            _collect_strings(x, out)


class StarkFasciaSource(BaseSource):
    """史塔克運動科學團隊 (stark.works) — 筋膜運動學系列課程（頭頸疤痕、下肢彈性行走、身體閱讀與骨盆帶、面口部、上肢、姿位放鬆等）."""

    source_id = "stark"
    source_name = "史塔克 筋膜運動學"
    source_type = "academy"
    home_url = "https://www.stark.works/pages/%E5%9F%B9%E8%A8%93%E8%AA%B2%E7%A8%8B"

    def _discover_form_url(self) -> str:
        """Follow stark.works 培訓課程 -> 筋膜運動學系列課程 to locate the latest live Google Form."""
        try:
            soup = self.get_html(self.home_url)
            for a in soup.find_all("a", href=True):
                h = urljoin(self.home_url, a["href"])
                if "fascia-" in h or "%E7%AD%8B%E8%86%9C%E9%81%8B%E5%8B%95%E5%AD%B8" in h:
                    try:
                        sub = self.get_html(h)
                        for b in sub.find_all("a", href=True):
                            bh = b["href"]
                            if "forms.gle/" in bh or "docs.google.com/forms/d/e/" in bh:
                                return bh
                    except Exception:
                        continue
        except Exception:
            pass
        return _DEFAULT_FORM_URL

    def fetch(self) -> Tuple[List[CourseItem], int]:
        form_url = self._discover_form_url()
        r = requests.get(form_url, headers=_GF_HEADERS, timeout=20, allow_redirects=True)
        r.raise_for_status()
        html = r.text
        closed = (
            "closedform" in html.lower()
            or "已停止接受回應" in html
            or "不再接受回應" in html
        )
        m = re.search(r"FB_PUBLIC_LOAD_DATA_\s*=\s*(\[.*?\]);\s*</script>", html, re.S)
        if not m:
            return [], 0

        arr = json.loads(m.group(1))
        strs: List[str] = []
        _collect_strings(arr, strs)
        full_text = "\n".join(strs)

        # Price from form fee block
        price_raw = ""
        nums = []
        for pm in re.finditer(r"([1-9][0-9]{0,2},[0-9]{3})\s*元/人", full_text):
            v = int(pm.group(1).replace(",", ""))
            if 5000 <= v <= 20000:
                nums.append(v)
        if nums:
            lo, hi = min(nums), max(nums)
            price_raw = f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"

        # Parse individual sessions like "主題一 : 頭頸部與疤痕 2027/01/02-03"
        items: List[CourseItem] = []
        doctor_only_count = 0
        seen = set()
        now_iso = now_taipei_iso()

        for s in strs:
            sm = re.match(
                r"^(主題[一二三四五六七八九十\d]+\s*[:：]\s*.+?)\s+(202[5-9][./-]\d{1,2}[./-]\d{1,2}(?:\s*[-~～]\s*(?:\d{1,2}[./-])?\d{1,2})?)$",
                clean_text(s),
            )
            if not sm:
                continue
            mod_name = clean_text(sm.group(1))
            date_raw = clean_text(sm.group(2))
            event_date, event_end_date = parse_date_range(date_raw)
            if not event_date:
                continue

            title = f"《筋膜運動學系列》{mod_name}"
            dedup_key = (title, event_date)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            loc_raw = "台北（詳見簡章）"
            m_loc = re.search(r"(?:上課地點|地點)[:：]\s*([^\n]{3,80})", full_text)
            if m_loc:
                loc_raw = clean_text(m_loc.group(1))

            loc_tags = extract_location_tags(loc_raw, title, full_text[:1500])
            credits = extract_credits(title, "", full_text[:2000], self.source_type, loc_tags)
            price_min, member_free, is_free = normalize_price(price_raw, title, full_text[:1200])
            elig = extract_eligibility(title, full_text[:1500])
            domains, methods = classify_course(title, f"{mod_name} 筋膜 徒手 動作評估")
            if "myofascial" not in methods:
                methods.append("myofascial")

            if elig.doctor_only:
                doctor_only_count += 1

            date_text = event_date if event_date == event_end_date else f"{event_date} ~ {event_end_date}"
            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, f"{form_url}#{mod_name}#{event_date}"),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=form_url,
                    event_date=event_date,
                    event_end_date=event_end_date,
                    date_text=date_text,
                    reg_status="closed" if closed else "open",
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
                    organizer="史塔克運動科學團隊",
                    summary=f"2027 筋膜運動學系列｜{mod_name}（單選原價 NT$ 10,000／早鳥 9,500／團報 9,000）",
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
        return items, doctor_only_count
