from typing import List, Dict, Optional
from datetime import datetime, timezone
import logging
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, SecretStr
from config import settings

logger = logging.getLogger(__name__)

class BudgetData(BaseModel):
    amount: float = Field(..., description="Budget amount in PKR")
    category: Optional[str] = Field(None, description="Category: predefined categories", examples=settings.EXPENSE_CATEGORIES)
    frequency: Optional[str] = Field(None, description="Frequency of budget", examples=settings.RECURRING_FREQUENCIES)

class BudgetCollector:
    """
    AI service for:
    1. Parsing natural language budget
    2. Generating user-friendly questions about budget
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
        self.parser = PydanticOutputParser(pydantic_object=BudgetData)
    
    async def parse_budget(
        self,
        user_input: str,
    ) -> BudgetData:
        """Parse budget from natural language input"""
        
        format_instructions = self.parser.get_format_instructions()
        print("format_instructions")
        print(format_instructions)
        
        try:
            prompt_template = PromptTemplate(
                template="""
                Extract budget information from the following user input.
                
                User input: {user_input}
                
                {format_instructions}
                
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
            logger.error(f"Error parsing budget: {e}")
            raise
        
def get_budget_collector_agent() -> BudgetCollector:
    """Factory function to get BudgetCollector service"""
    return BudgetCollector()