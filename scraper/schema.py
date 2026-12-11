from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CreditInfo:
    pt_total: Optional[float] = None
    pt_pro: Optional[float] = None
    pt_quality: Optional[float] = None
    pt_ethics: Optional[float] = None
    pt_law: Optional[float] = None
    ltc_points: Optional[float] = None
    has_pt_credit: bool = False
    has_mandatory_category: bool = False  # 品質 / 倫理 / 法規 / 感控 / 性別
    has_ltc_credit: bool = False
    is_online_ce: bool = False  # 網路繼續教育（計入 80 點上限）
    credit_text: str = ""


@dataclass
class EligibilityInfo:
    doctor_only: bool = False
    student_ok: bool = False
    pt_target: bool = True
    note: str = ""


@dataclass
class CourseItem:
    id: str
    source_id: str
    source_name: str
    source_type: str  # "association" | "academy"
    kind: str  # "course" | "notice"
    title: str
    url: str
    course_code: str = ""
    brochure_url: str = ""
    event_date: str = ""  # YYYY-MM-DD
    event_end_date: str = ""  # YYYY-MM-DD
    date_text: str = ""
    reg_start_date: str = ""
    reg_end_date: str = ""
    reg_status: str = "unknown"  # open | almost_full | full | closed | unknown
    location_raw: str = ""
    location_tags: List[str] = field(default_factory=list)
    price_raw: str = ""
    price_min: Optional[int] = None
    price_member_free: bool = False
    is_free: bool = False
    credits: CreditInfo = field(default_factory=CreditInfo)
    eligibility: EligibilityInfo = field(default_factory=EligibilityInfo)
    domains: List[str] = field(default_factory=list)
    methods: List[str] = field(default_factory=list)
    lecturer: str = ""
    organizer: str = ""
    summary: str = ""
    published_at: str = ""  # YYYY-MM-DD
    first_seen_at: str = ""  # ISO8601 +08:00
    last_seen_at: str = ""  # ISO8601 +08:00
    related_sources: List[Dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SourceHealth:
    source_id: str
    source_name: str
    source_type: str
    home_url: str
    status: str  # "ok" | "degraded" | "error"
    count: int = 0
    course_count: int = 0
    notice_count: int = 0
    doctor_only_filtered: int = 0
    duration_ms: int = 0
    checked_at: str = ""
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
