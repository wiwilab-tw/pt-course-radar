from __future__ import annotations

import json
import re
from typing import List, Tuple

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


def _collect_strings(obj, out: List[str]) -> None:
    if isinstance(obj, str):
        s = obj.strip()
        if len(s) > 2 and not s.startswith("<") and "<div" not in s and "<span" not in s and "<br" not in s:
            out.append(s)
    elif isinstance(obj, list):
        for x in obj:
            _collect_strings(x, out)


def _extract_prices(text: str) -> str:
    nums = []
    for m in re.finditer(r"(?:NT\$?|\$)\s*([1-9][0-9]{0,2},[0-9]{3}|[1-9][0-9]{3,4})", text):
        v = int(m.group(1).replace(",", ""))
        if 1000 <= v <= 100000 and v not in (2025, 2026, 2027, 2028):
            nums.append(v)
    if not nums:
        return ""
    lo, hi = min(nums), max(nums)
    return f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"


class MovementHealth360Source(BaseSource):
    """動作健康360（動作科學訓練顧問有限公司）— M.A.S.O. 動作分析協同優化、BPS 呼吸體態側彎、M&P 動作診斷與疼痛神經科學."""

    source_id = "maso"
    source_name = "動作健康360 MASO"
    source_type = "academy"
    home_url = "https://portaly.cc/movementhealth360"

    def _discover_portaly_forms(self) -> List[Tuple[str, str]]:
        resp = self.session.get(self.home_url, timeout=self.timeout)
        resp.raise_for_status()
        resp.encoding = "utf-8"
        html = resp.text
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        if not m:
            return []
        nd = json.loads(m.group(1))
        data = nd.get("props", {}).get("pageProps", {}).get("data") or {}
        links_map = data.get("links") or {}
        found: List[Tuple[str, str]] = []
        seen = set()
        for blk in data.get("blocks") or []:
            if blk.get("hidden") in (True, "true"):
                continue
            for it in blk.get("items") or []:
                lid = it.get("linkId")
                label = clean_text(it.get("text") or "")
                if not lid or lid not in links_map or not label:
                    continue
                url = (links_map[lid].get("url") or "").strip()
                if not url or url in seen:
                    continue
                if "forms.gle" not in url and "docs.google.com/forms" not in url:
                    continue
                # Keep PT / movement science workshops; skip consumer fitness camp & books
                if any(k in label.upper() for k in ("M.A.S.O", "MASO", "BPS", "M&P")):
                    seen.add(url)
                    found.append((label, url))
        return found

    def _parse_google_form(self, label: str, url: str) -> List[CourseItem]:
        r = requests.get(url, headers=_GF_HEADERS, timeout=20, allow_redirects=True)
        r.raise_for_status()
        html = r.text
        closed = (
            "closedform" in html.lower()
            or "已停止接受回應" in html
            or "不再接受回應" in html
        )
        m = re.search(r"FB_PUBLIC_LOAD_DATA_\s*=\s*(\[.*?\]);\s*</script>", html, re.S)
        if not m:
            return []
        arr = json.loads(m.group(1))
        strs: List[str] = []
        _collect_strings(arr, strs)
        full_text = "\n".join(strs)

        # Region cue from Portaly label (北部場 / 中部場 / 南部場)
        m_reg = re.search(r"[（(](北部場|中部場|南部場|台北場|台中場|高雄場)[）)]", label)
        reg_suffix = f"（{m_reg.group(1)}）" if m_reg else ""

        # Extract individual 【研習課程資訊】 sections
        sessions: List[Tuple[str, str]] = []
        for idx, s in enumerate(strs):
            if "【研習課程資訊】" in s:
                sec_title = clean_text(s.replace("【研習課程資訊】", ""))
                body = strs[idx + 1] if idx + 1 < len(strs) else ""
                if not re.search(r"研習時間|研習地點|202[67]", body):
                    # Sometimes body is 2 indices away after duplicate HTML
                    for j in range(idx + 1, min(idx + 4, len(strs))):
                        if re.search(r"研習時間|研習地點", strs[j]):
                            body = strs[j]
                            break
                if sec_title and body:
                    sessions.append((sec_title, body))

        now_iso = now_taipei_iso()
        items: List[CourseItem] = []

        # Fallback to single form-level entry if section headers changed
        if not sessions:
            sessions = [(label, full_text[:1500])]

        seen_keys = set()
        for sec_title, body in sessions:
            title = sec_title
            if reg_suffix and not re.search(r"北部|中部|南部|台北|臺北|台中|臺中|高雄", title):
                title = f"{title}{reg_suffix}"

            # Parse dates inside body (may have 2 consecutive days like 2027年06月19日 ... 2027年06月20日)
            m_time = re.search(r"研習時間[:：]\s*(.+?)(?:研習地點|研習名額|報名費用|$)", body, re.S)
            time_blk = m_time.group(1) if m_time else body
            date_matches = re.findall(r"(202[5-9])\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", time_blk)
            if date_matches:
                iso_dates = sorted({f"{int(y):04d}-{int(mo):02d}-{int(d):02d}" for y, mo, d in date_matches})
                event_date = iso_dates[0]
                event_end_date = iso_dates[-1]
                date_text = event_date if event_date == event_end_date else f"{event_date} ~ {event_end_date}"
            else:
                event_date, event_end_date = parse_date_range(time_blk)
                date_text = event_date

            dedup_key = (title, event_date)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            m_loc = re.search(r"研習地點[:：]\s*(.+?)(?:研習名額|報名費用|研習時間|$)", body, re.S)
            loc_raw = clean_text(m_loc.group(1))[:110] if m_loc else ""
            if not loc_raw and reg_suffix:
                loc_raw = m_reg.group(1)

            price_raw = _extract_prices(body) or _extract_prices(full_text[:4000])
            price_min, member_free, is_free = normalize_price(price_raw, title, body)

            loc_tags = extract_location_tags(loc_raw, title, reg_suffix)
            # Note PT credits only when form explicitly states PT credit approval/application
            cred_ctx = ""
            m_cred = re.search(r"([^\n。]{0,25}(?:物理治療師?[^\n。]{0,20}(?:學分|積分)|繼續教育積分[^\n。]{0,30}))", full_text)
            if m_cred:
                cred_ctx = clean_text(m_cred.group(1))
            credits = extract_credits(title, cred_ctx, cred_ctx, self.source_type, loc_tags)
            elig = extract_eligibility(title, full_text[:1500])
            domains, methods = classify_course(title, f"{body} {full_text[:800]}")

            reg_status = "closed" if closed else "open"
            if not closed and ("已額滿" in body or "額滿" in title):
                reg_status = "full"

            summary = clean_text(f"{loc_raw}｜{price_raw}" if loc_raw and price_raw else body)[:180]
            items.append(
                CourseItem(
                    id=make_item_id(self.source_id, f"{url}#{title}#{event_date}"),
                    source_id=self.source_id,
                    source_name=self.source_name,
                    source_type=self.source_type,
                    kind="course",
                    title=title,
                    url=url,
                    event_date=event_date,
                    event_end_date=event_end_date,
                    date_text=date_text,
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
                    organizer="動作健康360（動作科學訓練顧問）",
                    summary=summary,
                    first_seen_at=now_iso,
                    last_seen_at=now_iso,
                )
            )
        return items

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        doctor_only_count = 0
        for label, url in self._discover_portaly_forms():
            try:
                parsed = self._parse_google_form(label, url)
                for it in parsed:
                    if it.eligibility.doctor_only:
                        doctor_only_count += 1
                    items.append(it)
            except Exception:
                continue
            self.sleep()
        return items, doctor_only_count
