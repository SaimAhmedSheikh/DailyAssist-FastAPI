from datetime import datetime, timezone, date
from dateutil.relativedelta import relativedelta

def next_due_date(frequency: str, frequency_day: int = 1, start_date: datetime | None = None) -> datetime:
    now = start_date or datetime.now(timezone.utc)
    if frequency not in ["daily", "weekly", "monthly", "yearly"]:
        raise ValueError(f"Invalid frequency: {frequency}")
    frequency_day = max(1, min(frequency_day, 28))  # constrain to valid day of month
    print(f"Calculating next run for frequency: {frequency}, frequency_day: {frequency_day}, now: {now}")
    if frequency == "weekly" and (frequency_day >= 1 and frequency_day <= 7):
        return now + relativedelta(weeks=1, weekday=frequency_day-1)  # weekday=0 is Monday
    elif frequency == "monthly" and (frequency_day >= 1 and frequency_day <= 28):
        return now + relativedelta(months=1, day=frequency_day)
    elif frequency == "yearly" and (frequency_day >= 1 and frequency_day <= 28):
        return now + relativedelta(years=1, month=now.month, day=frequency_day)
    elif frequency == "daily":
        return now + relativedelta(days=1)
    return now + relativedelta(days=1)  # fallback to daily if frequency is invalid
