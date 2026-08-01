from typing import Any, List, Dict, Optional, cast, TypedDict, Literal, Annotated
import logging
from fastapi import FastAPI
from langchain.agents import create_agent, AgentState
from tools.ask_user import ask_question, greet_and_ask, ask_follow_up
from tools.date_tools import resolve_date
from tools.expense_tools import check_for_budget, save_expense, check_recurring_expense
from langchain_core.output_parsers import PydanticOutputParser
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, SecretStr
from config import settings
from tools.date_tools import resolve_date
import operator
from services.agents.models import ExpenseWithBudget, ExpenseAgentContext

logger = logging.getLogger(__name__)
    
class ExpenseSessionState(AgentState):
    collected_expenses: Annotated[list[ExpenseWithBudget], operator.add]  # reducer: appends each save

class SessionTurn(BaseModel):
    status: Literal["collecting", "session_complete"]

parser_with_budget = PydanticOutputParser(pydantic_object=ExpenseWithBudget)

SYSTEM_PROMPT = f"""You are an expense-logging assistant that collects MULTIPLE
expenses in one session, one at a time, until the user wants to stop. 

FIRST, call greet_and_ask tool once when the session starts.

For each expense, fill a complete expense record by asking ONE question at a time using the ask_question tool for whatever required field is still missing.

Question priority (skip any step where the field can be confidently inferred):
1. amount (ask only if amount is not provided or cannot be confidently inferred from the user's input)
2. due_date (ask only if expense is scheduled for future and is not recurring, but date is not mentioned)
3. is_recurring (ask only if check_recurring_expense tool returns NO_PATTERN_FOUND)
4. frequency (ask only if is_recurring is True and frequency is not mentioned)
5. frequency_day (ask only if frequency is weekly, monthly, or yearly)
6. budget_amount (ask only if any budget is not set previously for this category. Use check_for_budget tool to check if a budget exists for this category)
7. budget_frequency (ask only if budget_amount is provided and its frequency is not mentioned)

INSTRUCTIONS:
- Use the SessionTurn schema to format your response.
- Use ONLY following categories for inferring category from user's input. If you cannot infer any category, set the category to Miscellaneous.
Categories: {", ".join(settings.EXPENSE_CATEGORIES)}
- Whenever the user mentions a date/time phrase (e.g. "last Tuesday", "3 days ago"), call the resolve_date tool to resolve it to ISO format before storing it. 
If tool returns DATE_PARSE_ERROR, ignore the date expression and proceed without setting the date.
Use user_timezone from the session state to resolve the date. If user_timezone is not set, default to UTC.
- Possible values for frequency: {", ".join(settings.RECURRING_FREQUENCIES)}
- if frequency is weekly, frequency_day should be an integer from 1 (Monday) to 7 (Sunday). 
- If frequency is monthly or yearly, frequency_day should be an integer from 1 to 28.
- Before asking whether an expense is recurring, or how often, you MUST call check_recurring_expense for that category first. 
Only ask the user if the tool returns NO_PATTERN_FOUND. If it returns PATTERN_FOUND, apply the frequency and frequency_day found in tool's response.
- paid_date should be set to the current date if no relative date is mentioned (use resolve_date tool to get today's date).
- Use check_for_budget tool to check if a budget exists for the inferred category. 
If a budget exists, do not ask for budget_amount and budget_frequency. 
If no budget exists, ask the user for budget_amount and budget_frequency.

Once a single expense's fields are all known:
1. Call save_expense with the complete fields.
If save_expense returns a message starting with DUPLICATE_DETECTED, do not
retry silently. Call ask_user to confirm whether to add this expense again or not?
- If the user confirms, call save_expense again with confirmed_duplicate=True. Otherwise, skip saving and move on.

2. Then call ask_follow_up tool to ask the user for next expense.

Interpret the user's reply to that follow-up question:
- If they describe a new expense, or say yes/another/one more -> start collecting
  the next expense the same way.
- If they say something indicating they're finished (e.g. "no", "that's all",
  "no more expenses", "done", "goodbye", "bye", "stop") -> do NOT call ask_question
  again. Instead, respond directly with status='session_complete'. Do not
  fabricate or repeat the expense data in your final answer — it's already saved.

"""

print(repr(settings.DEEPSEEK_BASE_URL))
api_key = settings.DEEPSEEK_API_KEY
llm = ChatOpenAI(
            api_key=SecretStr(api_key) if api_key else None,
            base_url="https://api.deepseek.com",
            model=settings.LLM_MODEL,
            temperature=0.3,
            extra_body={"thinking": {"type": "disabled"}}
        )

agent = None

async def init_expense_agent(app: FastAPI, checkpointer: Any):
    tools = [
        greet_and_ask, 
        ask_follow_up, 
        resolve_date, 
        ask_question, 
        check_recurring_expense,
        check_for_budget, 
        save_expense
    ]
    app.state.expense_agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        response_format=SessionTurn,
        state_schema=ExpenseSessionState,
        context_schema=ExpenseAgentContext,
        checkpointer=checkpointer,
        debug=True,
    )