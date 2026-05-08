import asyncio
import os
import re
import smtplib
from email.message import EmailMessage
from typing import Optional
from app.models import feedback as feedback_models
from app.db import db_client
from app.services import auth_service
import uuid
from datetime import datetime
import logging
from pymongo import ReturnDocument

logger = logging.getLogger(__name__)

async def _normalize_producer_id(producer_id: Optional[str]) -> Optional[str]:
    if not producer_id or not isinstance(producer_id, str):
        return None
    normalized = producer_id.strip().lower()
    match = re.match(r"^p-(\d+)$", normalized)
    if not match:
        return None
    return f"p-{int(match.group(1)):03d}"

async def _get_next_producer_id() -> str:
    result = await db_client.db.counters.find_one_and_update(
        {"_id": "producer_seq"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    seq = int(result.get("seq", 0) if result else 0)
    return f"p-{seq:03d}"


async def get_next_producer_id() -> str:
    return await _get_next_producer_id()


CRITICAL_QUALITY_THRESHOLD = float(os.getenv("CRITICAL_QUALITY_THRESHOLD", "3.0"))
ALERT_SMTP_HOST = os.getenv("FEEDBACK_ALERT_SMTP_HOST")
ALERT_SMTP_PORT = int(os.getenv("FEEDBACK_ALERT_SMTP_PORT", "587"))
ALERT_SMTP_USER = os.getenv("FEEDBACK_ALERT_SMTP_USERNAME")
ALERT_SMTP_PASSWORD = os.getenv("FEEDBACK_ALERT_SMTP_PASSWORD")
ALERT_FROM = os.getenv("FEEDBACK_ALERT_FROM")
ALERT_TO = os.getenv("FEEDBACK_ALERT_TO")
ALERT_USE_TLS = os.getenv("FEEDBACK_ALERT_USE_TLS", "true").strip().lower() in ("1", "true", "yes", "on")

if ALERT_SMTP_HOST:
    ALERT_SMTP_HOST = ALERT_SMTP_HOST.strip()
if ALERT_SMTP_USER:
    ALERT_SMTP_USER = ALERT_SMTP_USER.strip()
if ALERT_SMTP_PASSWORD:
    ALERT_SMTP_PASSWORD = ALERT_SMTP_PASSWORD.strip()
if ALERT_FROM:
    ALERT_FROM = ALERT_FROM.strip()
if ALERT_TO:
    ALERT_TO = ALERT_TO.strip()


def _is_critical_feedback(record: dict) -> bool:
    note = record.get("note_qualite")
    if note is not None:
        try:
            if float(note) <= CRITICAL_QUALITY_THRESHOLD:
                return True
        except (TypeError, ValueError):
            pass

    text = record.get("feedback_brut") or record.get("text") or ""
    if "critique" in str(text).lower():
        return True

    categorie = record.get("categorie_probleme") or ""
    return "critique" in str(categorie).lower()


def _build_alert_message(record: dict) -> EmailMessage:
    subject = f"[ALERTE CRITIQUE] LOT QUALITÉ CRITIQUE — {record.get('producer_id', 'unknown')}"
    body = (
        "ALERTE CRITIQUE\n"
        "Un lot à qualité critique a été détecté. Une action immédiate est requise.\n\n"
        "DETAILS DU LOT\n"
        f"Producteur : {record.get('producer_id', 'inconnu')}\n"
        f"Utilisateur : {record.get('created_by', 'inconnu')}\n"
        f"Région : {record.get('region', 'inconnue')}\n"
        f"Campagne : {record.get('campagne', 'inconnue')}\n"
        f"Note qualité : {record.get('note_qualite', 'non renseignée')}\n"
        f"Catégorie problème : {record.get('categorie_probleme', 'non renseignée')}\n\n"
        "Problème détecté :\n"
        f"{record.get('feedback_brut', record.get('text', ''))}\n\n"
        "Actions immédiates requises :\n"
        "- Générer ou consulter le rapport complet\n"
        "- Appliquer les recommandations\n"
        "- Analyser les points critiques identifiés\n"
        "- Exécuter les actions correctives immédiates\n\n"
        "Référence au rapport détaillé :\n"
        "Le rapport généré contient les recommandations détaillées. Il doit être consulté sans délai.\n\n"
        "Cordialement,\n"
        "Système intelligent de surveillance qualité cacao\n"
    )
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = ALERT_FROM
    message["To"] = ALERT_TO
    message.set_content(body)
    return message


def _send_alert_email(record: dict) -> bool:
    if not ALERT_SMTP_HOST or not ALERT_FROM or not ALERT_TO:
        logger.debug("Feedback alert email is not configured; skipping alert.")
        return False
    if not _is_critical_feedback(record):
        return False

    message = _build_alert_message(record)
    try:
        if ALERT_USE_TLS:
            server = smtplib.SMTP(ALERT_SMTP_HOST, ALERT_SMTP_PORT, timeout=10)
            server.starttls()
        else:
            server = smtplib.SMTP_SSL(ALERT_SMTP_HOST, ALERT_SMTP_PORT, timeout=10)

        if ALERT_SMTP_USER and ALERT_SMTP_PASSWORD:
            server.login(ALERT_SMTP_USER, ALERT_SMTP_PASSWORD)

        server.send_message(message)
        server.quit()
        logger.info("Critical feedback alert sent to %s", ALERT_TO)
        return True
    except Exception as exc:
        logger.warning("Unable to send critical feedback alert: %s", exc)
        return False


async def _send_critical_feedback_alert(record: dict) -> bool:
    if not _is_critical_feedback(record):
        return False
    return await asyncio.to_thread(_send_alert_email, record)


async def create_feedback(item: feedback_models.FeedbackIn, user_email: Optional[str] = None) -> feedback_models.FeedbackOut:
    # store in DB, possibly updating an existing entry if the same user has
    # already submitted feedback for the given region.  This emulates the
    # ‘optimisation’ requirement mentionnée par le user: un nouveau feedback
    # pour la même région remplace l'ancien plutôt que de créer un doublon.
    record = item.dict()
    record["feedback_brut"] = record.get("feedback_brut") or record.get("text")
    record["statut"] = "en_attente"
    if user_email:
        record["created_by"] = user_email
        user_code = await auth_service.get_user_code_by_email(user_email)
        if user_code:
            record["user_code"] = user_code
            record["producer_id"] = user_code

    # Normalisation région + campagne
    if record.get("region") and isinstance(record["region"], str):
        record["region"] = record["region"].strip().lower()
    if record.get("campagne") and isinstance(record["campagne"], str):
        record["campagne"] = record["campagne"].strip().lower()

    producer_id = await _normalize_producer_id(record.get("producer_id"))
    if not producer_id:
        producer_id = await _get_next_producer_id()
    record["producer_id"] = producer_id
    region = record.get("region")
    campagne = record.get("campagne")

    # upsert par producer_id + region + campagne
    existing = None
    if producer_id and region is not None and campagne is not None:
        existing = await db_client.db.feedback.find_one({
            "producer_id": producer_id,
            "region": region,
            "campagne": campagne,
        })

    alert_on_save = False
    if existing:
        # preserve id, created_at, user_code et créateur
        record["id"] = existing.get("id")
        record["created_at"] = existing.get("created_at")
        record["date_creation"] = existing.get("date_creation", existing.get("created_at"))
        record["user_code"] = existing.get("user_code", record.get("user_code"))
        record["created_by"] = existing.get("created_by", record.get("created_by"))
        record["_id"] = existing.get("_id")

        feedback_changed = any(
            existing.get(key) != record.get(key)
            for key in (
                "text",
                "feedback_brut",
                "categorie_probleme",
                "note_qualite",
                "production_kg",
                "region",
                "campagne",
                "cooperative",
                "type_feves",
            )
        )
        if feedback_changed:
            record["statut"] = "en_attente"
            record["analysis"] = None
            record["analysis_id"] = None
            alert_on_save = True
        else:
            record["statut"] = existing.get("statut", record["statut"])
            record["analysis"] = existing.get("analysis", None)
            record["analysis_id"] = existing.get("analysis_id", None)

        logger.debug(f"Updating existing feedback {record['id']} for user {user_email}")
        await db_client.db.feedback.replace_one({"_id": existing.get("_id")}, record)
        logger.info(f"Feedback {record['id']} updated")
    else:
        record["id"] = str(uuid.uuid4())
        record["created_at"] = datetime.utcnow()
        record["date_creation"] = record["created_at"]
        record["analysis"] = None
        logger.debug(f"Creating feedback record {record['id']}")
        await db_client.insert_feedback(record)
        logger.info(f"Feedback {record['id']} stored")
        alert_on_save = True

    if alert_on_save:
        await _send_critical_feedback_alert(record)
    return feedback_models.FeedbackOut(**record)


async def get_feedbacks_for_user(user_email: str, page: int = 1, limit: int = 20, statut: Optional[str] = None):
    """Return a page of feedbacks created by the given user."""
    query = {"created_by": user_email}
    if statut:
        query["statut"] = statut

    results = []
    skip = max(page - 1, 0) * max(limit, 1)
    cursor = (
        db_client.db.feedback.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(max(limit, 1))
    )
    async for doc in cursor:
        results.append(feedback_models.FeedbackOut(**doc))
    return results


async def get_all_feedbacks(page: int = 1, limit: int = 50, filters: dict | None = None):
    """Return paginated feedbacks with optional filtering for reporting and listing."""
    query = {}
    filters = filters or {}
    if filters.get("region"):
        query["region"] = {"$regex": filters["region"], "$options": "i"}
    if filters.get("cooperative"):
        query["cooperative"] = {"$regex": filters["cooperative"], "$options": "i"}
    if filters.get("categorie_probleme"):
        query["categorie_probleme"] = {"$regex": filters["categorie_probleme"], "$options": "i"}
    campaign_value = filters.get("campagne") or filters.get("campaign")
    if campaign_value:
        query["campagne"] = {"$regex": campaign_value, "$options": "i"}
    if filters.get("note_qualite") is not None:
        try:
            min_note = float(filters["note_qualite"])
            query["note_qualite"] = {"$gte": min_note}
        except (TypeError, ValueError):
            pass

    results = []
    skip = max(page - 1, 0) * max(limit, 1)
    cursor = (
        db_client.db.feedback.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(max(limit, 1))
    )
    async for doc in cursor:
        results.append(feedback_models.FeedbackOut(**doc))
    return results


async def get_feedback_by_id(feedback_id: str):
    if not feedback_id:
        return None
    doc = await db_client.db.feedback.find_one({"id": feedback_id})
    if not doc:
        return None
    return feedback_models.FeedbackOut(**doc)


async def delete_feedback(feedback_id: str, user_email: str) -> bool:
    if not feedback_id:
        raise ValueError("Feedback id is required")

    fb = await db_client.db.feedback.find_one({"id": feedback_id})
    if not fb:
        raise ValueError("Feedback non trouvé")

    if not fb.get("created_by") or fb.get("created_by") != user_email:
        raise PermissionError("Vous n'avez pas l'autorisation de supprimer ce feedback.")

    result = await db_client.db.feedback.delete_one({"id": feedback_id})
    return result.deleted_count == 1


async def run_analysis_task(feedback_id: str):
    """Used by BackgroundTasks to perform NLP analysis after insert."""
    from app.services import analysis_service
    doc = await db_client.db.feedback.find_one({"id": feedback_id})
    if not doc:
        return
    await analysis_service.analyze_and_store(doc, feedback_id)
