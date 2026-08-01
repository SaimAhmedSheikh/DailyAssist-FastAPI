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
from typing import Any, Optional, TypedDict, Sequence

from fastapi import UploadFile

from config import settings
from database import SessionLocal
from models.models import Expense
from services.agents.expense_collector import ExpenseCollector, ExpenseData as CollectorExpenseData, ExpenseWithBudget, get_expense_collector_agent
from utils.next_due_date import next_due_date as calculate_next_due_date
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

class ExpenseData(TypedDict, total=False):
    title: Optional[str]
    amount: Optional[float]
    category: Optional[str]
    is_recurring: Optional[bool]
    frequency: Optional[str]
    frequency_day: Optional[int]
    is_fixed_amount: Optional[bool]
    due_date: Optional[str]
    budget_amount: Optional[float]
    budget_frequency: Optional[str]
    notes: Optional[str]
class Question(TypedDict):
    field: str
    question: str
class Answer(TypedDict):
    field: str
    question: str
    answer: str

class GraphState(TypedDict, total=False):
    user_id: str
    raw_text: Optional[str]
    expense_data: Optional[ExpenseData]
    missing_fields: Optional[list[str]]  # for validation
    questions: Optional[list[Question]]  # for tracking which question was asked
    answers: Optional[list[Answer]]  # for tracking user's answers
    question_to_ask: Optional[Question]  # for tracking which question is being asked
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

## ------------------ Node Functions ------------------- ##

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
            "expense_data": None,  # reset for next turn
            "missing_fields": None,  # reset for next turn
            "questions": None,  # reset for next turn
            "answers": None,  # reset for next turn
            "question_to_ask": None,  # reset for next turn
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

    return _populate_graph_state_from_parsed(state, parsed)

def validate_information(state: GraphState) -> GraphState:
    """
    Validates the extracted information and identifies any missing fields.
    """
    retries = state.get("retries", 0) or 0
    if retries >= 1:
        return {**state, "last_bot_message": "Too many retries. Let's start over.", "missing_fields": None}

    missing_fields = []
    expense_data = state.get("expense_data", {}) or {}
    title = expense_data.get("title") or ""
    amount = expense_data.get("amount") or 0.0
    is_recurring = expense_data.get("is_recurring")
    is_fixed_amount = expense_data.get("is_fixed_amount")
    frequency = expense_data.get("frequency")
    frequency_day = expense_data.get("frequency_day")
    if title.strip() == "":
        missing_fields.append("title")
    if is_recurring is None:
        missing_fields.append("is_recurring")

    if is_recurring and is_recurring is True:
        if is_fixed_amount is None:
            missing_fields.append("is_fixed_amount")
        if is_fixed_amount is True and amount == 0.0:
            missing_fields.append("amount")
        if frequency is None or frequency.strip() == "":
            missing_fields.append("frequency")
        if frequency_day is None or frequency_day <= 0:
            missing_fields.append("frequency_day")
    else:
        if amount == 0.0:
            missing_fields.append("amount")

    category = expense_data.get("category")
    if category:
        is_budget_set = _check_for_budget(category)
        if not is_budget_set:
            missing_fields.append("budget_amount")
            missing_fields.append("budget_frequency")


    return {**state, "missing_fields": missing_fields}

def route_after_extraction(state: GraphState) -> str:
    missing = state.get("missing_fields", []) or []    
    missing_count = len(missing)
    if missing_count == 0:
        return "save_to_db"

    for field in missing:
        if field == "title":
            return "give_up"  # title is essential, if missing, give up
        else:
            return "generate_questions"  # for missing fields, generate questions

    return "save_to_db"

async def generate_questions(state: GraphState) -> GraphState:
    """
    Generates user-friendly questions for any missing fields.
    """
    missing_fields = state.get("missing_fields", []) or []

    expense_collector = get_expense_collector_agent()

    try:
        questions = await expense_collector.generate_questions(missing_fields)
        retries = state.get("retries", 0) or 0
        return {**state, 
                "last_bot_message": "New questions generated.", 
                "questions": questions, 
                "retries": retries + 1
            }
    except Exception as e:
        return {**state, 
                "last_bot_message": f"Error generating questions: {str(e)}",         
                "retries": state.get("retries", 0) + 1
}

def ask_question(state: GraphState) -> GraphState:
    questions = state.get("questions", []) 
    question = questions[0] if questions and len(questions) > 0 else None
    field = question.get("field") if question else ""
    possible_answers = []
    if field == "expense_type":
        possible_answers = [e.value for e in ExpenseType]
    elif field == "frequency":
        possible_answers = [f.value for f in Frequency]
    elif field == "budget_frequency":
        possible_answers = [f.value for f in Frequency]

    return {
        **state,
        "question_to_ask": question,
        "last_bot_message": question.get("question") if question else "No question.",
        "possible_answers": possible_answers,
    }

async def receive_answer(state: GraphState) -> GraphState:
    reply = interrupt({"prompt": state.get("last_bot_message", "")})
    questions = state.get("questions", [])
    question = state.get("question_to_ask", {}) or None
    if not question:
        return {**state, "last_bot_message": "No question to answer."}
    field = question.get("field", "")
    answers = state.get("answers", []) or []
    answers.append({"field": field, "question": question.get("question", ""), "answer": reply})
    questions = questions[1:] if questions else None  # remove the answered question
    return {**state, "questions": questions, "answers": answers, "question_to_ask": None, "last_bot_message": f"Received answer for {field}: {reply}"}

def are_all_questions_answered(state: GraphState) -> str:
    questions = state.get("questions", []) or []
    if len(questions) == 0:
        return 'Yes'
    else:
        return 'No'

async def parse_answers(state: GraphState) -> GraphState:
    """
    Parses answers for the previously generated questions.
    """
    expense_collector = get_expense_collector_agent()

    try:
        answers = state.get("answers", []) or []
        context = json.dumps(state.get("expense_data", {}) or {})

        parsed = await expense_collector.parse_answers(answers, context)

        print(f"# -------Parsed answers ------------")
        print(parsed)
        if not parsed:
            return {**state, "last_bot_message": "Error parsing user response. Plz try again."}

        return {**_populate_graph_state_from_parsed(state, parsed), "last_bot_message": "Parsed answers successfully."}

    except Exception as e:
        return {**state, "last_bot_message": f"Error parsing answers: {str(e)}"}

def save_to_db(state: GraphState) -> GraphState:
    user_id = state.get("user_id")
    expense_data = state.get("expense_data", {}) or {}
    amount = expense_data.get("amount")

    if not user_id or amount is None:
        raise ValueError("user_id and amount are required to save an expense")

    title = expense_data.get("title")
    category = expense_data.get("category")
    notes = expense_data.get("notes") or ""
    is_recurring = expense_data.get("is_recurring") or False
    is_fixed_amount = expense_data.get("is_fixed_amount") or True
    frequency = expense_data.get("frequency")
    frequency_day = expense_data.get("frequency_day")

    # Validate frequency
    next_due_date = None
    if is_recurring and frequency and frequency.strip() != "" and frequency_day is not None:
        next_due_date = calculate_next_due_date(
            frequency,
            frequency_day
        )
    else:
        next_due_date = expense_data.get("due_date")

    with SessionLocal() as db:
        new_expense = Expense(
            user_id=user_id,
            title=title,
            amount=amount,
            category=category,
            is_recurring=is_recurring,
            is_fixed_amount=is_fixed_amount,
            frequency=frequency,
            frequency_day=frequency_day,
            last_paid_date=None,
            next_due_date=next_due_date,
            notes=notes
        )
        db.add(new_expense)

        ## Save budget_amount if provided
        budget_amount = state.get("budget_amount")
        budget_frequency = state.get("budget_frequency")
        if budget_amount is not None and budget_frequency is not None:
            # Save budget_amount to database
            from models.models import Budget
            budget_entry = Budget(
                user_id=user_id,
                category=category,
                amount=budget_amount,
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

## ------------------ helper functions ------------------- ##

def _populate_graph_state_from_parsed(state: GraphState, parsed: CollectorExpenseData | ExpenseWithBudget) -> GraphState:
    expense_data: ExpenseData = {}
    expense_data["title"] = parsed.title if parsed.title is not None else ""
    expense_data["amount"] = parsed.amount if parsed.amount is not None else 0.0
    expense_data["category"] = parsed.category if parsed.category is not None else ""

    is_recurring = parsed.is_recurring if parsed.is_recurring is not None else False
    expense_data["is_recurring"] = is_recurring
    
    if is_recurring and parsed.frequency is not None and parsed.frequency.strip() != "":
        expense_data["frequency"] = parsed.frequency
    if is_recurring and parsed.frequency_day is not None and parsed.frequency_day > 0:
        expense_data["frequency_day"] = parsed.frequency_day
    if is_recurring and parsed.is_fixed_amount is not None:
        expense_data["is_fixed_amount"] = parsed.is_fixed_amount
    if parsed.due_date is not None and parsed.due_date.strip() != "":
        expense_data["due_date"] = parsed.due_date
    if parsed.notes is not None and parsed.notes.strip() != "":
        expense_data["notes"] = parsed.notes
    if isinstance(parsed, ExpenseWithBudget) and parsed.budget_amount is not None and parsed.budget_amount > 0.0:
        expense_data["budget_amount"] = parsed.budget_amount
    if isinstance(parsed, ExpenseWithBudget) and parsed.budget_frequency is not None and parsed.budget_frequency.strip() != "":
        expense_data["budget_frequency"] = parsed.budget_frequency
    return {**state, "expense_data": expense_data, "missing_fields": None, "questions": None, "answers": None, "question_to_ask": None, "last_bot_message": "Parsed expense data successfully."}

def _check_for_budget(category: str) -> bool:
    """
    Checks if a budget_amount is set for the given category.
    Returns True if a budget_amount exists, False otherwise.
    """
    from models.models import Budget
    with SessionLocal() as db:
        budget_amount = db.query(Budget).filter(Budget.category == category).first()
        return budget_amount is not None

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
    graph.add_node("generate_questions", generate_questions)
    graph.add_node("ask_question", ask_question)
    graph.add_node("receive_answer", receive_answer)
    graph.add_node("parse_answers", parse_answers)
    graph.add_node("save_to_db", save_to_db)
    graph.add_node("give_up", give_up)

    graph.add_edge(START, "greet_and_ask")
    graph.add_edge("greet_and_ask", "receive_expense")
    graph.add_edge("receive_expense", "extract_info")
    graph.add_edge("extract_info", "validate_information")

    graph.add_conditional_edges(
        "validate_information",
        route_after_extraction,
        {   "generate_questions": "generate_questions", 
            "save_to_db": "save_to_db",
            "give_up": "give_up"
        },
    )

    # missing amount -> reprompt -> loop back through receive_expense/extract_info
    graph.add_edge("generate_questions", "ask_question")
    graph.add_edge("ask_question", "receive_answer")
    graph.add_conditional_edges(
        "receive_answer", 
        are_all_questions_answered, 
        {
            "Yes": "parse_answers", 
            "No": "ask_question"
        })
    graph.add_edge("parse_answers", "validate_information")

    graph.add_edge("save_to_db", "greet_and_ask")
    graph.add_edge("give_up", END)

    return graph.compile(checkpointer=checkpointer, debug=True)