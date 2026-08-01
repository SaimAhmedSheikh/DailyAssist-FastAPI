# routers/sessions.py - API endpoints for expense sessions and questions

from fastapi import APIRouter, Depends, HTTPException, status
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select
from datetime import date,timezone
from pydantic import BaseModel
from datetime import datetime, date, timezone
from database import get_db
from models.models import User, ExpenseSession, ExpenseQuestion, ExpenseSessionStatus
from routers.auth import get_current_user
from services.session_service import SessionManager
from services.agents.qa_agent import (
    QuesAnsAgentService,
    AnswerQuestion,
    get_qa_agent_service,
)

router = APIRouter(prefix="/api/sessions", tags=["expense-sessions"])


# ==================== Pydantic Schemas ====================

class QuestionResponse(BaseModel):
    id: str
    question_text: str
    amount: float
    category: str
    question_order: int
    is_answered: bool
    user_answer: Optional[bool]
    
    class Config:
        from_attributes = True


class SessionResponse(BaseModel):
    id: str
    session_date: str
    status: str
    total_questions: int
    answered_questions: int
    progress_percentage: int
    total_pending_amount: float
    created_at: str
    
    class Config:
        from_attributes = True


class SessionWithQuestionsResponse(BaseModel):
    session: SessionResponse
    questions: List[QuestionResponse]


# class AnswerQuestion(BaseModel):
#     question_id: str
#     question_text: str
#     answer_text: str

class AnswerQuestionRequest(BaseModel):
    answers: List[AnswerQuestion]

# ==================== Routes ====================

@router.post("/pending-expenses")
async def create_session(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    qa_agent: QuesAnsAgentService = Depends(get_qa_agent_service)
):
    """
    Mark session as started (when user opens it)
    """
    session_manager = SessionManager(db)

    response = await session_manager.process_user_expenses(current_user, qa_agent=qa_agent)
        
    return response


@router.get("/{session_id}", response_model=Optional[SessionWithQuestionsResponse])
async def get_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get active session for current user (if any)
    
    Returns the current session with all questions
    """
    
    session_manager = SessionManager(db)

    session = db.query(ExpenseSession).filter(
        ExpenseSession.id == session_id,
        ExpenseSession.user_id == current_user.id
    ).first()
    
    if not session:
        return None
    
    questions = session_manager.get_session_questions(session_id)
    
    return {
        "session": {
            "id": session.id,
            "session_date": session.session_date.isoformat(),
            "status": session.status.value,
            "total_questions": session.total_questions,
            "answered_questions": session.answered_questions,
            "progress_percentage": session.progress_percentage,
            "total_pending_amount": session.total_pending_amount,
            "created_at": session.created_at.isoformat(),
        },
        "questions": [
            {
                "id": q.id,
                "question_text": q.question_text,
                "amount": q.amount,
                "category": q.category,
                "question_order": q.question_order,
                "is_answered": q.is_answered,
                "user_answer": q.user_answer
            }
            for q in questions
        ]
    }


@router.post("/{session_id}/start")
async def start_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Mark session as started (when user opens it)
    """
        
    session = db.query(ExpenseSession).filter(
        ExpenseSession.id == session_id,
        ExpenseSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    db.query(ExpenseSession).filter(ExpenseSession.id == session_id).update(
        {ExpenseSession.started_at: datetime.now(timezone.utc)}
    )
    
    return {"status": "started", "session_id": session_id}


@router.post("/{session_id}/answers")
async def answer_question(
    session_id: str,
    answer_data: AnswerQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    qa_agent_service: QuesAnsAgentService = Depends(get_qa_agent_service)
):
    """
    Answers to all questions in the session
    
    Args:
        session_id: Session ID
        answer_data: Question answer with optional notes
    """
    
    answers = answer_data.answers

    parsed_answers = await qa_agent_service.parse_answers(answers)

    session_manager = SessionManager(db)
    results = []
    for parsed_answer in parsed_answers:
        result = await session_manager.answer_question(
            user_id=current_user.id,
            session_id=session_id,
            question_id=parsed_answer["question_id"],
            answer=parsed_answer["answer"],
            amount_paid=parsed_answer["amount_paid"],
            paid_date=parsed_answer["paid_date"],
            notes=parsed_answer["notes"]
        )
        results.append(result)
    
    # Update session
    session = db.query(ExpenseSession).filter(
        ExpenseSession.id == session_id
    ).update({
        ExpenseSession.status: ExpenseSessionStatus.COMPLETED,
        ExpenseSession.completed_at: datetime.now(timezone.utc)
    })

    return {
        "session_id": session_id,
        "results": results,
        "success": True
    }


@router.get("/{session_id}/progress")
async def get_session_progress(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get current session progress
    """

    result = db.execute(
        select(ExpenseSession)
        .where(
            ExpenseSession.id == session_id,
            ExpenseSession.user_id == current_user.id
        )
        .order_by(ExpenseSession.created_at.desc())
        .limit(1)
        )
    session = result.scalar_one_or_none()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return {
        "session_id": session.id,
        "status": session.status.value,
        "total_questions": session.total_questions,
        "answered_questions": session.answered_questions,
        "progress_percentage": session.progress_percentage,
        "is_completed": session.is_completed,
        "total_pending_amount": session.total_pending_amount,
        "created_at": session.created_at.isoformat(),
        "completed_at": session.completed_at.isoformat() if session.completed_at else None
    }


@router.get("/{session_id}/questions")
async def get_session_questions(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    answered_only: bool = False
):
    """
    Get all questions in a session
    
    Args:
        session_id: Session ID
        answered_only: If True, return only answered questions
    """
    
    session = db.query(ExpenseSession).filter(
        ExpenseSession.id == session_id,
        ExpenseSession.user_id == current_user.id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    query = db.query(ExpenseQuestion).filter(
        ExpenseQuestion.session_id == session_id
    )
    
    if answered_only:
        query = query.filter(ExpenseQuestion.is_answered == True)
    
    questions = query.order_by(ExpenseQuestion.question_order).all()
    
    return {
        "session_id": session_id,
        "total": len(questions),
        "questions": [
            {
                "id": q.id,
                "order": q.question_order,
                "question_text": q.question_text,
                "amount": q.amount,
                "category": q.category,
                "is_answered": q.is_answered,
                "user_answer": q.user_answer,
                "answer_notes": q.answer_notes
            }
            for q in questions
        ]
    }


@router.post("/{session_id}/skip")
async def skip_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Skip/close a session without answering all questions
    """
    
    session_manager = SessionManager(db)
    result = session_manager.skip_session(session_id)
    
    return result


@router.get("/history")
async def get_session_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    days: int = 30,
    limit: int = 10
):
    """
    Get past sessions for current user
    
    Args:
        days: How many days back to look
        limit: Maximum sessions to return
    """
    
    from datetime import datetime, timedelta
    
    start_date = datetime.utcnow() - timedelta(days=days)
    
    sessions = db.query(ExpenseSession).filter(
        ExpenseSession.user_id == current_user.id,
        ExpenseSession.created_at >= start_date,
        ExpenseSession.status != ExpenseSessionStatus.ACTIVE
    ).order_by(ExpenseSession.session_date.desc()).limit(limit).all()
    
    return {
        "total": len(sessions),
        "sessions": [
            {
                "id": s.id,
                "session_date": s.session_date.isoformat(),
                "status": s.status.value,
                "total_questions": s.total_questions,
                "answered_questions": s.answered_questions,
                "progress_percentage": s.progress_percentage,
                "total_pending_amount": s.total_pending_amount,
                "created_at": s.created_at.isoformat(),
                "completed_at": s.completed_at.isoformat() if s.completed_at else None
            }
            for s in sessions
        ]
    }


@router.get("/today/summary")
async def get_today_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get summary of today's expenses and session
    """
    
    today = date.today()
    
    session = db.query(ExpenseSession).filter(
        ExpenseSession.user_id == current_user.id,
        ExpenseSession.session_date == today
    ).first()
    
    if not session:
        return {
            "has_session": False,
            "message": "No expense session for today"
        }
    
    # Count paid vs unpaid
    questions = db.query(ExpenseQuestion).filter(
        ExpenseQuestion.session_id == session.id
    ).all()
    
    paid_count = sum(1 for q in questions if q.user_answer == True)
    unpaid_count = sum(1 for q in questions if q.user_answer == False)
    pending_count = sum(1 for q in questions if not q.is_answered)
    
    total_paid = sum(q.amount for q in questions if q.user_answer == True)
    total_unpaid = sum(q.amount for q in questions if q.user_answer == False)
    
    return {
        "has_session": True,
        "session_id": session.id,
        "status": session.status.value,
        "total_questions": session.total_questions,
        "paid": {
            "count": paid_count,
            "amount": total_paid
        },
        "unpaid": {
            "count": unpaid_count,
            "amount": total_unpaid
        },
        "pending": pending_count,
        "progress_percentage": session.progress_percentage
    }