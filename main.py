# main.py - FastAPI Application Entry Point

from fastapi import FastAPI, Depends, Response
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging
from typing import Optional

from routers.auth import get_current_user
from config import settings
from database import engine, SessionLocal, Base
from models.models import User
from routers import expenses, auth, users, sessions, expense_agent
from services.scheduler_service import SchedulerService
from services.notification_service import NotificationService
from services.agents.qa_agent import QuesAnsAgentService
from services.session_service import SessionManager
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool
from psycopg import AsyncConnection
from psycopg.rows import dict_row, DictRow
from services.expense_assistant import build_graph, StateGraph
from langgraph.types import Command
from langchain_core.runnables import RunnableConfig

from services.speech.google_tts import synthesize
from services.agents.expense_collector_agent import init_expense_agent

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global scheduler instance
scheduler_service: Optional[SchedulerService] = None
notification_service: Optional[NotificationService] = None

pool: AsyncConnectionPool[AsyncConnection[DictRow]] = AsyncConnectionPool(
    conninfo=settings.DATABASE_URL,
    max_size=10,
    kwargs={"autocommit": True, "row_factory": dict_row},
    open=False,  # explicit open in lifespan, avoids opening before an event loop exists
)
 
@asynccontextmanager
async def lifespan(app: FastAPI):
    # STARTUP
    logger.info("Initializing checkpoint schema...")
    await pool.open()
    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()  # creates checkpoint tables once, idempotent
    await init_expense_agent(app, checkpointer)

    db = SessionLocal()
    
    # Initialize services
    qa_agent = QuesAnsAgentService()
    session_service = SessionManager(db)
        
    scheduler_service = SchedulerService(
        db=db,
        qa_agent=qa_agent,
        session_service=session_service
    )
    
    scheduler_service.start()
    logger.info("Scheduler started")
    
    yield
    
    # SHUTDOWN
    
    scheduler_service.stop()
    db.close()
    await pool.close()
    logger.info("Scheduler stopped")


# Create FastAPI app
app = FastAPI(
    title="DailyAssist AI",
    description="AI-powered daily assistant for managing expenses, schedules, and notifications.",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Dependency to get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Include routers
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(expenses.router)
app.include_router(sessions.router)
app.include_router(expense_agent.router)

# Health check endpoint
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "database": "connected",
        "scheduler": "running" if scheduler_service and scheduler_service.scheduler.running else "stopped"
    }

# Root endpoint
@app.get("/")
async def root():
    return {
        "message": "Welcome to DailyAssist AI",
        "version": "1.0.0",
        "docs": "/docs",
        "features": [
            "Add expenses via voice/text input",
            "Support for recurring expenses",
            "Support for scheduled expenses",
            "Daily push notifications for due expenses",
            "Multi-language support (English & Urdu)"
        ]
    }


# async def chat(
#     chat_id: str,     
#     current_user: User = Depends(get_current_user),
#     message: Optional[str] = None
# ):
#     if Command is None or StateGraph is None:
#         fallback_reply = "Expense assistant is currently unavailable."
#         if message:
#             fallback_reply = f"Thanks! I received: {message}"
#         return {"error": fallback_reply, "done": True}

#     if expense_agent is None:
#         return {"error": "Expense assistant is still starting up. Please try again in a moment.", "done": False}

#     logger.info(f"Received message for chat_id {chat_id}: {message}")
#     if message is None or message.strip() == "":
#         return {"error": "Sorry, I couldn't receive your message.", "done": False}

#     config: RunnableConfig = {"configurable": {"thread_id": chat_id}}

#     snapshot = await compiled_graph.aget_state(config)
#     result = None

#     if snapshot.next:
#         result = await compiled_graph.ainvoke(Command(resume=message), config=config)
#     else:
#         result = await compiled_graph.ainvoke({"user_id": current_user.id}, config=config)
#     if result is None:
#         return {"error": "Sorry, I couldn't process that.", "done": True}
#     else:
#         return {
#             "reply": result.get("last_bot_message", ""), 
#             "possible_answers": result.get("possible_answers",[]), 
#             "done": bool(result.get("done", False))
#         }

@app.post("/api/tts")
async def tts(request: dict):

    audio = synthesize(
        text=request["text"],
        language_code=request.get("language", "en-US"),
        voice_name=request.get("voice", "en-US-Neural2-F")
    )

    return Response(
        content=audio,
        media_type="audio/mpeg"
    )
# Error handlers
@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    return {
        "status": "error",
        "message": str(exc)
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG
    )
