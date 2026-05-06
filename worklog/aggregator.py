from typing import Optional

import pandas as pd

from .models import DayLog


def build_dataframe(
    days: list[DayLog],
    projects: Optional[list[str]],
    time_unit: str = "hours",
) -> pd.DataFrame:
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

        # Concatenate all comments grouped by project
        comment_parts = [
            f"[{p}] {'; '.join(project_descs[p])}"
            for p in projects
            if project_descs[p]
        ]
        row['comments'] = ' | '.join(comment_parts)
        rows.append(row)

    return pd.DataFrame(rows)
