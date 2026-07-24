"""
Expense Tracker Conversational Agent — full LangGraph wiring.

Flow:
  greet_and_ask
      -> receive_expense (interrupt)
      -> extract_info (LLM)
      -> [conditional] ask_amount (if amount missing, loop back to receive_expense)
      -> [conditional] ask_frequency | ask_due_date | save_to_db
      -> save_to_db
      -> END

Uses LangGraph's `interrupt()` + `Command(resume=...)` pattern so each turn
maps cleanly onto a stateless HTTP request in FastAPI. The Postgres
checkpointer persists graph state between calls, keyed by thread_id
(= your session_id).
"""

import json
import os
import re
import tempfile
from datetime import datetime, date, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional, TypedDict

from fastapi import UploadFile

from config import settings
from database import SessionLocal
from models.models import Expense, RecurringExpense, ScheduledExpense
from services.agents.expense_collector import ExpenseCollector, get_expense_collector_agent

try:
    from langchain_openai import ChatOpenAI
    from pydantic import SecretStr
except ImportError:  # pragma: no cover - optional dependency guard
    ChatOpenAI = None
    SecretStr = None

from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langchain_core.runnables import RunnableConfig

from langgraph.checkpoint.postgres import PostgresSaver

# ---------------------------------------------------------------------------
# 1. State
# ---------------------------------------------------------------------------

class ExpenseType(str, Enum):
    ONE_TIME = "one_time"
    RECURRING = "recurring"
    SCHEDULED = "scheduled"


class Frequency(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class GraphState(TypedDict, total=False):
    user_id: str
    raw_text: Optional[str]
    title: Optional[str]     
    amount: Optional[float]
    category: Optional[str]
    budget: Optional[float]
    budget_frequency: Optional[str]
    expense_type: Optional[str]
    frequency: Optional[str]
    frequency_day: Optional[int]
    start_date: Optional[str]
    due_date: Optional[str]
    notes: Optional[str]
    missing_fields: Optional[list[str]]  # for validation
    retries: int                     # guards against infinite reprompt loops
    last_bot_message: str            # what to show the user after this turn
    possible_answers: Optional[list[str]]  # for UI buttons, if any
    started: bool
    done: bool


# ---------------------------------------------------------------------------
# 2. Nodes
# ---------------------------------------------------------------------------

greet_and_ask_questions = [
    "Hi. Did you have any new expenses today?",
    "Hello, Sir! Any purchases or expenses to record?",
    "Hi there! Have any new expenses to log?",
    "Hi! What expenses should I save for you today?",
    "Any expenses you'd like to record? You can type or speak.",
    "Great to see you back! What did you spend on today?",
    "Hello, Sir! Tell me about today's expenses.",
    "Hi there! Anything to add to your expense tracker?",
    "Let's log today's spending. What did you spend on?",
    "Hi! What would you like to log today?",
    "Hi there! Have any expenses to track?",
    "Hi! Anything new to add to your expenses?",
    "Ready to log today's expenses? Type or speak.",
]
follow_up_questions = [
    "Anything more to add to your expense tracker?",
    "Have any other expenses to track?",
    "Anything new to add to your spending record?",
    "Any other expenses you'd like to record?",
    "Anything else you'd like to record?",
    "Anything else to add to your expense tracker?",
]

def greet_and_ask(state: GraphState) -> GraphState:
    flow_started = state.get("started", False)
    random_question = "Did you have any new expenses today?" 
    if not flow_started:
        random_question = greet_and_ask_questions[datetime.now().second % len(greet_and_ask_questions)]
        return {
            **state,
            "last_bot_message": random_question,
            "started": True,
            "retries": 0,
            "done": False
        }
    else: 
        random_question = follow_up_questions[datetime.now().second % len(follow_up_questions)]
        return {
            **state,
            "last_bot_message": random_question,
            "raw_text": None,  # reset for next turn
            "title": None,  # reset for next turn     
            "amount": None,  # reset for next turn
            "category": None,  # reset for next turn
            "expense_type": None,  # reset for next turn
            "frequency": None,  # reset for next turn
            "frequency_day": None,  # reset for next turn
            "start_date": None,  # reset for next turn
            "due_date": None,  # reset for next turn
            "notes": None,  # reset for next turn
            "possible_answers": None,  # reset for next turn
            "retries": 0,
            "done": False,
        }

def receive_expense(state: GraphState) -> GraphState:
    """
    Pauses the graph. The FastAPI layer resumes it with
    Command(resume=<transcribed_text>) once the next message arrives.
    """
    user_reply = interrupt({"prompt": state.get("last_bot_message", "")})
    return {**state, "raw_text": user_reply}


async def extract_info(state: GraphState) -> GraphState:
    expense_collector = get_expense_collector_agent()

    raw_text = state.get("raw_text", "")

    if not raw_text:
        return {**state, "last_bot_message": "I didn't catch that. Could you repeat?"}

    parsed = await expense_collector.parse_expense(raw_text)

    if not parsed:
        return {**state, "last_bot_message": "Error parsing user response. Plz try again."}

    updatedGraphState: GraphState = {**state}
    if parsed.title is not None and parsed.title.strip() != "":
        updatedGraphState["title"] = parsed.title
    if parsed.amount is not None and parsed.amount > 0.0:
        updatedGraphState["amount"] = parsed.amount
    if parsed.category is not None and parsed.category.strip() != "":
        updatedGraphState["category"] = parsed.category
    expense_type = parsed.expense_type
    if expense_type is not None and expense_type.strip() != "":
        updatedGraphState["expense_type"] = expense_type
    if expense_type == 'recurring' and parsed.frequency is not None and parsed.frequency.strip() != "":
        updatedGraphState["frequency"] = parsed.frequency
    if expense_type == 'recurring' and parsed.frequency_day > 0:
        updatedGraphState["frequency_day"] = parsed.frequency_day
    if expense_type == 'scheduled' and parsed.due_date is not None and parsed.due_date.strip() != "":
        updatedGraphState["due_date"] = parsed.due_date
    if parsed.notes is not None and parsed.notes.strip() != "":
        updatedGraphState["notes"] = parsed.notes
    return updatedGraphState

def validate_information(state: GraphState) -> GraphState:
    """
    Validates the extracted information and identifies any missing fields.
    """
    missing_fields = []
    if not state.get("title"):
        missing_fields.append("title")
    if not state.get("amount"):
        missing_fields.append("amount")
    if not state.get("expense_type"):
        missing_fields.append("expense_type")
    
    # Additional checks based on expense type
    expense_type = state.get("expense_type")
    if expense_type == 'recurring':
        if not state.get("frequency"):
            missing_fields.append("frequency")
        if not state.get("frequency_day"):
            missing_fields.append("frequency_day")
    elif expense_type == 'scheduled':
        if not state.get("due_date"):
            missing_fields.append("due_date")
    else:
        category = state.get("category")
        if category:
            is_budget_set = check_for_budget(category)
            if not is_budget_set:
                missing_fields.append("budget")
                missing_fields.append("budget_frequency")


    return {**state, "missing_fields": missing_fields}

def route_after_extraction(state: GraphState) -> str:
    missing = state.get("missing_fields", []) or []
    if missing and len(missing) == 0:
        return "save_to_db"

    for field in missing:
        if field == "title":
            return "give_up"  # title is essential, if missing, give up
        elif field == "amount":
            return "ask_amount"
        elif field == "expense_type":
            return "save_to_db"  # essential field, if missing, we can still save to db with default type
        elif field == "frequency":
            return "ask_frequency"
        elif field == "frequency_day":
            return "ask_frequency_day"
        elif field == "due_date":
            return "ask_due_date"
        elif field == "budget":
            return "ask_budget"
        elif field == "budget_frequency":
            return "ask_budget_frequency"

    return "save_to_db"
    
def ask_amount(state: GraphState) -> GraphState:
    return {
        **state,
        "last_bot_message": "I couldn't catch the amount — how much was it?",
    }
async def receive_amount(state: GraphState) -> GraphState:
    reply = interrupt({"prompt": state.get("last_bot_message", "")})
    expense_collector = get_expense_collector_agent()
    parsed_amount = await expense_collector.parse_amount(reply)
    return {**state, "amount": parsed_amount}

def ask_frequency(state: GraphState) -> GraphState:
    return {"last_bot_message": "How often does it repeat?", "possible_answers": [value for value in settings.RECURRING_FREQUENCIES]}
def receive_frequency(state: GraphState) -> GraphState:
    reply = interrupt({"prompt": state.get("last_bot_message", "")})
    normalized = reply.strip().lower()
    for freq in settings.RECURRING_FREQUENCIES:
        if freq in normalized:
            return {**state,"frequency": freq}
    return {**state,"frequency": 'monthly'}  # sensible default, avoids a dead end

def ask_frequency_day(state: GraphState) -> GraphState:
    frequncy = state.get("frequency")
    if frequncy is None:
        raise ValueError("frequency is required to ask for frequency day")
    if frequncy == 'weekly':
        return {"last_bot_message": "On which day of the week does it repeat?", "possible_answers": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
    return {"last_bot_message": "On which day of the month does it repeat?", "possible_answers": []}

def receive_frequency_day(state: GraphState) -> GraphState:
    reply = interrupt({"prompt": state.get("last_bot_message", "")})
    normalized = reply.strip().lower()
    for day in range(1, 30):
        if str(day) in normalized:
            return {**state, "frequency_day": day}
    return {**state, "frequency_day": 1}  # sensible default, avoids a dead end


def ask_due_date(state: GraphState) -> GraphState:
    return {**state, "last_bot_message": "Plz let me know what's the due date of this expense?"}

async def receive_due_date(state: GraphState) -> GraphState:
    reply = interrupt({"prompt": state.get("last_bot_message", "")})
        
    expense_collector = get_expense_collector_agent()

    parsed = await expense_collector.parse_date(reply)

    if(not parsed or not re.match(r"\d{4}-\d{2}-\d{2}", parsed)):
        raise ValueError(f"Invalid parsed date: {parsed}, expected YYYY-MM-DD")
    return {**state, "due_date": parsed}

def check_for_budget(category: str) -> bool:
    """
    Checks if a budget is set for the given category.
    Returns True if a budget exists, False otherwise.
    """
    from models.models import Budget
    with SessionLocal() as db:
        budget = db.query(Budget).filter(Budget.category == category).first()
        return budget is not None

def ask_budget(state: GraphState) -> GraphState:
    return {
        **state,
        "last_bot_message": f"Would you like to set a budget for {state.get('category', 'this category')}? If yes, please specify the amount and period of this budget.",
    }
async def receive_budget(state: GraphState) -> GraphState:
    reply = interrupt({"prompt": state.get("last_bot_message", "")})
    from services.agents.budget_collector import get_budget_collector_agent
    budget_collector = get_budget_collector_agent()
    parsed_budget = await budget_collector.parse_budget(reply)
    return {**state, "budget": parsed_budget.amount, "budget_frequency": parsed_budget.frequency}

def ask_budget_frequency(state: GraphState) -> GraphState:
    return {"last_bot_message": "Set the period for this budget (Select one option)", "possible_answers": [value for value in settings.RECURRING_FREQUENCIES]}


def receive_budget_frequency(state: GraphState) -> GraphState:
    reply = interrupt({"prompt": state.get("last_bot_message", "")})
    normalized = reply.strip().lower()
    for freq in settings.RECURRING_FREQUENCIES:
        if freq in normalized:
            return {**state,"budget_frequency": freq}
    return {**state,"budget_frequency": 'monthly'}  # sensible default, avoids a dead end

def save_to_db(state: GraphState) -> GraphState:
    user_id = state.get("user_id")
    amount = state.get("amount")
    expense_type = state.get("expense_type")

    if not user_id or amount is None:
        raise ValueError("user_id and amount are required to save an expense")

    title = state.get("title")
    category = state.get("category")
    notes = state.get("notes") or ""

    with SessionLocal() as db:
        if expense_type == 'recurring':
            frequency = state.get("frequency") or ""
            frequency_day=state.get("frequency_day", 1) or 1
            recurring = RecurringExpense(
                user_id=user_id,
                title=title,
                amount=amount,
                category=category,
                frequency=frequency,
                frequency_day=frequency_day,
                next_due_date=_next_run_from_frequency(frequency, frequency_day),
                is_active=True,
            )
            db.add(recurring)
        elif expense_type == 'scheduled':
            due_date_value = state.get("due_date")
            if isinstance(due_date_value, str):
                due_date = date.fromisoformat(due_date_value)
            else:
                raise ValueError(f"Invalid due_date: {due_date_value}, expected YYYY-MM-DD string")
            scheduled = ScheduledExpense(
                user_id=user_id,
                title=title,
                amount=amount,
                category=category,
                due_date=due_date,
                notes=notes,
            )
            db.add(scheduled)
        else:
            expense = Expense(
                user_id=user_id,
                title=title,
                amount=amount,
                category=category,
                notes=notes,
                paid_date=datetime.now(),
            )
            db.add(expense)

        ## Save budget if provided
        budget = state.get("budget")
        budget_frequency = state.get("budget_frequency")
        if budget is not None and budget_frequency is not None:
            # Save budget to database
            from models.models import Budget
            budget_entry = Budget(
                user_id=user_id,
                category=category,
                amount=budget,
                frequency=budget_frequency,
            )
            db.add(budget_entry)

        db.commit()

    return {
        "last_bot_message": "Saved",
        "done": False,
    }

def give_up(state: GraphState) -> GraphState:
    return {
        **state,
        "last_bot_message": "",
        "done": True,
    }

def _next_run_from_frequency(frequency: str, frequency_day: int = 1) -> datetime:
    from dateutil.relativedelta import relativedelta
    now = datetime.now(timezone.utc)
    if frequency not in ["daily", "weekly", "monthly", "yearly"]:
        raise ValueError(f"Invalid frequency: {frequency}")
    frequency_day = max(1, min(frequency_day, 28))  # constrain to valid day of month
    print(f"Calculating next run for frequency: {frequency}, frequency_day: {frequency_day}, now: {now}")
    if frequency == "weekly" and (frequency_day >= 1 and frequency_day <= 7):
        return now + relativedelta(weeks=1, weekday=frequency_day-1)  # weekday=0 is Monday
    elif frequency == "monthly" and (frequency_day >= 1 and frequency_day <= 28):
        return now + relativedelta(months=1, day=frequency_day)
    elif frequency == "yearly" and (frequency_day >= 1 and frequency_day <= 28):
        return now + relativedelta(years=1, month=now.month, day=frequency_day)
    elif frequency == "daily":
        return now + relativedelta(days=1)
    return now + relativedelta(days=1)  # fallback to daily if frequency is invalid

# ---------------------------------------------------------------------------
# 5. Build the graph
# ---------------------------------------------------------------------------

def build_graph(checkpointer):
    if StateGraph is None:
        raise RuntimeError("langgraph is not installed")

    graph = StateGraph(GraphState)

    graph.add_node("greet_and_ask", greet_and_ask)
    graph.add_node("receive_expense", receive_expense)
    graph.add_node("extract_info", extract_info)
    graph.add_node("validate_information", validate_information)
    graph.add_node("ask_amount", ask_amount)
    graph.add_node("receive_amount", receive_amount)
    graph.add_node("ask_frequency", ask_frequency)
    graph.add_node("receive_frequency", receive_frequency)
    graph.add_node("ask_frequency_day", ask_frequency_day)
    graph.add_node("receive_frequency_day", receive_frequency_day)
    graph.add_node("ask_due_date", ask_due_date)
    graph.add_node("ask_budget", ask_budget)
    graph.add_node("receive_budget", receive_budget)
    graph.add_node("ask_budget_frequency", ask_budget_frequency)
    graph.add_node("receive_budget_frequency", receive_budget_frequency)

    graph.add_node("receive_due_date", receive_due_date)
    graph.add_node("save_to_db", save_to_db)
    graph.add_node("give_up", give_up)

    graph.add_edge(START, "greet_and_ask")
    graph.add_edge("greet_and_ask", "receive_expense")
    graph.add_edge("receive_expense", "extract_info")
    graph.add_edge("extract_info", "validate_information")

    graph.add_conditional_edges(
        "validate_information",
        route_after_extraction,
        {   "ask_amount": "ask_amount", 
            "ask_frequency": "ask_frequency",
            "ask_due_date": "ask_due_date",
            "ask_budget": "ask_budget",
            "ask_budget_frequency": "ask_budget_frequency",
            "save_to_db": "save_to_db",
            "give_up": "give_up"
        },
    )

    # missing amount -> reprompt -> loop back through receive_expense/extract_info
    graph.add_edge("ask_amount", "receive_amount")
    graph.add_edge("receive_amount", "validate_information")

    graph.add_edge("ask_frequency", "receive_frequency")
    graph.add_edge("receive_frequency", "ask_frequency_day")
    graph.add_edge("ask_frequency_day", "receive_frequency_day")
    graph.add_edge("receive_frequency_day", "validate_information")

    graph.add_edge("ask_due_date", "receive_due_date")
    graph.add_edge("receive_due_date", "validate_information")

    graph.add_edge("ask_budget", "receive_budget")
    graph.add_edge("receive_budget", "validate_information")

    graph.add_edge("ask_budget_frequency", "receive_budget_frequency")
    graph.add_edge("receive_budget_frequency", "validate_information")

    graph.add_edge("save_to_db", "greet_and_ask")
    graph.add_edge("give_up", END)

    return graph.compile(checkpointer=checkpointer, debug=True)