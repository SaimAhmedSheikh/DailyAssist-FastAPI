
import re


def extract_amount(text: str) -> float | None:
    pattern = r'-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+(?:\.\d+)?'

    match = re.search(pattern, text)
    if not match:
        return None

    amount = match.group().replace(",", "")
    return float(amount)
    