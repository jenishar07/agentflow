import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.config import settings
from backend.app.db import db_client

# Setup logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("agentflow")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Connect to MongoDB on startup
    logger.info("Starting up AgentFlow backend...")
    await db_client.connect()
    yield
    # Close connection on shutdown
    logger.info("Shutting down AgentFlow backend...")
    await db_client.close()

app = FastAPI(
    title="AgentFlow Governance & Reliability Runtime API",
    version="1.0.0",
    lifespan=lifespan
)

from backend.app.routes import router as api_router
app.include_router(api_router, prefix="/api")

# Enable CORS for local React development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "mongodb_connected": db_client.db is not None
    }
