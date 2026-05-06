from datetime import date

import pytest

from worklog.aggregator import build_dataframe
from worklog.models import DayLog, LogEntry


def make_day(d: str, *entries: LogEntry) -> DayLog:
    return DayLog(date=date.fromisoformat(d), entries=list(entries))


def entry(minutes: float, desc: str, project: str, skip_comments: bool = False) -> LogEntry:
    return LogEntry(duration_minutes=minutes, description=desc, project=project, skip_comments=skip_comments)


class TestBuildDataframe:
    def test_single_day_single_project(self):
        days = [make_day("2026-01-05", entry(60.0, "Task A", "X"))]
        df = build_dataframe(days, projects=["X"])
        assert list(df.columns) == ["date", "X", "comments"]
        assert df.loc[0, "X"] == 1.0
        assert df.loc[0, "date"] == "2026-01-05"

    def test_time_accumulates_across_entries(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "Task A", "X"),
            entry(30.0, "Task B", "X"),
        )]
        df = build_dataframe(days, projects=["X"])
        assert df.loc[0, "X"] == 1.5

    def test_multiple_projects_in_one_day(self):
        days = [make_day(
            "2026-01-05",
            entry(120.0, "Task A", "X"),
            entry(90.0, "Task B", "Y"),
        )]
        df = build_dataframe(days, projects=["X", "Y"])
        assert df.loc[0, "X"] == 2.0
        assert df.loc[0, "Y"] == 1.5

    def test_zero_for_absent_project(self):
        days = [make_day("2026-01-05", entry(60.0, "Task", "X"))]
        df = build_dataframe(days, projects=["X", "Y"])
        assert df.loc[0, "Y"] == 0.0

    def test_multiple_days(self):
        days = [
            make_day("2026-01-05", entry(60.0, "Task A", "X")),
            make_day("2026-01-06", entry(90.0, "Task B", "X")),
        ]
        df = build_dataframe(days, projects=["X"])
        assert len(df) == 2
        assert df.loc[0, "X"] == 1.0
        assert df.loc[1, "X"] == 1.5

    def test_time_unit_minutes(self):
        days = [make_day("2026-01-05", entry(90.0, "Task", "X"))]
        df = build_dataframe(days, projects=["X"], time_unit="minutes")
        assert df.loc[0, "X"] == 90.0

    def test_time_unit_hours_default(self):
        days = [make_day("2026-01-05", entry(90.0, "Task", "X"))]
        df = build_dataframe(days, projects=["X"])
        assert df.loc[0, "X"] == 1.5

    def test_auto_detect_projects(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "Task A", "Alpha"),
            entry(30.0, "Task B", "Beta"),
        )]
        df = build_dataframe(days, projects=None)
        assert "Alpha" in df.columns
        assert "Beta" in df.columns

    def test_auto_detect_projects_sorted(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "T", "Zebra"),
            entry(30.0, "T", "Alpha"),
        )]
        df = build_dataframe(days, projects=None)
        project_cols = [c for c in df.columns if c not in ("date", "comments")]
        assert project_cols == sorted(project_cols)

    def test_comments_contain_descriptions(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "Morning standup", "X"),
            entry(30.0, "Code review", "X"),
        )]
        df = build_dataframe(days, projects=["X"])
        comments = df.loc[0, "comments"]
        assert "Morning standup" in comments
        assert "Code review" in comments

    def test_comments_grouped_by_project(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "Task A", "X"),
            entry(30.0, "Task B", "Y"),
        )]
        df = build_dataframe(days, projects=["X", "Y"])
        comments = df.loc[0, "comments"]
        assert "[X]" in comments
        assert "[Y]" in comments

    def test_skip_comments_excludes_description(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "Public task", "X"),
            entry(30.0, "Private task", "X", skip_comments=True),
        )]
        df = build_dataframe(days, projects=["X"])
        assert df.loc[0, "X"] == 1.5  # time still accumulates
        assert "Private task" not in df.loc[0, "comments"]
        assert "Public task" in df.loc[0, "comments"]

    def test_skip_comments_time_still_accumulates(self):
        days = [make_day(
            "2026-01-05",
            entry(120.0, "Silent work", "X", skip_comments=True),
        )]
        df = build_dataframe(days, projects=["X"])
        assert df.loc[0, "X"] == 2.0

    def test_all_skip_comments_yields_empty_comment_cell(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "Silent", "X", skip_comments=True),
        )]
        df = build_dataframe(days, projects=["X"])
        assert df.loc[0, "comments"] == ""

    def test_unknown_project_ignored_when_list_given(self):
        days = [make_day(
            "2026-01-05",
            entry(60.0, "Task", "Unknown"),
        )]
        df = build_dataframe(days, projects=["X"])
        assert df.loc[0, "X"] == 0.0
        assert "Unknown" not in df.columns

    def test_date_column_is_iso_string(self):
        days = [make_day("2026-03-15", entry(60.0, "Task", "X"))]
        df = build_dataframe(days, projects=["X"])
        assert df.loc[0, "date"] == "2026-03-15"

    def test_empty_days_returns_empty_dataframe(self):
        df = build_dataframe([], projects=["X"])
        assert len(df) == 0
