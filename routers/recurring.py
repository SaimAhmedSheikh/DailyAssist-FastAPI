# routers/recurring.py - Recurring expenses management

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime, timedelta, timezone
from pydantic import BaseModel, Field
from dateutil.relativedelta import relativedelta

from database import get_db
from models.models import RecurringExpense, ExpenseRecord
from routers.auth import get_current_user
from models.models import User

router = APIRouter(prefix="/api/recurring", tags=["recurring-expenses"])

# Pydantic schemas
class RecurringExpenseCreate(BaseModel):
    title: str
    amount: float = Field(..., gt=0)
    category: str
    frequency: str  # 'daily', 'weekly', 'bi-weekly', 'monthly', 'quarterly', 'yearly'
    frequency_day: Optional[int] = None  # For weekly: 0-6, For monthly: 1-31
    start_date: Optional[datetime] = None

class RecurringExpenseUpdate(BaseModel):
    title: Optional[str] = None
    amount: Optional[float] = None
    category: Optional[str] = None
    frequency: Optional[str] = None
    frequency_day: Optional[int] = None
    is_active: Optional[bool] = None

class RecurringExpenseResponse(BaseModel):
    id: str
    title: str
    amount: float
    category: str
    frequency: str
    frequency_day: Optional[int]
    last_paid_date: Optional[datetime]
    next_due_date: Optional[datetime]
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class RecurringExpenseListResponse(BaseModel):
    total: int
    recurring_expenses: List[RecurringExpenseResponse]


# Helper functions
def calculate_next_due_date(
    frequency: str,
    frequency_day: Optional[int] = None,
    from_date: Optional[datetime] = None
) -> datetime:
    """Calculate next due date based on frequency"""
    
    print(f"Calculating next due date: frequency={frequency}, frequency_day={frequency_day}, from_date={from_date}")
    if from_date is None:
        from_date = datetime.now(timezone.utc)
    
    if frequency == "daily":
        return from_date + timedelta(days=1)
    
    elif frequency == "weekly":
        if frequency_day is None:
            frequency_day = 0  # Default to Monday
        
        days_ahead = frequency_day - from_date.weekday()
        if days_ahead <= 0:
            days_ahead += 7
        
        return from_date + timedelta(days=days_ahead)
    
    elif frequency == "bi-weekly":
        return from_date + timedelta(days=14)
    
    elif frequency == "monthly":
        next_month = from_date + relativedelta(months=1)
        # Handle month-end dates
        return next_month.replace(day=from_date.day)
    
    elif frequency == "quarterly":
        return from_date + relativedelta(months=3)
    
    elif frequency == "yearly":
        return from_date + relativedelta(years=1)
    
    else:
        raise ValueError(f"Invalid frequency: {frequency}")


@router.post("/", response_model=RecurringExpenseResponse)
async def create_recurring_expense(
    expense: RecurringExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new recurring expense
    
    Args:
        title: Expense name (e.g., "Electricity Bill")
        amount: Amount in PKR
        category: Category (e.g., "Bills", "Food")
        frequency: 'daily', 'weekly', 'bi-weekly', 'monthly', 'quarterly', 'yearly'
        frequency_day: For weekly (0-6: Mon-Sun), for monthly (1-31: day of month)
        start_date: When to start (default: today)
    
    Example:
    ```json
    {
        "title": "Electricity Bill",
        "amount": 5000,
        "category": "Bills",
        "frequency": "monthly",
        "frequency_day": 27
    }
    ```
    """
    
    # Validate frequency
    valid_frequencies = ["daily", "weekly", "bi-weekly", "monthly", "quarterly", "yearly"]
    if expense.frequency not in valid_frequencies:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Frequency must be one of: {', '.join(valid_frequencies)}"
        )
    
    # Validate frequency_day if weekly or monthly
    if expense.frequency == "weekly" and expense.frequency_day is not None:
        if not (0 <= expense.frequency_day <= 6):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="For weekly frequency, frequency_day must be 0-6 (Monday-Sunday)"
            )
    
    if expense.frequency == "monthly" and expense.frequency_day is not None:
        if not (1 <= expense.frequency_day <= 31):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="For monthly frequency, frequency_day must be 1-31"
            )
    
    # Calculate first due date
    start_date = expense.start_date or datetime.now(timezone.utc)
    next_due_date = calculate_next_due_date(
        expense.frequency,
        expense.frequency_day,
        start_date
    )
    
    # Create recurring expense
    new_recurring = RecurringExpense(
        user_id=current_user.id,
        title=expense.title,
        amount=expense.amount,
        category=expense.category,
        frequency=expense.frequency,
        frequency_day=expense.frequency_day,
        next_due_date=next_due_date,
        is_active=True
    )
    
    db.add(new_recurring)
    db.commit()
    db.refresh(new_recurring)
    
    return new_recurring


@router.get("/", response_model=RecurringExpenseListResponse)
async def list_recurring_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    is_active: Optional[bool] = True,
    category: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
):
    """
    Get all recurring expenses for current user
    
    Args:
        is_active: Filter by active status (default: True)
        category: Filter by category
        limit: Results per page
        offset: Pagination offset
    """
    
    query = db.query(RecurringExpense).filter(
        RecurringExpense.user_id == current_user.id
    )
    
    if is_active is not None:
        query = query.filter(RecurringExpense.is_active == is_active)
    
    if category:
        query = query.filter(RecurringExpense.category == category)
    
    total = query.count()
    
    recurring_expenses = query.order_by(
        RecurringExpense.next_due_date
    ).limit(limit).offset(offset).all()
    
    return {
        "total": total,
        "recurring_expenses": recurring_expenses
    }


@router.get("/{expense_id}", response_model=RecurringExpenseResponse)
async def get_recurring_expense(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get a specific recurring expense
    """
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.id == expense_id,
        RecurringExpense.user_id == current_user.id
    ).first()
    
    if not recurring:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurring expense not found"
        )
    
    return recurring


@router.put("/{expense_id}", response_model=RecurringExpenseResponse)
async def update_recurring_expense(
    expense_id: str,
    update_data: RecurringExpenseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update a recurring expense
    
    Only update fields that are provided (others remain unchanged)
    """
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.id == expense_id,
        RecurringExpense.user_id == current_user.id
    ).first()
    
    if not recurring:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurring expense not found"
        )
    
    # Update provided fields
    if update_data.title is not None:
        recurring.title = update_data.title
    
    if update_data.amount is not None:
        if update_data.amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Amount must be greater than 0"
            )
        recurring.amount = update_data.amount
    
    if update_data.category is not None:
        recurring.category = update_data.category
    
    if update_data.frequency is not None:
        valid_frequencies = ["daily", "weekly", "bi-weekly", "monthly", "quarterly", "yearly"]
        if update_data.frequency not in valid_frequencies:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Frequency must be one of: {', '.join(valid_frequencies)}"
            )
        recurring.frequency = update_data.frequency
    
    if update_data.frequency_day is not None:
        recurring.frequency_day = update_data.frequency_day
    
    if update_data.is_active is not None:
        recurring.is_active = update_data.is_active
    
    recurring.updated_at = datetime.now(timezone.utc)
    
    db.add(recurring)
    db.commit()
    db.refresh(recurring)
    
    return recurring


@router.post("/{expense_id}/mark-paid")
async def mark_recurring_paid(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark a recurring expense as paid and calculate next due date
    """
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.id == expense_id,
        RecurringExpense.user_id == current_user.id
    ).first()
    
    if not recurring:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurring expense not found"
        )
    
    # Create expense record
    expense_record = ExpenseRecord(
        user_id=current_user.id,
        recurring_expense_id=recurring.id,
        amount=recurring.amount,
        paid_date=datetime.now(timezone.utc)
    )
    
    # Update recurring expense
    recurring.last_paid_date = datetime.now(timezone.utc)
    recurring.next_due_date = calculate_next_due_date(
        recurring.frequency,
        recurring.frequency_day,
        recurring.last_paid_date
    )
    
    db.add(expense_record)
    db.add(recurring)
    db.commit()
    db.refresh(recurring)
    
    next_due_date = recurring.next_due_date

    return {
        "status": "marked_paid",
        "expense_id": str(recurring.id),
        "last_paid_date": recurring.last_paid_date,
        "next_due_date": next_due_date,
        "message": (
            f"Recurring expense marked as paid. Next due: {next_due_date.strftime('%Y-%m-%d')}"
            if next_due_date is not None
            else "Recurring expense marked as paid."
        )
    }


@router.post("/{expense_id}/pause")
async def pause_recurring_expense(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Pause a recurring expense (temporarily disable)
    """
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.id == expense_id,
        RecurringExpense.user_id == current_user.id
    ).first()
    
    if not recurring:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurring expense not found"
        )
    
    recurring.is_active = False
    recurring.updated_at = datetime.now(timezone.utc)
    
    db.add(recurring)
    db.commit()
    
    return {
        "status": "paused",
        "expense_id": str(recurring.id),
        "message": f"Recurring expense '{recurring.title}' has been paused"
    }


@router.post("/{expense_id}/resume")
async def resume_recurring_expense(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Resume a paused recurring expense
    """
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.id == expense_id,
        RecurringExpense.user_id == current_user.id
    ).first()
    
    if not recurring:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurring expense not found"
        )
    
    recurring.is_active = True
    recurring.updated_at = datetime.now(timezone.utc)
    
    # Recalculate next due date if it's in the past
    if recurring.next_due_date is None or recurring.next_due_date < datetime.now(timezone.utc):
        recurring.next_due_date = calculate_next_due_date(
            recurring.frequency,
            recurring.frequency_day,
            datetime.now(timezone.utc)
        )
    
    db.add(recurring)
    db.commit()
    db.refresh(recurring)
    
    return {
        "status": "resumed",
        "expense_id": str(recurring.id),
        "next_due_date": recurring.next_due_date,
        "message": f"Recurring expense '{recurring.title}' has been resumed"
    }


@router.delete("/{expense_id}")
async def delete_recurring_expense(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a recurring expense and all associated records
    """
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.id == expense_id,
        RecurringExpense.user_id == current_user.id
    ).first()
    
    if not recurring:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurring expense not found"
        )
    
    title = recurring.title
    
    # Delete (cascade will handle related records)
    db.delete(recurring)
    db.commit()
    
    return {
        "status": "deleted",
        "message": f"Recurring expense '{title}' has been deleted"
    }


@router.get("/{expense_id}/history")
async def get_recurring_expense_history(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 12
):
    """
    Get payment history for a recurring expense
    """
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.id == expense_id,
        RecurringExpense.user_id == current_user.id
    ).first()
    
    if not recurring:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recurring expense not found"
        )
    
    # Get payment history
    history = db.query(ExpenseRecord).filter(
        ExpenseRecord.recurring_expense_id == expense_id,
        ExpenseRecord.user_id == current_user.id
    ).order_by(ExpenseRecord.paid_date.desc()).limit(limit).all()
    
    return {
        "expense_id": str(recurring.id),
        "title": recurring.title,
        "total_payments": len(history),
        "payments": [
            {
                "id": str(h.id),
                "amount": h.amount,
                "paid_date": h.paid_date
            }
            for h in history
        ]
    }
