import calendar
from datetime import date
from typing import Optional

import pandas as pd

from .models import DayLog


def _fill_month_dates(days: list[DayLog]) -> list[DayLog]:
    """Expand days so every calendar day in each represented month has a row."""
    if not days:
        return days
    months = {(d.date.year, d.date.month) for d in days}
    day_map = {d.date: d for d in days}
    result = []
    for year, month in sorted(months):
        _, num_days = calendar.monthrange(year, month)
        for day_num in range(1, num_days + 1):
            d = date(year, month, day_num)
            result.append(day_map.get(d, DayLog(date=d, entries=[])))
    return result


def build_dataframe(
    days: list[DayLog],
    projects: Optional[list[str]],
    time_unit: str = "hours",
    fill_dates: bool = False,
) -> pd.DataFrame:
    if fill_dates:
        days = _fill_month_dates(days)

    if not projects:
        seen: set[str] = set()
        for day in days:
            for entry in day.entries:
                seen.add(entry.project)
        projects = sorted(seen)

    rows = []
    for day in days:
        project_minutes: dict[str, float] = {p: 0.0 for p in projects}
        project_descs: dict[str, list[str]] = {p: [] for p in projects}

        for entry in day.entries:
            if entry.project in project_minutes:
                project_minutes[entry.project] += entry.duration_minutes
                if not entry.skip_comments:
                    project_descs[entry.project].append(entry.description)

        row: dict = {'date': day.date.isoformat()}
        for p in projects:
            mins = project_minutes[p]
            row[p] = mins if time_unit == "minutes" else round(mins / 60, 2)

        comment_parts = [
            f"[{p}] {'; '.join(project_descs[p])}"
            for p in projects
            if project_descs[p]
        ]
        row['comments'] = ' | '.join(comment_parts)
        rows.append(row)

    return pd.DataFrame(rows)
