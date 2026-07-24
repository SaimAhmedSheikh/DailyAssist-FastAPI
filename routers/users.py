# routers/users.py - User profile and settings management

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timezone
from pydantic import BaseModel, EmailStr

from database import get_db
from models.models import User
from routers.auth import get_current_user

router = APIRouter(prefix="/api/users", tags=["users"])

# Pydantic schemas
class UserUpdateProfile(BaseModel):
    full_name: Optional[str] = None
    phone_number: Optional[str] = None
    preferred_language: Optional[str] = None
    timezone: Optional[str] = None

class NotificationSettings(BaseModel):
    push_notifications_enabled: bool
    email_notifications_enabled: bool

class NotificationTokenRequest(BaseModel):
    token: str
    platform: str  # 'ios' or 'android'

class UserStats(BaseModel):
    total_expenses: int
    total_spent: float
    recurring_expenses_count: int
    scheduled_expenses_count: int
    average_monthly_spending: float

class UserProfileResponse(BaseModel):
    id: str
    email: str
    full_name: Optional[str]
    phone_number: Optional[str]
    preferred_language: str
    timezone: str
    push_notifications_enabled: bool
    email_notifications_enabled: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


@router.get("/profile", response_model=UserProfileResponse)
async def get_user_profile(
    current_user: User = Depends(get_current_user)
):
    """
    Get current user's profile information
    """
    return current_user


@router.put("/profile", response_model=UserProfileResponse)
async def update_user_profile(
    profile_data: UserUpdateProfile,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update user profile information
    
    Args:
        full_name: User's full name
        phone_number: Phone number
        preferred_language: 'en' or 'ur'
        timezone: User's timezone (e.g., 'Asia/Karachi')
    """
    
    # Update only provided fields
    if profile_data.full_name is not None:
        current_user.full_name = profile_data.full_name
    
    if profile_data.phone_number is not None:
        current_user.phone_number = profile_data.phone_number
    
    if profile_data.preferred_language is not None:
        if profile_data.preferred_language not in ["en", "ur"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Supported languages: en, ur"
            )
        current_user.preferred_language = profile_data.preferred_language
    
    if profile_data.timezone is not None:
        current_user.timezone = profile_data.timezone
    
    current_user.updated_at = datetime.now(timezone.utc)
    
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    
    return current_user


@router.get("/settings/notifications", response_model=NotificationSettings)
async def get_notification_settings(
    current_user: User = Depends(get_current_user)
):
    """
    Get user's notification preferences
    """
    return {
        "push_notifications_enabled": current_user.push_notifications_enabled,
        "email_notifications_enabled": current_user.email_notifications_enabled
    }


@router.put("/settings/notifications", response_model=NotificationSettings)
async def update_notification_settings(
    settings: NotificationSettings,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update user's notification preferences
    
    Args:
        push_notifications_enabled: Enable/disable push notifications
        email_notifications_enabled: Enable/disable email notifications
    """
    
    current_user.push_notifications_enabled = settings.push_notifications_enabled
    current_user.email_notifications_enabled = settings.email_notifications_enabled
    current_user.updated_at = datetime.now(timezone.utc)
    
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    
    return {
        "push_notifications_enabled": current_user.push_notifications_enabled,
        "email_notifications_enabled": current_user.email_notifications_enabled
    }


@router.post("/notification-token")
async def register_notification_token(
    token_request: NotificationTokenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Register device push notification token
    
    Called when app starts or user enables notifications
    
    Args:
        token: Push notification token from OneSignal/FCM
        platform: 'ios' or 'android'
    """
    
    if not token_request.token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token cannot be empty"
        )
    
    if token_request.platform not in ["ios", "android"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Platform must be 'ios' or 'android'"
        )
    
    # Store token (for OneSignal/FCM, store the user_id as external_id)
    current_user.push_notification_token = token_request.token
    current_user.updated_at = datetime.now(timezone.utc)
    
    db.add(current_user)
    db.commit()
    
    return {
        "status": "success",
        "message": f"Notification token registered for {token_request.platform}",
        "token_type": token_request.platform
    }


@router.post("/verify-email")
async def send_verification_email(
    current_user: User = Depends(get_current_user)
):
    """
    Send email verification link (placeholder)
    
    TODO: Implement actual email sending
    """
    
    if current_user.is_verified:
        return {
            "status": "success",
            "message": "Email already verified"
        }
    
    # TODO: Generate verification token and send email
    # For now, just return success
    
    return {
        "status": "success",
        "message": f"Verification email sent to {current_user.email}"
    }


@router.post("/verify-email/{token}")
async def verify_email_token(
    token: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Verify email with token from email link
    """
    
    # TODO: Verify token from email
    # For now, just mark as verified
    
    current_user.is_verified = True
    current_user.updated_at = datetime.now(timezone.utc)
    
    db.add(current_user)
    db.commit()
    
    return {
        "status": "success",
        "message": "Email verified successfully"
    }


@router.get("/stats", response_model=UserStats)
async def get_user_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get user's expense statistics
    """
    
    from models.models import Expense, RecurringExpense, ScheduledExpense
    from sqlalchemy import func
    from datetime import timedelta
    
    # Total expenses count
    total_expenses = db.query(func.count(Expense.id)).filter(
        Expense.user_id == current_user.id
    ).scalar() or 0
    
    # Total amount spent (one-time expenses only, not recurring/scheduled)
    total_spent = db.query(func.sum(Expense.amount)).filter(
        Expense.user_id == current_user.id,
    ).scalar() or 0.0
    
    # Recurring expenses count
    recurring_count = db.query(func.count(RecurringExpense.id)).filter(
        RecurringExpense.user_id == current_user.id,
        RecurringExpense.is_active == True
    ).scalar() or 0
    
    # Scheduled expenses count
    scheduled_count = db.query(func.count(ScheduledExpense.id)).filter(
        ScheduledExpense.user_id == current_user.id,
        ScheduledExpense.is_paid == False
    ).scalar() or 0
    
    # Average monthly spending (last 30 days)
    thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
    monthly_spending = db.query(func.sum(Expense.amount)).filter(
        Expense.user_id == current_user.id,
        Expense.created_at >= thirty_days_ago,
    ).scalar() or 0.0
    
    average_monthly = monthly_spending / 30
    
    return {
        "total_expenses": int(total_expenses),
        "total_spent": float(total_spent),
        "recurring_expenses_count": int(recurring_count),
        "scheduled_expenses_count": int(scheduled_count),
        "average_monthly_spending": float(average_monthly)
    }


@router.delete("/account")
async def delete_account(
    password: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete user account and all associated data
    
    CAUTION: This is irreversible!
    """
    
    from routers.auth import verify_password
    
    # Verify password for security
    if not verify_password(password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid password. Account deletion cancelled."
        )
    
    # Delete user (cascade deletes all expenses via foreign key)
    db.delete(current_user)
    db.commit()
    
    return {
        "status": "success",
        "message": "Account and all associated data deleted successfully"
    }


@router.get("/preferences")
async def get_user_preferences(
    current_user: User = Depends(get_current_user)
):
    """
    Get all user preferences in one call
    """
    
    return {
        "language": current_user.preferred_language,
        "timezone": current_user.timezone,
        "push_notifications": current_user.push_notifications_enabled,
        "email_notifications": current_user.email_notifications_enabled,
        "verified": current_user.is_verified
    }


@router.post("/export-data")
async def export_user_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate a downloadable CSV with all user data (GDPR compliance)
    
    Returns a download link or could return the CSV directly
    """
    
    from models.models import Expense, RecurringExpense, ScheduledExpense
    import csv
    import io
    from datetime import datetime
    
    # This is a placeholder - actual implementation would generate real CSV
    
    return {
        "status": "success",
        "message": "Data export requested. Check your email for download link.",
        "request_time": datetime.now(timezone.utc),
        "data_includes": [
            "User profile",
            "All expenses",
            "Recurring expenses",
            "Scheduled expenses",
            "Notification logs"
        ]
    }


@router.get("/activity-log")
async def get_activity_log(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 50,
    offset: int = 0
):
    """
    Get user's activity log (login history, expense additions, etc.)
    
    Placeholder for future implementation
    """
    
    return {
        "total": 0,
        "limit": limit,
        "offset": offset,
        "activities": []
    }
