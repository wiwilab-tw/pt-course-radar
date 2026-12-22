from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .icons import sync_all_icons
from .schema import CourseItem, SourceHealth
from .sources import get_all_sources
from .taxonomy import TZ_TAIPEI, now_taipei_iso, taxonomy_payload, today_taipei

ROOT_DIR = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT_DIR / "site"
DATA_DIR = SITE_DIR / "data"
COURSES_JSON = DATA_DIR / "courses.json"
HEALTH_JSON = DATA_DIR / "health.json"
FEED_XML = SITE_DIR / "feed.xml"

SITE_URL = "https://pt.wiwilab.com"


def _load_previous_items() -> Dict[str, Dict[str, Any]]:
    if not COURSES_JSON.exists():
        return {}
    try:
        data = json.loads(COURSES_JSON.read_text(encoding="utf-8"))
        return {item["id"]: item for item in data.get("items", []) if "id" in item}
    except Exception:
        return {}


def _load_failing_since() -> Dict[str, str]:
    try:
        data = json.loads(HEALTH_JSON.read_text(encoding="utf-8"))
        return {s["source_id"]: s["failing_since"] for s in data["sources"] if s.get("failing_since")}
    except Exception:
        return {}


def _normalize_title_key(title: str) -> str:
    """Normalize title for cross-association sibling detection (same online CE co-hosted by multiple county unions)."""
    s = re.sub(r"^\s*[（(]第[一二三]次報名用[)）]\s*", "", title)
    s = re.sub(r"^\s*【[^】]*(?:網路繼續教育|藍海\d+)[^】]*】\s*", "", s)
    s = re.sub(r"^\s*\d{1,2}\s*月份?網路課程[\s_\-－]*", "", s)
    s = re.sub(r"^\s*\d{1,2}\s*月[\s_\-－]+", "", s)
    s = re.sub(r"^\s*(?:1\d{2}|20\d{2})\s*[年./-]\s*\d{1,2}\s*[月./-]?(?:\d{1,2}\s*日?)?[_－\-\s]*", "", s)
    s = re.sub(r"[（(][^）)]*(?:網路繼續教育|線上|第二階段|報名|場次)[^）)]*[)）]", "", s)
    s = re.sub(r"[\s:：\-_—–/／,，、。!！?？「」『』《》【】()（）]+", "", s).lower()
    return s[:40]


def _link_cohosted_siblings(items: List[Dict[str, Any]]) -> None:
    """Annotate co-hosted courses across different associations without deleting either registration link."""
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for it in items:
        if it.get("kind") != "course":
            continue
        tkey = _normalize_title_key(it.get("title", ""))
        if len(tkey) < 8:
            continue
        ym = (it.get("event_date") or "")[:7]
        groups.setdefault((tkey, ym), []).append(it)

    for group in groups.values():
        if len(group) < 2:
            continue
        distinct_sources = {g["source_id"] for g in group}
        if len(distinct_sources) < 2:
            continue
        for it in group:
            siblings = [
                {
                    "id": other["id"],
                    "source_id": other["source_id"],
                    "source_name": other["source_name"],
                    "url": other["url"],
                }
                for other in group
                if other["id"] != it["id"]
            ]
            it["related_sources"] = siblings


def _write_rss(items: List[Dict[str, Any]], site_url: str, generated_at: str) -> None:
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = "台灣物理治療師進修雷達（PT 進修雷達）"
    ET.SubElement(ch, "link").text = site_url
    ET.SubElement(ch, "description").text = "自動彙整台灣物理治療師公會全聯會、TPTA、各縣市公會與專業機構之物理治療繼續教育課程與學分。"
    ET.SubElement(ch, "language").text = "zh-TW"
    ET.SubElement(ch, "lastBuildDate").text = format_datetime(datetime.now(TZ_TAIPEI))

    course_items = [
        it for it in items
        if it.get("kind") == "course" and not (it.get("eligibility") or {}).get("doctor_only")
    ]
    for it in course_items[:50]:
        entry = ET.SubElement(ch, "item")
        ET.SubElement(entry, "title").text = f"[{it['source_name']}] {it['title']}"
        ET.SubElement(entry, "link").text = it["url"]
        ET.SubElement(entry, "guid", isPermaLink="false").text = f"pt-radar:{it['id']}"

        desc_parts = []
        if it.get("date_text") or it.get("event_date"):
            desc_parts.append(f"日期：{it.get('date_text') or it.get('event_date')}")
        if it.get("location_raw"):
            desc_parts.append(f"地點：{it['location_raw']}")
        cred = (it.get("credits") or {}).get("credit_text")
        if cred:
            desc_parts.append(f"積分：{cred}")
        if it.get("price_raw"):
            desc_parts.append(f"費用：{it['price_raw']}")
        if it.get("summary"):
            desc_parts.append(it["summary"])
        ET.SubElement(entry, "description").text = "｜".join(desc_parts)

        ts_str = it.get("first_seen_at") or generated_at
        try:
            dt = datetime.fromisoformat(ts_str)
            ET.SubElement(entry, "pubDate").text = format_datetime(dt)
        except Exception:
            pass

    tree = ET.ElementTree(rss)
    ET.indent(tree, space="  ")
    tree.write(FEED_XML, encoding="utf-8", xml_declaration=True)


def run_pipeline(site_url: str = SITE_URL) -> Dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prev_by_id = _load_previous_items()
    prev_by_source: Dict[str, List[Dict[str, Any]]] = {}
    for prev_item in prev_by_id.values():
        prev_by_source.setdefault(prev_item["source_id"], []).append(prev_item)

    prev_failing_since = _load_failing_since()

    generated_at = now_taipei_iso()
    today = today_taipei()
    all_items: List[Dict[str, Any]] = []
    health_records: List[Dict[str, Any]] = []

    def _run_one(src) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        t0 = time.monotonic()
        print(f"[scraper] Fetching {src.source_name} ({src.home_url}) ...", flush=True)
        try:
            fetched, doc_filtered = src.fetch()
            elapsed = int((time.monotonic() - t0) * 1000)

            src_dicts: List[Dict[str, Any]] = []
            seen_ids = set()
            for item in fetched:
                d = item.to_dict()
                if d["id"] in seen_ids:
                    continue
                seen_ids.add(d["id"])
                if d["id"] in prev_by_id and prev_by_id[d["id"]].get("first_seen_at"):
                    d["first_seen_at"] = prev_by_id[d["id"]]["first_seen_at"]
                src_dicts.append(d)

            # A blocked or redesigned page often parses to nothing without raising; keep the cached items.
            if not src_dicts and not getattr(src, "allow_empty", False):
                raise RuntimeError("抓取結果為 0 筆")

            course_cnt = sum(1 for x in src_dicts if x["kind"] == "course")
            notice_cnt = sum(1 for x in src_dicts if x["kind"] == "notice")
            health = SourceHealth(
                source_id=src.source_id,
                source_name=src.source_name,
                source_type=src.source_type,
                home_url=src.home_url,
                status="ok",
                count=len(src_dicts),
                course_count=course_cnt,
                notice_count=notice_cnt,
                doctor_only_filtered=doc_filtered,
                duration_ms=elapsed,
                checked_at=generated_at,
            ).to_dict()
            print(
                f"  -> OK [{src.source_name}]: {len(src_dicts)} items ({course_cnt} courses, {notice_cnt} notices, "
                f"{doc_filtered} doctor-only flagged) in {elapsed}ms",
                flush=True,
            )
            return src_dicts, health
        except Exception as exc:
            elapsed = int((time.monotonic() - t0) * 1000)
            cached = prev_by_source.get(src.source_id, [])
            health = SourceHealth(
                source_id=src.source_id,
                source_name=src.source_name,
                source_type=src.source_type,
                home_url=src.home_url,
                status="degraded" if cached else "error",
                count=len(cached),
                course_count=sum(1 for x in cached if x.get("kind") == "course"),
                notice_count=sum(1 for x in cached if x.get("kind") == "notice"),
                duration_ms=elapsed,
                checked_at=generated_at,
                error=str(exc)[:240],
            ).to_dict()
            print(f"  -> ERR [{src.source_name}] ({elapsed}ms): {exc} (fallback cached={len(cached)})", flush=True)
            return cached, health

    sources = get_all_sources()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_run_one, sources))

    for src_dicts, health in results:
        all_items.extend(src_dicts)
        if health["status"] != "ok":
            health["failing_since"] = prev_failing_since.get(health["source_id"], generated_at)
        health_records.append(health)

    _link_cohosted_siblings(all_items)

    # Default ordering: newest published/event upcoming first
    def _sort_key(it: Dict[str, Any]) -> Tuple[str, str, str]:
        return (
            it.get("published_at") or it.get("first_seen_at", "")[:10],
            it.get("event_date") or "9999-99-99",
            it.get("title") or "",
        )

    all_items.sort(key=_sort_key, reverse=True)

    courses_only = [x for x in all_items if x["kind"] == "course" and not x["eligibility"]["doctor_only"]]
    upcoming_courses = [
        x for x in courses_only
        if not x["event_date"] or (x["event_end_date"] or x["event_date"]) >= today
    ]
    doctor_only_total = sum(1 for x in all_items if x["eligibility"]["doctor_only"])

    # Ensure every source has a localized official favicon (cached on disk; fast no-op once downloaded)
    icon_map = sync_all_icons(force=False)
    for h in health_records:
        h["icon"] = icon_map.get(h["source_id"], "")

    sources_meta = [
        {
            "id": h["source_id"],
            "name": h["source_name"],
            "type": h["source_type"],
            "home_url": h["home_url"],
            "icon": h.get("icon", ""),
            "count": h["count"],
            "course_count": h["course_count"],
            "status": h["status"],
        }
        for h in health_records
    ]

    payload = {
        "schema_version": 1,
        "generated_at": generated_at,
        "today": today,
        "stats": {
            "total_items": len(all_items),
            "total_courses": len(courses_only),
            "upcoming_courses": len(upcoming_courses),
            "notices_count": sum(1 for x in all_items if x["kind"] == "notice"),
            "doctor_only_count": doctor_only_total,
            "sources_count": len(health_records),
            "pt_credit_courses": sum(1 for x in upcoming_courses if x["credits"]["has_pt_credit"]),
            "mandatory_courses": sum(1 for x in upcoming_courses if x["credits"]["has_mandatory_category"]),
            "ltc_courses": sum(1 for x in upcoming_courses if x["credits"]["has_ltc_credit"]),
        },
        "sources": sources_meta,
        "taxonomy": taxonomy_payload(),
        "items": all_items,
    }

    COURSES_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    HEALTH_JSON.write_text(
        json.dumps({"generated_at": generated_at, "sources": health_records}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_rss(all_items, site_url=site_url, generated_at=generated_at)

    print(
        f"\n[pipeline] Done! Total={len(all_items)}, PT courses={len(courses_only)} "
        f"(upcoming={len(upcoming_courses)}), doctor-only flagged={doctor_only_total}",
        flush=True,
    )
    return payload


if __name__ == "__main__":
    import os

    run_pipeline(site_url=os.environ.get("SITE_URL", SITE_URL))
