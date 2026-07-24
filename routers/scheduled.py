# routers/scheduled.py - Scheduled expenses management

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime, date, timezone
from pydantic import BaseModel, Field

from database import get_db
from models.models import ScheduledExpense, ExpenseRecord
from routers.auth import get_current_user
from models.models import User

router = APIRouter(prefix="/api/scheduled", tags=["scheduled-expenses"])

# Pydantic schemas
class ScheduledExpenseCreate(BaseModel):
    title: str
    amount: float = Field(..., gt=0)
    category: str
    due_date: date
    notes: Optional[str] = None

class ScheduledExpenseUpdate(BaseModel):
    title: Optional[str] = None
    amount: Optional[float] = None
    category: Optional[str] = None
    due_date: Optional[date] = None
    notes: Optional[str] = None
    is_paid: Optional[bool] = None

class ScheduledExpenseResponse(BaseModel):
    id: str
    title: str
    amount: float
    category: str
    due_date: date
    is_paid: bool
    paid_date: Optional[datetime]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime
    days_until_due: Optional[int]  # Calculated field
    
    class Config:
        from_attributes = True

class ScheduledExpenseListResponse(BaseModel):
    total: int
    overdue_count: int
    due_soon_count: int  # Due in next 7 days
    scheduled_expenses: List[ScheduledExpenseResponse]


def calculate_days_until_due(due_date: date) -> int:
    """Calculate days until due date"""
    today = date.today()
    delta = due_date - today
    return delta.days


@router.post("/", response_model=ScheduledExpenseResponse)
async def create_scheduled_expense(
    expense: ScheduledExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new scheduled expense with a specific due date
    
    Args:
        title: Expense name (e.g., "Car Insurance")
        amount: Amount in PKR
        category: Category (e.g., "Bills", "Insurance")
        due_date: Due date (YYYY-MM-DD format)
        notes: Optional notes
    
    Example:
    ```json
    {
        "title": "Car Insurance",
        "amount": 25000,
        "category": "Bills",
        "due_date": "2024-07-15",
        "notes": "Annual car insurance premium"
    }
    ```
    """
    
    # Validate due date is not in past
    today = date.today()
    if expense.due_date < today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Due date cannot be in the past"
        )
    
    # Create scheduled expense
    new_scheduled = ScheduledExpense(
        user_id=current_user.id,
        title=expense.title,
        amount=expense.amount,
        category=expense.category,
        due_date=expense.due_date,
        notes=expense.notes,
        is_paid=False
    )
    
    db.add(new_scheduled)
    db.commit()
    db.refresh(new_scheduled)
    
    return {
        **new_scheduled.__dict__,
        "days_until_due": calculate_days_until_due(new_scheduled.due_date)
    }


@router.get("/", response_model=ScheduledExpenseListResponse)
async def list_scheduled_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    is_paid: Optional[bool] = False,
    category: Optional[str] = None,
    sort_by: str = "due_date",  # 'due_date', 'amount', 'created_at'
    limit: int = 50,
    offset: int = 0
):
    """
    Get scheduled expenses for current user
    
    Args:
        is_paid: Filter by payment status (default: False - unpaid only)
        category: Filter by category
        sort_by: Sort by 'due_date', 'amount', or 'created_at'
        limit: Results per page
        offset: Pagination offset
    """
    
    query = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id
    )
    
    if is_paid is not None:
        query = query.filter(ScheduledExpense.is_paid == is_paid)
    
    if category:
        query = query.filter(ScheduledExpense.category == category)
    
    total = query.count()
    
    # Sort results
    if sort_by == "due_date":
        query = query.order_by(ScheduledExpense.due_date)
    elif sort_by == "amount":
        query = query.order_by(ScheduledExpense.amount.desc())
    elif sort_by == "created_at":
        query = query.order_by(ScheduledExpense.created_at.desc())
    
    scheduled_expenses = query.limit(limit).offset(offset).all()
    
    # Calculate overdue and due soon counts
    today = date.today()
    overdue_count = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.is_paid == False,
        ScheduledExpense.due_date < today
    ).count()
    
    from datetime import timedelta
    due_soon_date = today + timedelta(days=7)
    due_soon_count = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.is_paid == False,
        ScheduledExpense.due_date >= today,
        ScheduledExpense.due_date <= due_soon_date
    ).count()
    
    return {
        "total": total,
        "overdue_count": overdue_count,
        "due_soon_count": due_soon_count,
        "scheduled_expenses": [
            {
                **exp.__dict__,
                "days_until_due": calculate_days_until_due(exp.due_date)
            }
            for exp in scheduled_expenses
        ]
    }


@router.get("/{expense_id}", response_model=ScheduledExpenseResponse)
async def get_scheduled_expense(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get a specific scheduled expense
    """
    
    scheduled = db.query(ScheduledExpense).filter(
        ScheduledExpense.id == expense_id,
        ScheduledExpense.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled expense not found"
        )
    
    return {
        **scheduled.__dict__,
        "days_until_due": calculate_days_until_due(scheduled.due_date)
    }


@router.put("/{expense_id}", response_model=ScheduledExpenseResponse)
async def update_scheduled_expense(
    expense_id: str,
    update_data: ScheduledExpenseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update a scheduled expense
    
    Only update fields that are provided
    """
    
    scheduled = db.query(ScheduledExpense).filter(
        ScheduledExpense.id == expense_id,
        ScheduledExpense.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled expense not found"
        )
    
    # Update provided fields
    if update_data.title is not None:
        scheduled.title = update_data.title
    
    if update_data.amount is not None:
        if update_data.amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Amount must be greater than 0"
            )
        scheduled.amount = update_data.amount
    
    if update_data.category is not None:
        scheduled.category = update_data.category
    
    if update_data.due_date is not None:
        # Allow updating to past dates but warn
        scheduled.due_date = update_data.due_date
    
    if update_data.notes is not None:
        scheduled.notes = update_data.notes
    
    if update_data.is_paid is not None:
        scheduled.is_paid = update_data.is_paid
        if update_data.is_paid:
            scheduled.paid_date = datetime.now(timezone.utc)
    
    scheduled.updated_at = datetime.now(timezone.utc)
    
    db.add(scheduled)
    db.commit()
    db.refresh(scheduled)
    
    return {
        **scheduled.__dict__,
        "days_until_due": calculate_days_until_due(scheduled.due_date)
    }


@router.post("/{expense_id}/mark-paid")
async def mark_scheduled_paid(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark a scheduled expense as paid
    """
    
    scheduled = db.query(ScheduledExpense).filter(
        ScheduledExpense.id == expense_id,
        ScheduledExpense.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled expense not found"
        )
    
    if scheduled.is_paid:
        paid_date_text = (
            scheduled.paid_date.strftime('%Y-%m-%d')
            if scheduled.paid_date is not None
            else "an unknown date"
        )
        return {
            "status": "already_paid",
            "message": f"This expense was already paid on {paid_date_text}"
        }
    
    # Create expense record
    expense_record = ExpenseRecord(
        user_id=current_user.id,
        scheduled_expense_id=scheduled.id,
        amount=scheduled.amount,
        paid_date=datetime.now(timezone.utc)
    )
    
    # Update scheduled expense
    scheduled.is_paid = True
    scheduled.paid_date = datetime.now(timezone.utc)
    scheduled.updated_at = datetime.now(timezone.utc)
    
    db.add(expense_record)
    db.add(scheduled)
    db.commit()
    db.refresh(scheduled)
    
    return {
        "status": "marked_paid",
        "expense_id": str(scheduled.id),
        "title": scheduled.title,
        "amount": scheduled.amount,
        "paid_date": scheduled.paid_date,
        "message": f"Scheduled expense '{scheduled.title}' marked as paid"
    }


@router.post("/{expense_id}/mark-unpaid")
async def mark_scheduled_unpaid(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark a scheduled expense as unpaid (undo payment)
    """
    
    scheduled = db.query(ScheduledExpense).filter(
        ScheduledExpense.id == expense_id,
        ScheduledExpense.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled expense not found"
        )
    
    if not scheduled.is_paid:
        return {
            "status": "not_paid",
            "message": "This expense is not marked as paid"
        }
    
    # Delete expense record
    expense_record = db.query(ExpenseRecord).filter(
        ExpenseRecord.scheduled_expense_id == expense_id
    ).first()
    
    if expense_record:
        db.delete(expense_record)
    
    # Update scheduled expense
    scheduled.is_paid = False
    scheduled.paid_date = None
    scheduled.updated_at = datetime.now(timezone.utc)
    
    db.add(scheduled)
    db.commit()
    db.refresh(scheduled)
    
    return {
        "status": "marked_unpaid",
        "expense_id": str(scheduled.id),
        "message": f"Scheduled expense '{scheduled.title}' marked as unpaid"
    }


@router.delete("/{expense_id}")
async def delete_scheduled_expense(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a scheduled expense
    """
    
    scheduled = db.query(ScheduledExpense).filter(
        ScheduledExpense.id == expense_id,
        ScheduledExpense.user_id == current_user.id
    ).first()
    
    if not scheduled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scheduled expense not found"
        )
    
    title = scheduled.title
    
    # Delete (cascade will handle related records)
    db.delete(scheduled)
    db.commit()
    
    return {
        "status": "deleted",
        "message": f"Scheduled expense '{title}' has been deleted"
    }


@router.get("/overdue/list")
async def get_overdue_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get all overdue scheduled expenses (due date < today, not paid)
    """
    
    today = date.today()
    
    overdue = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.is_paid == False,
        ScheduledExpense.due_date < today
    ).order_by(ScheduledExpense.due_date).all()
    
    return {
        "total": len(overdue),
        "total_overdue_amount": sum(e.amount for e in overdue),
        "overdue_expenses": [
            {
                **exp.__dict__,
                "days_overdue": calculate_days_until_due(exp.due_date) * -1
            }
            for exp in overdue
        ]
    }


@router.get("/due-soon/list")
async def get_due_soon_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    days: int = 7
):
    """
    Get scheduled expenses due soon (within next N days, not paid)
    
    Args:
        days: Number of days to look ahead (default: 7)
    """
    
    from datetime import timedelta
    
    today = date.today()
    future_date = today + timedelta(days=days)
    
    due_soon = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.is_paid == False,
        ScheduledExpense.due_date >= today,
        ScheduledExpense.due_date <= future_date
    ).order_by(ScheduledExpense.due_date).all()
    
    return {
        "total": len(due_soon),
        "total_amount": sum(e.amount for e in due_soon),
        "days_lookahead": days,
        "due_soon_expenses": [
            {
                **exp.__dict__,
                "days_until_due": calculate_days_until_due(exp.due_date)
            }
            for exp in due_soon
        ]
    }


@router.get("/by-date/{target_date}")
async def get_expenses_by_date(
    target_date: date,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get all scheduled expenses due on a specific date
    """
    
    expenses = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.due_date == target_date
    ).all()
    
    return {
        "date": target_date,
        "total": len(expenses),
        "total_amount": sum(e.amount for e in expenses),
        "expenses": expenses
    }
