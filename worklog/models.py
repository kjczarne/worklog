from dataclasses import dataclass, field
from datetime import date


@dataclass
class LogEntry:
    duration_minutes: float
    description: str
    project: str
    skip_comments: bool = False


@dataclass
class DayLog:
    date: date
    entries: list[LogEntry] = field(default_factory=list)
