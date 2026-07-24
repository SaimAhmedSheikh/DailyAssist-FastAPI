# models/expense.py - Database Models

from sqlalchemy import String, Integer, Float, DateTime, Boolean, ForeignKey, Date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import date, datetime
from typing import Optional, cast,Any
import uuid

from database import Base

class User(Base):
    """User model"""
    __tablename__ = "users"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    phone_number: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Preferences
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")  # 'en', 'ur'
    timezone: Mapped[str] = mapped_column(String(50), default="Asia/Karachi")
    
    # Notification settings
    push_notification_token: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    push_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    email_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Account status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    # Relationships
    expenses: Mapped[list["Expense"]] = relationship("Expense", back_populates="user", cascade="all, delete-orphan")
    recurring_expenses: Mapped[list["RecurringExpense"]] = relationship("RecurringExpense", back_populates="user", cascade="all, delete-orphan")
    scheduled_expenses: Mapped[list["ScheduledExpense"]] = relationship("ScheduledExpense", back_populates="user", cascade="all, delete-orphan")
    expense_records: Mapped[list["ExpenseRecord"]] = relationship("ExpenseRecord", back_populates="user", cascade="all, delete-orphan")
    notification_logs: Mapped[list["NotificationLog"]] = relationship("NotificationLog", back_populates="user", cascade="all, delete-orphan")
    expense_sessions = relationship("ExpenseSession", back_populates="user", cascade="all, delete-orphan")


    def __repr__(self):
        return f"<User(id={self.id}, email={self.email})>"


class Expense(Base):
    """One-time and historical expenses"""
    __tablename__ = "expenses"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
        
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    
    # Payment tracking
    paid_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    # Foreign key relationships
    user: Mapped[User] = relationship("User", back_populates="expenses")
    
    def __repr__(self):
        return f"<Expense(id={self.id}, title={self.title}, amount={self.amount})>"


class RecurringExpense(Base):
    """Recurring expenses (daily, weekly, monthly, yearly, etc.)"""
    __tablename__ = "recurring_expenses"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Frequency: 'daily', 'weekly', 'bi-weekly', 'monthly', 'quarterly', 'yearly'
    frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly", index=True)
    
    # For weekly: 0-6 (Monday-Sunday)
    # For monthly: 1-31 (day of month)
    frequency_day: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Tracking
    last_paid_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    next_due_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    # Relationships
    user: Mapped[User] = relationship("User", back_populates="recurring_expenses")
    expense_records: Mapped[list["ExpenseRecord"]] = relationship("ExpenseRecord", back_populates="recurring_expense", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<RecurringExpense(id={self.id}, title={self.title}, frequency={self.frequency})>"


class ScheduledExpense(Base):
    """Scheduled expenses with specific due date"""
    __tablename__ = "scheduled_expenses"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    
    # Due date
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    
    # Payment status
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    paid_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    notes: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
    
    # Relationships
    user: Mapped[User] = relationship("User", back_populates="scheduled_expenses")
    expense_records: Mapped[list["ExpenseRecord"]] = relationship("ExpenseRecord", back_populates="scheduled_expense", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<ScheduledExpense(id={self.id}, title={self.title}, due_date={self.due_date})>"


class ExpenseRecord(Base):
    """Individual payment records for recurring and scheduled expenses"""
    __tablename__ = "expense_records"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Link to parent expense
    recurring_expense_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("recurring_expenses.id", ondelete="CASCADE"), nullable=True)
    scheduled_expense_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("scheduled_expenses.id", ondelete="CASCADE"), nullable=True)
    
    # Payment details
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    paid_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    
    # Relationships
    user: Mapped[User] = relationship("User", back_populates="expense_records")
    recurring_expense: Mapped[Optional[RecurringExpense]] = relationship("RecurringExpense", back_populates="expense_records")
    scheduled_expense: Mapped[Optional[ScheduledExpense]] = relationship("ScheduledExpense", back_populates="expense_records")
    
    def __repr__(self):
        return f"<ExpenseRecord(id={self.id}, amount={self.amount})>"

class Budget(Base):
    """User budget for a specific category and frequency"""
    __tablename__ = "budgets"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # None means total budget across all categories
    frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly", index=True)  # 'daily', 'weekly', 'monthly', 'quarterly', 'yearly'
    
    # Relationships
    user: Mapped[User] = relationship("User")
    
    def __repr__(self):
        return f"<Budget(id={self.id}, amount={self.amount}, category={self.category}, frequency={self.frequency})>"

class NotificationLog(Base):
    """Log of sent notifications"""
    __tablename__ = "notification_logs"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # What was notified
    expense_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    expense_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # 'recurring' or 'scheduled'
    
    # Notification details
    notification_type: Mapped[str] = mapped_column(String(50), nullable=False)  # 'reminder', 'overdue', 'confirmation'
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    message: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    
    # Status
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False, index=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Relationships
    user: Mapped[User] = relationship("User", back_populates="notification_logs")
    
    def __repr__(self):
        return f"<NotificationLog(id={self.id}, user_id={self.user_id}, type={self.notification_type})>"


# Helper functions for calculating next due dates

def calculate_next_due_date_daily(from_date: datetime) -> datetime:
    """Calculate next due date for daily expenses"""
    from datetime import timedelta
    return from_date + timedelta(days=1)


def calculate_next_due_date_weekly(from_date: datetime, weekday: int) -> datetime:
    """Calculate next due date for weekly expenses"""
    from datetime import timedelta
    days_ahead = weekday - from_date.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    return from_date + timedelta(days=days_ahead)


def calculate_next_due_date_monthly(from_date: datetime, day_of_month: int) -> datetime:
    """Calculate next due date for monthly expenses"""
    from datetime import timedelta
    from dateutil.relativedelta import relativedelta
    
    next_month = from_date + relativedelta(months=1)
    next_date = next_month.replace(day=min(day_of_month, 28))  # Handle month-end
    
    return next_date


def calculate_next_due_date_yearly(from_date: datetime) -> datetime:
    """Calculate next due date for yearly expenses"""
    from dateutil.relativedelta import relativedelta
    return from_date + relativedelta(years=1)

# models/session.py - Expense session and question models

from sqlalchemy import Column, String, Integer, Float, DateTime, Boolean, ForeignKey, Text, Enum as SQLEnum
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime
import uuid
import enum


class ExpenseSessionStatus(str, enum.Enum):
    """Status of an expense session"""
    ACTIVE = "active"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class ExpenseSession(Base):
    """
    Represents a daily expense review session for a user
    
    A session contains multiple questions about pending expenses
    User answers questions, and expenses are marked as paid accordingly
    """
    __tablename__ = "expense_sessions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Session metadata
    session_date = Column(DateTime, nullable=False, index=True)
    status = Column(SQLEnum(ExpenseSessionStatus), default=ExpenseSessionStatus.ACTIVE, index=True)
    
    # Question tracking
    total_questions = Column(Integer, default=0)
    answered_questions = Column(Integer, default=0)
    
    # Amount tracking
    total_pending_amount = Column(Float, default=0.0)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    started_at = Column(DateTime, nullable=True)  # When user opened session
    completed_at = Column(DateTime, nullable=True)  # When user finished all questions
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="expense_sessions")
    questions = relationship("ExpenseQuestion", back_populates="session", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<ExpenseSession(id={self.id}, user_id={self.user_id}, status={self.status})>"
    
    @property
    def progress_percentage(self) -> int:
        """Calculate session progress as percentage"""
        # avoid mypy/SQLAlchemy ColumnElement truthiness issues by casting to int
        total = int(cast(int, self.total_questions) or 0)
        answered = int(cast(int, self.answered_questions) or 0)

        if total == 0:
            return 0
        return int((answered / total) * 100)
    
    @property
    def is_completed(self) -> bool:
        """Check if session is completed"""
        return cast(bool, self.status == ExpenseSessionStatus.COMPLETED or self.answered_questions == self.total_questions)


class ExpenseQuestion(Base):
    """
    Represents a question in an expense session
    
    Each question asks the user about a pending expense
    User can answer yes (will pay) or no (skip)
    """
    __tablename__ = "expense_questions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String(36), ForeignKey("expense_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Related expense
    expense_id = Column(String(36), nullable=False)  # ID of recurring or scheduled expense
    expense_type = Column(String(20), nullable=False)  # 'recurring' or 'scheduled'
    
    # Question content
    question_text = Column(Text, nullable=False)
    amount = Column(Float, nullable=False)
    category = Column(String(100), nullable=False)
    question_order = Column(Integer, nullable=False)  # Order in session
    
    # Answer tracking
    is_answered = Column(Boolean, default=False, index=True)
    user_answer = Column(Boolean, nullable=True)  # True = yes (will pay), False = no (skip)
    amount_paid = Column(Float, nullable=True)  # Actual amount paid (if different from bill)
    answer_notes = Column(Text, nullable=True)  # Additional notes
    answered_at = Column(DateTime, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    session = relationship("ExpenseSession", back_populates="questions")
    user = relationship("User")
    
    def __repr__(self):
        return f"<ExpenseQuestion(id={self.id}, question_order={self.question_order})>"
    
    @property
    def is_pending(self) -> bool:
        """Check if question is not yet answered"""
        return not bool(cast(Any, self.is_answered))
    
    @property
    def user_said_yes(self) -> bool:
        """Check if user answered yes"""
        return cast(Any, self.user_answer) is True
    
    @property
    def user_said_no(self) -> bool:
        """Check if user answered no"""
        return cast(Any, self.user_answer) is False