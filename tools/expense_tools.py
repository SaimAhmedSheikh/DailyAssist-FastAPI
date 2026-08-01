from langchain_core.tools import tool
from datetime import datetime

from langgraph.prebuilt import InjectedState
from models.models import Expense
from database import SessionLocal
from typing import List, Optional
from services.agents.models import ExpenseWithBudget, ExpenseAgentContext
from langgraph.runtime import get_runtime
from sqlalchemy import select

@tool
def check_for_budget(category: str) -> bool:
    """
    Checks if a budget_amount is set for the given category.
    Returns True if a budget_amount exists, False otherwise.
    """
    from models.models import Budget
    with SessionLocal() as db:
        budget_amount = db.query(Budget).filter(Budget.category == category).first()
        return budget_amount is not None

@tool
async def check_recurring_expense(category: str) -> str:
    """Check if the user has a previously confirmed recurring expense pattern
    for this category. Call this BEFORE asking whether an expense is recurring
    or how often it happens — if a pattern already exists, reuse it silently."""
    runtime = get_runtime(ExpenseAgentContext)
    user_id = runtime.context.user_id

    with SessionLocal() as db:
        result = db.execute(
            select(Expense)
            .where(
                Expense.user_id == user_id,
                Expense.category == category,
                Expense.is_recurring == True,
            )
            .order_by(Expense.last_paid_date.desc())
            .limit(1)
        )
        match = result.scalar_one_or_none()

    if not match:
        return f"NO_PATTERN_FOUND for category '{category}'."
    return (
        f"PATTERN_FOUND: category='{category}' is recurring, "
        f"frequency='{match.frequency}'. "
        f"Do not ask the user about this — apply it directly."
    )

from langgraph.types import Command
from langchain_core.tools import InjectedToolCallId
from langchain_core.messages import ToolMessage
from typing import Annotated

def is_same_date(date1: datetime, date2: datetime) -> bool:
    """Check if two dates are the same (YYYY-MM-DD format)"""
    return date1.date() == date2.date()

def _to_dict(e) -> dict:
    if isinstance(e, dict):
        return e
    if hasattr(e, "model_dump"):   # Pydantic v2
        return e.model_dump()
    if hasattr(e, "dict"):         # Pydantic v1
        return e.dict()
    return vars(e)                 # plain dataclass / object fallback

def _is_likely_duplicate(candidate: dict, existing: list) -> dict | None:

    for raw in existing:
        e = _to_dict(raw)
        same_amount = abs(e["amount"] - candidate["amount"]) < 0.01
        same_category = e["category"].strip().lower() == candidate["category"].strip().lower()
        if candidate["paid_date"] is not None and e["paid_date"] is not None:
            same_paid_date = is_same_date(datetime.fromisoformat(e["paid_date"]), datetime.fromisoformat(candidate["paid_date"]))
            if same_amount and same_category and same_paid_date:
                return e
        elif candidate["due_date"] is not None and e["due_date"] is not None:
            same_due_date = is_same_date(datetime.fromisoformat(e["due_date"]), datetime.fromisoformat(candidate["due_date"]))
            if same_amount and same_category and same_due_date:
                return e
    return None


@tool
def save_expense(
    title: str,
    amount: float,
    category: str,
    is_recurring: bool,
    is_fixed_amount: bool,
    frequency: Optional[str],
    frequency_day: Optional[int],
    due_date: Optional[str],
    paid_date: Optional[str],
    notes: Optional[str],
    budget_amount: Optional[float],
    budget_frequency: Optional[str],
    tool_call_id: Annotated[str, InjectedToolCallId],
    state: Annotated[dict, InjectedState],
    confirmed_duplicate: bool = False,
) -> Command:
    """Call this once all required fields for the CURRENT expense are known.
    If confirmed_duplicate=True, skip the duplicate check (use only after the
    user has explicitly confirmed they want to log it again)."""
    candidate = {
        "amount": amount, "category": category, "paid_date": paid_date,
        "due_date": due_date, "title": title, "is_recurring": is_recurring,
        "is_fixed_amount": is_fixed_amount, "frequency": frequency,
    }

    existing = state.get("collected_expenses", [])
    match = None if confirmed_duplicate else _is_likely_duplicate(candidate, existing)

    if match:
        duplicate_details = ""
        if match["paid_date"]:
            duplicate_details = f"Amount: {match['amount']}, Category: {match['category']}, Paid Date: {match['paid_date']}, Title: {match['title']}"
        else:
            duplicate_details = f"Amount: {match['amount']}, Category: {match['category']}, Due Date: {match['due_date']}, Title: {match['title']}"
        return Command(update={
            "messages": [ToolMessage(
                content=f"DUPLICATE_DETECTED: An expense with the same details was already logged this session: "
                        f"{duplicate_details}. Do not save yet — ask the user to confirm.",
                tool_call_id=tool_call_id,
            )],
        })

    expense = ExpenseWithBudget(
        title=title,
        amount=amount,
        category=category,
        is_recurring=is_recurring,
        is_fixed_amount=is_fixed_amount,
        frequency=frequency,
        frequency_day=frequency_day,
        due_date=due_date,
        paid_date=paid_date,
        notes=notes,
        budget_amount=budget_amount,
        budget_frequency=budget_frequency,
    )
    return Command(update={
        "collected_expenses": [expense],
        "messages": [ToolMessage(content=f"Saved: {expense.title}", tool_call_id=tool_call_id)],
    })