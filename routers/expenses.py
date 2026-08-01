from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, Union
from datetime import datetime, date
from pydantic import BaseModel, Field
from models.models import Expense, User
from database import get_db
from routers.auth import get_current_user
from services.agents.expense_collector import ExpenseCollector
from config import settings
from utils.next_due_date import next_due_date as calculate_next_due_date

# ==================== Pydantic Schemas ====================

# One-Time Expense
class ExpenseCreate(BaseModel):
    title: str
    amount: float = Field(..., gt=0)
    category: str
    paid_date: Optional[datetime] = None
    notes: Optional[str] = None
    is_recurring: Optional[bool] = False
    is_fixed_amount: Optional[bool] = False
    frequency: Optional[str] = None  # For recurring expenses
    frequency_day: Optional[int] = None  # For recurring expenses (0-6 for weekly, 1-31 for monthly)
    start_date: Optional[datetime] = None
    due_date: Optional[date] = None

class ExpenseResponse(BaseModel):
    id: str
    title: str
    amount: float
    category: str
    paid_date: datetime
    notes: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class ExpenseUpdateBase(BaseModel):
    title: Optional[str] = None
    amount: Optional[float] = None
    category: Optional[str] = None
    notes: Optional[str] = None
    is_recurring: Optional[bool] = None
    frequency: Optional[str] = None
    frequency_day: Optional[int] = None
    is_fixed_amount: Optional[bool] = None
    due_date: Optional[datetime] = None


def get_ai_service() -> ExpenseCollector:
    return ExpenseCollector()


router = APIRouter(prefix="/api/expenses", tags=["expenses"])

@router.post("/", response_model=dict)
async def create_expense(
    data: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create an expense.    
    """
    
    try:       
        # Validate frequency
        valid_frequencies = ["daily", "weekly", "monthly", "quarterly", "yearly"]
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
            if not (1 <= data.frequency_day <= 28):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="For monthly frequency, frequency_day must be 1-28"
                )
        
        # Calculate first due date
        start_date = data.start_date or datetime.now()
        next_due_date = None
        if data.is_recurring and data.frequency:
            next_due_date = calculate_next_due_date(
                data.frequency,
                data.frequency_day if data.frequency_day is not None else 1,
                start_date
            )
        else:
            next_due_date = data.due_date

        new_expense = Expense(
            user_id=current_user.id,
            title=data.title,
            amount=data.amount,
            category=data.category,
            is_recurring=data.is_recurring,
            is_fixed_amount=data.is_fixed_amount,
            frequency=data.frequency,
            frequency_day=data.frequency_day,
            last_paid_date=data.paid_date,
            next_due_date=next_due_date,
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
            "is_recurring": new_expense.is_recurring,
            "is_fixed_amount": new_expense.is_fixed_amount,
            "frequency": new_expense.frequency,
            "frequency_day": new_expense.frequency_day,
            "paid_date": new_expense.last_paid_date,
            "next_due_date": new_expense.next_due_date,
            "notes": new_expense.notes,
            "created_at": new_expense.created_at,
            "status": "saved"
        }    
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{expense_id}", response_model=dict)
async def update_expense(
    expense_id: str,
    update_data: ExpenseUpdateBase,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update an existing expense by type."""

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
        if getattr(update_data, "frequency", None) is not None:
            valid_frequencies = ["daily", "weekly", "bi-weekly", "monthly", "quarterly", "yearly"]
            if update_data.frequency not in valid_frequencies:
                raise HTTPException(status_code=400, detail=f"Frequency must be one of: {', '.join(valid_frequencies)}")
            expense.frequency = update_data.frequency
        if getattr(update_data, "frequency_day", None) is not None:
            expense.frequency_day = update_data.frequency_day
        if getattr(update_data, "due_date", None) is not None:
            expense.next_due_date = update_data.due_date

        db.add(expense)
        db.commit()
        db.refresh(expense)
        return {
            "id": str(expense.id),
            "type": "one_time",
            "title": expense.title,
            "amount": expense.amount,
            "category": expense.category,
            "paid_date": expense.last_paid_date,
            "notes": expense.notes,
            "created_at": expense.created_at,
            "status": "updated"
        }

    raise HTTPException(status_code=404, detail="Expense not found")


@router.delete("/{expense_id}", response_model=dict)
async def delete_expense(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete an existing expense by type, or auto-detect it."""

    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.user_id == current_user.id
    ).first()
    if expense:
        db.delete(expense)
        db.commit()
        return {"status": "deleted", "expense_id": expense_id}
    raise HTTPException(status_code=404, detail="Expense not found")


# @router.post("/parse")
# async def parse_expense(
#     user_input: str,
#     current_user: User = Depends(get_current_user),
#     db: Session = Depends(get_db),
#     ai_service: ExpenseCollector = Depends(get_ai_service)
# ):
#     """
#     Add expense from natural language input.
    
#     Args:
#         user_input: Voice transcription or text (Urdu or English)
    
#     Example input (Urdu):
#     "میں نے آج کھانے پر پانچ سو روپے خرچ کیے"
#     (I spent 500 rupees on food today)
#     """
    
#     try:
#         # Parse expense using AI
#         expense_data = await ai_service.parse_expense(
#             user_input=user_input,
#         )
        
#         if expense_data.expense_type == "one_time":
#             # Save as one-time expense
#             expense = Expense(
#                 user_id=current_user.id,
#                 title=expense_data.title,
#                 amount=expense_data.amount,
#                 category=expense_data.category,
#                 paid_date=datetime.now()
#             )
#             db.add(expense)
#             db.commit()
            
#             return {
#                 "id": str(expense.id),
#                 "title": expense.title,
#                 "amount": expense.amount,
#                 "category": expense.category,
#                 "status": "saved"
#             }
        
#         elif expense_data.expense_type == "recurring":
#             # recurring_data should include frequency, frequency_day
#             recurring = RecurringExpense(
#                 user_id=current_user.id,
#                 title=expense_data.title,
#                 amount=expense_data.amount,
#                 category=expense_data.category,
#                 frequency=expense_data.frequency,  # Parsed from input
#                 is_active=True
#             )
#             db.add(recurring)
#             db.commit()
            
#             return {
#                 "id": str(recurring.id),
#                 "type": "recurring",
#                 "title": recurring.title,
#                 "amount": recurring.amount,
#                 "next_due_date": recurring.next_due_date
#             }
        
#         elif expense_data.expense_type == "scheduled":
#             # scheduled_data should include due_date
#             scheduled = ScheduledExpense(
#                 user_id=current_user.id,
#                 title=expense_data.title,
#                 amount=expense_data.amount,
#                 category=expense_data.category,
#                 due_date=expense_data.due_date  # Parsed from input
#             )
#             db.add(scheduled)
#             db.commit()
            
#             return {
#                 "id": str(scheduled.id),
#                 "type": "scheduled",
#                 "title": scheduled.title,
#                 "amount": scheduled.amount,
#                 "due_date": scheduled.due_date
#             }
    
#     except Exception as e:
#         raise HTTPException(status_code=400, detail=str(e))


@router.get("/")
async def get_expenses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    category: Optional[str] = None,
    is_recurring: Optional[bool] = None,
):
    """Get user's expenses with optional filtering"""
    
    query = db.query(Expense).filter(Expense.user_id == current_user.id)
    
    if category:
        query = query.filter(Expense.category == category)
    if is_recurring is not None:
        query = query.filter(Expense.is_recurring == is_recurring)

    expenses = query.order_by(Expense.created_at.desc()).all()
    
    return expenses


@router.post("/{expense_id}/mark-paid")
async def mark_expense_paid(
    expense_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark recurring or scheduled expense as paid"""
    
    expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.user_id == current_user.id
    ).first()

    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")

    # Update last paid date and calculate next due date if recurring
    expense.last_paid_date = datetime.now()
    if expense.is_recurring and expense.frequency:
        expense.next_due_date = calculate_next_due_date(
            expense.frequency,
            expense.frequency_day if expense.frequency_day is not None else 1,
            expense.last_paid_date
        )
    db.add(expense)
    db.commit()

    return {"status": "marked_paid"}

