from datetime import date
from pathlib import Path

import pytest

from worklog.models import LogEntry
from worklog.parser import _parse_duration_minutes, _parse_entry, _resolve_wikilinks, _strip_obsidian_comments, parse_file


class TestResolveWikilinks:
    def test_aliased_link_uses_alias(self):
        assert _resolve_wikilinks("[[some page|human readable]]") == "human readable"

    def test_plain_link_uses_page_name(self):
        assert _resolve_wikilinks("[[some page]]") == "some page"

    def test_multiple_links_in_text(self):
        result = _resolve_wikilinks("[[A|X]] and [[B]]")
        assert result == "X and B"

    def test_text_without_links_unchanged(self):
        assert _resolve_wikilinks("plain text") == "plain text"

    def test_whitespace_trimmed_from_alias(self):
        assert _resolve_wikilinks("[[page| alias with spaces ]]") == "alias with spaces"

    def test_whitespace_trimmed_from_page_name(self):
        assert _resolve_wikilinks("[[ page name ]]") == "page name"

    def test_link_embedded_in_sentence(self):
        result = _resolve_wikilinks("worked on [[My Project|Project X]] feature")
        assert result == "worked on Project X feature"


class TestStripObsidianComments:
    def test_inline_closed_comment_removed(self):
        result = _strip_obsidian_comments("before %% comment %% after")
        assert "comment" not in result
        assert "before" in result
        assert "after" in result

    def test_multiline_block_comment_removed(self):
        text = "before\n%%\nblock content\n%%\nafter"
        result = _strip_obsidian_comments(text)
        assert "block content" not in result
        assert "before" in result
        assert "after" in result

    def test_unclosed_comment_removes_rest_of_line(self):
        text = "valid line\n%% unclosed comment here\nnext line"
        result = _strip_obsidian_comments(text)
        assert "unclosed comment here" not in result
        assert "valid line" in result
        assert "next line" in result

    def test_text_with_no_comments_unchanged(self):
        text = "# 2026-01-01\n\n- 1h Task [project:: X]"
        assert _strip_obsidian_comments(text) == text


class TestParseDurationMinutes:
    @pytest.mark.parametrize("s,expected", [
        ("1h", 60.0),
        ("30m", 30.0),
        ("1h30m", 90.0),
        ("1h 30m", 90.0),
        ("2h", 120.0),
        ("5m", 5.0),
        ("0h0m", None),
    ])
    def test_durations(self, s, expected):
        assert _parse_duration_minutes(s) == expected


class TestParseEntry:
    def test_time_range(self):
        entry = _parse_entry("- 8:30 - 9:30 Task A [project:: X]")
        assert entry == LogEntry(duration_minutes=60.0, description="Task A", project="X")

    def test_time_range_crosses_hour(self):
        entry = _parse_entry("- 10:45 - 11:15 Short meeting [project:: Y]")
        assert entry is not None
        assert entry.duration_minutes == 30.0

    def test_duration_hours_only(self):
        entry = _parse_entry("- 1h Task A [project:: X]")
        assert entry is not None
        assert entry.duration_minutes == 60.0
        assert entry.description == "Task A"
        assert entry.project == "X"

    def test_duration_minutes_only(self):
        entry = _parse_entry("- 20m Task B [project:: Y]")
        assert entry is not None
        assert entry.duration_minutes == 20.0

    def test_duration_combined_no_space(self):
        entry = _parse_entry("- 1h30m Long task [project:: X]")
        assert entry is not None
        assert entry.duration_minutes == 90.0

    def test_duration_combined_with_space(self):
        entry = _parse_entry("- 1h 30m Long task [project:: X]")
        assert entry is not None
        assert entry.duration_minutes == 90.0

    def test_skip_tag_returns_none(self):
        assert _parse_entry("- 1h Private task [project:: X] [worklog:: skip]") is None

    def test_skip_comments_tag_sets_flag(self):
        entry = _parse_entry("- 1h Private task [project:: X] [worklog:: skip-comments]")
        assert entry is not None
        assert entry.skip_comments is True
        assert entry.duration_minutes == 60.0
        assert entry.project == "X"

    def test_no_worklog_tag_skip_comments_false(self):
        entry = _parse_entry("- 1h Normal task [project:: X]")
        assert entry is not None
        assert entry.skip_comments is False

    def test_no_project_field_returns_none(self):
        assert _parse_entry("- 1h Task with no project") is None

    def test_no_project_field_returns_default(self):
        entry = _parse_entry("- 1h Task with no project", default_project="default")
        assert entry is not None
        assert entry.project == "default"

    def test_non_list_item_returns_none(self):
        assert _parse_entry("1h Task [project:: X]") is None

    def test_empty_line_returns_none(self):
        assert _parse_entry("") is None

    def test_inline_fields_stripped_from_description(self):
        entry = _parse_entry("- 1h Some task [project:: P] [worklog:: skip-comments]")
        assert entry is not None
        assert "[project" not in entry.description
        assert "[worklog" not in entry.description

    def test_description_with_multiple_words(self):
        entry = _parse_entry("- 2h Code review and planning [project:: Alpha]")
        assert entry is not None
        assert entry.description == "Code review and planning"
        assert entry.project == "Alpha"

    def test_project_name_with_spaces(self):
        entry = _parse_entry("- 1h Task [project:: My Project]")
        assert entry is not None
        assert entry.project == "My Project"

    def test_wikilink_alias_resolved_in_description(self):
        entry = _parse_entry("- 1h [[some page|human readable]] [project:: X]")
        assert entry is not None
        assert entry.description == "human readable"

    def test_wikilink_plain_resolved_in_description(self):
        entry = _parse_entry("- 1h [[some page]] [project:: X]")
        assert entry is not None
        assert entry.description == "some page"

    def test_wikilink_in_time_range_entry(self):
        entry = _parse_entry("- 9:00 - 10:00 [[Project Alpha|Alpha]] sync [project:: X]")
        assert entry is not None
        assert entry.description == "Alpha sync"

    def test_multiple_wikilinks_in_description(self):
        entry = _parse_entry("- 1h [[Task A|A]] and [[Task B]] [project:: X]")
        assert entry is not None
        assert entry.description == "A and Task B"


class TestParseFile:
    def test_single_day_single_entry(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text("# 2026-01-05\n\n## Work Log\n\n- 8:30 - 9:30 Task A [project:: X]\n")
        days = parse_file(f)
        assert len(days) == 1
        assert days[0].date == date(2026, 1, 5)
        assert len(days[0].entries) == 1
        assert days[0].entries[0].duration_minutes == 60.0

    def test_multiple_days(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text(
            "# 2026-01-05\n\n## Work Log\n\n- 1h Task [project:: X]\n\n"
            "# 2026-01-06\n\n## Work Log\n\n- 30m Task [project:: Y]\n"
        )
        days = parse_file(f)
        assert len(days) == 2
        assert days[0].date == date(2026, 1, 5)
        assert days[1].date == date(2026, 1, 6)

    def test_only_work_log_section_parsed(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text(
            "# 2026-01-05\n\n"
            "## Other Section\n\n- 1h Ignored [project:: X]\n\n"
            "## Work Log\n\n- 1h Real task [project:: X]\n"
        )
        days = parse_file(f)
        assert len(days[0].entries) == 1
        assert days[0].entries[0].description == "Real task"

    def test_entries_after_next_h2_not_parsed(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text(
            "# 2026-01-05\n\n"
            "## Work Log\n\n- 1h Task A [project:: X]\n\n"
            "## Notes\n\n- 1h Should not appear [project:: X]\n"
        )
        days = parse_file(f)
        assert len(days[0].entries) == 1

    def test_custom_work_log_heading(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text("# 2026-01-05\n\n## Daily Log\n\n- 1h Task [project:: X]\n")
        days = parse_file(f, work_log_heading="Daily Log")
        assert len(days[0].entries) == 1

    def test_obsidian_block_comment_excludes_entries(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text(
            "# 2026-01-05\n\n## Work Log\n\n"
            "- 1h Real task [project:: X]\n"
            "%%\n"
            "- 1h Inside comment [project:: Y]\n"
            "%%\n"
            "- 30m After comment [project:: Z]\n"
        )
        days = parse_file(f)
        projects = {e.project for e in days[0].entries}
        assert "X" in projects
        assert "Y" not in projects
        assert "Z" in projects

    def test_skip_tag_entry_excluded(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text(
            "# 2026-01-05\n\n## Work Log\n\n"
            "- 1h Visible [project:: X]\n"
            "- 30m Private [project:: X] [worklog:: skip]\n"
        )
        days = parse_file(f)
        assert len(days[0].entries) == 1
        assert days[0].entries[0].description == "Visible"

    def test_skip_comments_tag_entry_included(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text(
            "# 2026-01-05\n\n## Work Log\n\n"
            "- 1h Silent task [project:: X] [worklog:: skip-comments]\n"
        )
        days = parse_file(f)
        assert len(days[0].entries) == 1
        assert days[0].entries[0].skip_comments is True

    def test_no_date_heading_returns_empty(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text("## Work Log\n\n- 1h Task [project:: X]\n")
        assert parse_file(f) == []

    def test_empty_work_log_section(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text("# 2026-01-05\n\n## Work Log\n\nNo list items here.\n")
        days = parse_file(f)
        assert len(days) == 1
        assert days[0].entries == []

    def test_mixed_time_formats_in_same_day(self, tmp_path: Path):
        f = tmp_path / "log.md"
        f.write_text(
            "# 2026-01-05\n\n## Work Log\n\n"
            "- 8:00 - 9:30 Morning [project:: X]\n"
            "- 1h Afternoon [project:: Y]\n"
            "- 20m Quick call [project:: X]\n"
        )
        days = parse_file(f)
        entries = days[0].entries
        assert len(entries) == 3
        assert entries[0].duration_minutes == 90.0
        assert entries[1].duration_minutes == 60.0
        assert entries[2].duration_minutes == 20.0
