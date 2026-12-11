from __future__ import annotations

import hashlib
import re
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .sources import get_all_sources
from .sources.base import DEFAULT_HEADERS

warnings.filterwarnings("ignore")

ROOT_DIR = Path(__file__).resolve().parent.parent
ICONS_DIR = ROOT_DIR / "site" / "assets" / "icons"

# Restrained editorial monochrome/muted palette for fallback monograms only
_MONO_BG = [
    "#18181b", "#1e3a5f", "#27374d", "#334155", "#3f3f46",
    "#1f4e5f", "#3b3a5c", "#44403c", "#1e40af", "#14532d",
]


def _is_too_wide(content: bytes, ext: str) -> bool:
    """Reject wide banner logos (ratio > 2.2) so 16x16 UI icons never turn into tiny unreadable slivers."""
    try:
        if ext == "png" and len(content) >= 24 and content.startswith(b"\x89PNG\r\n\x1a\n"):
            w = int.from_bytes(content[16:20], "big")
            h = int.from_bytes(content[20:24], "big")
            if w > 0 and h > 0 and max(w, h) / min(w, h) > 2.2:
                return True
        if ext == "jpg" and content.startswith(b"\xff\xd8"):
            i = 2
            while i + 9 < len(content):
                if content[i] != 0xFF:
                    break
                marker = content[i + 1]
                length = int.from_bytes(content[i + 2 : i + 4], "big")
                if marker in (0xC0, 0xC1, 0xC2):
                    h = int.from_bytes(content[i + 5 : i + 7], "big")
                    w = int.from_bytes(content[i + 7 : i + 9], "big")
                    if w > 0 and h > 0 and max(w, h) / min(w, h) > 2.2:
                        return True
                    break
                i += 2 + length
    except Exception:
        pass
    return False


def _detect_ext(content: bytes, content_type: str, url: str) -> Optional[str]:
    if not content or len(content) < 60:
        return None
    head = content[:64]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\x00\x00\x01\x00") or head.startswith(b"\x00\x00\x02\x00"):
        return "ico"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"GIF87a") or head.startswith(b"GIF89a"):
        return "gif"
    if head.startswith(b"RIFF") and b"WEBP" in head[:16]:
        return "webp"
    if b"<svg" in content[:512].lower():
        return "svg"
    # Reject HTML error pages masquerading as favicon.ico
    low = content[:256].lstrip().lower()
    if low.startswith(b"<!doctype") or low.startswith(b"<html") or b"<head" in low:
        return None
    ct = (content_type or "").lower()
    if "image/png" in ct:
        return "png"
    if "image/x-icon" in ct or "image/vnd.microsoft.icon" in ct:
        return "ico"
    if "image/svg" in ct:
        return "svg"
    if "image/jpeg" in ct:
        return "jpg"
    if "image/webp" in ct:
        return "webp"
    return None


def _write_fallback_svg(source_id: str, source_name: str) -> str:
    # Pick 1 crisp representative character (or 2 ASCII letters)
    clean = re.sub(r"（[^）]*）|\([^)]*\)", "", source_name).strip()
    m_ascii = re.match(r"^([A-Za-z]{2,3})\b", clean)
    if m_ascii:
        glyph = m_ascii.group(1)[:2].upper()
        fsize = "8.5"
    else:
        # Skip generic prefixes like 台灣/臺灣/中華 when picking a distinctive character
        short = re.sub(r"^(?:台灣|臺灣|中華|社團法人|衛福部)", "", clean) or clean
        glyph = short[0]
        fsize = "10.5"

    idx = int(hashlib.md5(source_id.encode("utf-8")).hexdigest()[:6], 16) % len(_MONO_BG)
    bg = _MONO_BG[idx]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 20 20">'
        f'<rect width="20" height="20" rx="4" fill="{bg}"/>'
        f'<text x="10" y="13.8" text-anchor="middle" fill="#ffffff" '
        f'font-family="-apple-system,BlinkMacSystemFont,PingFang TC,Noto Sans TC,sans-serif" '
        f'font-size="{fsize}" font-weight="700">{glyph}</text>'
        f"</svg>"
    )
    out = ICONS_DIR / f"{source_id}.svg"
    out.write_text(svg, encoding="utf-8")
    return f"assets/icons/{source_id}.svg"


def _candidate_icon_urls(home_url: str, session: requests.Session) -> List[str]:
    parsed = urlparse(home_url)
    origin = f"{parsed.scheme}://{parsed.netloc}/"
    candidates: List[Tuple[int, str]] = []

    for page_url in dict.fromkeys([home_url, origin]):
        try:
            try:
                r = session.get(page_url, timeout=10)
            except requests.exceptions.SSLError:
                r = session.get(page_url, timeout=10, verify=False)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "lxml")
            for link in soup.find_all("link", href=True):
                rels = " ".join(link.get("rel") or []).lower()
                if "icon" not in rels:
                    continue
                href = urljoin(r.url, link["href"])
                # Prioritize crisp PNG/SVG apple-touch-icon & explicit icon sizes
                prio = 10
                if "apple-touch-icon" in rels:
                    prio = 1
                elif ".svg" in href.lower():
                    prio = 2
                elif ".png" in href.lower():
                    prio = 3
                elif "shortcut" in rels or "icon" in rels:
                    prio = 5
                candidates.append((prio, href))
            # Also check header brand logo as lower-priority official fallback if no favicon exists
            for img in soup.select("header img[src], .logo img[src], a.navbar-brand img[src]")[:2]:
                src = urljoin(r.url, img["src"])
                if not src.startswith("data:") and any(ext in src.lower() for ext in (".png", ".svg", ".webp", ".jpg")):
                    candidates.append((20, src))
            if candidates:
                break
        except Exception:
            continue

    candidates.append((15, urljoin(origin, "/favicon.ico")))
    candidates.append((16, urljoin(origin, "/favicon.png")))
    candidates.sort(key=lambda x: x[0])

    deduped: List[str] = []
    seen = set()
    for _, u in candidates:
        if u not in seen:
            seen.add(u)
            deduped.append(u)
    return deduped


def fetch_icon_for_source(source_id: str, source_name: str, home_url: str, force: bool = False) -> Tuple[str, str, str]:
    """Fetch official icon into site/assets/icons/<source_id>.<ext>. Returns (source_id, rel_path, mode)."""
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    if not force:
        for ext in ("png", "svg", "ico", "webp", "jpg"):
            existing = ICONS_DIR / f"{source_id}.{ext}"
            if existing.exists() and existing.stat().st_size > 80:
                return source_id, f"assets/icons/{source_id}.{ext}", "cached"

    # Remove old icon files of other extensions before updating
    for old in ICONS_DIR.glob(f"{source_id}.*"):
        old.unlink()

    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    parsed_home = urlparse(home_url)
    origin_ref = f"{parsed_home.scheme}://{parsed_home.netloc}/"

    for icon_url in _candidate_icon_urls(home_url, session):
        try:
            try:
                r = session.get(icon_url, timeout=10, headers={"Referer": origin_ref})
            except requests.exceptions.SSLError:
                r = session.get(icon_url, timeout=10, headers={"Referer": origin_ref}, verify=False)
            if r.status_code != 200 or len(r.content) > 800_000:
                continue
            ext = _detect_ext(r.content, r.headers.get("Content-Type", ""), icon_url)
            if not ext or _is_too_wide(r.content, ext):
                continue
            out = ICONS_DIR / f"{source_id}.{ext}"
            out.write_bytes(r.content)
            return source_id, f"assets/icons/{source_id}.{ext}", f"official({ext})"
        except Exception:
            continue

    rel = _write_fallback_svg(source_id, source_name)
    return source_id, rel, "monogram(svg)"


def sync_all_icons(force: bool = False) -> Dict[str, str]:
    sources = get_all_sources()
    icon_map: Dict[str, str] = {}

    def _work(src) -> Tuple[str, str, str]:
        return fetch_icon_for_source(src.source_id, src.source_name, src.home_url, force=force)

    with ThreadPoolExecutor(max_workers=10) as pool:
        for sid, rel, mode in pool.map(_work, sources):
            icon_map[sid] = rel
            print(f"[icons] {sid:14s} -> {rel} [{mode}]", flush=True)
    return icon_map


if __name__ == "__main__":
    sync_all_icons(force=True)
