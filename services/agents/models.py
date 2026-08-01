from pydantic import BaseModel, Field
from typing import Annotated, Optional

from dataclasses import dataclass
from config import settings

@dataclass
class ExpenseAgentContext:
    user_id: str
    user_timezone: Annotated[Optional[str], Field(default="UTC", description="User's timezone in IANA format, e.g. 'America/New_York'")]
    
class ExpenseData(BaseModel):
    title: str = Field(default="", description="Expense name")
    amount: float = Field(default=0.0, description="Expense amount in PKR")
    category: str = Field(default="", description="Category: Select from predefined categories", examples=settings.EXPENSE_CATEGORIES)
    is_recurring: bool = Field(default=False, description="Whether the expense is recurring")
    is_fixed_amount: bool = Field(default=True, description="Whether amount is fixed or not. If False, user can pay variable amounts")
    frequency: Optional[str] = Field(default=None, description="Frequency of expense", examples=settings.RECURRING_FREQUENCIES)
    frequency_day: Optional[int] = Field(default=0, description="Day of the week (1-7) if frequency is weekly, day of the month (1-28) if frequency is monthly or yearly", ge=0, le=28)
    due_date: Optional[str] = Field(default=None, description="Scheduled date of expense in YYYY-MM-DD format")
    paid_date: Optional[str] = Field(default=None, description="Date when the expense was paid in YYYY-MM-DD format")
    notes: Optional[str] = Field(default="", description="Additional notes")

class ExpenseWithBudget(ExpenseData):
    budget_amount: Optional[float] = Field(default=0.0, description="Budget amount in PKR")
    budget_frequency: Optional[str] = Field(default=None, description="Frequency of budget", examples=settings.RECURRING_FREQUENCIES)
