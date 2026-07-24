import re
from typing import List, Dict, Optional
from datetime import datetime, timezone
import logging
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, SecretStr
from config import settings
from utils.extract_amount import extract_amount

logger = logging.getLogger(__name__)

class ExpenseData(BaseModel):
    title: str = Field(..., description="Expense name")
    amount: float = Field(..., description="Expense amount in PKR")
    category: str = Field(..., description="Category: Select from predefined categories", examples=settings.EXPENSE_CATEGORIES)
    expense_type: str = Field(..., description="Expense Type: one_time, recurring or scheduled")
    frequency: str = Field(..., description="Frequency of expense", examples=settings.RECURRING_FREQUENCIES)
    frequency_day: int = Field(default=0, description="Day of the week (1-7) if frequency is weekly, day of the month (1-28) if frequency is monthly or yearly", ge=0, le=28)
    due_date: str = Field(..., description="Scheduled date of expense in YYYY-MM-DD format")
    notes: str = Field(default="", description="Additional notes")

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
    
    async def parse_expense(
        self,
        user_input: str,
    ) -> ExpenseData:
        """Parse expense from natural language input"""
        
        format_instructions = self.parser.get_format_instructions()
        print("format_instructions")
        print(format_instructions)
        
        try:
            prompt_template = PromptTemplate(
                template="""
                Extract expense information from the following user input.
                
                User input: {user_input}
                
                {format_instructions}
                
                If expense frequency is found in user input, expense_type should be recurring.
                If expense is scheduled for another date, expense_type should be scheduled.
                Otherwise, expense_type should be one_time.
                Return only valid JSON without any markdown or extra text.
                """,
                input_variables=["user_input"],
                partial_variables={"format_instructions": format_instructions}
            )
            
            chain = prompt_template | self.llm | self.parser
            result = await chain.ainvoke({
                "user_input": user_input,
            })
            
            return result
        except Exception as e:
            logger.error(f"Error parsing expense: {e}")
            raise

    async def parse_date(
        self,
        user_input: str,
    ) -> str:
        """Parse date from natural language input"""
        
        prompt = f"""Convert this into an ISO date (YYYY-MM-DD). Today is {datetime.now(timezone.utc).date()}.
Text: "{user_input}"
Return ONLY the date, nothing else."""
        
        try:
            result = await self.llm.ainvoke(prompt)
            
            return result.content.strip() if isinstance(result.content, str) else ""
        except Exception as e:
            logger.error(f"Error parsing date: {e}")
            raise


    async def parse_amount(
        self,
        user_input: str,
    ) -> float:
        """Parse amount from natural language input"""

        amount = extract_amount(user_input)
        if amount is not None:
            return amount
        
        prompt = f"""Extract numeric amount from the text. Text: "{user_input}"
Return ONLY the amount, nothing else."""
        
        try:
            result = await self.llm.ainvoke(prompt)
            print("parse_amount result:", result.content)
            parsed = result.content.strip() if isinstance(result.content, str) else "0.0"
            return float(parsed) if parsed else 0.0
        except Exception as e:
            logger.error(f"Error parsing amount: {e}")
            raise

    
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