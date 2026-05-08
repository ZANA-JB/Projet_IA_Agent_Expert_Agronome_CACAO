import logging
import json

logger = logging.getLogger(__name__)

async def get_summary():
    # combine analysis results into a synthetic report
    logger.debug("Generating summary report")
    from app.services import analysis_service
    issues = await analysis_service.get_top_quality_issues()
    # also compute the most recent analysis time
    from app.db import db_client
    pipeline = [
        {"$match": {"analysis.updated_at": {"$exists": True}}},
        {"$group": {"_id": None, "latest": {"$max": "$analysis.updated_at"}}}
    ]
    cursor = db_client.db.feedback.aggregate(pipeline)
    latest = None
    async for doc in cursor:
        latest = doc.get("latest")
    result = {"total_feedback": await _count_feedback(), "top_issues": issues[:10]}
    if latest:
        result["latest_analysis"] = latest
    return result

async def _count_feedback():
    from app.db import db_client
    return await db_client.db.feedback.count_documents({})

async def by_region():
    from app.db import db_client
    pipeline = [
        {"$match": {"region": {"$nin": [None, ""]}}},
        {"$group": {"_id": {"$toLower": "$region"}, "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ]
    cursor = db_client.db.feedback.aggregate(pipeline)
    results = []
    async for doc in cursor:
        region = doc.get("_id")
        if region is None:
            region = "non renseignée"
        results.append({"region": region, "count": int(doc.get("count", 0))})
    return results

from datetime import datetime, timedelta

async def by_period(start_date: str = None, end_date: str = None):
    from app.db import db_client
    match = {}

    def parse_date(value):
        if not value:
            return None
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
            try:
                return datetime.strptime(value, fmt)
            except Exception:
                continue
        try:
            return datetime.fromisoformat(value)
        except Exception:
            return None

    start = parse_date(start_date)
    end = parse_date(end_date)

    if start:
        match["created_at"] = {"$gte": start}
    if end:
        # end inclusive for the chosen day
        end_inclusive = end + timedelta(days=1)
        match.setdefault("created_at", {})["$lt"] = end_inclusive

    pipeline = [
        {"$match": match},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "count": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
    ]

    cursor = db_client.db.feedback.aggregate(pipeline)
    return [doc async for doc in cursor]

async def by_severity():
    from app.db import db_client
    pipeline = [
        {"$group": {"_id": "$severite", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ]
    cursor = db_client.db.feedback.aggregate(pipeline)
    return [doc async for doc in cursor]

async def production_impact():
    from app.db import db_client
    pipeline = [
        {"$group": {"_id": "$categorie_probleme", "avg_production": {"$avg": "$production_kg"}}}
    ]
    cursor = db_client.db.feedback.aggregate(pipeline)
    return [doc async for doc in cursor]


async def commercial_summary():
    from app.db import db_client
    pipeline = [
        {"$group": {"_id": "$cooperative", "feedback_count": {"$sum": 1}, "avg_qualite": {"$avg": "$note_qualite"}}},
        {"$sort": {"feedback_count": -1}}
    ]
    cursor = db_client.db.feedback.aggregate(pipeline)
    return [doc async for doc in cursor]


async def generate_report(new_feedbacks: list[dict], user_email: str = None):
    from app.services import feedback_service, llm_service
    from app.db import db_client
    logger.info(f"Génération de rapport RAG déclenchée par {user_email or 'anonyme'}")

    # Historique des feedbacks (limit 40 pour garder la requête raisonnable)
    historique = await feedback_service.get_all_feedbacks(page=1, limit=40)
    historique_courante = [f.dict() if hasattr(f, 'dict') else f for f in historique]

    new_input = []
    ids_to_update = []
    for fb in new_feedbacks or []:
        if isinstance(fb, dict):
            new_input.append(fb)
            if fb.get('id'):
                ids_to_update.append(fb['id'])
        elif hasattr(fb, 'dict'):
            parsed = fb.dict()
            new_input.append(parsed)
            if parsed.get('id'):
                ids_to_update.append(parsed['id'])

    context = {
        "historical_feedbacks": historique_courante,
        "new_feedbacks": new_input,
    }

    report_raw = await llm_service.generate_report(context)
    report_obj = report_raw
    if isinstance(report_raw, str):
        try:
            report_obj = json.loads(report_raw)
        except Exception:
            report_obj = {"raw": report_raw}

    if ids_to_update:
        await db_client.db.feedback.update_many(
            {"id": {"$in": ids_to_update}},
            {"$set": {"statut": "analysé"}}
        )

    return {
        "context": context,
        "report": report_obj,
        "updated_ids": ids_to_update,
    }


async def generate_feedback_report(feedback_id: str, user_email: str = None):
    from app.services import feedback_service, llm_service
    from app.db import db_client

    logger.info(f"Génération de rapport pour feedback {feedback_id} par {user_email or 'anonyme'}")

    feedback = await feedback_service.get_feedback_by_id(feedback_id)
    if not feedback:
        raise ValueError("Feedback introuvable")

    feedback_dict = feedback.dict()
    sources_csv = llm_service.get_sources_for_feedback(feedback_dict)
    report_obj = await llm_service.generate_analyse(feedback_dict, sources_csv)
    if not isinstance(report_obj, dict):
        report_obj = {"raw": str(report_obj)}

    report_obj.setdefault('source_examples', sources_csv[:3])

    await db_client.db.feedback.update_one(
        {"id": feedback_id},
        {
            "$set": {
                "statut": "analysé",
                "analysis": {
                    "report": report_obj,
                    "updated_at": datetime.utcnow().isoformat(),
                }
            }
        }
    )

    updated_feedback = await feedback_service.get_feedback_by_id(feedback_id)
    return report_obj, updated_feedback.dict()
