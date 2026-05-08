import os
from motor.motor_asyncio import AsyncIOMotorClient
from typing import Any, Dict
from dotenv import load_dotenv

load_dotenv()

MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
DATABASE_NAME = os.getenv("DB_NAME", "sac_feedback")

# connection pool persistent pour éviter réouverture à chaque requête
client: AsyncIOMotorClient = AsyncIOMotorClient(
    MONGO_URL,
    maxPoolSize=int(os.getenv("MONGO_MAX_POOL_SIZE", "20")),
    minPoolSize=int(os.getenv("MONGO_MIN_POOL_SIZE", "5")),
    serverSelectionTimeoutMS=5000,
)
db = client[DATABASE_NAME]

async def insert_feedback(document: Dict[str, Any]):
    await db.feedback.insert_one(document)

# additional helper methods to query analysis results
