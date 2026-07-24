from datetime import datetime, date, timezone
from sqlalchemy.orm import Session
from typing import List, Dict
import logging
import uuid
from datetime import datetime, date, timezone

from models.models import User, RecurringExpense, ScheduledExpense, ExpenseQuestion, ExpenseSession, ExpenseRecord
from config import settings
from services.agents.qa_agent import QuesAnsAgentService
from services.notification_service import NotificationService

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
                if question.expense_type == "recurring":
                    expense = self.db.query(RecurringExpense).filter(
                        RecurringExpense.id == question.expense_id
                    ).first()
                    
                    if expense:
                        # Calculate next due date
                        from routers.recurring import calculate_next_due_date
                        # Create expense record
                        expense_record = ExpenseRecord(
                            user_id=user_id,
                            recurring_expense_id=expense.id,
                            amount=amount_paid or expense.amount,
                            paid_date=datetime.now(timezone.utc)
                        )
                        expense.last_paid_date = datetime.now(timezone.utc)
                        expense.next_due_date = calculate_next_due_date(
                            expense.frequency,
                            expense.frequency_day,
                            expense.last_paid_date
                        )
                        self.db.add(expense_record)
                        self.db.add(expense)

                elif question.expense_type == "scheduled":
                    expense = self.db.query(ScheduledExpense).filter(
                        ScheduledExpense.id == question.expense_id
                    ).first()
                    
                    if expense:
                        expense.is_paid = True
                        expense.paid_date = datetime.now(timezone.utc)
                        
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
                session.status = "skipped"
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
        
        # Get pending recurring expenses
        pending_recurring = self._get_due_recurring_expenses(user.id)
        
        # Get pending scheduled expenses
        pending_scheduled = self._get_due_scheduled_expenses(user.id)
        
        # If no pending expenses, skip
        if not pending_recurring and not pending_scheduled:
            logger.info(f"No pending expenses for user {user.id}")
            return { "status": "no_pending_expenses" }
        
        logger.info(f"User {user.id} has {len(pending_recurring)} recurring and {len(pending_scheduled)} scheduled expenses")
        
        # Generate questions via LLM
        questions = await self._generate_questions_via_llm(
            user,
            pending_recurring,
            pending_scheduled,
            qa_agent
        )
        
        # Create session with questions
        session = await self._create_expense_session(
            user,
            questions,
            pending_recurring,
            pending_scheduled
        )
        
        # Send notification to user
        await self._send_expense_notification(
            user,
            pending_recurring,
            pending_scheduled,
            session
        )
        
        logger.info(f"Processed expenses for user {user.id}, created session {session.id}")

        return {"session_id": session.id, "status": "session_created", "total_questions": len(questions)}
    
    def _get_due_recurring_expenses(self, user_id: str) -> List[RecurringExpense]:
        """Get all recurring expenses that are due today"""
        
        today = date.today()
        
        recurring = self.db.query(RecurringExpense).filter(
            RecurringExpense.user_id == user_id,
            RecurringExpense.is_active == True,
            RecurringExpense.next_due_date <= today
        ).all()
        
        return recurring
    
    def _get_due_scheduled_expenses(self, user_id: str) -> List[ScheduledExpense]:
        """Get all scheduled expenses that are due today and not paid"""
        
        today = date.today()
        
        scheduled = self.db.query(ScheduledExpense).filter(
            ScheduledExpense.user_id == user_id,
            ScheduledExpense.is_paid == False,
            ScheduledExpense.due_date <= today
        ).all()
        
        return scheduled
    
    async def _generate_questions_via_llm(
        self,
        user: User,
        recurring_expenses: List[RecurringExpense],
        scheduled_expenses: List[ScheduledExpense],
        qa_agent: QuesAnsAgentService
    ) -> List[Dict]:
        """
        Generate user-friendly questions about pending expenses using LLM
        
        Args:
            user: User object
            recurring_expenses: List of due recurring expenses
            scheduled_expenses: List of due scheduled expenses
        
        Returns:
            List of questions with metadata
        """
        
        try:
            # Prepare context data for LLM
            context = self._prepare_expense_context(
                recurring_expenses,
                scheduled_expenses
            )
            
            # Call LLM service to generate questions
            questions = await qa_agent.generate_expense_questions(
                context=context,
                user_name=user.full_name or "User"
            )
            
            logger.info(f"Generated {len(questions)} questions for user {user.id}")
            
            return questions
        
        except Exception as e:
            logger.error(f"Error generating questions via LLM: {e}")
            # Fallback: generate basic questions without LLM
            return self._generate_fallback_questions(recurring_expenses, scheduled_expenses)
    
    def _prepare_expense_context(
        self,
        recurring_expenses: List[RecurringExpense],
        scheduled_expenses: List[ScheduledExpense]
    ) -> Dict:
        """
        Prepare expense data as context for LLM
        
        Returns dictionary with formatted expense information
        """
        
        context = {
            "recurring_expenses": [
                {
                    "id": exp.id,
                    "title": exp.title,
                    "amount": exp.amount,
                    "category": exp.category,
                    "frequency": exp.frequency,
                    "last_paid": exp.last_paid_date.isoformat() if exp.last_paid_date else None,
                    "next_due": exp.next_due_date.isoformat() if exp.next_due_date else None
                }
                for exp in recurring_expenses
            ],
            "scheduled_expenses": [
                {
                    "id": exp.id,
                    "title": exp.title,
                    "amount": exp.amount,
                    "category": exp.category,
                    "due_date": exp.due_date.isoformat(),
                    "notes": exp.notes
                }
                for exp in scheduled_expenses
            ],
        }
        
        return context
    
    def _generate_fallback_questions(
        self,
        recurring_expenses: List[RecurringExpense],
        scheduled_expenses: List[ScheduledExpense]
    ) -> List[Dict]:
        """
        Generate basic questions without LLM (fallback)
        
        Used if LLM service fails
        """
        
        questions = []
        
        # Questions for recurring expenses
        for expense in recurring_expenses:
            questions.append({
                "id": str(uuid.uuid4()),
                "expense_id": expense.id,
                "expense_type": "recurring",
                "question": f"Have you paid the {expense.title} bill (PKR {expense.amount})?",
                "amount": expense.amount,
                "category": expense.category,
                "order": len(questions),
                "is_answered": False
            })
        
        # Questions for scheduled expenses
        for expense in scheduled_expenses:
            questions.append({
                "id": str(uuid.uuid4()),
                "expense_id": expense.id,
                "expense_type": "scheduled",
                "question": f"Is the {expense.title} payment (PKR {expense.amount}) due today?",
                "amount": expense.amount,
                "category": expense.category,
                "order": len(questions),
                "is_answered": False
            })
        
        return questions
    
    async def _create_expense_session(
        self,
        user: User,
        questions: List[Dict],
        recurring_expenses: List[RecurringExpense],
        scheduled_expenses: List[ScheduledExpense]
    ) -> 'ExpenseSession':
        """
        Create an expense session with questions for the user
        
        Args:
            user: User object
            questions: List of generated questions
            recurring_expenses: Pending recurring expenses
            scheduled_expenses: Pending scheduled expenses
        
        Returns:
            Created ExpenseSession object
        """
        
        try:
            # Create session
            session = ExpenseSession(
                id=str(uuid.uuid4()),
                user_id=user.id,
                session_date=date.today(),
                status="active",  # active, completed, skipped
                total_questions=len(questions),
                answered_questions=0,
                total_pending_amount=sum(exp.amount for exp in recurring_expenses) + 
                                    sum(exp.amount for exp in scheduled_expenses),
                created_at=datetime.now(timezone.utc)
            )
            
            self.db.add(session)
            self.db.flush()  # Get session ID
            
            # Create questions for this session
            for question_data in questions:
                question = ExpenseQuestion(
                    id=question_data.get("id", str(uuid.uuid4())),
                    session_id=session.id,
                    user_id=user.id,
                    expense_id=question_data.get("expense_id"),
                    expense_type=question_data.get("expense_type"),
                    question_text=question_data.get("question"),
                    amount=question_data.get("amount"),
                    category=question_data.get("category"),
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
        recurring_expenses: List[RecurringExpense],
        scheduled_expenses: List[ScheduledExpense],
        session: 'ExpenseSession'
    ):
        """
        Send a single notification to user about pending expenses
        
        Args:
            user: User object
            recurring_expenses: Pending recurring expenses
            scheduled_expenses: Pending scheduled expenses
            session: Created expense session
        """
        
        if not user.push_notifications_enabled or not user.push_notification_token:
            logger.warning(f"Push notifications disabled for user {user.id}")
            return
        
        try:
            # Calculate totals
            total_recurring = sum(exp.amount for exp in recurring_expenses)
            total_scheduled = sum(exp.amount for exp in scheduled_expenses)
            total_amount = total_recurring + total_scheduled
            
            # Build notification title and body
            if recurring_expenses and scheduled_expenses:
                title = "💰 Pending Expenses Today"
                body = f"You have {len(recurring_expenses)} recurring and {len(scheduled_expenses)} scheduled expenses worth PKR {total_amount}. Tap to review."
            elif recurring_expenses:
                title = "📊 Recurring Bills Due"
                body = f"{len(recurring_expenses)} bill(s) due today - PKR {total_recurring}. Tap to pay."
            else:
                title = "📅 Scheduled Payment Due"
                body = f"{len(scheduled_expenses)} payment(s) due today - PKR {total_scheduled}. Tap to pay."
            
            # Send notification
            notification_service = NotificationService()
            await notification_service.send_notification(
                token=user.push_notification_token,
                title=title,
                body=body,
                data={
                    "type": "expense_session",
                    "session_id": str(session.id),
                    "recurring_count": len(recurring_expenses),
                    "scheduled_count": len(scheduled_expenses),
                    "total_amount": total_amount,
                    "action": "open_questions"
                }
            )
            
            logger.info(f"Sent notification to user {user.id}")
        
        except Exception as e:
            logger.error(f"Error sending notification to user {user.id}: {e}")
