import re
from datetime import date
from pathlib import Path
from typing import Optional

from .models import DayLog, LogEntry

_INLINE_FIELD_RE = re.compile(r"\[(\w+)::\s*(.+?)\]")
_H1_DATE_RE = re.compile(r"^#\s+(\d{4}-\d{2}-\d{2})\s*$")
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_TIME_RANGE_RE = re.compile(r"^(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s+(.*)")
# Matches: "1h30m", "1h 30m", "1h", "30m"
_DURATION_RE = re.compile(r"^(\d+h(?:\s*\d+m)?|\d+m)\s+(.*)")
# Matches [[page|alias]] or [[page]]
_WIKILINK_RE = re.compile(r"\[\[([^\]|]+?)(?:\|([^\]]+?))?\]\]")


def _strip_obsidian_comments(text: str) -> str:
    # Remove %% ... %% block comments (Obsidian syntax)
    text = re.sub(r"%%.*?%%", "", text, flags=re.DOTALL)
    # Remove any remaining unclosed %% lines
    text = re.sub(r"%%.*$", "", text, flags=re.MULTILINE)
    return text


def _resolve_wikilinks(text: str) -> str:
    def _replace(m: re.Match) -> str:
        page, alias = m.group(1), m.group(2)
        return alias.strip() if alias else page.strip()

    return _WIKILINK_RE.sub(_replace, text)


def _parse_duration_minutes(s: str) -> Optional[float]:
    hours_m = re.search(r"(\d+)h", s)
    mins_m = re.search(r"(\d+)m", s)
    hours = int(hours_m.group(1)) if hours_m else 0
    mins = int(mins_m.group(1)) if mins_m else 0
    total = hours * 60 + mins
    return float(total) if total > 0 else None


def _parse_entry(line: str, default_project: str | None = None) -> Optional[LogEntry]:
    line = line.strip()
    if not line.startswith("-"):
        return None
    content = line[1:].strip()

    fields = {m.group(1): m.group(2).strip() for m in _INLINE_FIELD_RE.finditer(content)}
    project = fields.get("project")
    if not project:
        # Behavior when project is `None`: skip
        if default_project is None:
            return None
        # Behavior when project is `None`: use default project
        else:
            project = default_project

    worklog_tag = fields.get("worklog", "")
    if worklog_tag == "skip":
        return None
    skip_comments = worklog_tag == "skip-comments"

    clean = _INLINE_FIELD_RE.sub("", content).strip()

    tr = _TIME_RANGE_RE.match(clean)
    if tr:
        h1, m1, h2, m2, desc = tr.groups()
        duration = float((int(h2) * 60 + int(m2)) - (int(h1) * 60 + int(m1)))
        return LogEntry(
            duration_minutes=duration,
            description=_resolve_wikilinks(desc.strip()),
            project=project,
            skip_comments=skip_comments,
        )

    dur = _DURATION_RE.match(clean)
    if dur:
        duration = _parse_duration_minutes(dur.group(1))
        if duration:
            return LogEntry(
                duration_minutes=duration,
                description=_resolve_wikilinks(dur.group(2).strip()),
                project=project,
                skip_comments=skip_comments,
            )

    return None


def parse_file(
    path: Path, work_log_heading: str = "Work Log", default_project: str | None = None
) -> list[DayLog]:
    text = _strip_obsidian_comments(path.read_text(encoding="utf-8"))
    days: list[DayLog] = []
    current_date: Optional[date] = None
    current_entries: list[LogEntry] = []
    in_work_log = False

    for line in text.splitlines():
        h1 = _H1_DATE_RE.match(line)
        if h1:
            if current_date is not None:
                days.append(DayLog(date=current_date, entries=current_entries))
            current_date = date.fromisoformat(h1.group(1))
            current_entries = []
            in_work_log = False
            continue

        h2 = _H2_RE.match(line)
        if h2:
            in_work_log = h2.group(1).strip() == work_log_heading
            continue

        if in_work_log and current_date is not None and line.strip().startswith("-"):
            entry = _parse_entry(line, default_project=default_project)
            if entry:
                current_entries.append(entry)

    if current_date is not None:
        days.append(DayLog(date=current_date, entries=current_entries))

    return days
