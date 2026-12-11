from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup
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

_ALLEVENTS_LTA_URL = (
    "https://allevents.in/org/"
    "%E9%82%8F%E8%BC%AF%E6%80%9D%E8%80%83%E7%AD%96%E7%95%A5logical-thinking-approach-%EF%BC%88lta%EF%BC%89/20540690"
)
_KKTIX_EMPOWER_JSON = "https://empowerptclinic.kktix.cc/events.json"
_FORMS_CONFIG_PATH = Path(__file__).resolve().parent.parent / "data" / "lta_forms.json"
# Companion replay form (shared with live webinars, not a separate duplicate course card)
_KNOWN_HELPER_FORMS = {"https://forms.gle/U2nwna5iMdgCau5i8"}

_PUBLIC_GROUP_NOISE = re.compile(r"公益講座|體驗課|小團課|主動長壽營|嬋柔|GYROKINESIS|筋膜動作訓練團體", re.I)


def _clean_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _strip_status_prefix(title: str) -> str:
    return re.sub(r"^[（(]\s*(?:已額滿|即將額滿|暫停報名)[^）)]*[）)]\s*", "", title).strip()


def _extract_form_fee(fee_text: str) -> str:
    """Extract clean course fee range from a Google Form '課程費用' block."""
    if not fee_text:
        return ""
    # Stop before payment/refund/cancellation boilerplate so admin/refund fees never leak
    head = re.split(r"繳款方式|匯款資訊|退費|取消|轉讓|注意事項", fee_text, maxsplit=1)[0]
    # Strip parenthetical notes like （價值3000元） or （89300+5700元場地...）
    cleaned = re.sub(r"[（(][^）)]*(?:價值|場地|含稅|行政|\+)[^）)]*[）)]", "", head)
    nums: List[int] = []
    for m in re.finditer(r"(?:新台幣|台幣|NT\$|\$)\s*([0-9][0-9,]{2,6})\s*元?|([0-9][0-9,]{3,6})\s*元", cleaned):
        raw = (m.group(1) or m.group(2) or "").replace(",", "")
        if raw.isdigit():
            val = int(raw)
            if 1000 <= val <= 300000:
                nums.append(val)
    if not nums:
        return ""
    hi = max(nums)
    # Filter small incidental/addon fees (e.g. 5700 venue fee or 1000 admin fee) when main tuition is high
    if hi >= 15000:
        nums = [n for n in nums if n >= hi * 0.45]
    lo, hi = min(nums), max(nums)
    return f"NT$ {lo:,}" if lo == hi else f"NT$ {lo:,} ~ {hi:,}"


class LTAEmpowerSource(BaseSource):
    """LTA 邏輯思考策略 / 癒健物理治療所 (官方 Google 報名表單即時同步 + AllEvents + KKTIX)."""

    source_id = "lta_empower"
    source_name = "LTA 邏輯思考策略／癒健"
    source_type = "academy"
    home_url = "https://empowerphysioclinic.com/"

    def _parse_en_card_date(self, txt: str) -> str:
        m = re.search(
            r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),?\s+(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(?:\s+(202\d))?",
            txt,
            re.I,
        )
        if not m:
            return ""
        d = int(m.group(1))
        mon = m.group(2).title()
        now = datetime.now()
        if m.group(3):
            yr = int(m.group(3))
        else:
            mon_num = datetime.strptime(mon, "%b").month
            yr = now.year + 1 if mon_num < now.month - 2 else now.year
        try:
            return datetime.strptime(f"{yr}-{mon}-{d}", "%Y-%b-%d").strftime("%Y-%m-%d")
        except ValueError:
            return ""

    def _fetch_google_form(self, url: str) -> Dict[str, object]:
        """Fetch live title, description, sections, fee, reg_status & discovered forms.gle links from a Google Form."""
        out: Dict[str, object] = {
            "ok": False,
            "title": "",
            "desc": "",
            "sections": {},
            "reg_status": "open",
            "fee_raw": "",
            "discovered_forms": [],
        }
        try:
            r = requests.get(
                url,
                headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip, deflate"},
                timeout=self.timeout,
            )
            if r.status_code != 200:
                return out
            text = r.text
            out["ok"] = True
            out["discovered_forms"] = sorted(set(re.findall(r"https://forms\.gle/[A-Za-z0-9]+", text)))

            m_title = re.search(r"<title>(.*?)</title>", text, re.S)
            raw_title = clean_text(html.unescape(m_title.group(1))) if m_title else ""
            m_og_desc = re.search(r'property="og:description"\s+content="([^"]*)"', text)
            og_desc = clean_text(html.unescape(m_og_desc.group(1))) if m_og_desc else ""

            is_closed_page = (
                "closedform" in r.url
                or "已停止接受回應" in text
                or "不再接受回應" in text
                or "no longer accepting responses" in text.lower()
            )

            fb_title = ""
            fb_desc = ""
            sections: Dict[str, str] = {}
            m_fb = re.search(r"var FB_PUBLIC_LOAD_DATA_\s*=\s*(\[.*?\]);\s*</script>", text, re.S)
            if m_fb:
                try:
                    data = json.loads(m_fb.group(1))
                    if len(data) > 1 and isinstance(data[1], list):
                        fb_desc = clean_text(data[1][0] or "")
                        if len(data[1]) > 8 and data[1][8]:
                            fb_title = clean_text(data[1][8])
                        qlist = data[1][1] if len(data[1]) > 1 and isinstance(data[1][1], list) else []
                        for q in qlist:
                            if isinstance(q, list) and len(q) >= 3 and q[1]:
                                sec_name = clean_text(str(q[1]))
                                sec_body = clean_text(str(q[2] or ""))
                                if sec_name and sec_body:
                                    sections[sec_name] = sec_body
                except Exception:
                    pass

            closed_body = ""
            if is_closed_page:
                sp = BeautifulSoup(text, "lxml")
                for t in sp(["script", "style"]):
                    t.decompose()
                closed_body = clean_text(sp.get_text(" ", strip=True))[:400]

            live_title = fb_title or raw_title
            live_desc = fb_desc or og_desc

            # Determine real-time registration status
            status_probe = f"{live_title} {closed_body[:160]}"
            if re.search(r"已額滿|暫停報名|名額已滿", status_probe):
                reg_status = "full"
            elif re.search(r"即將額滿", status_probe):
                reg_status = "almost_full"
            elif is_closed_page:
                reg_status = "closed"
            else:
                reg_status = "open"

            fee_text = ""
            for k, v in sections.items():
                if "費用" in k or "學費" in k:
                    fee_text = v
                    break

            out["title"] = live_title
            out["desc"] = live_desc
            out["sections"] = sections
            out["reg_status"] = reg_status
            out["fee_raw"] = _extract_form_fee(fee_text)
            return out
        except Exception:
            return out

    def _fetch_allevents_detail(self, url: str) -> Tuple[str, str]:
        try:
            dsoup = self.get_html(url)
            node = dsoup.select_one(".event-description-html, #event-description, .description")
            if not node:
                return "", ""
            raw = node.get_text("\n", strip=True)
            raw = re.split(r"Also check out other", raw, maxsplit=1)[0].strip()
            lines = [clean_text(l) for l in raw.splitlines() if clean_text(l)]
            desc = " ".join(lines)
            lecturer = ""
            for idx, ln in enumerate(lines):
                if re.search(r"講師簡介|授課講師|主講人", ln) and idx + 1 < len(lines):
                    cand = lines[idx + 1]
                    if 3 <= len(cand) <= 80:
                        lecturer = cand
                    break
            return desc, lecturer
        except Exception:
            return "", ""

    def fetch(self) -> Tuple[List[CourseItem], int]:
        items: List[CourseItem] = []
        now_iso = now_taipei_iso()
        seen_urls: Set[str] = set()
        seen_keys: Set[str] = set()

        # 1) Curated LTA official Google Forms (live-synced every run for fees, credits, full/open status & new form discovery)
        form_cache: Dict[str, Dict[str, object]] = {}
        discovered_extra_forms: Set[str] = set()
        configured_urls: Set[str] = set()

        if _FORMS_CONFIG_PATH.exists():
            try:
                form_entries = json.loads(_FORMS_CONFIG_PATH.read_text(encoding="utf-8"))
            except Exception:
                form_entries = []

            for cfg in form_entries:
                url = str(cfg.get("url") or "").strip()
                if not url:
                    continue
                configured_urls.add(url)
                if url not in form_cache:
                    form_cache[url] = self._fetch_google_form(url)
                    self.sleep()
                live = form_cache[url]
                for extra_u in live.get("discovered_forms") or []:
                    discovered_extra_forms.add(str(extra_u))

                sections: Dict[str, str] = live.get("sections") or {}  # type: ignore[assignment]
                live_desc = str(live.get("desc") or "")
                all_sec_text = " ".join(f"{k} {v}" for k, v in sections.items())
                full_blob = f"{live.get('title') or ''} {live_desc} {all_sec_text}"

                title = clean_text(cfg.get("title") or _strip_status_prefix(str(live.get("title") or "")))
                ev_start = str(cfg.get("event_date") or "")
                ev_end = str(cfg.get("event_end_date") or ev_start)
                date_text = str(cfg.get("date_text") or (f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start))
                loc_raw = str(cfg.get("location_raw") or "LTA 大腦極限基地（台北市大同區承德路一段8號4樓）")
                lecturer = str(cfg.get("lecturer") or "楊宛青物理治療師／LTA 講師群")
                price_raw = str(live.get("fee_raw") or "")
                reg_status = str(live.get("reg_status") or "open")
                # Online webinars share one live form and are not tied to physical course full flags
                if cfg.get("online_only") and reg_status == "full":
                    reg_status = "open"

                loc_tags = ["online"] if cfg.get("online_only") else extract_location_tags(loc_raw, title)
                credit_probe = f"{live_desc} {all_sec_text}"
                credit_raw = ""
                m_cred = re.search(r"物理治療師?[^\n。＊*]{0,20}(?:繼續教育)?(?:積分|學分)[^\n。＊*]{0,12}", credit_probe)
                if m_cred:
                    credit_raw = clean_text(m_cred.group(0))[:60]

                credits = extract_credits(title, credit_raw, credit_probe[:2500], self.source_type, loc_tags)
                price_min, member_free, is_free = normalize_price(price_raw, title, all_sec_text[:1000])
                elig = extract_eligibility(title, full_blob[:1500])
                domains, methods = classify_course(title, full_blob[:1500])
                if cfg.get("domains"):
                    domains = list(cfg["domains"])
                if cfg.get("methods"):
                    methods = list(cfg["methods"])

                summary = clean_text(str(cfg.get("summary_hint") or live_desc or all_sec_text))[:190]
                if not summary:
                    summary = "由癒健物理治療所楊宛青院長創辦之 LTA® 臨床推理、鑑別診斷與國際認證課程。"

                # Unique ID: use key when multiple webinars share one registration form
                uid_seed = f"{url}#{cfg.get('key')}" if cfg.get("online_only") else url
                seen_urls.add(url)
                seen_keys.add(f"{ev_start}|{'crafta' if 'CRAFTA' in title.upper() else title[:16].lower()}")

                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, uid_seed),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=title,
                        url=url,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=date_text,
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
                        lecturer=lecturer[:80],
                        organizer="邏輯思考策略 LTA®／癒健物理治療所",
                        summary=summary,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )

            # 1b) Auto-discover brand-new LTA Google Forms linked inside closed forms (zero-maintenance discovery!)
            for extra_url in sorted(discovered_extra_forms - configured_urls - _KNOWN_HELPER_FORMS):
                live = self._fetch_google_form(extra_url)
                self.sleep()
                if not live.get("ok"):
                    continue
                raw_t = _strip_status_prefix(str(live.get("title") or ""))
                if not raw_t or len(raw_t) < 6 or _PUBLIC_GROUP_NOISE.search(raw_t):
                    continue
                sections = live.get("sections") or {}  # type: ignore[assignment]
                blob = f"{raw_t} {live.get('desc') or ''} {' '.join(sections.values())}"
                ev_start, ev_end = parse_date_range(blob[:1800])
                if not ev_start:
                    continue
                seen_urls.add(extra_url)
                loc_raw = "LTA 大腦極限基地（台北市）"
                for k, v in sections.items():
                    if "地點" in k:
                        loc_raw = clean_text(v)[:100]
                        break
                loc_tags = extract_location_tags(loc_raw, raw_t)
                price_raw = str(live.get("fee_raw") or "")
                price_min, member_free, is_free = normalize_price(price_raw, raw_t, blob[:1000])
                credits = extract_credits(raw_t, "", blob[:2200], self.source_type, loc_tags)
                domains, methods = classify_course(raw_t, blob[:1500])
                items.append(
                    CourseItem(
                        id=make_item_id(self.source_id, extra_url),
                        source_id=self.source_id,
                        source_name=self.source_name,
                        source_type=self.source_type,
                        kind="course",
                        title=raw_t,
                        url=extra_url,
                        event_date=ev_start,
                        event_end_date=ev_end,
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                        reg_status=str(live.get("reg_status") or "open"),
                        location_raw=loc_raw,
                        location_tags=loc_tags,
                        price_raw=price_raw,
                        price_min=price_min,
                        price_member_free=member_free,
                        is_free=is_free,
                        credits=credits,
                        eligibility=extract_eligibility(raw_t, blob[:1500]),
                        domains=domains,
                        methods=methods,
                        organizer="邏輯思考策略 LTA®／癒健物理治療所",
                        summary=clean_text(str(live.get("desc") or ""))[:190],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )

        # 2) LTA official organizer feed on AllEvents (keeps historical LTA modules & catches newly posted FB Events)
        try:
            soup = self.get_html(_ALLEVENTS_LTA_URL)
            ld_by_url = {}
            for sc in soup.find_all("script", type="application/ld+json"):
                try:
                    raw = json.loads(sc.string or "{}")
                    objs = raw if isinstance(raw, list) else [raw]
                    for o in objs:
                        if isinstance(o, dict) and o.get("@type") == "Event" and o.get("url"):
                            ld_by_url[_clean_url(o["url"])] = o
                except Exception:
                    continue

            ae_added = 0
            for card in soup.select("li.event-card, .event-card, [data-link]"):
                raw_link = card.get("data-link") or ""
                if not raw_link or not raw_link.startswith("http") or "/org/" in raw_link:
                    continue
                link = _clean_url(raw_link)
                if link in seen_urls:
                    continue
                txt = clean_text(card.get_text(" | ", strip=True))
                parts = [p.strip() for p in txt.split("|") if p.strip()]
                if len(parts) < 2:
                    continue

                ld = ld_by_url.get(link) or {}
                title = clean_text(ld.get("name") or parts[1])
                if not title or len(title) < 5:
                    continue

                ev_start = str(ld.get("startDate") or "")[:10]
                ev_end = str(ld.get("endDate") or "")[:10] or ev_start
                if not ev_start:
                    ev_start = self._parse_en_card_date(parts[0])
                    ev_end = ev_start

                dedup_key = f"{ev_start}|{'crafta' if 'CRAFTA' in title.upper() else title[:16].lower()}"
                if dedup_key in seen_keys:
                    continue
                seen_urls.add(link)
                seen_keys.add(dedup_key)

                loc_raw = ""
                if isinstance(ld.get("location"), dict):
                    loc_raw = clean_text(ld["location"].get("name") or "")
                if not loc_raw and len(parts) >= 3:
                    loc_raw = parts[2]
                if not loc_raw:
                    loc_raw = "LTA 大腦極限基地（台北市大同區承德路一段8號4樓）"

                detail_desc = ""
                lecturer = "楊宛青物理治療師／LTA 講師群"
                if ev_start >= "2026-12-01" and ae_added < 3:
                    d_text, d_lec = self._fetch_allevents_detail(link)
                    if d_text:
                        detail_desc = d_text
                    if d_lec:
                        lecturer = d_lec
                    self.sleep()

                loc_tags = extract_location_tags(loc_raw, f"{title} 台北")
                credits = extract_credits(title, "", detail_desc or "LTA 物理治療專業培訓課程", self.source_type, loc_tags)
                elig = extract_eligibility(title, detail_desc[:1500])
                domains, methods = classify_course(title, detail_desc[:1500] or "物理治療 臨床推理 鑑別診斷 徒手治療 運動治療")
                if "manual" not in methods:
                    methods = ["manual"] + methods[:1]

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
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                        reg_status="open",
                        location_raw=loc_raw[:100],
                        location_tags=loc_tags,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        lecturer=lecturer[:80],
                        organizer="邏輯思考策略 LTA®／癒健物理治療所",
                        summary=(
                            detail_desc[:190]
                            if detail_desc
                            else "由癒健物理治療所楊宛青院長創辦之 LTA® 臨床推理、鑑別診斷與國際認證課程（LTA 大腦極限基地）。"
                        ),
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
                ae_added += 1
                if ae_added >= 10:
                    break
        except Exception:
            pass

        # 3) Official Empower PT Clinic KKTIX JSON feed (ISST Schroth, LTA, clinical PT courses)
        try:
            r = self.session.get(_KKTIX_EMPOWER_JSON, timeout=self.timeout)
            r.raise_for_status()
            entries = r.json().get("entry") or []
            for e in entries[:25]:
                url = str(e.get("url") or "").strip()
                title = clean_text(e.get("title") or "")
                if not url or not title or url in seen_urls:
                    continue
                if _PUBLIC_GROUP_NOISE.search(title):
                    continue
                if not re.search(r"LTA|Logical|ISST|Schroth|CRAFTA|認證|物理治療|脊椎側彎|疼痛|讀書會", title, re.I):
                    continue
                seen_urls.add(url)

                content = str(e.get("content") or "")
                summary = clean_text(e.get("summary") or "")
                m_time = re.search(r"時間\s*[:：]\s*([^\n]+)", content)
                m_loc = re.search(r"地點\s*[:：]\s*([^\n]+)", content)
                date_str = m_time.group(1) if m_time else str(e.get("published") or "")
                ev_start, ev_end = parse_date_range(date_str)
                loc_raw = clean_text(m_loc.group(1)) if m_loc else "LTA 大腦極限基地（台北市）"

                loc_tags = extract_location_tags(loc_raw, title)
                credits = extract_credits(title, "", f"{summary} {content}", self.source_type, loc_tags)
                elig = extract_eligibility(title, summary)
                domains, methods = classify_course(title, summary)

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
                        date_text=f"{ev_start} ~ {ev_end}" if ev_end and ev_end != ev_start else ev_start,
                        reg_status="open",
                        location_raw=loc_raw[:100],
                        location_tags=loc_tags,
                        credits=credits,
                        eligibility=elig,
                        domains=domains,
                        methods=methods,
                        organizer="癒健物理治療所／LTA®",
                        summary=summary[:190],
                        published_at=str(e.get("published") or "")[:10],
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                    )
                )
        except Exception:
            pass

        return items, 0
