# services/expense_service.py - Business logic for expense operations

from sqlalchemy.orm import Session
from datetime import datetime, date, timezone
from typing import Optional, Dict, List
from pydantic import BaseModel
import json

from models.models import (
    Expense, RecurringExpense, ScheduledExpense, ExpenseRecord
)
from config import settings


class ExpenseData(BaseModel):
    """Parsed expense data from AI"""
    title: str
    amount: float
    category: str
    notes: Optional[str] = ""


class ExpenseService:
    """Service class for expense operations"""
    
    def __init__(self, db: Session):
        self.db = db
    
    # ==================== One-time Expenses ====================
    
    def create_one_time_expense(
        self,
        user_id: str,
        title: str,
        amount: float,
        category: str,
        notes: Optional[str] = None,
        paid_date: Optional[datetime] = None
    ) -> Expense:
        """
        Create a one-time expense
        
        Args:
            user_id: User ID
            title: Expense title
            amount: Amount in PKR
            category: Expense category
            notes: Optional notes
            paid_date: When the expense was paid (default: now)
        
        Returns:
            Created Expense object
        """
        
        if amount <= 0:
            raise ValueError("Amount must be greater than 0")
        
        if not category:
            raise ValueError("Category is required")
        
        if category not in settings.EXPENSE_CATEGORIES:
            raise ValueError(f"Invalid category. Valid categories: {', '.join(settings.EXPENSE_CATEGORIES)}")
        
        expense = Expense(
            user_id=user_id,
            title=title,
            amount=amount,
            category=category,
            description=notes,
            notes=notes,
            paid_date=paid_date or datetime.now()
        )
        
        self.db.add(expense)
        self.db.commit()
        self.db.refresh(expense)
        
        return expense
    
    def get_user_expenses(
        self,
        user_id: str,
        category: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        limit: int = 50,
        offset: int = 0
    ) -> tuple[List[Expense], int]:
        """
        Get user's one-time expenses with optional filtering
        
        Args:
            user_id: User ID
            category: Filter by category
            start_date: Filter by date range (from)
            end_date: Filter by date range (to)
            limit: Results per page
            offset: Pagination offset
        
        Returns:
            Tuple of (expenses list, total count)
        """
        
        query = self.db.query(Expense).filter(
            Expense.user_id == user_id,
        )
        
        if category:
            query = query.filter(Expense.category == category)
        
        if start_date:
            query = query.filter(Expense.created_at >= start_date)
        
        if end_date:
            query = query.filter(Expense.created_at <= end_date)
        
        total = query.count()
        
        expenses = query.order_by(Expense.created_at.desc()).limit(limit).offset(offset).all()
        
        return expenses, total
    
    def get_expense_by_id(self, user_id: str, expense_id: str) -> Optional[Expense]:
        """Get expense by ID (verify ownership)"""
        
        return self.db.query(Expense).filter(
            Expense.id == expense_id,
            Expense.user_id == user_id
        ).first()
    
    def update_expense(
        self,
        user_id: str,
        expense_id: str,
        **kwargs
    ) -> Optional[Expense]:
        """Update expense fields"""
        
        expense = self.get_expense_by_id(user_id, expense_id)
        
        if not expense:
            return None
        
        # Only update allowed fields
        allowed_fields = ["title", "amount", "category", "notes", "description"]
        
        for key, value in kwargs.items():
            if key in allowed_fields and value is not None:
                if key == "amount" and value <= 0:
                    raise ValueError("Amount must be greater than 0")
                
                if key == "category" and value not in settings.EXPENSE_CATEGORIES:
                    raise ValueError(f"Invalid category: {value}")
                
                setattr(expense, key, value)
        
        expense.updated_at = datetime.now()
        
        self.db.add(expense)
        self.db.commit()
        self.db.refresh(expense)
        
        return expense
    
    def delete_expense(self, user_id: str, expense_id: str) -> bool:
        """Delete an expense"""
        
        expense = self.get_expense_by_id(user_id, expense_id)
        
        if not expense:
            return False
        
        self.db.delete(expense)
        self.db.commit()
        
        return True
    
    # ==================== Analytics & Statistics ====================
    
    def get_expense_summary(
        self,
        user_id: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> Dict:
        """
        Get expense summary for a date range
        
        Args:
            user_id: User ID
            start_date: Start date (default: beginning of month)
            end_date: End date (default: today)
        
        Returns:
            Dictionary with summary stats
        """
        
        from datetime import timedelta
        from sqlalchemy import func
        
        if not start_date:
            # Default to beginning of current month
            today = date.today()
            start_date = date(today.year, today.month, 1)
        
        if not end_date:
            end_date = date.today()
        
        # Convert dates to datetime
        start_datetime = datetime.combine(start_date, datetime.min.time())
        end_datetime = datetime.combine(end_date, datetime.max.time())
        
        query = self.db.query(Expense).filter(
            Expense.user_id == user_id,
            Expense.created_at >= start_datetime,
            Expense.created_at <= end_datetime
        )
        
        # Total spent
        total_spent = self.db.query(func.sum(Expense.amount)).filter(
            Expense.user_id == user_id,
            Expense.created_at >= start_datetime,
            Expense.created_at <= end_datetime
        ).scalar() or 0.0
        
        # By category
        by_category = {}
        categories_query = self.db.query(
            Expense.category,
            func.sum(Expense.amount).label('total'),
            func.count(Expense.id).label('count')
        ).filter(
            Expense.user_id == user_id,
            Expense.created_at >= start_datetime,
            Expense.created_at <= end_datetime
        ).group_by(Expense.category).all()
        
        for category, total, count in categories_query:
            by_category[category] = {
                "total": float(total or 0),
                "count": int(count or 0)
            }
        
        # Calculate daily average
        days_in_range = (end_datetime.date() - start_date).days + 1
        average_daily = total_spent / days_in_range if days_in_range > 0 else 0
        
        return {
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "days": days_in_range
            },
            "total_spent": float(total_spent),
            "total_expenses": query.count(),
            "by_category": by_category,
            "average_daily_spending": float(average_daily)
        }
    
    def get_spending_trends(
        self,
        user_id: str,
        days: int = 30
    ) -> Dict:
        """
        Get spending trends over time
        
        Args:
            user_id: User ID
            days: Number of days to look back
        
        Returns:
            Dictionary with trend data
        """
        
        from datetime import timedelta
        from sqlalchemy import func
        
        start_date = datetime.now(timezone.utc) - timedelta(days=days)
        
        # Daily spending
        daily_data = self.db.query(
            func.date(Expense.created_at).label('date'),
            func.sum(Expense.amount).label('total')
        ).filter(
            Expense.user_id == user_id,
            Expense.created_at >= start_date
        ).group_by(
            func.date(Expense.created_at)
        ).order_by('date').all()
        
        trend_data = [
            {
                "date": str(date_val),
                "amount": float(total or 0)
            }
            for date_val, total in daily_data
        ]
        
        # Calculate statistics
        total_spent = sum(item["amount"] for item in trend_data)
        avg_daily = total_spent / len(trend_data) if trend_data else 0
        max_spent = max((item["amount"] for item in trend_data), default=0)
        min_spent = min((item["amount"] for item in trend_data), default=0)
        
        return {
            "period_days": days,
            "total_spent": float(total_spent),
            "average_daily": float(avg_daily),
            "max_daily_spending": float(max_spent),
            "min_daily_spending": float(min_spent),
            "trend_data": trend_data
        }
    
    def get_category_breakdown(
        self,
        user_id: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> Dict:
        """
        Get expense breakdown by category
        """
        
        from sqlalchemy import func
        
        if not start_date:
            today = date.today()
            start_date = date(today.year, today.month, 1)
        
        if not end_date:
            end_date = date.today()
        
        start_datetime = datetime.combine(start_date, datetime.min.time())
        end_datetime = datetime.combine(end_date, datetime.max.time())
        
        results = self.db.query(
            Expense.category,
            func.sum(Expense.amount).label('total'),
            func.count(Expense.id).label('count'),
            func.avg(Expense.amount).label('average')
        ).filter(
            Expense.user_id == user_id,
            Expense.created_at >= start_datetime,
            Expense.created_at <= end_datetime
        ).group_by(Expense.category).order_by('total').all()
        
        breakdown = {}
        total_all = 0
        
        for category, total, count, average in results:
            total = float(total or 0)
            breakdown[category] = {
                "total": total,
                "count": int(count or 0),
                "average": float(average or 0),
                "percentage": 0  # Will calculate after we have total
            }
            total_all += total
        
        # Calculate percentages
        for category in breakdown:
            if total_all > 0:
                breakdown[category]["percentage"] = round(
                    (breakdown[category]["total"] / total_all) * 100, 2
                )
        
        return {
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            },
            "total": float(total_all),
            "breakdown": breakdown
        }
    
    # ==================== Recurring Expenses Helper Methods ====================
    
    def get_due_recurring_expenses(
        self,
        user_id: str
    ) -> List[RecurringExpense]:
        """
        Get recurring expenses that are due today or overdue
        
        Returns:
            List of due recurring expenses
        """
        
        return self.db.query(RecurringExpense).filter(
            RecurringExpense.user_id == user_id,
            RecurringExpense.is_active == True,
            RecurringExpense.next_due_date <= datetime.now()
        ).all()
    
    # ==================== Scheduled Expenses Helper Methods ====================
    
    def get_due_scheduled_expenses(
        self,
        user_id: str
    ) -> List[ScheduledExpense]:
        """
        Get scheduled expenses that are due today
        
        Returns:
            List of scheduled expenses due today
        """
        
        today = date.today()
        
        return self.db.query(ScheduledExpense).filter(
            ScheduledExpense.user_id == user_id,
            ScheduledExpense.is_paid == False,
            ScheduledExpense.due_date <= today
        ).all()
    
    # ==================== Bulk Operations ====================
    
    def bulk_delete_expenses(
        self,
        user_id: str,
        expense_ids: List[str]
    ) -> int:
        """
        Delete multiple expenses at once
        
        Args:
            user_id: User ID
            expense_ids: List of expense IDs to delete
        
        Returns:
            Number of expenses deleted
        """
        
        deleted_count = self.db.query(Expense).filter(
            Expense.id.in_(expense_ids),
            Expense.user_id == user_id
        ).delete()
        
        self.db.commit()
        
        return deleted_count
    
    # ==================== Data Export ====================
    
    def export_expenses_as_csv(
        self,
        user_id: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> str:
        """
        Export expenses as CSV format
        
        Args:
            user_id: User ID
            start_date: Optional filter
            end_date: Optional filter
        
        Returns:
            CSV string
        """
        
        import csv
        import io
        
        expenses, _ = self.get_user_expenses(
            user_id,
            start_date=start_date,
            end_date=end_date,
            limit=10000
        )
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow([
            "ID", "Title", "Amount", "Category", "Type",
            "Date", "Notes"
        ])
        
        # Data rows
        for exp in expenses:
            writer.writerow([
                exp.id,
                exp.title,
                exp.amount,
                exp.category,
                exp.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                exp.notes or ""
            ])
        
        return output.getvalue()
    
    # ==================== Validation Helpers ====================
    
    def is_valid_category(self, category: str) -> bool:
        """Check if category is valid"""
        return category in settings.EXPENSE_CATEGORIES
    
    def get_valid_categories(self) -> List[str]:
        """Get list of valid categories"""
        return settings.EXPENSE_CATEGORIES
    
    def is_valid_frequency(self, frequency: str) -> bool:
        """Check if frequency is valid"""
        return frequency in settings.RECURRING_FREQUENCIES
    
    def get_valid_frequencies(self) -> List[str]:
        """Get list of valid frequencies"""
        return settings.RECURRING_FREQUENCIES
