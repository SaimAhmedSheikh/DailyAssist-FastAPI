from typing import List, Dict, Optional
import json
import logging
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, SecretStr
from config import settings
from utils.resolve_date import resolve_date

logger = logging.getLogger(__name__)

class ExpenseData(BaseModel):
    title: str = Field(..., description="Expense name")
    amount: float = Field(..., description="Expense amount in PKR")
    category: str = Field(..., description="Category: Food, Transport, Bills, etc.", examples=settings.EXPENSE_CATEGORIES)
    frequency: str = Field(..., description="Frequency of expense", examples=settings.RECURRING_FREQUENCIES)
    due_date: str = Field(..., description="Scheduled date of expense in YYYY-MM-DD format")
    notes: str = Field(default="", description="Additional notes")

class AnswerQuestion(BaseModel):
    question_id: str
    question_text: str
    answer_text: str

class ParsedAnswer(BaseModel):
    """Parsed Answer about an answer"""
    question_id: str 
    question_text: str 
    answer: bool 
    amount_paid: float 
    notes: str 
    is_answered: bool

class QuesAnsAgentService:

    """
    AI service for parsing natural language answers about answers into structured data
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
        self.parser = PydanticOutputParser(pydantic_object=ParsedAnswer)


    # ==================== Questions Generation (Recurring/Scheduled) ====================
    
    async def generate_expense_questions(
        self,
        context: str,
        user_name: str = "User"
    ) -> List[Dict]:
        """
        Generate user-friendly questions about pending expenses using LLM
        
        Args:
            context: Dictionary containing:
                - expenses: List of pending expenses
            user_name: User's name for personalization
        
        Returns:
            List of generated questions with metadata
        """
        
        try:            
            # Create prompt for question generation
            prompt = f"""
You are a friendly expense tracking assistant. Generate natural, friendly, and concise questions about these pending expenses.

{context}

Each question should:
- Be simple and easy to understand
- Be answerable with yes/no
- Be personalized and empathetic

INSTRUCTIONS:
- If the expense is recurring and is_fixed_amount is False, DO NOT include the amount in the question. Only include the amount if is_fixed_amount is True.
- If the expense is not recurring and next_due is set, include the amount and next_due date in the question.

Return as JSON only (no extra text):
[
  {{
    "id": "unique_id",
    "expense_id": "expense_id",
    "question": "Question text",
    "order": 0
  }}
]
"""
            
            # Call LLM            
            response = await self.llm.ainvoke(prompt)
            
            # Parse response
            questions = self._parse_questions_response(response.content if isinstance(response.content, str) else json.dumps(response.content))
            
            logger.info(f"Generated {len(questions)} questions")
            
            return questions
        
        except Exception as e:
            logger.error(f"Error generating questions: {e}")
            raise
        
    def _parse_questions_response(self, response: str) -> List[Dict]:
        """Parse LLM response into question objects"""
        
        try:
            # Extract JSON from response
            import re
            json_match = re.search(r'\[.*\]', response, re.DOTALL)
            
            if not json_match:
                logger.warning("No JSON found in response, generating fallback")
                return []
            
            json_str = json_match.group()
            questions = json.loads(json_str)
            
            # Validate and enrich questions
            enriched = []
            for i, q in enumerate(questions):
                enriched.append({
                    "id": q.get("id", f"q_{i}"),
                    "expense_id": q.get("expense_id"),
                    "question": q.get("question"),
                    "order": q.get("order", i),
                    "is_answered": False
                })
            
            return enriched
        
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            return []
        except Exception as e:
            logger.error(f"Error parsing questions response: {e}")
            return []

    # ==================== Parse Answers (Yes/No) for above generted qustions ====================

    async def parse_answers(
        self,
        answers: List[AnswerQuestion],
    ) -> List[Dict]:
        """Parse answer from natural language input"""
        
        questions_and_answers = "\n".join(
            [f"question_id: {ans.question_id}\nQuestion: {ans.question_text}\nAnswer: {ans.answer_text}" for ans in answers]
        )
        print("questions_and_answers:")
        print(questions_and_answers)
        try:
            prompt = f"""
Analyse this question-answer session and extract information as per the instructions. 
                
{questions_and_answers}
                
If there is something other than 'yes' or 'no', include it in the notes.
If any amount mentioned in the answer, include it in JSON output as 'amount_paid'.
 
Return as JSON only (no extra text):
[
  {{
    "question_id": "question_id",
    "question_text": "Text of the question",
    "answer": True or False (True = yes (paid), False = no (skip)),
    "amount_paid": amount if any else 0,
    "paid_date": "any date expression in answer or null",
    "notes": "answer notes if any",
    "is_answered": Whether answered (True/False)
  }}
]
"""

            response = await self.llm.ainvoke(prompt)
            
            # Parse response
            parsed_answers = self._parse_answers_response(response.content)

            logger.info(f"Parsed {len(parsed_answers)} answers")
            logger.debug(f"Parsed answers: {parsed_answers}")
            return parsed_answers
        except Exception as e:
            logger.error(f"Error parsing answers: {e}")
            raise

    def _parse_answers_response(self, response: str | list[str | dict]) -> List[Dict]:
        """Parse LLM response into question objects"""
        
        try:
            # Extract JSON from response
            import re
            
            json_match = re.search(r'\[.*\]', response if isinstance(response, str) else json.dumps(response), re.DOTALL)
            
            if not json_match:
                logger.warning("No JSON found in response, generating fallback")
                return []
            
            json_str = json_match.group()
            questions = json.loads(json_str)
            
            # Validate and enrich questions
            enriched = []
            for i, q in enumerate(questions):
                paid_date = None
                if q.get("paid_date"):
                    try:
                        paid_date = resolve_date(q.get("paid_date"))
                    except Exception as e:
                        logger.warning(f"Could not resolve paid_date '{q.get('paid_date')}' for question_id {q.get('question_id')}: {e}")
                        paid_date = None
                enriched.append({
                    "question_id": q.get("question_id", ""),
                    "question_text": q.get("question_text", ""),
                    "answer": q.get("answer", False),
                    "amount_paid": q.get("amount_paid", 0),
                    "paid_date": paid_date,
                    "notes": q.get("notes", ""),
                    "is_answered": q.get("is_answered", False)
                })
            
            return enriched
        
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            return []
        except Exception as e:
            logger.error(f"Error parsing answers response: {e}")
            return []


def get_qa_agent_service() -> QuesAnsAgentService:
    return QuesAnsAgentService()
