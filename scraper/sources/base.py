from __future__ import annotations

import time
import warnings
from abc import ABC, abstractmethod
from typing import List, Tuple

import requests
from bs4 import BeautifulSoup

from ..schema import CourseItem

warnings.filterwarnings("ignore")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
}


class BaseSource(ABC):
    source_id: str = ""
    source_name: str = ""
    source_type: str = "association"  # "association" | "academy"
    home_url: str = ""

    def __init__(self, timeout: int = 18, polite_delay: float = 0.25) -> None:
        self.timeout = timeout
        self.polite_delay = polite_delay
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def get_html(self, url: str, **kwargs) -> BeautifulSoup:
        resp = self.session.get(url, timeout=self.timeout, **kwargs)
        resp.raise_for_status()
        if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding or "utf-8"
        return BeautifulSoup(resp.text, "lxml")

    def sleep(self) -> None:
        if self.polite_delay > 0:
            time.sleep(self.polite_delay)

    @abstractmethod
    def fetch(self) -> Tuple[List[CourseItem], int]:
        """Return (items, doctor_only_count)."""
        raise NotImplementedError
