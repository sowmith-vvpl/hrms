"""
Calendar-day helpers.

Timestamps are stored in UTC; the company's calendar day is decided by settings.REPORTS_TIMEZONE
(an IANA name such as Asia/Kolkata). Used wherever "today" matters: daily reports, employee tenure
and joining-date checks.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.core.config import settings


def local_timezone() -> ZoneInfo:
    return ZoneInfo(settings.REPORTS_TIMEZONE)


def today_local() -> date:
    return datetime.now(local_timezone()).date()
