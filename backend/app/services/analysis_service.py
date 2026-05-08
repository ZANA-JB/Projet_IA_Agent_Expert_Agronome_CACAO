"""
analysis_service.py — SAC Cacao
================================
Corrections apportées :
1. analyze_and_store() : analyze_feedback() retourne un dict, pas une string JSON.
   Suppression du json.loads() qui faisait planter silencieusement toute l'analyse.
2. Mapping explicite des champs MongoDB → feedback_data pour llm_service.
   Sans ce mapping, le LLM recevait des clés MongoDB brutes (ex: "_id", "created_by")
   au lieu des champs attendus (text, categorie_probleme, region, etc.)
   → rapports statiques / hallucinations.
3. get_key_recommendations() : suppression de l'appel à
   llm_service.get_recommendations_for_category() qui n'existe pas dans le llm_service
   fourni → évite une AttributeError silencieuse.
4. Gestion d'erreur robuste : si le LLM retourne un dict vide ou incomplet,
   on stocke quand même un résultat minimal plutôt que de crasher.
"""

import logging
import re
from datetime import datetime
from typing import Dict, List

from app.db import db_client
from app.services import llm_service

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# 1. TOP PROBLÈMES QUALITÉ
# ─────────────────────────────────────────────
async def get_top_quality_issues() -> List[Dict]:
    """Retourne les 5 catégories de problèmes les plus fréquentes."""
    pipeline = [
        {"$match": {"categorie_probleme": {"$exists": True, "$nin": [None, ""]}}},
        {"$group": {"_id": "$categorie_probleme", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 5},
        {"$project": {"categorie_probleme": "$_id", "count": 1, "_id": 0}},
    ]
    cursor = db_client.db.feedback.aggregate(pipeline)
    results = []
    async for doc in cursor:
        results.append(doc)
    return results


# ─────────────────────────────────────────────
# 2. RECOMMANDATIONS CLÉS (basées sur données réelles)
# ─────────────────────────────────────────────
async def get_key_recommendations() -> List[str]:
    """
    Génère des recommandations actionnables basées sur les top problems réels en base.
    Analyse les occurrences par catégorie et par région, puis renvoie des phrases
    précises triées par fréquence.
    """
    pipeline = [
        {"$match": {"categorie_probleme": {"$exists": True, "$nin": [None, ""]}}},
        {
            "$group": {
                "_id": {"categorie_probleme": "$categorie_probleme", "region": "$region"},
                "count": {"$sum": 1},
                "note_sum": {"$sum": {"$ifNull": ["$note_qualite", 0]}},
                "note_count": {
                    "$sum": {
                        "$cond": [{"$gt": ["$note_qualite", None]}, 1, 0]
                    }
                },
            }
        },
        {"$sort": {"count": -1}},
    ]

    cursor = db_client.db.feedback.aggregate(pipeline)
    category_stats: dict = {}

    async for doc in cursor:
        category = doc["_id"]["categorie_probleme"] or "non précisée"
        region = doc["_id"]["region"] or "région inconnue"
        count = int(doc.get("count", 0) or 0)
        note_sum = float(doc.get("note_sum", 0) or 0)
        note_count = int(doc.get("note_count", 0) or 0)

        entry = category_stats.setdefault(category, {
            "count": 0,
            "regions": {},
            "note_sum": 0.0,
            "note_count": 0,
        })
        entry["count"] += count
        entry["note_sum"] += note_sum
        entry["note_count"] += note_count
        entry["regions"][region] = entry["regions"].get(region, 0) + count

    if not category_stats:
        return []

    def _pick_action(category_label: str) -> str:
        actions = [
            (re.compile(r"fermentation", re.I), "Optimiser fermentation"),
            (re.compile(r"tri|classification|contr[oô]le qualit[eé]", re.I), "Renforcer tri qualité"),
            (re.compile(r"stockage", re.I), "Optimiser stockage"),
            (re.compile(r"transport", re.I), "Améliorer logistique"),
            (re.compile(r"humidit", re.I), "Réduire humidité"),
            (re.compile(r"moisiss", re.I), "Éviter moisissure"),
            (re.compile(r"recolte|récolte|maturit", re.I), "Améliorer récolte"),
        ]
        for pattern, action in actions:
            if pattern.search(category_label):
                return action
        return "Renforcer processus"

    sorted_categories = sorted(
        category_stats.items(), key=lambda item: item[1]["count"], reverse=True
    )[:5]

    recommendations: List[str] = []
    for category, stats in sorted_categories:
        total_count = stats["count"]
        action = _pick_action(category)
        recommendations.append(
            f"{category} ({total_count}) → {action}"
        )

    return recommendations


# ─────────────────────────────────────────────
# 3. MAPPING MONGODB → FEEDBACK_DATA
# ─────────────────────────────────────────────
def _map_feedback_to_llm_input(feedback: dict) -> dict:
    """
    Convertit un document MongoDB brut en dict compatible avec llm_service.analyze_feedback().

    Problème corrigé : sans ce mapping, le LLM recevait des champs MongoDB (_id, created_by,
    created_at...) au lieu des champs métier attendus. Le prompt restait vide de contexte
    et le LLM générait un rapport template générique — toujours le même.

    Gère les variantes de noms de champs possibles selon la version du modèle MongoDB.
    """
    # Texte du feedback — essayer plusieurs noms de champ possibles
    text = (
        feedback.get("text")
        or feedback.get("feedback_text")
        or feedback.get("message")
        or feedback.get("contenu")
        or ""
    ).strip()

    return {
        "text": text,
        "categorie_probleme": feedback.get("categorie_probleme") or feedback.get("categorie") or "non précisée",
        "region": feedback.get("region") or "non précisée",
        "note_qualite": feedback.get("note_qualite"),
        "cooperative": feedback.get("cooperative") or feedback.get("coopérative") or "non précisée",
        "variete": feedback.get("variete") or feedback.get("variété") or "non précisée",
        "campagne": feedback.get("campagne") or "N/A",
        "production_kg": feedback.get("production_kg") or feedback.get("production"),
    }


# ─────────────────────────────────────────────
# 4. ANALYSE ET STOCKAGE PRINCIPAL
# ─────────────────────────────────────────────
async def analyze_and_store(feedback: dict, feedback_id: str) -> dict:
    """
    Analyse un feedback via le LLM et stocke le résultat dans MongoDB.

    Corrections critiques :
    - analyze_feedback() retourne déjà un dict Python — json.loads() supprimé
      (c'est lui qui faisait planter toute l'analyse silencieusement)
    - Mapping explicite des champs avant l'appel au LLM
    - Validation souple : si NLPAnalysis échoue, on stocke quand même le dict brut
      plutôt que de perdre le résultat
    - timestamp updated_at ajouté systématiquement
    """
    logger.info(f"Démarrage analyse LLM pour feedback {feedback_id}")

    # Étape 1 : Mapper les champs MongoDB → format LLM
    feedback_data = _map_feedback_to_llm_input(feedback)
    logger.debug(
        f"feedback_data mappé — text='{feedback_data['text'][:60]}', "
        f"categorie={feedback_data['categorie_probleme']}, region={feedback_data['region']}"
    )

    # Étape 2 : Appel LLM — retourne directement un dict (pas une string JSON)
    try:
        result: dict = await llm_service.analyze_feedback(feedback_data)
    except Exception as e:
        logger.error(f"Erreur llm_service.analyze_feedback pour {feedback_id} : {e}")
        result = {
            "resume_executif": "Erreur lors de l'analyse LLM.",
            "recommandations": ["Relancer l'analyse ou vérifier la configuration LLM."],
            "niveau_confiance": "Faible",
            "avertissement": f"Exception LLM : {str(e)}",
        }

    # Étape 3 : Validation via NLPAnalysis (souple — ne bloque pas le stockage)
    validated: dict = result
    try:
        from app.models.nlp import NLPAnalysis
        analysis = NLPAnalysis(**result)
        validated = {**result, **analysis.dict()}
        logger.debug(f"NLPAnalysis validé pour {feedback_id}")
    except Exception as e:
        logger.warning(
            f"NLPAnalysis validation échouée pour {feedback_id} ({e}) "
            f"— stockage du dict brut."
        )
        validated = result
        validated["validation_warning"] = str(e)

    # Étape 4 : Timestamp + stockage MongoDB
    validated["updated_at"] = datetime.utcnow().isoformat()

    await db_client.db.feedback.update_one(
        {"id": feedback_id},
        {"$set": {"analysis": validated}},
    )

    logger.info(
        f"Analyse stockée pour {feedback_id} — "
        f"confiance={validated.get('niveau_confiance', 'N/A')}"
    )
    return validated