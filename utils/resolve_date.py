from datetime import datetime
from zoneinfo import ZoneInfo
import dateparser

def resolve_date(
    expression: str,
    timezone: str = "Asia/Karachi",
) -> str:
    """
    Convert natural language dates into ISO datetime.

    Examples:
    tomorrow
    next Monday
    in 3 weeks
    first day of next month
    """
    reference_dt = datetime.now().replace(tzinfo=ZoneInfo(timezone))
    parsed_date = dateparser.parse(
        expression,
        settings={
            "RELATIVE_BASE": reference_dt,
            "TIMEZONE": timezone,
            "RETURN_AS_TIMEZONE_AWARE": True,
            "PREFER_DATES_FROM": "future",
        },
    )
    if parsed_date is None:
        raise ValueError(f"Could not parse date expression: {expression}")
    return parsed_date.astimezone(ZoneInfo(timezone)).isoformat()

def diff_days(date1: str, date2: str) -> int:
    """
    Calculate the difference in days between two ISO date strings.
    """
    dt1 = datetime.fromisoformat(date1)
    dt2 = datetime.fromisoformat(date2)
    return abs((dt1 - dt2).days)