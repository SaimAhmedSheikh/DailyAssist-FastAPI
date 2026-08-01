# config.py - Configuration Settings

import os
from dotenv import load_dotenv
from typing import List

load_dotenv()

# os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.getenv(
#     "GOOGLE_APPLICATION_CREDENTIALS", "secrets/serviceAccountKey.json"
# )

class Settings:
    # Application
    APP_NAME: str = "DailyAssist AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = os.getenv("DEBUG", "False") == "True"
    
    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://user:password@localhost:5432/dailyassist"
    )
    
    # JWT
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
    JWT_REFRESH_SECRET_KEY: str = os.getenv("JWT_REFRESH_SECRET_KEY", "your-secret-key-change-in-production")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24  # Access token valid for 24 hours
    JWT_REFRESH_EXPIRATION_DAYS: int = 30  # Refresh token valid for 30 days
    
    # DeepSeek
    DEEPSEEK_API_KEY=os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")   
    LLM_MODEL: str = os.getenv("LLM_MODEL", "deepseek-v4-flash")  # or claude-opus
    
    # Notifications
    NOTIFICATION_PROVIDER: str = os.getenv("NOTIFICATION_PROVIDER", "onesignal")  # onesignal or fcm
    ONESIGNAL_API_KEY: str = os.getenv("ONESIGNAL_API_KEY", "")
    ONESIGNAL_APP_ID: str = os.getenv("ONESIGNAL_APP_ID", "")
    FCM_SERVICE_ACCOUNT_JSON: str = os.getenv("FCM_SERVICE_ACCOUNT_JSON", "")
    
    # Scheduler
    SCHEDULER_TIMEZONE: str = os.getenv("TIMEZONE", "Asia/Karachi")
    SCHEDULER_CHECK_TIME: str = os.getenv("SCHEDULER_CHECK_TIME", "09:00")  # 9 AM
    
    # CORS
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8081",
        "http://localhost:19000",  # Expo development
        os.getenv("FRONTEND_URL", "http://localhost:3000"),
    ]
    
    # Language settings
    SUPPORTED_LANGUAGES: List[str] = ["en", "ur"]  # English and Urdu
    DEFAULT_LANGUAGE: str = "en"
    DEFAULT_CURRENCY: str = "PKR"
    
    # Expense categories
    EXPENSE_CATEGORIES: List[str] = [
        "Household",
        "Food / Grocery",
        "Education",
        "Healthcare",
        "Transportation",
        "Bills / Utilities",
        "Shopping",
        "Entertainment",
        "Personal Care",
        "Business / Work",
        "Family & Kids",
        "Travel & Vacation",
        "Gifts & Donations",
        "Pets",
        "Financial",
        "Miscellaneous",
    ]
    
    # Recurring frequencies
    RECURRING_FREQUENCIES: List[str] = [
        "daily",
        "weekly",
        "monthly",
        "quarterly",
        "yearly"
    ]
    
    # Rate limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_PERIOD: int = 3600  # seconds (1 hour)
    
    # File upload
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10MB
    
    # Email (optional - for expense reminders via email)
    SMTP_SERVER: str = os.getenv("SMTP_SERVER", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", 587))
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    
    # Redis (for caching)
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    REDIS_ENABLED: bool = os.getenv("REDIS_ENABLED", "False") == "True"

settings = Settings()

# Example .env file content:
"""
# Application
DEBUG=True
APP_NAME=DailyAssist AI

# Database
DATABASE_URL=postgresql://postgres:password@localhost:5432/dailyassist

# JWT
JWT_SECRET_KEY=your-super-secret-key-change-this-in-production

# OpenAI
OPENAI_API_KEY=sk-xxx...
LLM_MODEL=gpt-4-turbo

# Or use Claude (Anthropic)
LLM_MODEL=claude-opus

# Notifications
NOTIFICATION_PROVIDER=onesignal
ONESIGNAL_API_KEY=your_onesignal_api_key
ONESIGNAL_APP_ID=your_onesignal_app_id

# Scheduler
TIMEZONE=Asia/Karachi
SCHEDULER_CHECK_TIME=09:00

# Frontend
FRONTEND_URL=http://localhost:3000

# Redis (optional)
REDIS_ENABLED=True
REDIS_URL=redis://localhost:6379/0
"""
