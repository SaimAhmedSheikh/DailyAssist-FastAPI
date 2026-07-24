from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, Union
from datetime import datetime, date
from pydantic import BaseModel, Field
from models.models import Expense, RecurringExpense, ScheduledExpense, User
from database import get_db
from routers.auth import get_current_user
from routers.recurring import calculate_next_due_date
from services.agents.expense_collector import ExpenseCollector
from config import settings


# ==================== Pydantic Schemas ====================

# One-Time Expense
class OneTimeExpenseCreate(BaseModel):
    expense_type: str = "one_time"
    title: str
    amount: float = Field(..., gt=0)
    category: str
    paid_date: Optional[datetime] = None
    notes: Optional[str] = None

class OneTimeExpenseResponse(BaseModel):
    id: str
    type: str = "one_time"
    title: str
    amount: float
    category: str
    paid_date: datetime
    notes: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


# Recurring Expense
class RecurringExpenseCreate(BaseModel):
    expense_type: str = "recurring"
    title: str
    amount: float = Field(..., gt=0)
    category: str
    frequency: Optional[str] = None  # 'daily', 'weekly', 'bi-weekly', 'monthly', 'quarterly', 'yearly'
    frequency_day: Optional[int] = None  # For weekly: 0-6, For monthly: 1-31
    start_date: Optional[datetime] = None
    notes: Optional[str] = None

class RecurringExpenseResponse(BaseModel):
    id: str
    type: str = "recurring"
    title: str
    amount: float
    category: str
    frequency: str
    frequency_day: Optional[int]
    next_due_date: Optional[datetime]
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


# Scheduled Expense
class ScheduledExpenseCreate(BaseModel):
    expense_type: str = "scheduled"
    title: str
    amount: float = Field(..., gt=0)
    category: str
    due_date: Optional[date] = None
    notes: Optional[str] = None

class ScheduledExpenseResponse(BaseModel):
    id: str
    type: str = "scheduled"
    title: str
    amount: float
    category: str
    due_date: date
    is_paid: bool
    paid_date: Optional[datetime]
    notes: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class ExpenseUpdateBase(BaseModel):
    expense_type: Optional[str] = None
    title: Optional[str] = None
    amount: Optional[float] = None
    category: Optional[str] = None
    notes: Optional[str] = None


class OneTimeExpenseUpdate(ExpenseUpdateBase):
    pass

class RecurringExpenseUpdate(ExpenseUpdateBase):
    frequency: Optional[str] = None
    frequency_day: Optional[int] = None


class ScheduledExpenseUpdate(ExpenseUpdateBase):
    due_date: Optional[date] = None


# Union response type
ExpenseResponse = Union[OneTimeExpenseResponse, RecurringExpenseResponse, ScheduledExpenseResponse]


def get_ai_service() -> ExpenseCollector:
    return ExpenseCollector()


router = APIRouter(prefix="/api/expenses", tags=["expenses"])

@router.post("/", response_model=dict)
async def create_expense(
    data: Union[OneTimeExpenseCreate, RecurringExpenseCreate, ScheduledExpenseCreate],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create an expense based on expense_type.
    
    Three types supported:
    
    1. **one_time**: Single expense transaction
    ```json
    {
        "expense_type": "one_time",
        "title": "Lunch",
        "amount": 1500,
        "category": "Food",
        "paid_date": "2026-06-29T12:30:00",
        "notes": "Had lunch with team"
    }
    ```
    
    2. **recurring**: Repeating expense
    ```json
    {
        "expense_type": "recurring",
        "title": "Electricity Bill",
        "amount": 5000,
        "category": "Bills",
        "frequency": "monthly",
        "frequency_day": 27,
        "start_date": "2026-06-29T00:00:00"
    }
    ```
    
    3. **scheduled**: One-time expense with future due date
    ```json
    {
        "expense_type": "scheduled",
        "title": "Car Insurance",
        "amount": 25000,
        "category": "Insurance",
        "due_date": "2026-07-15",
        "notes": "Annual insurance premium"
    }
    ```
    """
    
    try:
        expense_type = data.expense_type
        
        if expense_type == "one_time":
            # Create one-time expense
            paid_date = data.paid_date or datetime.now()
            
            new_expense = Expense(
                user_id=current_user.id,
                title=data.title,
                amount=data.amount,
                category=data.category,
                paid_date=paid_date,
                notes=data.notes
            )
            
            db.add(new_expense)
            db.commit()
            db.refresh(new_expense)
            
            return {
                "id": str(new_expense.id),
                "type": "one_time",
                "title": new_expense.title,
                "amount": new_expense.amount,
                "category": new_expense.category,
                "paid_date": new_expense.paid_date,
                "notes": new_expense.notes,
                "created_at": new_expense.created_at,
                "status": "saved"
            }
        
        elif expense_type == "recurring":
            # Validate frequency
            valid_frequencies = ["daily", "weekly", "bi-weekly", "monthly", "quarterly", "yearly"]
            if data.frequency is not None and data.frequency not in valid_frequencies:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Frequency must be one of: {', '.join(valid_frequencies)}"
                )
            
            # Validate frequency_day if weekly or monthly
            if data.frequency == "weekly" and data.frequency_day is not None:
                if not (0 <= data.frequency_day <= 6):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="For weekly frequency, frequency_day must be 0-6 (Monday-Sunday)"
                    )
            
            if data.frequency == "monthly" and data.frequency_day is not None:
                if not (1 <= data.frequency_day <= 31):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="For monthly frequency, frequency_day must be 1-31"
                    )
            
            # Calculate first due date
            start_date = data.start_date or datetime.now()
            next_due_date = calculate_next_due_date(
                data.frequency,
                data.frequency_day,
                start_date
            )
            print(f"Calculated next due date: {next_due_date}")
            new_recurring = RecurringExpense(
                user_id=current_user.id,
                title=data.title,
                amount=data.amount,
                category=data.category,
                frequency=data.frequency,
                frequency_day=data.frequency_day,
                next_due_date=next_due_date,
                is_active=True
            )
            
            db.add(new_recurring)
            db.commit()
            db.refresh(new_recurring)
            
            return {
                "id": str(new_recurring.id),
                "type": "recurring",
                "title": new_recurring.title,
                "amount": new_recurring.amount,
                "category": new_recurring.category,
                "frequency": new_recurring.frequency,
                "frequency_day": new_recurring.frequency_day,
                "next_due_date": new_recurring.next_due_date,
                "is_active": new_recurring.is_active,
                "created_at": new_recurring.created_at,
                "status": "created"
            }
        
        elif expense_type == "scheduled":
            # Validate due date is not in past
            today = date.today()
            if data.due_date < today:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Due date cannot be in the past"
                )
            
            new_scheduled = ScheduledExpense(
                user_id=current_user.id,
                title=data.title,
                amount=data.amount,
                category=data.category,
                due_date=data.due_date,
                notes=data.notes,
                is_paid=False
            )
            
            db.add(new_scheduled)
            db.commit()
            db.refresh(new_scheduled)
            
            days_until_due = (data.due_date - today).days
            
            return {
                "id": str(new_scheduled.id),
                "type": "scheduled",
                "title": new_scheduled.title,
                "amount": new_scheduled.amount,
                "category": new_scheduled.category,
                "due_date": new_scheduled.due_date,
                "is_paid": new_scheduled.is_paid,
                "notes": new_scheduled.notes,
                "days_until_due": days_until_due,
                "created_at": new_scheduled.created_at,
                "status": "created"
            }
        
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid expense_type. Must be 'one_time', 'recurring', or 'scheduled'"
            )
    
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{expense_id}", response_model=dict)
async def update_expense(
    expense_id: str,
    update_data: Union[OneTimeExpenseUpdate, RecurringExpenseUpdate, ScheduledExpenseUpdate],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update an existing expense by type."""

    expense_type = getattr(update_data, "expense_type", None)

    if expense_type in (None, "one_time"):
        expense = db.query(Expense).filter(
            Expense.id == expense_id,
            Expense.user_id == current_user.id
        ).first()
        if expense:
            if update_data.title is not None:
                expense.title = update_data.title
            if update_data.amount is not None:
                if update_data.amount <= 0:
                    raise HTTPException(status_code=400, detail="Amount must be greater than 0")
                expense.amount = update_data.amount
            if update_data.category is not None:
                expense.category = update_data.category
            if update_data.notes is not None:
                expense.notes = update_data.notes

            db.add(expense)
            db.commit()
            db.refresh(expense)
            return {
                "id": str(expense.id),
                "type": "one_time",
                "title": expense.title,
                "amount": expense.amount,
                "category": expense.category,
                "paid_date": expense.paid_date,
                "notes": expense.notes,
                "created_at": expense.created_at,
                "status": "updated"
            }

    if expense_type in (None, "recurring"):
        recurring = db.query(RecurringExpense).filter(
            RecurringExpense.id == expense_id,
            RecurringExpense.user_id == current_user.id
        ).first()
        if recurring:
            if update_data.title is not None:
                recurring.title = update_data.title
            if update_data.amount is not None:
                if update_data.amount <= 0:
                    raise HTTPException(status_code=400, detail="Amount must be greater than 0")
                recurring.amount = update_data.amount
            if update_data.category is not None:
                recurring.category = update_data.category
            if getattr(update_data, "frequency", None) is not None:
                valid_frequencies = ["daily", "weekly", "bi-weekly", "monthly", "quarterly", "yearly"]
                if update_data.frequency not in valid_frequencies:
                    raise HTTPException(status_code=400, detail=f"Frequency must be one of: {', '.join(valid_frequencies)}")
                recurring.frequency = update_data.frequency
            if getattr(update_data, "frequency_day", None) is not None:
                recurring.frequency_day = update_data.frequency_day
            recurring.updated_at = datetime.now()
            db.add(recurring)
            db.commit()
            db.refresh(recurring)
            return {
                "id": str(recurring.id),
                "type": "recurring",
                "title": recurring.title,
                "amount": recurring.amount,
                "category": recurring.category,
                "frequency": recurring.frequency,
                "frequency_day": recurring.frequency_day,
                "next_due_date": recurring.next_due_date,
                "is_active": recurring.is_active,
                "created_at": recurring.created_at,
                "status": "updated"
            }

    if expense_type in (None, "scheduled"):
        scheduled = db.query(ScheduledExpense).filter(
            ScheduledExpense.id == expense_id,
            ScheduledExpense.user_id == current_user.id
        ).first()
        if scheduled:
            if update_data.title is not None:
                scheduled.title = update_data.title
            if update_data.amount is not None:
                if update_data.amount <= 0:
                    raise HTTPException(status_code=400, detail="Amount must be greater than 0")
                scheduled.amount = update_data.amount
            if update_data.category is not None:
                scheduled.category = update_data.category
            if update_data.notes is not None:
                scheduled.notes = update_data.notes
            if getattr(update_data, "due_date", None) is not None:
                scheduled.due_date = update_data.due_date

            scheduled.updated_at = datetime.now()
            db.add(scheduled)
            db.commit()
            db.refresh(scheduled)
            return {
                "id": str(scheduled.id),
                "type": "scheduled",
                "title": scheduled.title,
                "amount": scheduled.amount,
                "category": scheduled.category,
                "due_date": scheduled.due_date,
                "is_paid": scheduled.is_paid,
                "notes": scheduled.notes,
                "created_at": scheduled.created_at,
                "status": "updated"
            }

    raise HTTPException(status_code=404, detail="Expense not found")


@router.delete("/{expense_id}", response_model=dict)
async def delete_expense(
    expense_id: str,
    expense_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete an existing expense by type, or auto-detect it."""

    if expense_type in (None, "one_time"):
        expense = db.query(Expense).filter(
            Expense.id == expense_id,
            Expense.user_id == current_user.id
        ).first()
        if expense:
            db.delete(expense)
            db.commit()
            return {"status": "deleted", "type": "one_time", "expense_id": expense_id}

    if expense_type in (None, "recurring"):
        recurring = db.query(RecurringExpense).filter(
            RecurringExpense.id == expense_id,
            RecurringExpense.user_id == current_user.id
        ).first()
        if recurring:
            db.delete(recurring)
            db.commit()
            return {"status": "deleted", "type": "recurring", "expense_id": expense_id}

    if expense_type in (None, "scheduled"):
        scheduled = db.query(ScheduledExpense).filter(
            ScheduledExpense.id == expense_id,
            ScheduledExpense.user_id == current_user.id
        ).first()
        if scheduled:
            db.delete(scheduled)
            db.commit()
            return {"status": "deleted", "type": "scheduled", "expense_id": expense_id}

    raise HTTPException(status_code=404, detail="Expense not found")


@router.post("/parse")
async def parse_expense(
    user_input: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ai_service: ExpenseCollector = Depends(get_ai_service)
):
    """
    Add expense from natural language input.
    
    Args:
        user_input: Voice transcription or text (Urdu or English)
    
    Example input (Urdu):
    "میں نے آج کھانے پر پانچ سو روپے خرچ کیے"
    (I spent 500 rupees on food today)
    """
    
    try:
        # Parse expense using AI
        expense_data = await ai_service.parse_expense(
            user_input=user_input,
        )
        
        if expense_data.expense_type == "one_time":
            # Save as one-time expense
            expense = Expense(
                user_id=current_user.id,
                title=expense_data.title,
                amount=expense_data.amount,
                category=expense_data.category,
                paid_date=datetime.now()
            )
            db.add(expense)
            db.commit()
            
            return {
                "id": str(expense.id),
                "title": expense.title,
                "amount": expense.amount,
                "category": expense.category,
                "status": "saved"
            }
        
        elif expense_data.expense_type == "recurring":
            # recurring_data should include frequency, frequency_day
            recurring = RecurringExpense(
                user_id=current_user.id,
                title=expense_data.title,
                amount=expense_data.amount,
                category=expense_data.category,
                frequency=expense_data.frequency,  # Parsed from input
                is_active=True
            )
            db.add(recurring)
            db.commit()
            
            return {
                "id": str(recurring.id),
                "type": "recurring",
                "title": recurring.title,
                "amount": recurring.amount,
                "next_due_date": recurring.next_due_date
            }
        
        elif expense_data.expense_type == "scheduled":
            # scheduled_data should include due_date
            scheduled = ScheduledExpense(
                user_id=current_user.id,
                title=expense_data.title,
                amount=expense_data.amount,
                category=expense_data.category,
                due_date=expense_data.due_date  # Parsed from input
            )
            db.add(scheduled)
            db.commit()
            
            return {
                "id": str(scheduled.id),
                "type": "scheduled",
                "title": scheduled.title,
                "amount": scheduled.amount,
                "due_date": scheduled.due_date
            }
    
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/one-time")
async def get_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    category: Optional[str] = None,
):
    """Get user's expenses with optional filtering"""
    
    query = db.query(Expense).filter(Expense.user_id == current_user.id)
    
    if category:
        query = query.filter(Expense.category == category)
        
    expenses = query.order_by(Expense.created_at.desc()).all()
    
    return [
        {
            "id": str(e.id),
            "title": e.title,
            "amount": e.amount,
            "category": e.category,
            "date": e.created_at
        }
        for e in expenses
    ]


@router.get("/recurring")
async def get_recurring_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all recurring expenses for current user"""
    
    recurring = db.query(RecurringExpense).filter(
        RecurringExpense.user_id == current_user.id,
        RecurringExpense.is_active == True
    ).all()
    
    return [
        {
            "id": str(r.id),
            "title": r.title,
            "amount": r.amount,
            "category": r.category,
            "frequency": r.frequency,
            "frequency_day": r.frequency_day,
            "next_due_date": r.next_due_date,
            "last_paid": r.last_paid_date,
        }
        for r in recurring
    ]


@router.get("/scheduled")
async def get_scheduled_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all scheduled expenses for current user"""
    
    scheduled = db.query(ScheduledExpense).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.is_paid == False
    ).all()
    
    return [
        {
            "id": str(s.id),
            "title": s.title,
            "amount": s.amount,
            "category": s.category,
            "due_date": s.due_date,
            "is_paid": s.is_paid,
            "date": s.created_at
        }
        for s in scheduled
    ]


@router.post("/{expense_id}/mark-paid")
async def mark_expense_paid(
    expense_id: str,
    expense_type: str,  # 'recurring' or 'scheduled'
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark recurring or scheduled expense as paid"""
    
    if expense_type == "recurring":
        recurring = db.query(RecurringExpense).filter(
            RecurringExpense.id == expense_id,
            RecurringExpense.user_id == current_user.id
        ).first()
        
        if not recurring:
            raise HTTPException(status_code=404, detail="Expense not found")
        
        recurring.last_paid_date = datetime.now()
        # Calculate next due date based on frequency
        recurring.next_due_date = calculate_next_due_date(
            recurring.frequency,
            recurring.frequency_day
        )
        
        db.commit()
        
        return {"status": "marked_paid"}
    
    elif expense_type == "scheduled":
        scheduled = db.query(ScheduledExpense).filter(
            ScheduledExpense.id == expense_id,
            ScheduledExpense.user_id == current_user.id
        ).first()
        
        if not scheduled:
            raise HTTPException(status_code=404, detail="Expense not found")
        
        scheduled.is_paid = True
        scheduled.paid_date = datetime.now()
        
        db.commit()
        
        return {"status": "marked_paid"}

