from datetime import datetime

from langgraph.types import interrupt, Command
from langchain.tools import tool

@tool
def ask_question(question: str) -> str:
    """Ask the user a single clarifying question about a missing expense field,
    and pause execution until they respond."""
    answer = interrupt({"question": question})
    return answer

@tool
def greet_and_ask() -> str:
    """Greet the user and ask a random question about their expenses."""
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
    random_question = greet_and_ask_questions[datetime.now().second % len(greet_and_ask_questions)]
    answer = interrupt({"question": random_question})
    return answer


@tool
def ask_follow_up() -> str:
    """Ask the user a follow-up question about their expenses."""
    follow_up_questions = [
        "Anything more to add to your expense tracker?",
        "Have any other expenses to track?",
        "Anything new to add to your spending record?",
        "Any other expenses you'd like to record?",
        "Anything else you'd like to record?",
        "Anything else to add to your expense tracker?",
    ]
    random_question = follow_up_questions[datetime.now().second % len(follow_up_questions)]
    answer = interrupt({"question": random_question})
    return answer


