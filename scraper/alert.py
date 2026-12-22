"""Keep one GitHub issue listing sources that have been failing for over 24 hours."""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

HEALTH_JSON = Path(__file__).resolve().parent.parent / "site" / "data" / "health.json"
TITLE = "資料來源抓取異常"
THRESHOLD = timedelta(hours=24)
MARKER = re.compile(r"<!-- failing:(.*?) -->")


def stale_sources(health: Dict[str, Any]) -> List[Dict[str, Any]]:
    now = datetime.fromisoformat(health["generated_at"])
    return [
        s for s in health["sources"]
        if s.get("failing_since") and now - datetime.fromisoformat(s["failing_since"]) >= THRESHOLD
    ]


def issue_body(stale: List[Dict[str, Any]], mention: str) -> str:
    lines = [f"@{mention} 以下來源已連續抓取失敗超過 24 小時，網站顯示的是舊資料：" if mention else "以下來源已連續抓取失敗超過 24 小時：", ""]
    for s in stale:
        error = (s.get("error") or "沒有抓到任何資料").replace("`", "'").replace("\n", " ")
        lines.append(f"- [{s['source_name']}]({s['home_url']})：自 {s['failing_since'][:16].replace('T', ' ')} 起，沿用 {s['count']} 筆\n  `{error}`")
    lines += ["", f"<!-- failing:{','.join(sorted(s['source_id'] for s in stale))} -->"]
    return "\n".join(lines)


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def main() -> None:
    health = json.loads(HEALTH_JSON.read_text(encoding="utf-8"))
    stale = stale_sources(health)
    mention = os.environ.get("ALERT_MENTION", "")
    found = json.loads(_gh("issue", "list", "--state", "open", "--search", f"{TITLE} in:title",
                           "--json", "number,title,body,author"))
    issue = next((i for i in found if i["title"] == TITLE and "github-actions" in i["author"]["login"]), None)

    if not stale:
        if issue:
            _gh("issue", "close", str(issue["number"]), "--comment", "所有來源已恢復。")
        return

    body = issue_body(stale, mention)
    if not issue:
        _gh("issue", "create", "--title", TITLE, "--body", body)
        return

    match = MARKER.search(issue["body"])
    known = set(match.group(1).split(",")) if match else set()
    added = [s for s in stale if s["source_id"] not in known]
    _gh("issue", "edit", str(issue["number"]), "--body", body)
    if added:  # editing the body does not notify anyone, a comment does
        names = "、".join(s["source_name"] for s in added)
        _gh("issue", "comment", str(issue["number"]), "--body", f"@{mention} 新增失敗來源：{names}" if mention else f"新增失敗來源：{names}")


if __name__ == "__main__":
    main()
