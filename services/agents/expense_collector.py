import re
from typing import Any, List, Dict, Optional, cast, TypedDict
from datetime import datetime, timezone
import logging
from langchain.messages import AnyMessage
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import PromptTemplate, ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, SecretStr
from zoneinfo import ZoneInfo
from config import settings
from tools.date_tools import resolve_date
from utils.extract_amount import extract_amount
import json

logger = logging.getLogger(__name__)

class ExpenseData(BaseModel):
    title: str = Field(default="", description="Expense name")
    amount: float = Field(default=0.0, description="Expense amount in PKR")
    category: str = Field(default="", description="Category: Select from predefined categories", examples=settings.EXPENSE_CATEGORIES)
    is_recurring: bool = Field(default=False, description="Whether the expense is recurring")
    is_fixed_amount: bool = Field(default=True, description="Whether amount is fixed or not. If False, user can pay variable amounts")
    frequency: Optional[str] = Field(default=None, description="Frequency of expense", examples=settings.RECURRING_FREQUENCIES)
    frequency_day: Optional[int] = Field(default=0, description="Day of the week (1-7) if frequency is weekly, day of the month (1-28) if frequency is monthly or yearly", ge=0, le=28)
    due_date: Optional[str] = Field(default=None, description="Scheduled date of expense in YYYY-MM-DD format")
    notes: Optional[str] = Field(default="", description="Additional notes")

class ExpenseWithBudget(ExpenseData):
    budget_amount: Optional[float] = Field(default=0.0, description="Budget amount in PKR")
    budget_frequency: Optional[str] = Field(default=None, description="Frequency of budget", examples=settings.RECURRING_FREQUENCIES)

class Question(TypedDict):
    field: str
    question: str
class Answer(TypedDict):
    field: str
    question: str
    answer: str
class FieldValue(TypedDict):
    field: str
    value: str
class ExpenseCollector:
    """
    AI service for:
    1. Parsing natural language expenses
    2. Generating user-friendly questions about pending expenses
    3. Multi-language support (Urdu/English)
    """
    
    def __init__(self):
        api_key = settings.DEEPSEEK_API_KEY
        self.llm = ChatOpenAI(
            api_key=SecretStr(api_key) if api_key else None,
            base_url=settings.DEEPSEEK_BASE_URL,
            model=settings.LLM_MODEL,
            temperature=0.3,
            extra_body={"thinking": {"type": "disabled"}}
        )
        self.parser = PydanticOutputParser(pydantic_object=ExpenseData)
        self.parser_with_budget = PydanticOutputParser(pydantic_object=ExpenseWithBudget)

    def _build_system_prompt(self) -> str:
        timezone_name = settings.SCHEDULER_TIMEZONE or "UTC"
        try:
            today = datetime.now(ZoneInfo(timezone_name)).date().isoformat()
        except Exception:
            timezone_name = "UTC"
            today = datetime.now(timezone.utc).date().isoformat()

        return f"""
You are an AI assistant that extracts expense information from natural language input. 
Current date:
{today}
Timezone:
{timezone_name}

Whenever the user mentions:

- tomorrow
- yesterday
- today
- next Monday
- next week
- next month
- after 10 days
- before Friday
- in 2 hours
- at 8 PM

you MUST call resolve_date.

Never calculate dates yourself.

Use the ISO datetime returned by the tool.
"""
    
    async def parse_expense(
        self,
        user_input: str,
    ) -> ExpenseData:
        """Parse expense from natural language input"""
        
        format_instructions = self.parser.get_format_instructions()
        print("format_instructions")
        print(format_instructions)
        
        try:
            prompt_template = ChatPromptTemplate.from_messages([
                ("system", "{system_prompt}"),
                ("human", """
                Extract expense information from the following user input.
                
                User input: {user_input}
                
                {format_instructions}
                
                Return only valid JSON without any markdown or extra text.
                """),
            ]).partial(format_instructions=format_instructions)

            llm_with_tools = self.llm.bind_tools([resolve_date])
            
            chain = prompt_template | llm_with_tools | self.parser
            result = await chain.ainvoke({
                "user_input": user_input,
                "system_prompt": self._build_system_prompt(),
            })
            
            return result
        except Exception as e:
            logger.error(f"Error parsing expense: {e}")
            raise

#     async def parse_date(
#         self,
#         user_input: str,
#     ) -> str:
#         """Parse date from natural language input"""
        
#         prompt = f"""Convert this into an ISO date (YYYY-MM-DD). Today is {datetime.now(timezone.utc).date()}.
# Text: "{user_input}"
# Return ONLY the date, nothing else."""
        
#         try:
#             result = await self.llm.ainvoke(prompt)
            
#             return result.content.strip() if isinstance(result.content, str) else ""
#         except Exception as e:
#             logger.error(f"Error parsing date: {e}")
#             raise


#     async def parse_amount(
#         self,
#         user_input: str,
#     ) -> float:
#         """Parse amount from natural language input"""

#         amount = extract_amount(user_input)
#         if amount is not None:
#             return amount
        
#         prompt = f"""Extract numeric amount from the text. Text: "{user_input}"
# Return ONLY the amount, nothing else."""
        
#         try:
#             result = await self.llm.ainvoke(prompt)
#             print("parse_amount result:", result.content)
#             parsed = result.content.strip() if isinstance(result.content, str) else "0.0"
#             return float(parsed) if parsed else 0.0
#         except Exception as e:
#             logger.error(f"Error parsing amount: {e}")
#             raise

    # ==================== Questions Generation (Missing fields) ====================
    
    async def generate_questions(
        self,
        missing_fields: List[str],
    ) -> List[Question]:
        """
        Generate user-friendly questions about pending expenses using LLM
        
        Args:
            missing_fields: List of missing fields for the expense
        Returns:
            List of generated questions with metadata
        """
        
        try:
            # Create prompt for question generation
            prompt = f"""
You are a friendly expense collector. Generate questions about these missing expense fields.

Missing fields: {', '.join(missing_fields)}

Each question should:
- Be simple and easy to understand
- Be courteous, polite and respectful

Return as JSON only (no extra text):
[
  {{
    "field": "field name question is related to",
    "question": "Generated question text",
  }}
]
"""            
            response = await self.llm.ainvoke(prompt)
            
            # Parse response
            json_data = self._parse_response(response)

            questions: List[Question] = []
            if isinstance(json_data, list):
                for i, q in enumerate(json_data):
                    if isinstance(q, dict) and "field" in q and "question" in q:
                        field = cast(str, q.get("field"))
                        question_text = cast(str, q.get("question"))
                        if field in missing_fields:
                            questions.append(Question(
                                field=field,
                                question=question_text,
                            ))
                        else:
                            logger.warning(f"Field '{field}' in question at index {i} is not in missing_fields: {missing_fields}")
                    else:
                        logger.warning(f"Invalid question format at index {i}: {q}")
            
            logger.info(f"Generated questions: {questions}")
            
            return questions
        
        except Exception as e:
            logger.error(f"Error generating questions: {e}")
            raise
    
    # ==================== Parse Answers for above generated questions ====================

    async def parse_answers(
        self,
        answers: list[Answer],
        context: str
    ) -> ExpenseWithBudget:
        """Parse answer from natural language input"""
        
        user_input = "\n".join(
            [f"Field: {ans['field']}\nAnswer: {ans['answer']}\n" for ans in answers]
        )
        print("user_input:")
        print(user_input)

        format_instructions = self.parser_with_budget.get_format_instructions()

        try:
            prompt_template = ChatPromptTemplate.from_messages([
                ("system", "{system_prompt}"),
                ("human", """
                Extract values from the answer for each given field.
                Also include the values from the context.
                Output in JSON format as per the instructions.
                                
                User answers: 
                {user_input}

                Context: 
                {context}

                {format_instructions}
                                
                Date should be in ISO format (YYYY-MM-DD). 
                Return only valid JSON without any markdown or extra text.
                """),
            ]).partial(format_instructions=format_instructions)

            llm_with_tools = self.llm.bind_tools([resolve_date])
            chain = prompt_template | llm_with_tools | self.parser_with_budget
            
            result = await chain.ainvoke({
                "context": context,
                "user_input": user_input,
                "system_prompt": self._build_system_prompt(),
            })

            return result

        except Exception as e:
            logger.error(f"Error parsing answers: {e}")
            raise

    def _parse_response(self, response: AnyMessage) -> Any:
        """Parse LLM response into question objects"""
        content = response.content if isinstance(response.content, str) else json.dumps(response.content)
        try:
            # Extract JSON from response
            import re
            json_match = re.search(r'\[.*\]', content, re.DOTALL)
            
            if not json_match:
                logger.warning("No JSON found in response, generating fallback")
                return []
            
            json_str = json_match.group()
            json_data = json.loads(json_str)
            return json_data
        except Exception as e:
            logger.error(f"Error parsing questions response: {e}")
            return []


    # ==================== Summarization ====================
    
    async def generate_session_summary(
        self,
        questions: List[Dict],
        answers: List[Dict],
        language: str = "en"
    ) -> str:
        """
        Generate a summary of the expense session
        
        Args:
            questions: List of questions asked
            answers: List of answers given
            language: 'en' or 'ur'
        
        Returns:
            Summary text
        """
        
        try:
            # Count answers
            paid_count = sum(1 for a in answers if a.get("user_answer") == True)
            total_paid = sum(a.get("amount", 0) for a in answers if a.get("user_answer") == True)
            
            if language == "ur":
                summary = f"""
سیشن کا خلاصہ:
- کل سوالات: {len(questions)}
- ادا کیے گئے اخراجات: {paid_count}
- ادا کی گئی رقم: PKR {total_paid}
- باقی ادائیگیاں: {len(questions) - paid_count}
"""
            else:
                summary = f"""
Session Summary:
- Total Questions: {len(questions)}
- Expenses Paid: {paid_count}
- Amount Paid: PKR {total_paid}
- Pending: {len(questions) - paid_count}
"""
            
            return summary
        
        except Exception as e:
            logger.error(f"Error generating summary: {e}")
            return ""
    
    # ==================== Expense Analysis ====================
    
    async def analyze_expense_patterns(
        self,
        expenses: List[Dict],
        language: str = "en"
    ) -> str:
        """
        Analyze spending patterns and provide insights
        
        Args:
            expenses: List of expenses with amounts and categories
            language: 'en' or 'ur'
        
        Returns:
            Analysis text with insights
        """
        
        try:
            # Prepare data
            total_spent = sum(e.get("amount", 0) for e in expenses)
            categories = {}
            for exp in expenses:
                cat = exp.get("category", "Other")
                categories[cat] = categories.get(cat, 0) + exp.get("amount", 0)
            
            # Get highest category
            if categories:
                highest_category, highest_amount = max(categories.items(), key=lambda item: item[1])
            else:
                highest_category = None
                highest_amount = 0
            
            # Generate insights
            if language == "ur":
                analysis = f"""
خرچ کے نمونے:
- کل خرچ: PKR {total_spent}
- سب سے زیادہ خرچ: {highest_category} - PKR {highest_amount}
- تقسیم: {', '.join(f'{cat}: PKR {amount}' for cat, amount in categories.items())}
"""
            else:
                analysis = f"""
Spending Insights:
- Total Spent: PKR {total_spent}
- Highest Category: {highest_category} - PKR {highest_amount}
- Breakdown: {', '.join(f'{cat}: PKR {amount}' for cat, amount in categories.items())}
"""
            
            return analysis
        
        except Exception as e:
            logger.error(f"Error analyzing patterns: {e}")
            return ""
        
def get_expense_collector_agent() -> ExpenseCollector:
    """Factory function to get ExpenseCollector service"""
    return ExpenseCollector()