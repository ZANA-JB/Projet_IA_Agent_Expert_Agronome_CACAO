from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging
import os
from app.routers import feedback, analysis, reports, auth

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="SAC Feedback NLP Analysis")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:[0-9]+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# En mode développement local, si tu veux éviter tout blocage CORS, tu peux temporairement utiliser :
# allow_origins=["*"]
# MAIS en production, bloquer aux domaines nécessaires reste conseillé.

from app.db import db_client

@app.on_event("startup")
async def create_indexes():
    # verify MongoDB connection first, to avoid silent crash when not running
    try:
        await db_client.client.admin.command("ping")
    except Exception as exc:
        logging.getLogger(__name__).error(
            f"MongoDB connection check failed: localhost:27017 inaccessible (WinError 10061 possible). Démarre MongoDB avec `net start MongoDB`. Erreur: {exc}"
        )
        return

    # ensure unique constraint on user email, user code/producer ID and useful indexes for feedback filtering
    try:
        await db_client.db.users.create_index("email", unique=True)
        await db_client.db.users.create_index(
            [("user_code", 1)],
            unique=True,
            partialFilterExpression={"user_code": {"$type": "string"}},
        )
        await db_client.db.users.create_index("producer_id", unique=True, sparse=True)
        await db_client.db.users.create_index("id", unique=True)
        await db_client.db.users.create_index("username", unique=True, sparse=True)
        await db_client.db.feedback.create_index("id", unique=True)
        await db_client.db.feedback.create_index("created_by")
        await db_client.db.feedback.create_index("statut")
        await db_client.db.feedback.create_index("created_at")
        await db_client.db.feedback.create_index("date_creation")
    except Exception as exc:
        logging.getLogger(__name__).error(f"MongoDB startup index error (startup continue): {exc}")

@app.on_event("startup")
async def validate_environment():
    if not os.getenv("ANTHROPIC_API_KEY"):
        logging.getLogger(__name__).warning("ANTHROPIC_API_KEY manquante — le fallback CSV sera utilisé")

@app.on_event("startup")
async def preload_optional_huggingface_model():
    # Ne précharge HuggingFace que si HUGGINGFACE_MODEL est explicitement défini.
    # Par défaut, on privilégie Mistral/Ollama local via MISTRAL_API_URL.
    if "HUGGINGFACE_MODEL" not in os.environ:
        return

    try:
        from app.services import llm_service
        model_name = os.getenv("HUGGINGFACE_MODEL")
        await __import__("asyncio").to_thread(llm_service._load_hf_model, model_name)
        logging.getLogger(__name__).info(f"Préchargement du modèle HuggingFace réussi : {model_name}")
    except Exception as exc:
        logging.getLogger(__name__).warning(
            f"Impossible de précharger le modèle HuggingFace {os.getenv('HUGGINGFACE_MODEL')} : {exc}"
        )

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(feedback.router, prefix="/api/feedbacks", tags=["feedback"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"])
app.include_router(reports.router, prefix="/api", tags=["reports"])
app.include_router(reports.router, prefix="/api/reports", tags=["reports"])

@app.get("/")
def root():
    return {"message": "Welcome to the SAC feedback analysis API"}

if __name__ == "__main__":
    import uvicorn

    # Sur Windows + Python 3.13, évitez `--reload` qui provoque des SpawnProcess
    # et des incompatibilités asyncio.run(loop_factory...) dans uvicorn 0.42.0.
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
