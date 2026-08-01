from datetime import datetime, date, timezone
from sqlalchemy.orm import Session
from typing import List, Dict
import logging
import uuid
from datetime import datetime, date, timezone

from models.models import Expense, User, ExpenseQuestion, ExpenseSession, ExpenseSessionStatus
from config import settings
from services.agents.qa_agent import QuesAnsAgentService
from services.notification_service import NotificationService
from utils.next_due_date import next_due_date
from utils.resolve_date import diff_days

import json
logger = logging.getLogger(__name__)



# API Functions for session management
class SessionManager:
    """Manage expense sessions and question answering"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_active_session(self, user_id: str) -> 'ExpenseSession|None':
        """
        Get active session for user (if any)
        
        Returns None if no active session
        """
        
        session = self.db.query(ExpenseSession).filter(
            ExpenseSession.user_id == user_id,
            ExpenseSession.session_date == date.today(),
            ExpenseSession.status == "active"
        ).first()
        
        return session
    
    def get_session_questions(self, session_id: str) -> List[ExpenseQuestion]:
        """
        Get all questions for a session
        Ordered by question_order
        """
        
        questions = self.db.query(ExpenseQuestion).filter(
            ExpenseQuestion.session_id == session_id
        ).order_by(ExpenseQuestion.question_order).all()
        
        return questions
    

    async def answer_question(
        self,
        user_id: str,
        session_id: str,
        question_id: str,
        answer: bool,
        amount_paid: float | None = None,
        paid_date: str | None = None,
        notes: str | None = None,
    ) -> Dict:
        """
        Record answer to a question and optionally mark expense as paid
        
        Args:
            user_id: User ID
            session_id: Session ID
            question_id: Question ID
            answer: User's answer (True for yes, False for no)
            amount_paid: Optional amount actually paid (if different from bill)
            notes: Optional notes
        
        Returns:
            Result with status and updated session info
        """
        
        try:
            # Get question
            question = self.db.query(ExpenseQuestion).filter(
                ExpenseQuestion.id == question_id,
                ExpenseQuestion.user_id == user_id
            ).first()
            
            if not question:
                return {"status": "error", "message": "Question not found"}
            
            # Update question
            question.is_answered = True
            question.user_answer = answer
            question.amount_paid = amount_paid
            question.answer_notes = notes
            question.answered_at = datetime.now(timezone.utc)
            
            # If user answered "yes", mark expense as paid
            if answer:
                expense = self.db.query(Expense).filter(
                    Expense.id == question.expense_id
                ).first()
                
                if expense:
                    # Create expense record
                    last_paid_date = datetime.fromisoformat(paid_date) if paid_date else datetime.now(timezone.utc)
                    if expense.is_recurring and expense.frequency:
                        expense.next_due_date = next_due_date(
                            expense.frequency,
                            expense.frequency_day if expense.frequency_day else 1,
                            last_paid_date
                        )
                    else:
                        expense.next_due_date = None  # For single/non-recurring expenses
                    expense.last_paid_date = last_paid_date
                    self.db.add(expense)

            return {
                "id": question.id,
                "text": question.question_text,
                "user_answer": question.user_answer,
                "expense_marked_paid": answer,
            }
        
        except Exception as e:
            logger.error(f"Error answering question: {e}")
            self.db.rollback()
            return {"status": "error", "message": str(e)}
    
    def get_session_progress(self, session_id: str) -> Dict:
        """Get session progress"""
        
        session = self.db.query(ExpenseSession).filter(
            ExpenseSession.id == session_id
        ).first()
        
        if not session:
            return {"error": "Session not found"}
        
        progress = {
            "session_id": session.id,
            "status": session.status,
            "total_questions": session.total_questions,
            "answered_questions": session.answered_questions,
            "total_pending_amount": session.total_pending_amount,
            "created_at": session.created_at,
            "completed_at": session.completed_at
        }
        
        return progress
    
    def skip_session(self, session_id: str) -> Dict:
        """Skip/close a session"""
        
        try:
            session = self.db.query(ExpenseSession).filter(
                ExpenseSession.id == session_id
            ).first()
            
            if session:
                session.status = ExpenseSessionStatus.SKIPPED
                self.db.commit()
                
                return {"status": "success", "message": "Session skipped"}
            
            return {"status": "error", "message": "Session not found"}
        
        except Exception as e:
            logger.error(f"Error skipping session: {e}")
            return {"status": "error", "message": str(e)}

    # ==================== Generate Quastions for Pending Expenses (Recurring/Scheduled)  ====================

    async def process_user_expenses(self, user: User, qa_agent: QuesAnsAgentService):
        """
        Process expenses for a single user:
        1. Get pending expenses
        2. Generate questions
        3. Create session
        4. Send notification
        """
        
        # Get pending expenses
        pending_expenses = self._get_due_expenses(user.id)
                
        # If no pending expenses, skip
        if not pending_expenses:
            logger.info(f"No pending expenses for user {user.id}")
            return { "status": "no_pending_expenses" }
        
        logger.info(f"User {user.id} has {len(pending_expenses)} pending expenses")
        
        # Generate questions via LLM
        questions = await self._generate_questions_via_llm(
            user,
            pending_expenses,
            qa_agent
        )
        
        # Create session with questions
        session = await self._create_expense_session(
            user,
            questions,
            pending_expenses,
        )
        
        # Send notification to user
        await self._send_expense_notification(
            user,
            expenses=pending_expenses,
            session=session
        )
        
        logger.info(f"Processed expenses for user {user.id}, created session {session.id}")

        return {"session_id": session.id, "status": "session_created", "total_questions": len(questions)}
    
    def _get_due_expenses(self, user_id: str) -> List[Expense]:
        """Get all expenses that are due today"""
        
        today = date.today()
        
        expenses = self.db.query(Expense).filter(
            Expense.user_id == user_id,
            Expense.next_due_date >= today,
            Expense.frequency != 'daily'  # Exclude daily expenses
        ).order_by(Expense.next_due_date).all()

        # Filter out expenses that have a difference less than 10 days from today 
        expenses = [exp for exp in expenses if exp.next_due_date and diff_days(exp.next_due_date.isoformat(), today.isoformat()) <= 10]
        
        return expenses
        
    async def _generate_questions_via_llm(
        self,
        user: User,
        expenses: List[Expense],
        qa_agent: QuesAnsAgentService
    ) -> List[Dict]:
        """
        Generate user-friendly questions about pending expenses using LLM
        
        Args:
            user: User object
            expenses: List of due expenses
        
        Returns:
            List of questions with metadata
        """
        
        try:
            # Prepare context data for LLM
            context = self._prepare_expense_context(expenses)
            
            # Call LLM service to generate questions
            questions = await qa_agent.generate_expense_questions(
                context=json.dumps(context),
                user_name=user.full_name or "User"
            )
            
            logger.info(f"Generated {len(questions)} questions for user {user.id}")
            
            return questions
        
        except Exception as e:
            logger.error(f"Error generating questions via LLM: {e}")
            # Fallback: generate basic questions without LLM
            return [
                {
                    "id": str(uuid.uuid4()),
                    "expense_id": exp.id,
                    "question": f"Do you want to pay {exp.title} of amount PKR {exp.amount}?",
                    "order": idx
                }
                for idx, exp in enumerate(expenses)
            ]
    
    def _prepare_expense_context(
        self,
        expenses: List[Expense]
    ) -> Dict:
        """
        Prepare expense data as context for LLM
        
        Returns dictionary with formatted expense information
        """
        
        context = {
            "expenses": [
                {
                    "id": exp.id,
                    "title": exp.title,
                    "amount": exp.amount,
                    "frequency": exp.frequency,
                    "is_recurring": exp.is_recurring,
                    "is_fixed_amount": exp.is_fixed_amount,
                    "last_paid": exp.last_paid_date.isoformat() if exp.last_paid_date else None,
                    "next_due": exp.next_due_date.isoformat() if exp.next_due_date else None,
                }
                for exp in expenses
            ],
        }
        
        return context
    
    async def _create_expense_session(
        self,
        user: User,
        questions: List[Dict],
        expenses: List[Expense]
    ) -> 'ExpenseSession':
        """
        Create an expense session with questions for the user
        
        Args:
            user: User object
            questions: List of generated questions
            expenses: Pending expenses
        
        Returns:
            Created ExpenseSession object
        """
        
        try:
            # Create session
            session = ExpenseSession(
                id=str(uuid.uuid4()),
                user_id=user.id,
                session_date=date.today(),
                status=ExpenseSessionStatus.ACTIVE,  # active, completed, skipped
                total_questions=len(questions),
                answered_questions=0,
                total_pending_amount=sum(exp.amount for exp in expenses),
                created_at=datetime.now(timezone.utc)
            )
            
            self.db.add(session)
            self.db.flush()  # Get session ID
            
            # Create questions for this session
            for question_data in questions:
                expense_id = question_data.get("expense_id")
                expense = next((exp for exp in expenses if exp.id == expense_id), None)
                if not expense:
                    logger.warning(f"Expense with ID {expense_id} not found for question: {question_data.get('question')}")
                    continue
                question = ExpenseQuestion(
                    id=str(uuid.uuid4()),
                    session_id=session.id,
                    user_id=user.id,
                    expense_id=question_data.get("expense_id"),
                    category=expense.category if expense else "Miscellaneous",
                    amount=expense.amount if expense else 0,
                    question_text=question_data.get("question"),
                    question_order=question_data.get("order", 0),
                    is_answered=False,
                    created_at=datetime.now(timezone.utc)
                )
                self.db.add(question)
            
            self.db.commit()
            self.db.refresh(session)
            
            logger.info(f"Created session {session.id} with {len(questions)} questions")
            
            return session
        
        except Exception as e:
            logger.error(f"Error creating expense session: {e}")
            self.db.rollback()
            raise

    async def _send_expense_notification(
        self,
        user: User,
        expenses: List[Expense],
        session: 'ExpenseSession'
    ):  
        """
        Send a single notification to user about pending expenses
        
        Args:
            user: User object
            expenses: List of pending expenses
            session: Created expense session
        """
        
        if not user.push_notifications_enabled or not user.push_notification_token:
            logger.warning(f"Push notifications disabled for user {user.id}")
            return
        
        try:
            # Calculate totals
            total_amount = session.total_pending_amount
            
            # Build notification title and body
            if expenses:
                title = "💰 Pending Expenses Today"
                body = f"You have {session.total_questions} pending expenses worth PKR {total_amount}. Tap to review."
            else:
                title = "📅 No Pending Expenses"
                body = "You have no pending expenses today."
            
            # Send notification
            notification_service = NotificationService()
            await notification_service.send_notification(
                token=user.push_notification_token,
                title=title,
                body=body,
                data={
                    "type": "expense_session",
                    "session_id": str(session.id),
                    "expense_count": len(expenses),
                    "total_amount": total_amount,
                    "action": "open_questions"
                }
            )
            
            logger.info(f"Sent notification to user {user.id}")
        
        except Exception as e:
            logger.error(f"Error sending notification to user {user.id}: {e}")
