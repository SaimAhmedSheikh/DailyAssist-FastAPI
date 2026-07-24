# services/scheduler_service.py - Daily scheduler job with AI-generated questions

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session
from typing import List, Dict
import logging
import pytz

from models.models import User, RecurringExpense, ScheduledExpense, ExpenseQuestion, ExpenseSession, ExpenseRecord
from config import settings
from services.session_service import SessionManager
from services.agents.qa_agent import QuesAnsAgentService

logger = logging.getLogger(__name__)


class SchedulerService:
    """
    Daily scheduler service that:
    1. Queries pending expenses for each user
    2. Generates AI questions about those expenses
    3. Creates expense sessions with questions
    4. Sends notifications to users
    """
    
    def __init__(self, db: Session, session_service: SessionManager, qa_agent: QuesAnsAgentService):
        self.scheduler = BackgroundScheduler()
        self.db = db
        self.session_service = session_service
        self.qa_agent = qa_agent
    
    def start(self):
        """Start the scheduler"""
        try:
            # Run daily at 9:00 AM in user's timezone
            # For simplicity, we'll run at 5:00 AM UTC and handle timezone in check_due_expenses
            self.scheduler.add_job(
                self._run_check_sync,  # New wrapper method
                CronTrigger(hour=2, minute=1, timezone=pytz.FixedOffset(5*60)),  # UTC+5:00 for Pakistan Standard Time
                id="daily_expense_check",
                name="Daily expense check and question generation",
                timezone="UTC+5:00"
            )
            self.scheduler.start()
            logger.info("Scheduler started successfully")
        except Exception as e:
            logger.error(f"Error starting scheduler: {e}")
            raise

    def _run_check_sync(self):
        """Synchronous wrapper to run async job"""
        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        loop.run_until_complete(self.check_and_process_due_expenses())

    async def check_and_process_due_expenses(self):
        """
        Main scheduler job that:
        1. Fetches all active users
        2. For each user, gets pending expenses
        3. Generates questions via LLM
        4. Creates session with questions
        5. Sends notification
        """
        
        try:
            logger.info("Starting daily expense check and processing...")
            
            # Get all active users
            users = self.db.query(User).filter(User.is_active == True).all()
            
            logger.info(f"Processing {len(users)} active users")
            
            for user in users:
                try:
                    await self.session_service.process_user_expenses(user, qa_agent=self.qa_agent)
                except Exception as e:
                    logger.error(f"Error processing expenses for user {user.id}: {e}")
                    continue
            
            logger.info("Daily expense processing completed")
        
        except Exception as e:
            logger.error(f"Error in check_and_process_due_expenses: {e}")
    
    
    def stop(self):
        """Stop the scheduler"""
        try:
            self.scheduler.shutdown()
            logger.info("Scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping scheduler: {e}")
    
    def is_running(self) -> bool:
        """Check if scheduler is running"""
        return self.scheduler.running