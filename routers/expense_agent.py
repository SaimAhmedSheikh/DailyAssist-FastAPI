from fastapi import APIRouter, HTTPException, Depends, Request
from langgraph.types import Command
from sqlalchemy.orm import Session
from routers.auth import get_db
from typing import Optional
import uuid
from datetime import datetime
from services.agents.models import ExpenseWithBudget, ExpenseAgentContext
from utils.next_due_date import next_due_date as calculate_next_due_date
from pydantic import BaseModel
from models.models import User
from routers.auth import get_current_user
from services.agents.expense_collector_agent import agent, SessionTurn
    
from langchain_core.runnables import RunnableConfig
from models.models import Expense

class StartSessionRequest(BaseModel):
    message: str

class ContinueSessionRequest(BaseModel):
    answer: str

class AgentTurnResponse(BaseModel):
    thread_id: str
    expenses: Optional[list[ExpenseWithBudget]] = None
    type: str  # "question" | "session_complete"
    question: Optional[str] = None
    # expense: Optional[dict] = None

router = APIRouter(prefix="/api/expenses/agent", tags=["expense-agent"])


def _config(chat_id: str, user_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": chat_id, "user_id": user_id}}


def _parse_result(result: dict, chat_id: str) -> AgentTurnResponse:
    if "__interrupt__" in result:
        question = result["__interrupt__"][0].value["question"]
        return AgentTurnResponse(thread_id=chat_id, type="question", question=question)

    structured: SessionTurn|None = result.get("structured_response")
    expenses = result.get("collected_expenses", [])

    if structured is None:
        # Model stopped without going through ask_user AND without confirming completion.
        # Something went wrong — don't silently tell the client the session is done.
        raise HTTPException(
            status_code=502,
            detail="Agent stopped unexpectedly without completing or asking a question.",
        )

    return AgentTurnResponse(thread_id=chat_id, type="session_complete", expenses=expenses)


@router.post("/chat", response_model=AgentTurnResponse)
async def start_session(
    request: Request,
    payload: StartSessionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    chat_id = str(uuid.uuid4())
    try:
        user_timezone = current_user.timezone if current_user and current_user.timezone else "UTC"

        result = await request.app.state.expense_agent.ainvoke(
            {"messages": [{"role": "user", "content": payload.message}]},
            config=_config(chat_id, current_user.id),
            context=ExpenseAgentContext(user_id=current_user.id, user_timezone=user_timezone),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent invocation failed: {e}")

    return _parse_result(result, chat_id)


@router.post("/chat/{chat_id}", response_model=AgentTurnResponse)
async def continue_session(
    request: Request,
    chat_id: str, 
    payload: ContinueSessionRequest, 
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)):
    # optional: verify thread_id exists / belongs to the requesting user before resuming
    try:
        user_timezone = current_user.timezone if current_user and current_user.timezone else "UTC"

        result = await request.app.state.expense_agent.ainvoke(
            Command(resume=payload.answer),
            config=_config(chat_id, current_user.id),
            context=ExpenseAgentContext(user_id=current_user.id, user_timezone=user_timezone),

        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent resume failed: {e}")

    parsed =  _parse_result(result, chat_id)
    expenses = parsed.expenses
    if expenses:
        for expense in expenses:
            start_date = datetime.now()
            next_due_date = None
            if expense.is_recurring and expense.frequency:
                next_due_date = calculate_next_due_date(
                    expense.frequency,
                    expense.frequency_day if expense.frequency_day is not None else 1,
                    start_date
                )
            else:
                next_due_date = expense.due_date
            new_expense = Expense(
            user_id=current_user.id,
            title=expense.title,
            amount=expense.amount,
            category=expense.category,
            is_recurring=expense.is_recurring,
            is_fixed_amount=expense.is_fixed_amount,
            frequency=expense.frequency,
            frequency_day=expense.frequency_day,
            last_paid_date=expense.paid_date,
            next_due_date=next_due_date,
            notes=expense.notes
        )
        
            db.add(new_expense)

            budget_amount = expense.budget_amount
            budget_frequency = expense.budget_frequency
            if budget_amount is not None and budget_frequency is not None:
                # Save budget_amount to database
                from models.models import Budget
                budget_entry = Budget(
                    user_id=current_user.id,
                    category=expense.category,
                    amount=budget_amount,
                    frequency=budget_frequency,
                )
                db.add(budget_entry)
            db.commit()
            db.refresh(new_expense)

    return parsed


