import os
from pydantic_settings import BaseSettings

# Load .env file manually in case pydantic settings doesn't pick it up from root
dotenv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
if os.path.exists(dotenv_path):
    from dotenv import load_dotenv
    load_dotenv(dotenv_path)

class Settings(BaseSettings):
    MONGODB_URI: str = "mongodb://localhost:27017/agentflow"
    ANTHROPIC_API_KEY: str = ""
    PORT: int = 8000
    ENVIRONMENT: str = "development"

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
