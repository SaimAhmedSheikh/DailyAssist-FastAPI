from langchain_core.tools import tool
from datetime import datetime
from zoneinfo import ZoneInfo
import dateparser

@tool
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
        return f"DATE_PARSE_ERROR: Could not parse date expression: {expression}. "
    return parsed_date.astimezone(ZoneInfo(timezone)).isoformat()
