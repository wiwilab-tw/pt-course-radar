from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from .schema import CreditInfo, EligibilityInfo

TZ_TAIPEI = timezone(timedelta(hours=8))

# North -> South Taiwan location taxonomy (single source of truth shipped in courses.json)
LOCATION_TAGS: List[Dict[str, str]] = [
    {"id": "online", "label": "線上／直播"},
    {"id": "keelung", "label": "基隆"},
    {"id": "taipei", "label": "台北"},
    {"id": "new_taipei", "label": "新北"},
    {"id": "taoyuan", "label": "桃園"},
    {"id": "hsinchu", "label": "新竹"},
    {"id": "miaoli", "label": "苗栗"},
    {"id": "taichung", "label": "台中"},
    {"id": "changhua", "label": "彰化"},
    {"id": "nantou", "label": "南投"},
    {"id": "yunlin", "label": "雲林"},
    {"id": "chiayi", "label": "嘉義"},
    {"id": "tainan", "label": "台南"},
    {"id": "kaohsiung", "label": "高雄"},
    {"id": "pingtung", "label": "屏東"},
    {"id": "yilan", "label": "宜蘭"},
    {"id": "hualien", "label": "花蓮"},
    {"id": "taitung", "label": "台東"},
    {"id": "islands", "label": "離島"},
    {"id": "unknown", "label": "地點待公告"},
]

_CITY_PATTERNS: List[Tuple[str, str]] = [
    ("keelung", r"基隆"),
    ("new_taipei", r"新北|板橋|雙和|新店|中和|永和|三重|林口長庚|淡水"),
    ("taipei", r"臺北|台北|陽明|台大|臺大|北醫|榮總|北投|內湖|信義|大安|松山|中山區|中正區|士林|萬華|南港"),
    ("taoyuan", r"桃園|中壢|龜山|長庚大學"),
    ("hsinchu", r"新竹|竹北"),
    ("miaoli", r"苗栗"),
    ("taichung", r"臺中|台中|中國醫|中山醫|中榮|沙鹿|光田|豐原"),
    ("changhua", r"彰化|員林|彰基"),
    ("nantou", r"南投|埔里"),
    ("yunlin", r"雲林|斗六|虎尾"),
    ("chiayi", r"嘉義|大林"),
    ("tainan", r"臺南|台南|成大|奇美|永康"),
    ("kaohsiung", r"高雄|高醫|高榮|鳳山|左營|義大(?!利)"),
    ("pingtung", r"屏東"),
    ("yilan", r"宜蘭|羅東"),
    ("hualien", r"花蓮|慈濟"),
    ("taitung", r"臺東|台東"),
    ("islands", r"金門|澎湖|馬祖|連江|綠島|蘭嶼"),
]

_ONLINE_PATTERN = re.compile(
    r"線上|網路繼續教育|網路課程|直播|視訊|遠距|webinar|zoom|google\s*meet|teams|藍海學苑平台|online",
    re.I,
)

# PT-centric two-axis taxonomy
DOMAIN_TAXONOMY: List[Dict[str, str]] = [
    {"id": "ortho", "label": "骨科肌骨", "desc": "脊椎、關節、術後、軟組織與疼痛"},
    {"id": "neuro", "label": "神經復健", "desc": "中風、腦傷、脊髓損傷、巴金森與神經動作"},
    {"id": "pediatric", "label": "小兒早療", "desc": "腦麻、發展遲緩、兒童動作與早療"},
    {"id": "cardiopulm", "label": "心肺胸腔", "desc": "心肺耐力、呼吸治療、加護與術後心肺"},
    {"id": "sports", "label": "運動傷害", "desc": "運動醫學、肌力體能、場邊防護與重返運動"},
    {"id": "womens_health", "label": "女性健康／骨盆底", "desc": "孕產婦、骨盆底肌、尿失禁與乳癌淋巴"},
    {"id": "ltc", "label": "長照高齡", "desc": "居家復能、失能預防、衰弱肌少與長照培訓"},
    {"id": "tmj_foot", "label": "顳顎／足踝", "desc": "TMJ、下肢生物力學、足踝與步態"},
    {"id": "mandatory", "label": "品質／倫理／法規", "desc": "感控、性別、法規、職安與病人安全"},
    {"id": "general", "label": "綜合／跨域", "desc": "研討會、教學師培與跨專業整合"},
]

METHOD_TAXONOMY: List[Dict[str, str]] = [
    {"id": "manual", "label": "徒手治療", "desc": "關節鬆動、軟組織放鬆、淋巴引流、神經動力學"},
    {"id": "exercise", "label": "動作控制／運動治療", "desc": "Kinetic Control、DNS、Redcord、皮拉提斯、核心與肌力"},
    {"id": "taping", "label": "貼紮技術", "desc": "肌能系 KT、動態貼布、白貼與運動貼紮"},
    {"id": "modality_us", "label": "儀器／超音波評估", "desc": "肌骨超音波、震波、振動治療與電熱療"},
    {"id": "assistive", "label": "輔具／鞋墊", "desc": "科技輔具、輪椅擺位、矯具與鞋墊"},
    {"id": "education_mgmt", "label": "師培／經營衛教", "desc": "臨床教師培訓、衛教溝通、治療所經營與法規實務"},
]

_DOMAIN_RULES: List[Tuple[str, str]] = [
    ("mandatory", r"感染管制|感控|手部衛生|clean\s*hands|性別|倫理|法規|職安法|職業安全|醫療機構|品質課程|病人安全|醫事法|多元族群|原住民"),
    ("pediatric", r"兒童|小兒|腦性麻痺|腦麻|發展遲緩|早期療育|早療|M\.A\.E\.S|MAES|兒復|嬰幼兒|感覺統合|學齡"),
    ("womens_health", r"婦女|女性健康|孕期|產後|骨盆底|尿失禁|乳癌|淋巴引流|佛德氏|Vodder|更年期"),
    ("cardiopulm", r"心肺|胸腔|呼吸|氣喘|COPD|心臟復健|有氧耐力|肺復原"),
    ("neuro", r"神經|中風|腦傷|巴金森|帕金森|脊髓損傷|失智|認知|前庭|眩暈|Bobath|PNF|偏癱|腦中風"),
    ("ltc", r"長照|長期照顧|高齡|銀髮|失能|居家復能|延緩失能|肌少|骨質疏鬆|照護方案|社區復健|樂齡"),
    ("tmj_foot", r"顳顎|TMJ|CRAFTA|顱顏|足踝|下肢生物力學|足部|鞋墊|扁平足|步態|拇趾外翻"),
    ("sports", r"運動傷害|運動醫學|運動員|帕拉運動|路跑|肌力|體能|壺鈴|ACL|前十字韌帶|運動處方|重返運動|防護"),
    ("ortho", r"骨科|脊椎|脊椎側彎|Schroth|ISST|LTA|Logical\s*Thinking|頸椎|腰椎|下背|肩關節|旋轉肌|髖部|轉子|膝關節|手腕|TFCC|三角纖維|肌筋膜|疼痛|激痛點|骨折|術後|關節|肌骨"),
]

_METHOD_RULES: List[Tuple[str, str]] = [
    ("taping", r"貼紮|肌能系|kinesio|肌內效|KTAI|動態貼布"),
    ("modality_us", r"超音波|振動治療|震波|雷射|電療|儀器|生物回饋|EMG|磁波"),
    ("assistive", r"輔具|輪椅|鞋墊|矯具|副木|穿戴裝置|擺位"),
    ("manual", r"徒手|鬆動|淋巴引流|肌筋膜放鬆|SMaRT|觸診|整脊|結構調理|筋膜|Mulligan|Maitland|Kaltenborn|關節調整|神經動力"),
    ("exercise", r"動作控制|kinetic\s*control|movement\s*solution|DNS|redcord|紅繩|皮拉提斯|pilates|核心訓練|運動治療|動作分析|動作評估|動作訓練|費登奎斯|瑜珈|適應運動|肌力訓練|口腔動作"),
    ("education_mgmt", r"師資培育|師培|臨床教師|衛教|法規|職安|經營|開業|研討會|論文|AI|數據"),
]


def now_taipei_iso() -> str:
    return datetime.now(TZ_TAIPEI).replace(microsecond=0).isoformat()


def today_taipei() -> str:
    return datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d")


def make_item_id(source_id: str, canonical_key: str) -> str:
    digest = hashlib.sha256(f"{source_id}::{canonical_key}".encode("utf-8")).hexdigest()
    return digest[:12]


def clean_text(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def roc_to_ad(year: int) -> int:
    return year + 1911 if year < 200 else year


def _safe_date(y: int, m: int, d: int) -> Optional[str]:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def parse_date_range(text: str, default_year: Optional[int] = None) -> Tuple[str, str]:
    """Extract (start_date, end_date) in YYYY-MM-DD from common Taiwanese course date strings."""
    if not text:
        return "", ""
    s = text.replace("／", "/").replace("－", "-").replace("–", "-").replace("—", "-").replace("至", "~").replace("～", "~")

    # 1) Full ISO / slash range: 2027-01-01 ~ 2027-01-31 or 2026/11/04 (三) ~ 2026/12/30
    m = re.search(
        r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\s*(?:\([^)]*\))?\s*[~-]\s*(?:(20\d{2})[-/.])?(\d{1,2})[-/.](\d{1,2})",
        s,
    )
    if m:
        y1, m1, d1 = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y2 = int(m.group(4)) if m.group(4) else y1
        m2, d2 = int(m.group(5)), int(m.group(6))
        if not m.group(4) and (m2, d2) < (m1, d1):
            y2 += 1
        d_start = _safe_date(y1, m1, d1) or ""
        d_end = _safe_date(y2, m2, d2) or d_start
        if d_start:
            return d_start, d_end

    # 1b) Same-month dotted/slashed range with day-only end: 2027.07.17-20 or 2027.10.5-7
    m = re.search(r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\s*[~-]\s*(\d{1,2})(?![-/.]\d)", s)
    if m:
        y1, m1, d1, d2 = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        d_start = _safe_date(y1, m1, d1) or ""
        d_end = _safe_date(y1, m1, d2) or d_start
        if d_start and d2 >= d1:
            return d_start, d_end

    # 2) Same-month Chinese date range: 2027年1月17~18日 or 116年1月17-18日
    m = re.search(
        r"(\d{3,4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*(?:日)?\s*(?:\([^)]*\))?\s*[~、-]\s*(?:(\d{1,2})\s*月\s*)?(\d{1,2})\s*日?",
        s,
    )
    if m:
        y1 = roc_to_ad(int(m.group(1)))
        m1, d1 = int(m.group(2)), int(m.group(3))
        m2 = int(m.group(4)) if m.group(4) else m1
        d2 = int(m.group(5))
        y2 = y1 + 1 if (m2, d2) < (m1, d1) else y1
        d_start = _safe_date(y1, m1, d1) or ""
        d_end = _safe_date(y2, m2, d2) or d_start
        if d_start:
            return d_start, d_end

    # 3) ROC dotted/slashed range: 115.12.12 ~ 115.12.13 or 116/01/16
    m = re.search(
        r"(1\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?:\s*[~-]\s*(?:(1\d{2})[-/.])?(\d{1,2})[-/.](\d{1,2}))?",
        s,
    )
    if m:
        y1 = roc_to_ad(int(m.group(1)))
        m1, d1 = int(m.group(2)), int(m.group(3))
        d_start = _safe_date(y1, m1, d1) or ""
        if m.group(5) and m.group(6):
            y2 = roc_to_ad(int(m.group(4))) if m.group(4) else y1
            d_end = _safe_date(y2, int(m.group(5)), int(m.group(6))) or d_start
        else:
            d_end = d_start
        if d_start:
            return d_start, d_end

    # 4) Single AD date: 2027-01-16 or 2027/01/16 or 2027.01.16
    m = re.search(r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        d_start = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3))) or ""
        if d_start:
            return d_start, d_start

    # 5) Single Chinese date: 116年01月16日 or 2027年1月16日
    m = re.search(r"(\d{3,4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", s)
    if m:
        y = roc_to_ad(int(m.group(1)))
        d_start = _safe_date(y, int(m.group(2)), int(m.group(3))) or ""
        if d_start:
            return d_start, d_start

    # 6) Month-only ROC/AD: 116年2月 or 116年01月
    m = re.search(r"(1\d{2}|20\d{2})\s*年\s*(\d{1,2})\s*月", s)
    if m:
        y = roc_to_ad(int(m.group(1)))
        mo = int(m.group(2))
        d_start = _safe_date(y, mo, 1) or ""
        if d_start:
            return d_start, d_start

    # 7) Short M/D with default_year (e.g. "(12/2)" or "(9/19-20)")
    if default_year:
        m = re.search(r"[（(]\s*(\d{1,2})/(\d{1,2})(?:\s*[-~]\s*(?:(\d{1,2})/)?(\d{1,2}))?\s*[)）]", s)
        if m:
            m1, d1 = int(m.group(1)), int(m.group(2))
            d_start = _safe_date(default_year, m1, d1) or ""
            if m.group(4):
                m2 = int(m.group(3)) if m.group(3) else m1
                d_end = _safe_date(default_year, m2, int(m.group(4))) or d_start
            else:
                d_end = d_start
            if d_start:
                return d_start, d_end

    return "", ""


def extract_location_tags(location_raw: str, title: str = "", summary: str = "") -> List[str]:
    """Derive canonical location_tags; hybrid courses receive both 'online' and city tag."""
    tags: List[str] = []
    combined_online = f"{title} {location_raw}"
    if _ONLINE_PATTERN.search(combined_online):
        tags.append("online")

    # Search both location_raw and title so "【台北場】" is always picked up even if venue only gives building name
    search_city = f"{location_raw} {title}".strip() or summary[:200]
    for city_id, pat in _CITY_PATTERNS:
        if re.search(pat, search_city):
            if city_id not in tags:
                tags.append(city_id)

    if not tags:
        tags.append("unknown")
    return tags


def normalize_price(price_raw: str, title: str = "", summary: str = "") -> Tuple[Optional[int], bool, bool]:
    """Return (price_min, price_member_free, is_free).

    Distinguishes:
      - is_free: genuinely free to everyone (免費報名 / 費用：免費 / 0元 without paid tier)
      - price_member_free: free specifically for association members (本會會員 0 元 / 會員免費) while non-members pay
    """
    text = f"{price_raw} {title}".strip()
    if not text:
        return None, False, False

    member_free = bool(
        re.search(r"(本會|有效)?會員[^。\n]{0,12}(免費|0\s*元|全額補助)", text)
        or re.search(r"(免費|0\s*元)[^。\n]{0,8}(限會員|會員)", text)
    )

    # Extract explicit monetary numbers like "NT$ 3,500", "8,000元", "300 元", "費用：1500"
    amounts: List[int] = []
    for m in re.finditer(r"(?:NT\$?|新台幣|\$)\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,6})", text, re.I):
        amounts.append(int(m.group(1).replace(",", "")))
    for m in re.finditer(r"(?<![0-9.])([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,6})\s*元", text):
        val = int(m.group(1).replace(",", ""))
        # Exclude ROC years or phone-like numbers
        if val <= 200000:
            amounts.append(val)

    # Also handle raw numeric strings like "0" or "2500"
    if not amounts and re.fullmatch(r"\d{1,6}", price_raw.strip()):
        amounts.append(int(price_raw.strip()))

    non_zero = [a for a in amounts if a > 0]
    has_zero = any(a == 0 for a in amounts)
    mentions_free = bool(re.search(r"免費|無須費用|免報名費|免費報名|免費參加|免費線上", text))

    if non_zero:
        if member_free or (has_zero and re.search(r"會員", text)):
            return min(non_zero), True, False
        return min(non_zero), False, False

    if mentions_free or has_zero:
        if member_free and re.search(r"非會員|其他身分", text):
            return 0, True, False
        return 0, member_free, True

    return None, member_free, False


def extract_credits(
    title: str,
    credit_raw: str = "",
    body_text: str = "",
    source_type: str = "association",
    location_tags: Optional[List[str]] = None,
) -> CreditInfo:
    """Parse Taiwan PT continuing education points and mandatory/LTC categories."""
    combined = f"{title}\n{credit_raw}\n{body_text}"
    info = CreditInfo(credit_text=clean_text(credit_raw))

    # Extract numeric points by category
    def _find_pts(pattern: str) -> Optional[float]:
        m = re.search(pattern, combined, re.I)
        if m:
            try:
                val = float(m.group(1))
                if 0 < val <= 80:
                    return round(val, 2)
            except ValueError:
                pass
        return None

    info.pt_pro = _find_pts(r"專業(?:課程)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:點|積分|學分)")
    info.pt_quality = _find_pts(r"(?:專業)?品質(?:課程)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:點|積分|學分)")
    info.pt_ethics = _find_pts(r"(?:專業)?倫理(?:課程)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:點|積分|學分)")
    info.pt_law = _find_pts(r"(?:專業相關)?法規(?:課程)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:點|積分|學分)")
    info.ltc_points = _find_pts(r"長照(?:人員)?\s*(?:繼續教育)?\s*(?:積分|點數|課程)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:點|積分|學分)")

    # Generic PT credit total (e.g. "繼續教育積分：3.6點" or "物理治療師繼續教育積分 12 點")
    generic_pt = _find_pts(
        r"(?:物理治療師?(?:繼續教育)?(?:積分|學分)|繼續教育積分(?:點數)?)\s*[:：]?\s*(?:專業\s*)?(\d+(?:\.\d+)?)\s*(?:點|積分|學分)"
    )

    parts = [p for p in [info.pt_pro, info.pt_quality, info.pt_ethics, info.pt_law] if p is not None]
    if parts:
        info.pt_total = round(sum(parts), 2)
    elif generic_pt is not None:
        info.pt_total = generic_pt

    # Check explicit mention of PT continuing education credit (even when "申請中")
    mentions_pt_ce = bool(
        re.search(
            r"物理治療師?(?:繼續教育|專業)?(?:積分|學分)|繼續教育積分|網路繼續教育|PT\d{4,5}|TSPT\d{4,5}|全聯會.*積分|物理治療學會.*積分",
            combined,
            re.I,
        )
    )
    info.has_pt_credit = bool(info.pt_total is not None or mentions_pt_ce)

    # Mandatory categories for 6-year 120-pt license renewal (12~24 pts: 品質/倫理/法規 含感控、性別)
    info.has_mandatory_category = bool(
        any(x is not None for x in [info.pt_quality, info.pt_ethics, info.pt_law])
        or re.search(
            r"感染管制|感控|手部衛生|clean\s*hands|性別議題|性別平等|專業品質|專業倫理|專業法規|相關法規|職安法|醫療法規|病人安全",
            combined,
            re.I,
        )
    )

    # LTC (長照小卡積分 / 抵免) — require explicit 長照 context before Level I/II/III so DNS/ScarWork Level 1 aren't misclassified
    info.has_ltc_credit = bool(
        info.ltc_points is not None
        or re.search(
            r"長照\s*(?:人員)?\s*(?:繼續教育)?\s*(?:積分|專業課程|認證)|長照\s*Level\s*[IⅡⅢ123]|長期照顧[^\n。]{0,18}Level\s*[IⅡⅢ123]|預防及延緩失能|居家復能",
            combined,
            re.I,
        )
    )

    # Online CE (counts toward the 80-point online cap!)
    info.is_online_ce = bool(
        re.search(r"網路繼續教育|線上繼續教育|預錄課程", combined)
        or (info.has_pt_credit and location_tags and "online" in location_tags and "直播" not in combined)
    )

    if not info.credit_text:
        snippets = []
        if info.pt_pro:
            snippets.append(f"專業 {info.pt_pro:g} 點")
        if info.pt_quality:
            snippets.append(f"品質 {info.pt_quality:g} 點")
        if info.pt_ethics:
            snippets.append(f"倫理 {info.pt_ethics:g} 點")
        if info.pt_law:
            snippets.append(f"法規 {info.pt_law:g} 點")
        if not snippets and info.pt_total:
            snippets.append(f"PT 積分 {info.pt_total:g} 點")
        if info.ltc_points:
            snippets.append(f"長照 {info.ltc_points:g} 點")
        elif info.has_ltc_credit:
            snippets.append("含長照相關積分")
        if not snippets and re.search(r"積分[^\n。]{0,12}申請中", combined):
            snippets.append("PT 積分申請中")
        elif not snippets and info.has_pt_credit:
            snippets.append("具物理治療繼續教育積分")
        info.credit_text = "／".join(snippets)

    return info


def extract_eligibility(title: str, body_text: str = "") -> EligibilityInfo:
    """Detect doctor-only courses (to filter out) and student-friendly courses."""
    combined = f"{title}\n{body_text}"

    # Careful doctor-only detection:
    # 1) Explicit restriction phrases ("限醫師", "僅限西醫師", etc.)
    # 2) Invasive medical procedures restricted to licensed physicians in Taiwan (針刀、乾針、注射介入、神經阻斷)
    doctor_only = bool(
        re.search(
            r"(?:僅?限|招收對象[^。\n]{0,12}僅?限)\s*(?:執業)?(?:西|中|牙|復健科|骨科|麻醉科)?醫師(?:參加|報名|，|\)|）|$)",
            combined,
        )
        or re.search(r"[（(]\s*限(?:西|中)?醫師[^)）]{0,12}[)）]", combined)
        or re.search(r"小針刀|針刀療法|增生療法注射|超音波導引注射|神經阻斷|介入性疼痛注射|DGSA\s*板機點乾針|板機點乾針(?:課程|進階)", title, re.I)
    )
    # If explicitly mentions 物理治療師 as eligible attendees (and not an invasive needle/injection procedure), override false positive
    is_invasive = bool(re.search(r"小針刀|針刀療法|增生療法注射|超音波導引注射|神經阻斷|DGSA\s*板機點乾針|板機點乾針", title, re.I))
    if doctor_only and not is_invasive and re.search(r"(?:對象|資格)[^。\n]{0,40}物理治療師", combined):
        doctor_only = False

    student_ok = bool(
        re.search(
            r"學生專案|在學學生|實習生|物理治療(?:學)?系學生|相關科系學生|學生優惠|學生價|大專院校學生",
            combined,
        )
    )

    pt_target = not doctor_only
    notes = []
    if doctor_only:
        notes.append("限醫師報名")
    if student_ok:
        notes.append("學生／實習生可報")
    if re.search(r"限本會會員|僅限.*會員", combined):
        notes.append("限該會會員優先／專屬")

    return EligibilityInfo(
        doctor_only=doctor_only,
        student_ok=student_ok,
        pt_target=pt_target,
        note=" · ".join(notes),
    )


def classify_course(title: str, body_text: str = "") -> Tuple[List[str], List[str]]:
    """Assign two-axis PT taxonomy (domains, methods)."""
    # Weight title stronger by checking title first, then title + snippet
    snippet = f"{title}\n{body_text[:600]}"
    domains: List[str] = []
    methods: List[str] = []

    for dom_id, pat in _DOMAIN_RULES:
        if re.search(pat, title, re.I):
            domains.append(dom_id)
    if len(domains) < 2:
        for dom_id, pat in _DOMAIN_RULES:
            if dom_id not in domains and re.search(pat, snippet, re.I):
                domains.append(dom_id)
                if len(domains) >= 2:
                    break
    if not domains:
        domains = ["general"]

    for met_id, pat in _METHOD_RULES:
        if re.search(pat, title, re.I):
            methods.append(met_id)
    if len(methods) < 2:
        for met_id, pat in _METHOD_RULES:
            if met_id not in methods and re.search(pat, snippet, re.I):
                methods.append(met_id)
                if len(methods) >= 2:
                    break

    return domains[:2], methods[:2]


def taxonomy_payload() -> Dict[str, Any]:
    return {
        "location_tags": LOCATION_TAGS,
        "domains": DOMAIN_TAXONOMY,
        "methods": METHOD_TAXONOMY,
    }
