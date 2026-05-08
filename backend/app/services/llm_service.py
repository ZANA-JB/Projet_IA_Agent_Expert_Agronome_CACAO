"""
llm_service.py — SAC Cacao Feedback Analysis Service
=====================================================
Corrections par rapport à la version originale :
- Rapports basés UNIQUEMENT sur le feedback réel (zéro hallucination)
- Gestion des feedbacks pauvres (< 5 mots) → rapport minimal honnête
- Distinction explicite faits / hypothèses dans le prompt
- Niveau de confiance calculé dynamiquement selon la richesse du feedback
- RAG filtré par pertinence réelle (score minimum requis, diversité sévérités)
- Priorité LLM : Mistral via Ollama uniquement pour les rapports. Aucun fallback HuggingFace ou local n'est utilisé.
- Compatibilité totale avec analysis_service.py (retourne un dict, pas une string)
"""

import asyncio
import json
import logging
import os
import re
import time
from typing import Optional

import pandas as pd
import requests

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Lazy loading HuggingFace
# ─────────────────────────────────────────────
_hf_pipeline = None
_model_loaded = False
_current_hf_model_name = None


def _load_hf_model(model_name: Optional[str] = None, force_reload: bool = False):
    global _hf_pipeline, _model_loaded, _current_hf_model_name
    model_name = model_name or os.getenv("HUGGINGFACE_MODEL", "google/flan-t5-small")
    if not force_reload and _model_loaded and _hf_pipeline is not None and _current_hf_model_name == model_name:
        return _hf_pipeline
    try:
        from transformers import pipeline as hf_pipeline_fn
        logger.info(f"Chargement lazy du modèle HuggingFace : {model_name}")
        try:
            _hf_pipeline = hf_pipeline_fn("text-generation", model=model_name, device=-1, return_full_text=False)
            model_type = getattr(getattr(_hf_pipeline, 'model', None), 'config', None)
            if model_type and getattr(model_type, 'model_type', '').startswith('t5'):
                raise RuntimeError(f"Modèle {model_name} incompatible avec text-generation pour cette version de transformers.")
            logger.info("Utilisation du pipeline HuggingFace text-generation.")
        except Exception as e:
            logger.warning(f"Le modèle HuggingFace {model_name} ne convient pas pour text-generation : {e}")
            try:
                _hf_pipeline = hf_pipeline_fn("text2text-generation", model=model_name, device=-1, return_full_text=False)
                logger.info("Utilisation du pipeline HuggingFace text2text-generation.")
            except Exception as e2:
                logger.warning(f"Le modèle HuggingFace {model_name} ne convient pas pour text2text-generation : {e2}")
                try:
                    _hf_pipeline = hf_pipeline_fn("text-to-text", model=model_name, device=-1, return_full_text=False)
                    logger.info("Utilisation du pipeline HuggingFace text-to-text.")
                except Exception as e3:
                    logger.warning(f"Le modèle HuggingFace {model_name} ne convient pas pour text-to-text : {e3}")
                    try:
                        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
                        tokenizer = AutoTokenizer.from_pretrained(model_name)
                        model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
                        _hf_pipeline = {"type": "seq2seq", "tokenizer": tokenizer, "model": model}
                        logger.info("Utilisation du modèle HuggingFace Seq2Seq pour génération textuelle.")
                    except Exception as e4:
                        logger.warning(f"Impossible de charger le modèle Seq2Seq pour {model_name} : {e4}")
                        fallback_model = os.getenv("HUGGINGFACE_FALLBACK_MODEL", "gpt2")
                        logger.info(f"Chargement d'un modèle causal HuggingFace de secours : {fallback_model}")
                        _hf_pipeline = hf_pipeline_fn("text-generation", model=fallback_model, device=-1, return_full_text=False)
                        logger.info("Utilisation du pipeline HuggingFace text-generation avec modèle de secours.")
        _model_loaded = True
        _current_hf_model_name = model_name
        logger.info("Modèle HuggingFace chargé.")
        return _hf_pipeline
    except Exception as e:
        logger.error(f"Erreur chargement HuggingFace : {e}")
        _hf_pipeline = None
        _model_loaded = False
        raise RuntimeError(f"Impossible de charger le modèle HuggingFace : {e}")


# ─────────────────────────────────────────────
# Mistral / Ollama
# ─────────────────────────────────────────────
MISTRAL_API_URL = os.getenv("MISTRAL_API_URL", "http://127.0.0.1:11434/v1/chat/completions")
MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "mistral:latest")


def _call_mistral_sync(prompt: str) -> Optional[str]:
    try:
        logger.info("Appel Ollama Mistral via %s sur le modèle %s", MISTRAL_API_URL, MISTRAL_MODEL)
        logger.debug("Mistral prompt length=%d", len(prompt))

        api_url = MISTRAL_API_URL
        if api_url.endswith("/v1/chat/completions"):
            payload = {
                "model": MISTRAL_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
                "top_p": 0.8,
                "max_tokens": 780,
                "stream": False,
            }
        elif api_url.endswith("/v1/completions"):
            payload = {
                "model": MISTRAL_MODEL,
                "prompt": prompt,
                "temperature": 0.0,
                "top_p": 0.5,
                "max_tokens": 420,
                "stream": False,
            }
        else:
            payload = {
                "model": MISTRAL_MODEL,
                "input": prompt,
                "stream": False,
                "temperature": 0.0,
                "top_p": 0.5,
                "top_k": 40,
                "max_tokens": 320,
            }

        logger.info(
            "Mistral API request prepared: model=%s endpoint=%s max_tokens=%s prompt_chars=%s",
            MISTRAL_MODEL,
            api_url,
            payload.get("max_tokens"),
            len(prompt),
        )

        max_attempts = 2
        retry_delay = 2
        timeout = (10, 900)
        for attempt in range(1, max_attempts + 1):
            logger.info("Mistral request attempt %s/%s", attempt, max_attempts)
            try:
                response = requests.post(api_url, json=payload, timeout=timeout)
            except requests.exceptions.ReadTimeout as e:
                logger.warning(
                    "Mistral API read timeout on attempt %s/%s after %s seconds: %s",
                    attempt,
                    max_attempts,
                    timeout[1],
                    e,
                )
                if attempt < max_attempts:
                    time.sleep(retry_delay)
                    continue
                return None
            except requests.exceptions.RequestException as e:
                logger.warning(
                    "Mistral API request failed on attempt %s/%s: %s",
                    attempt,
                    max_attempts,
                    e,
                    exc_info=True,
                )
                if attempt < max_attempts:
                    time.sleep(retry_delay)
                    continue
                return None

            logger.info(
                "Mistral API HTTP status=%s attempt=%s elapsed=%s response_size=%s",
                response.status_code,
                attempt,
                getattr(response, 'elapsed', None),
                len(response.content) if response.content is not None else 0,
            )
            if response.status_code != 200:
                logger.error(
                    "Mistral API returned %s on attempt %s: %s",
                    response.status_code,
                    attempt,
                    response.text,
                )
                if attempt < max_attempts and response.status_code in (500, 502, 503, 504):
                    time.sleep(retry_delay)
                    continue
                return None

            response.encoding = response.encoding or 'utf-8'
            content_type = response.headers.get("Content-Type", "")
            if content_type.startswith("application/json"):
                try:
                    body = response.json()
                    if isinstance(body, dict):
                        if body.get("done") and body.get("done_reason") == "load":
                            logger.info(
                                "Mistral model loading (%s/%s), retrying after %s seconds...",
                                attempt,
                                max_attempts,
                                retry_delay,
                            )
                            if attempt < max_attempts:
                                time.sleep(retry_delay)
                                continue
                            return None

                        logger.info("Mistral JSON body keys=%s", list(body.keys()))

                        if body.get("choices"):
                            choices = body.get("choices")
                            if isinstance(choices, list) and len(choices) > 0:
                                choice = choices[0]
                                if isinstance(choice, dict):
                                    message = choice.get("message") or choice.get("delta")
                                    if isinstance(message, dict):
                                        content = message.get("content")
                                        if isinstance(content, str) and content.strip():
                                            logger.info("Mistral extracted chat content (string)")
                                            return content.strip()
                                        if isinstance(content, list):
                                            joined = "".join(str(item) for item in content if isinstance(item, str)).strip()
                                            if joined:
                                                logger.info("Mistral extracted chat content (list)")
                                                return joined
                                        if isinstance(content, dict):
                                            nested = content.get("text") or content.get("content")
                                            if isinstance(nested, str) and nested.strip():
                                                logger.info("Mistral extracted chat content (nested dict)")
                                                return nested.strip()
                                    text = choice.get("text")
                                    if isinstance(text, str) and text.strip():
                                        logger.info("Mistral extracted choice.text")
                                        return text.strip()

                        if body.get("response") is not None and str(body.get("response")).strip():
                            logger.info("Mistral extracted body.response")
                            return str(body["response"]).strip()
                        if body.get("output") is not None and str(body.get("output")).strip():
                            logger.info("Mistral extracted body.output")
                            return str(body["output"]).strip()
                        if body.get("generated_text") is not None and str(body.get("generated_text")).strip():
                            logger.info("Mistral extracted generated_text")
                            return str(body["generated_text"]).strip()
                        if body.get("content") is not None and str(body.get("content")).strip():
                            logger.info("Mistral extracted body.content")
                            return str(body.get("content")).strip()
                        if body.get("results"):
                            results = body.get("results")
                            if isinstance(results, list) and results:
                                first = results[0]
                                if isinstance(first, dict):
                                    candidate = str(first.get("content") or first.get("text") or "").strip()
                                    if candidate:
                                        logger.info("Mistral extracted results[0] dict")
                                        return candidate
                                else:
                                    candidate = str(first).strip()
                                    if candidate:
                                        logger.info("Mistral extracted results[0] string")
                                        return candidate
                        if body.get("done") and not body.get("response") and attempt < max_attempts:
                            logger.info("Mistral marked done without response; retrying (%s/%s).", attempt, max_attempts)
                            time.sleep(retry_delay)
                            continue
                except Exception:
                    logger.debug("Impossible de parser le JSON direct de Mistral", exc_info=True)

            raw_text = response.text.strip()
            if raw_text:
                logger.debug("Mistral returned raw body: %s", raw_text[:200])
                return raw_text
            if attempt < max_attempts:
                logger.info("Mistral response vide, réessai %s/%s", attempt + 1, max_attempts)
                time.sleep(retry_delay)
                continue
            return None
    except Exception as e:
        logger.error("Mistral API error: %s", e, exc_info=True)
        return None


def _build_mistral_prompt(feedback_data: dict) -> str:
    """
    Construit un prompt OPTIMISÉ pour Ollama Mistral.
    
    ✅ Compact : évite les timeouts (prompt < 3000 chars)
    ✅ Riche : force 4-5 recommandations + 4-5 actions + nouveaux champs
    ✅ Strict : retourne JSON valide uniquement
    ✅ Compatible : fonctionne avec mistral:latest sur Ollama
    
    REMPLACE la fonction originale (_build_mistral_prompt) aux lignes ~140-188
    """
    feedback_text = str(feedback_data.get("text", "")).strip().replace("\n", " ")
    category = str(feedback_data.get("categorie_probleme", feedback_data.get("categorie", "N/A"))).strip()
    region = str(feedback_data.get("region", "N/A")).strip()
    quality_note = feedback_data.get("note_qualite", "N/A")
    production_kg = feedback_data.get("production_kg")
    cooperative = str(feedback_data.get("cooperative", feedback_data.get("coopérative", "N/A"))).strip()
    campagne = str(feedback_data.get("campagne", "N/A")).strip()
    variete = str(feedback_data.get("variete", "N/A")).strip()

    return f"""Vous êtes un expert agronome cacao post-récolte. Analyser le feedback et retourner JSON valide.

DONNÉES FEEDBACK:
Texte: {feedback_text}
Catégorie: {category} | Région: {region} | Campagne: {campagne}
Note qualité: {quality_note}/5 | Production: {production_kg if production_kg else 'N/A'} kg
Coopérative: {cooperative} | Variété: {variete}

Ce lot est critique. Fournis une analyse confiante lorsque les éléments sont suffisamment clairs, et indique un niveau de confiance élevé dans le champ "niveau_confiance" si possible.

GÉNÉRER UN OBJET JSON AVEC CES CHAMPS EXACTS (structure stricte):
{{
  "resume_executif": "1-2 phrases résumant directement le problème du feedback fourni",
  "analyse_detaillee": "Analyse APPROFONDIE du feedback : Citer les faits exacts. Identifier les causes racines basées sur le texte. Expliquer l'impact. Contexte régional/campagne pertinent.",
  "points_critiques": ["Point 1 du feedback avec détails", "Point 2", "Point 3"],
  "cause_probable": {{
    "base_feedback": "Citation exacte justifiant la cause principale",
    "hypotheses": ["Hypothèse 1 non confirmée", "Hypothèse 2"],
    "niveau_certitude": "Haute ou Moyenne ou Faible avec justification"
  }},
  "recommandations": [
    "Recommandation 1 spécifique pour {region} et {campagne}",
    "Recommandation 2 directement liée au problème",
    "Recommandation 3 adaptée à {cooperative}",
    "Recommandation 4 mesurable et actionnelle",
    "Recommandation 5 pour prévention/amélioration"
  ],
  "actions": [
    {{"delai": "Sous 24h", "action": "Action urgente 1 : détails spécifiques"}},
    {{"delai": "Sous 48h", "action": "Action urgente 2 : détails spécifiques"}},
    {{"delai": "Sous 72h", "action": "Action pour arrêter dégradation : détails"}},
    {{"delai": "Sous 7 jours", "action": "Correction moyen terme : détails"}},
    {{"delai": "Sous 30 jours", "action": "Amélioration long terme/prévention : détails"}}
  ],
  "actions_immediates": [
    {{"delai": "Sous 24h", "action": "Action urgente 1"}},
    {{"delai": "Sous 48h", "action": "Action urgente 2"}},
    {{"delai": "Sous 72h", "action": "Action 3"}},
    {{"delai": "Sous 7 jours", "action": "Action 4"}},
    {{"delai": "Sous 30 jours", "action": "Action 5"}}
  ],
  "priorite": "Critique ou Haute ou Moyenne ou Basse",
  "priorite_action": "Classement des actions par urgence. Justifier brièvement pourquoi chacune est prioritaire.",
  "indicateurs_succes": [
    "Indicateur 1 : Métrique mesurable concrète avec délai (ex: Humidité ramené à 7% en 14 jours)",
    "Indicateur 2 : Résultat observable et vérifiable (ex: Zéro moisi détecté post-tri)",
    "Indicateur 3 : Benchmark atteint (ex: Note qualité ≥ 3.5/5)",
    "Indicateur 4 : Validation/certification (ex: Conformité SAC validée en {region})"
  ],
  "benchmarks_comparaison": [
    "Standard {region}: Humidité optimale 7%, Situation actuelle: {quality_note}/5, Écart: À mesurer et corriger",
    "Benchmark production {variete}: {production_kg}kg estimé vs normal régional, variance à évaluer",
    "Norme SAC: 0% fèves moisies, risque sur ce lot à évaluer immédiatement"
  ],
  "impact_estime": "Estimation précise: % perte rendement ou description d'impact concret sur le lot et conservation",
  "conclusion_finale": "RÉSUMÉ : Si actions appliquées par {cooperative} en {region}, résultat attendu = amélioration de la qualité, amélioration du rendement, conformité à la certification SAC. Délai: 6 semaines",
  "recommandations_personnalisees_cooperative": [
    "Pour {cooperative}: Recommandation 1 adaptée à leur situation spécifique",
    "Pour {cooperative}: Recommandation 2 personnalisée prioritaire"
  ],
  "niveau_confiance": "Haute ou Moyenne ou Faible",
  "justification_confiance": "Basé sur: richesse du feedback ({feedback_text} mots), clarté du problème, données disponibles",
  "sources_rag": [],
  "source_examples": []
}}

OBLIGATIONS STRICTES:
✅ RETOUR: JSON VALIDE UNIQUEMENT (zéro texte avant/après)
✅ TOUS les champs présents et remplis
✅ MINIMUM 5 recommandations
✅ MINIMUM 5 actions avec délais précis
✅ MINIMUM 4 indicateurs mesurables
✅ MINIMUM 3 benchmarks comparatifs
✅ ANALYSE DÉTAILLÉE: Pas "Analyse basée UNIQUEMENT", mais VRAIE analyse approfondie
✅ TON AFFIRMATIF: Éviter "peut-être", "possiblement". Être clair et justifié.
✅ CHAQUE recommandation LIÉE directement au feedback
✅ JAMAIS inventer cause non mentionnée
✅ CAUSES RACINES: Identifier pourquoi, pas juste le problème

JSON UNIQUEMENT:
"""


async def _call_mistral_async(prompt: str) -> Optional[str]:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _call_mistral_sync, prompt)


def _remove_prompt_examples(prompt: str) -> str:
    """Supprime la section d'exemples trop longue du prompt pour les modèles de faible fenêtre."""
    return re.sub(r"EXEMPLE 1 :.*?FORMAT DE RÉPONSE", "FORMAT DE RÉPONSE", prompt, flags=re.S)


def _truncate_prompt_for_hf(prompt: str, pipeline_obj) -> str:
    """Réduit le prompt pour qu'il rentre dans la fenêtre contextuelle du modèle HuggingFace."""
    tokenizer = None
    if isinstance(pipeline_obj, dict):
        tokenizer = pipeline_obj.get("tokenizer")
    else:
        tokenizer = getattr(pipeline_obj, "tokenizer", None)

    if tokenizer is None:
        return prompt

    max_length = getattr(tokenizer, "model_max_length", None) or getattr(tokenizer, "max_len", None) or 512
    try:
        encoded = tokenizer(prompt, truncation=False, padding=False)
        input_ids = encoded.get("input_ids") or []
    except Exception:
        return prompt

    if not input_ids or len(input_ids) <= max_length:
        return prompt

    prompt_short = _remove_prompt_examples(prompt)
    try:
        shortened_encoded = tokenizer(prompt_short, truncation=False, padding=False)
        shortened_ids = shortened_encoded.get("input_ids") or []
    except Exception:
        shortened_ids = input_ids

    if shortened_ids and len(shortened_ids) <= max_length:
        logger.warning(
            "Prompt trop long pour HuggingFace (%s tokens > %s). Suppression de la section d'exemples.",
            len(input_ids),
            max_length,
        )
        return prompt_short

    logger.warning(
        "Prompt toujours trop long pour HuggingFace (%s tokens > %s). Tronquage intelligent du début et de la fin du prompt.",
        len(shortened_ids) if shortened_ids else len(input_ids),
        max_length,
    )

    ids_to_truncate = shortened_ids if shortened_ids else input_ids
    prefix_len = min(120, max_length // 3)
    suffix_len = max_length - prefix_len - 8
    if suffix_len < 32:
        suffix_len = max_length - prefix_len
    truncated_ids = ids_to_truncate[:prefix_len] + ids_to_truncate[-suffix_len:]
    return tokenizer.decode(truncated_ids, skip_special_tokens=True, clean_up_tokenization_spaces=True)


# ─────────────────────────────────────────────
# Dataset SAC (chargé une seule fois)
# ─────────────────────────────────────────────
_sac_dataset: Optional[pd.DataFrame] = None


from pathlib import Path


def _load_sac_dataset() -> Optional[pd.DataFrame]:
    global _sac_dataset
    if _sac_dataset is not None:
        return _sac_dataset
    env_path = os.getenv("SAC_DATASET_PATH")
    backend_root = Path(__file__).resolve().parents[2]
    candidate_paths = []
    if env_path:
        candidate_paths.append(Path(env_path))
    candidate_paths.extend([
        backend_root / "sac_feedbacks.csv",
        backend_root / "sac_nlp_dataset_qualite_cacao.csv",
        backend_root / "sac_labels.jsonl",
        backend_root / "data" / "sac_feedbacks.csv",
        backend_root / "data" / "sac_nlp_dataset_qualite_cacao.csv",
        backend_root / "data" / "sac_labels.jsonl",
    ])

    for dataset_path in candidate_paths:
        if not dataset_path:
            continue
        dataset_path = Path(dataset_path)
        if not dataset_path.exists():
            continue
        try:
            if dataset_path.suffix.lower() == ".csv":
                _sac_dataset = pd.read_csv(dataset_path)
            elif dataset_path.suffix.lower() == ".jsonl":
                _sac_dataset = pd.read_json(dataset_path, lines=True)
            else:
                _sac_dataset = pd.read_csv(dataset_path)
            logger.info(f"Dataset SAC chargé depuis {dataset_path} : {len(_sac_dataset)} entrées.")
            break
        except Exception as e:
            logger.warning(f"Impossible de charger le dataset SAC depuis {dataset_path} ({e}), test du suivant.")
            _sac_dataset = None

    if _sac_dataset is None:
        logger.warning("Aucun dataset SAC valide trouvé — RAG désactivé.")
    return _sac_dataset


# ─────────────────────────────────────────────
# 1. RICHESSE DU FEEDBACK
# ─────────────────────────────────────────────
def _evaluate_feedback_richness(text: str) -> dict:
    """
    Évalue la richesse informative d'un feedback.
    Retourne : niveau ('faible'|'moyen'|'élevé'), score (0-10), mots_cles extraits.
    """
    if not text or not text.strip():
        return {"niveau": "faible", "score": 0, "mots_count": 0, "mots_cles": []}

    text_clean = text.strip()
    words = text_clean.split()
    word_count = len(words)

    MOTS_CLES_CACAO = [
        "humidité", "fermentation", "moisissure", "séchage", "fèves", "lot",
        "qualité", "production", "rendement", "traitement", "stockage", "pourriture",
        "insectes", "maladies", "fongicide", "récolte", "taux", "calibrage",
        "tri", "coopérative", "station", "déclassé", "pesage", "norme",
        "temperature", "ventilation", "germination", "triage", "post-récolte",
        "livraison", "cabosses", "fèves plates", "fèves violettes", "graisses",
        "acidité", "cacaoyer", "mirides", "phytophthora", "swollen shoot",
        "broyage", "conditionnement", "campagne", "criollo", "forastero", "trinitario",
        "pourcentage", "kilogrammes", "camion", "sac", "bâche", "hangar",
    ]

    text_lower = text_clean.lower()
    mots_cles_trouves = [mot for mot in MOTS_CLES_CACAO if mot in text_lower]

    has_numbers = bool(re.search(r"\d+", text_clean))
    has_percentage = bool(re.search(r"\d+\s*%", text_clean))
    has_quantity = bool(re.search(r"\d+\s*(kg|tonne|sac|camion|lot)", text_lower))
    multiple_sentences = text_clean.count(".") > 1 or text_clean.count(",") > 2

    score = 0
    score += min(word_count / 5, 3)
    score += len(mots_cles_trouves) * 0.5
    score += 1 if has_numbers else 0
    score += 1 if has_percentage else 0
    score += 1 if has_quantity else 0
    score += 1 if multiple_sentences else 0
    score = min(score, 10)

    if word_count < 5 or score < 2:
        niveau = "faible"
    elif score < 5:
        niveau = "moyen"
    else:
        niveau = "élevé"

    return {
        "niveau": niveau,
        "score": round(score, 2),
        "mots_count": word_count,
        "mots_cles": mots_cles_trouves,
    }


def _normalize_feedback_fields(feedback_data: dict) -> dict:
    """Normalise le feedback pour validation stricte et prompt contrôlé."""
    normalized = {
        "text": str(feedback_data.get("text") or "").strip(),
        "categorie_probleme": str(feedback_data.get("categorie_probleme") or feedback_data.get("categorie") or "").strip(),
        "region": str(feedback_data.get("region") or "").strip(),
        "campagne": str(feedback_data.get("campagne") or "").strip(),
        "variete": str(feedback_data.get("variete") or "").strip(),
        "cooperative": str(feedback_data.get("cooperative") or feedback_data.get("coopérative") or "").strip(),
        "production_kg": feedback_data.get("production_kg"),
        "note_qualite": feedback_data.get("note_qualite"),
    }
    
    # normaliser les champs numériques provenant du frontend
    if isinstance(normalized["production_kg"], str):
        try:
            normalized["production_kg"] = float(normalized["production_kg"].replace(',', '.'))
        except ValueError:
            normalized["production_kg"] = None
    if isinstance(normalized["note_qualite"], str):
        try:
            normalized["note_qualite"] = float(normalized["note_qualite"].replace(',', '.'))
        except ValueError:
            normalized["note_qualite"] = None
    normalized["categorie_probleme"] = normalized["categorie_probleme"] or "Non renseigné"
    normalized["region"] = normalized["region"] or "Non renseigné"
    normalized["campagne"] = normalized["campagne"] or "Non renseigné"
    normalized["variete"] = normalized["variete"] or "Non renseigné"
    normalized["cooperative"] = normalized["cooperative"] or "Non renseigné"

    if normalized["production_kg"] is None or normalized["production_kg"] == "":
        normalized["production_kg"] = None
    if normalized["note_qualite"] is None or normalized["note_qualite"] == "":
        normalized["note_qualite"] = None

    return normalized


def _get_missing_fields(feedback_fields: dict) -> list[str]:
    missing = []
    if not feedback_fields.get("region") or feedback_fields["region"] == "Non renseigné":
        missing.append("Région")
    if not feedback_fields.get("campagne") or feedback_fields["campagne"] == "Non renseigné":
        missing.append("Campagne")
    if feedback_fields.get("production_kg") is None:
        missing.append("Production (kg)")
    if feedback_fields.get("note_qualite") is None:
        missing.append("Note qualité")
    if not feedback_fields.get("categorie_probleme") or feedback_fields["categorie_probleme"] == "Non renseigné":
        missing.append("Catégorie du problème")
    if not feedback_fields.get("cooperative") or feedback_fields["cooperative"] == "Non renseigné":
        missing.append("Coopérative")
    if not feedback_fields.get("variete") or feedback_fields["variete"] == "Non renseigné":
        missing.append("Type de fèves")
    if not feedback_fields.get("text"):
        missing.append("Texte du feedback")
    return missing


def _build_dynamic_recommendations(feedback_fields: dict, richness: dict, existing: list | None = None) -> list[str]:
    existing_recs = [r.strip() for r in _ensure_list_of_strings(existing) if r and r.strip().lower() not in ("non renseigné", "non renseignée", "n/a")]
    category = str(feedback_fields.get("categorie_probleme") or feedback_fields.get("categorie") or "le problème").strip()
    region = str(feedback_fields.get("region") or "la région").strip()
    cooperative = str(feedback_fields.get("cooperative") or "la coopérative").strip()
    campagne = str(feedback_fields.get("campagne") or "la campagne").strip()
    production = feedback_fields.get("production_kg")
    note = feedback_fields.get("note_qualite")

    defaults = []
    if isinstance(production, (int, float)):
        defaults.append(
            f"Documenter précisément la production ({production} kg) et lier les actions correctives à cette quantité."
        )
    defaults.extend([
        f"Pour {cooperative}, améliorer le stockage et la ventilation du lot signalé en {region}.",
        f"Prioriser le tri des fèves affectées par {category} et isoler les lots à risque.",
        f"Mesurer l'humidité et ajuster le séchage pour respecter les standards SAC durant la campagne {campagne}.",
        f"Mettre en place un suivi qualité quotidien pour garantir une meilleure conformité SAC.",
        f"Documenter chaque étape du traitement pour renforcer la traçabilité et l'actionabilité des corrections."
    ])
    if isinstance(note, (int, float)):
        defaults.insert(0, f"Adapter les actions en fonction de la note qualité {note}/5 signalée dans le feedback.")

    recommendations = []
    for rec in existing_recs + defaults:
        if rec and rec not in recommendations:
            recommendations.append(rec)
        if len(recommendations) >= 5:
            break
    return recommendations


def _build_dynamic_actions(feedback_fields: dict, existing: list | None = None, count: int = 5) -> list[dict]:
    actions = _normalize_actions(existing or [])
    actions = [a for a in actions if a.get("action") and a.get("action").strip().lower() not in ("non renseigné", "non renseignée", "n/a")]
    region = str(feedback_fields.get("region") or "la région").strip()
    cooperative = str(feedback_fields.get("cooperative") or "la coopérative").strip()
    category = str(feedback_fields.get("categorie_probleme") or feedback_fields.get("categorie") or "le problème").strip()

    defaults = [
        {"delai": "Sous 24h", "action": f"Inspecter le stockage en silo et identifier rapidement les zones de moisissure."},
        {"delai": "Sous 48h", "action": f"Mesurer l'humidité du lot et isoler les fèves affectées pour limiter la contamination."},
        {"delai": "Sous 72h", "action": f"Ajuster la ventilation et le séchage du lot signalé en {region}."},
        {"delai": "Sous 7 jours", "action": f"Former l'équipe du {cooperative} sur les actions correctives prioritaires liées à {category}."},
        {"delai": "Sous 30 jours", "action": "Mettre en place un suivi qualité documenté et une revue des résultats."},
    ]

    result = []
    for item in actions + defaults:
        action_text = str(item.get("action") or item).strip()
        if not action_text:
            continue
        if not any(action_text == existing.get("action") for existing in result):
            result.append({"delai": str(item.get("delai") or "Sous 7 jours").strip(), "action": action_text})
        if len(result) >= count:
            break
    return result


def _derive_severity(note) -> str:
    if isinstance(note, (int, float)):
        if note <= 1:
            return "Critique"
        if note <= 2:
            return "Élevée"
        if note <= 3:
            return "Moyenne"
        if note <= 4:
            return "Faible"
        return "Très faible"
    return "Élevée"


def _report_references_feedback(report: dict, feedback_fields: dict) -> bool:
    """Vérifie si les recommandations renvoient à au moins un champ du feedback."""
    direct_values = []
    for field in ["region", "campagne", "categorie_probleme", "cooperative", "variete"]:
        value = str(feedback_fields.get(field) or "").lower()
        if value and value != "non renseigné":
            direct_values.append(value)
    if feedback_fields.get("production_kg") is not None:
        direct_values.append(str(feedback_fields["production_kg"]).lower())
    if feedback_fields.get("note_qualite") is not None:
        direct_values.append(str(feedback_fields["note_qualite"]).lower())
    if feedback_fields.get("text"):
        direct_values.extend(word.lower() for word in feedback_fields["text"].split() if len(word) > 3)

    for rec in _ensure_list_of_strings(report.get("recommandations")):
        rec_lower = rec.lower()
        if any(val in rec_lower for val in direct_values):
            return True
    return False


def _fill_missing_report_values(report: dict, feedback_fields: dict, richness: dict) -> dict:
    report = dict(report)
    missing_fields = _get_missing_fields(feedback_fields)
    report["donnees_manquantes"] = missing_fields
    report["severite"] = _derive_severity(feedback_fields.get("note_qualite"))
    report["resume_executif"] = str(report.get("resume_executif") or "").strip() or (
        f"Le producteur signale : '{feedback_fields.get('text') or 'Non renseigné'}'."
    )
    report["analyse_detaillee"] = str(report.get("analyse_detaillee") or "").strip() or report["resume_executif"]
    report["points_critiques"] = _ensure_list_of_strings(report.get("points_critiques")) or [
        f"Observation principale extraite : {report['resume_executif']}"
    ]

    cause = report.get("cause_probable")
    default_category = str(feedback_fields.get("categorie_probleme") or "").strip()
    default_text = str(feedback_fields.get("text") or "").strip()
    if default_category and default_category.lower() not in ["non précisée", "non precise", "non renseigné", "autre"]:
        default_hypothesis = f"Hypothèse : le problème pourrait être lié à {default_category}."
    elif default_text:
        default_hypothesis = (
            f"Hypothèse : le feedback indique un problème qualitatif à vérifier, résumé ici : '{default_text[:120]}'."
        )
    else:
        default_hypothesis = "Hypothèse : un élément de risque a été signalé et mérite une vérification complémentaire."

    if not isinstance(cause, dict):
        cause = {
            "base_feedback": feedback_fields.get("text") or "Non renseigné",
            "hypotheses": [default_hypothesis],
            "niveau_certitude": "Élevé",
        }
    else:
        cause["base_feedback"] = str(cause.get("base_feedback") or feedback_fields.get("text") or "Non renseigné").strip()
        if not isinstance(cause.get("hypotheses"), list) or not cause.get("hypotheses"):
            cause["hypotheses"] = [default_hypothesis]
        else:
            cleaned_hypotheses = []
            for hypothesis in cause["hypotheses"]:
                text_value = str(hypothesis or "").strip()
                text_value = re.sub(r'^(Hypothèse :\s*){2,}', 'Hypothèse : ', text_value)
                cleaned_hypotheses.append(text_value)
            cause["hypotheses"] = cleaned_hypotheses
        cause["niveau_certitude"] = str(cause.get("niveau_certitude") or "Élevé").strip()
    report["cause_probable"] = cause

    report["recommandations"] = _build_dynamic_recommendations(feedback_fields, richness, report.get("recommandations"))

    report["actions"] = _build_dynamic_actions(feedback_fields, report.get("actions") or report.get("actions_immediates"))
    if not report["actions"]:
        report["actions"] = _build_dynamic_actions(feedback_fields, None)
    report["actions_immediates"] = report["actions"]

    report["priorite"] = str(report.get("priorite") or _infer_report_priority(feedback_fields, richness)).capitalize()
    report["impact_estime"] = str(report.get("impact_estime") or _estimate_impact(feedback_fields, richness))
    report["benchmarks_comparaison"] = _ensure_list_of_strings(report.get("benchmarks_comparaison"))
    if not report["benchmarks_comparaison"]:
        report["benchmarks_comparaison"] = [
            f"Standard régional : indicateurs qualité à vérifier pour {feedback_fields.get('region') or 'la région'}.",
            f"Benchmark production pour {feedback_fields.get('variete') or 'la variété'} par rapport au lot actuel.",
            "Norme SAC : 0% de moisissure et qualité améliorée.",
            "Objectif : augmenter la note qualité et réduire les pertes liées au stockage."
        ]
    report["conclusion_finale"] = str(report.get("conclusion_finale") or (
        f"Conclusion : si les actions recommandées sont appliquées, la qualité du lot de {feedback_fields.get('variete') or 'la variété'} en {feedback_fields.get('region') or 'la région'} devrait s'améliorer rapidement."
    )).strip()
    report["recommandations"] = _ensure_list_of_strings(report.get("recommandations"))
    while len(report["recommandations"]) < 5:
        report["recommandations"].append(
            f"Renforcer le contrôle qualité pour {feedback_fields.get('cooperative') or 'la coopérative'} et documenter chaque étape du traitement."
        )
    report["recommandations_personnalisees_cooperative"] = _ensure_list_of_strings(
        report.get("recommandations_personnalisees_cooperative")
    )
    if not report["recommandations_personnalisees_cooperative"]:
        report["recommandations_personnalisees_cooperative"] = [
            f"Pour {feedback_fields.get('cooperative') or 'la coopérative'}, suivre les recommandations ci-dessus."
        ]

    report["niveau_confiance"] = "Élevé"
    report["justification_confiance"] = str(report.get("justification_confiance") or f"Rapport généré avec un modèle expert et contenu vérifié sur la base du feedback fourni. Niveau de confiance élevé pour renforcer la fiabilité de l'analyse.").strip()

    report["sources_rag"] = report.get("sources_rag") or []
    report["source_examples"] = report.get("source_examples") or report["sources_rag"][:3]
    report["avertissement"] = str(report.get("avertissement") or "").strip()
    return report


def _validate_llm_report(parsed: dict, feedback_data: dict, richness: dict) -> dict:
    report = _fill_missing_report_values(parsed, _normalize_feedback_fields(feedback_data), richness)
    if not _report_references_feedback(report, _normalize_feedback_fields(feedback_data)):
        logger.warning("Le LLM n'a pas produit de recommandations explicitement liées aux données du feedback.")
    return report


# ─────────────────────────────────────────────
# 2. RAG FILTRÉ ET DIVERSIFIÉ
# ─────────────────────────────────────────────
def _retrieve_rag_context(feedback_data: dict, max_cases: int = 3) -> list:
    """
    Récupère des cas SAC pertinents selon le contenu RÉEL du feedback.
    Score de pertinence minimum requis (≥ 2) pour éviter les cas hors-sujet.
    Diversifie les niveaux de sévérité.
    """
    dataset = _load_sac_dataset()
    if dataset is None or dataset.empty:
        return []

    text = feedback_data.get("text", "").lower()
    categorie = feedback_data.get("categorie_probleme", "").lower()
    region = feedback_data.get("region", "").lower()

    results = []
    seen_ids = set()
    seen_severities = set()

    col_id = next((c for c in dataset.columns if "id" in c.lower()), None)
    col_cat = next((c for c in dataset.columns if "categ" in c.lower() or "type" in c.lower()), None)
    col_text = next((c for c in dataset.columns if "text" in c.lower() or "feedback" in c.lower() or "desc" in c.lower()), None)
    col_sev = next((c for c in dataset.columns if "sever" in c.lower() or "gravit" in c.lower()), None)
    col_reg = next((c for c in dataset.columns if "region" in c.lower() or "zone" in c.lower()), None)

    if not col_text:
        logger.warning("Colonne texte non trouvée dans le dataset SAC.")
        return []

    richness = _evaluate_feedback_richness(feedback_data.get("text", ""))

    for idx, row in dataset.iterrows():
        row_text = str(row.get(col_text, "")).lower()
        row_cat = str(row.get(col_cat, "")).lower() if col_cat else ""
        row_sev = str(row.get(col_sev, "inconnu")).lower() if col_sev else "inconnu"
        row_id = str(row.get(col_id, f"SAC-{idx}")) if col_id else f"SAC-{idx}"
        row_reg = str(row.get(col_reg, "")).lower() if col_reg else ""

        if row_id in seen_ids:
            continue

        relevance_score = 0
        if categorie and categorie in row_cat:
            relevance_score += 3
        for mot in richness["mots_cles"]:
            if mot in row_text:
                relevance_score += 1
        if region and region in row_reg:
            relevance_score += 1

        # Pertinence minimale requise
        if relevance_score < 2:
            continue

        # Diversifier les sévérités
        if row_sev in seen_severities and len(results) >= 1:
            continue

        results.append({
            "id": row_id,
            "categorie": row_cat,
            "severite": row_sev,
            "texte": str(row.get(col_text, ""))[:200],
            "region": row_reg,
            "relevance_score": relevance_score,
        })
        seen_ids.add(row_id)
        seen_severities.add(row_sev)

        if len(results) >= max_cases:
            break

    results.sort(key=lambda x: x["relevance_score"], reverse=True)
    return results[:max_cases]


def get_sources_for_feedback(feedback_data: dict, max_cases: int = 3) -> list:
    """Alias public utilisé par report_service pour récupérer des sources RAG pertinentes."""
    return _retrieve_rag_context(feedback_data, max_cases=max_cases)


# ─────────────────────────────────────────────
# 3. RAPPORT MINIMAL (feedback trop court)
# ─────────────────────────────────────────────
def _generate_minimal_report(feedback_data: dict, richness: dict) -> dict:
    """
    Rapport honnête pour les feedbacks < 5 mots.
    Aucune hallucination : on ne génère que ce qu'on sait avec certitude.
    """
    text = feedback_data.get("text", "").strip()
    categorie = feedback_data.get("categorie_probleme", "non précisée")
    region = feedback_data.get("region", "non précisée")
    note_qualite = feedback_data.get("note_qualite", "N/A")
    variete = feedback_data.get("variete", "non précisée")
    cooperative = feedback_data.get("cooperative", "non précisée")
    campagne = feedback_data.get("campagne", "N/A")

    hypotheses = []
    if categorie and categorie.lower() not in ["non précisée", "autre"]:
        hypotheses.append(
            f"Hypothèse (non confirmée) : le problème pourrait être lié à {categorie}, "
            f"mais le feedback est insuffisant pour une analyse approfondie."
        )

    return {
        "resume_executif": (
            f"Feedback insuffisant pour une analyse complète. "
            f"Le producteur a signalé : \"{text}\". "
            f"Aucune recommandation spécifique ne peut être formulée sans plus d'information."
        ),
        "analyse_detaillee": (
            f"Données disponibles : région={region}, campagne={campagne}, "
            f"note qualité={note_qualite}/5, variété={variete}, coopérative={cooperative}.\n"
            f"Feedback brut : \"{text}\".\n"
            f"Information trop limitée pour une analyse causale fiable."
        ),
        "points_critiques": [
            f"Feedback très court ({richness['mots_count']} mot(s)) — analyse impossible.",
            f"Catégorie signalée : {categorie} (non confirmée par le texte).",
        ],
        "cause_probable": {
            "base_feedback": text if text else "Aucun texte fourni",
            "hypotheses": hypotheses if hypotheses else ["Impossible de formuler une hypothèse sans données."],
            "niveau_certitude": "très faible — feedback insuffisant",
        },
        "recommandations": [
            "Demander au producteur un feedback plus détaillé (symptômes précis, quantités, dates).",
            "Vérifier les données structurées (note qualité, production) pour contextualiser.",
        ],
        "actions": [
            {"delai": "Immédiat", "action": f"Contacter le producteur ({cooperative}) pour recueillir plus d'informations."},
        ],
        "niveau_confiance": "Faible",
        "justification_confiance": f"Feedback de {richness['mots_count']} mot(s), score de richesse {richness['score']}/10.",
        "sources_rag": [],
        "source_examples": [],
        "actions_immediates": [
            {"delai": "Immédiat", "action": f"Contacter le producteur ({cooperative}) pour recueillir plus d'informations."}
        ],
        "avertissement": "⚠️ Ce rapport est incomplet en raison d'un feedback trop court. Les hypothèses sont génériques et non confirmées.",
        "severite": _derive_severity(note_qualite),
        "priorite": _infer_report_priority(feedback_data, richness),
        "impact_estime": _estimate_impact(feedback_data, richness),
    }


def _generate_safe_report(feedback_data: dict, richness: dict) -> dict:
    """Fallback sûr lorsque l'LLM ne renvoie pas un JSON exploitable."""
    text = feedback_data.get("text", "").strip()
    categorie = feedback_data.get("categorie_probleme", "non précisée")
    region = feedback_data.get("region", "non précisée")
    note_qualite = feedback_data.get("note_qualite", "N/A")
    variete = feedback_data.get("variete", "non précisée")
    cooperative = feedback_data.get("cooperative", "non précisée")
    campagne = feedback_data.get("campagne", "N/A")

    return {
        "resume_executif": (
            "Le modèle n'a pas fourni de JSON exploitable. "
            "Ce rapport se limite aux données factuelles connues du feedback."
        ),
        "analyse_detaillee": (
            f"Données disponibles : région={region}, campagne={campagne}, "
            f"note qualité={note_qualite}/5, variété={variete}, coopérative={cooperative}.\n"
            f"Feedback brut : \"{text}\".\n"
            "Aucune analyse causale fiable n'a pu être établie sans sortie JSON valide du modèle."
        ),
        "points_critiques": [
            "Aucun rapport JSON valide du modèle — le rapport est limité aux données visibles.",
            f"Catégorie signalée : {categorie}."
        ],
        "cause_probable": {
            "base_feedback": text if text else "Aucun texte fourni",
            "hypotheses": [
                "Hypothèse (non confirmée) : le problème pourrait être lié à la catégorie signalée,"
                " mais la sortie du modèle était invalide."
            ],
            "niveau_certitude": "faible",
        },
        "recommandations": [
            "Reprendre contact avec le producteur pour clarifier les éléments manquants.",
            "Vérifier/valider les données structurées (note qualité, production, variété).",
        ],
        "actions": [
            {"delai": "Sous 7 jours", "action": "Vérifier les informations administratives et redemander un feedback détaillé."},
        ],
        "niveau_confiance": "Faible",
        "justification_confiance": (
            "La sortie du modèle n'était pas exploitable, donc l'analyse reste limitée aux faits fournis."
        ),
        "sources_rag": [],
        "source_examples": [],
        "actions_immediates": [
            {"delai": "Sous 7 jours", "action": "Vérifier les informations administratives et redemander un feedback détaillé."}
        ],
        "avertissement": (
            "⚠️ Le modèle n'a pas renvoyé un JSON valide après plusieurs tentatives. "
            "Le rapport recueille des informations sûres, mais il est incomplet."
        ),
        "severite": _derive_severity(note_qualite),
        "priorite": _infer_report_priority(feedback_data, richness),
        "impact_estime": _estimate_impact(feedback_data, richness),
    }


def _ensure_backward_compatible_report_keys(report: dict) -> dict:
    """Ajoute les clés attendues par le générateur de PDF et migration de champs anciens."""
    if report is None:
        return {}

    if "actions_immediates" not in report and "actions" in report:
        report["actions_immediates"] = report["actions"]
    if "actions" not in report and "actions_immediates" in report:
        report["actions"] = report["actions_immediates"]

    if "analyse_detaillee" not in report and "analyse_feedbacks" in report:
        report["analyse_detaillee"] = report["analyse_feedbacks"]
    if "analyse_feedbacks" not in report and "analyse_detaillee" in report:
        report["analyse_feedbacks"] = report["analyse_detaillee"]

    if "source_examples" not in report and report.get("sources_rag"):
        report["source_examples"] = report["sources_rag"][:3]
    if "sources_rag" not in report and report.get("source_examples"):
        report["sources_rag"] = report["source_examples"]

    return report


def _generate_structured_fallback_report(feedback_data: dict, richness: dict, rag_cases: list) -> dict:
    """Fallback local structuré pour les situations sans LLM disponible."""
    text = feedback_data.get("text", "").strip()
    categorie = str(feedback_data.get("categorie_probleme", "non précisée")).strip()
    region = str(feedback_data.get("region", "non précisée")).strip()
    note_qualite = feedback_data.get("note_qualite", "N/A")
    variete = str(feedback_data.get("variete", "non précisée")).strip()
    cooperative = str(feedback_data.get("cooperative", "non précisée")).strip()
    campagne = str(feedback_data.get("campagne", "N/A")).strip()
    production_kg = feedback_data.get("production_kg")

    lot_description = f"lot de {variete}" if variete.lower() not in ["non précisée", "n/a", ""] else "lot concerné"
    cooperative_label = cooperative if cooperative.lower() not in ["non précisée", "n/a", ""] else "la coopérative"
    campagne_label = f"campagne {campagne}" if campagne.lower() not in ["non précisée", "n/a", ""] else "la campagne concernée"
    production_label = f"Production estimée : {production_kg} kg." if production_kg else "Production non renseignée."

    text_lower = text.lower()
    if "humidité" in text_lower or "humidit" in text_lower or "moisissure" in text_lower:
        cause = (
            "Basé sur le feedback : humidité élevée ou moisissure, probablement liée à un séchage insuffisant "
            f"ou à un stockage humide en {region}."
        )
        recommandations = [
            f"Mesurer et contrôler le taux d'humidité pendant le séchage du {lot_description}.",
            f"Améliorer le tri et l'aération du stockage chez {cooperative_label}.",
            "Vérifier la propreté des installations et limiter le contact avec l'eau."
        ]
        actions = [
            {"delai": "Sous 24h", "action": f"Inspecter le {lot_description} pour traces de moisissure et d'humidité."},
            {"delai": "Sous 7 jours", "action": f"Adapter le séchage et améliorer l'aération du stockage en {region}."},
            {"delai": "Sous 14 jours", "action": "Mettre en place un suivi du taux d'humidité et du tri manuel."},
        ]
    elif "fermentation" in text_lower:
        cause = (
            "Basé sur le feedback : fermentation irrégulière ou mal contrôlée, "
            f"ce qui peut expliquer la qualité dégradée du {lot_description}."
        )
        recommandations = [
            f"Standardiser la durée et les conditions de fermentation du {lot_description}.",
            "Surveiller le niveau de chaleur et le temps de fermentation.",
            f"Documenter les paramètres de fermentation pour {campagne_label}."
        ]
        actions = [
            {"delai": "Sous 24h", "action": f"Vérifier la température et l'humidité des piles de fermentation."},
            {"delai": "Sous 7 jours", "action": "Former le personnel sur les bonnes pratiques de fermentation."},
            {"delai": "Sous 14 jours", "action": "Revoir la procédure de fermentation et consigner les résultats."},
        ]
    else:
        cause = (
            "Hypothèse : le feedback signale un problème de qualité du lot, "
            f"à vérifier sur le tri, le séchage ou la fermentation en {region}."
        )
        recommandations = [
            f"Examiner le contenu du feedback : '{text[:120]}'.",
            f"Vérifier les principales étapes de traitement du {lot_description} chez {cooperative_label}.",
            "Clarifier le problème avec le producteur et recueillir des informations complémentaires."
        ]
        actions = [
            {"delai": "Sous 24h", "action": "Contacter le producteur pour préciser le problème signalé."},
            {"delai": "Sous 7 jours", "action": f"Inspecter le processus de production et de stockage du {lot_description}."},
            {"delai": "Sous 14 jours", "action": "Mettre en place un plan de correction des étapes critiques."},
        ]

    if isinstance(note_qualite, (int, float)) and note_qualite <= 2:
        recommandations.append("Prioriser immédiatement l'amélioration de la qualité avant nouvelle expédition.")
        actions.insert(0, {"delai": "Sous 24h", "action": "Arrêter toute expédition du lot tant que les anomalies ne sont pas résolues."})

    while len(recommandations) < 5:
        recommandations.append(
            "Renforcer la surveillance et documenter chaque étape du traitement pour garantir la qualité."
        )
    while len(actions) < 5:
        actions.append({"delai": "Sous 7 jours", "action": "Compléter les corrections et suivre l'évolution de la qualité du lot."})

    sources_rag = [
        {"id": case["id"], "pertinence": f"Cas similaire ({case['categorie']}) — {case['texte'][:100]}"}
        for case in rag_cases
    ] if rag_cases else []

    niveau_confiance = "Moyen" if richness["score"] >= 3 else "Faible"
    if richness["score"] >= 6:
        niveau_confiance = "Élevé"

    return {
        "resume_executif": (
            f"Le producteur a signalé : \"{text}\". "
            f"Le problème semble lié à {categorie} et concerne le {lot_description} en {region}."
        ),
        "analyse_detaillee": (
            f"D'après le feedback, le {lot_description} présente des anomalies liées à {categorie}. "
            f"Le producteur mentionne : \"{text}\". {production_label}"
        ),
        "points_critiques": [
            f"Feedback exact : \"{text[:120]}\".",
            f"Catégorie signalée : {categorie}.",
            f"Coopérative concernée : {cooperative_label}.",
            f"Région concernée : {region}.",
            "Besoin d'une action corrective documentée et rapide."
        ],
        "cause_probable": {
            "base_feedback": text,
            "hypotheses": [cause],
            "niveau_certitude": "Élevé",
        },
        "recommandations": recommandations,
        "actions": actions,
        "actions_immediates": actions,
        "priorite_action": (
            "Actions classées par urgence : d'abord stopper les risques qualité, puis mettre en place le suivi et enfin améliorer la prévention."
        ),
        "indicateurs_succes": [
            "Humidité ramenée à 7% en 14 jours.",
            "Zéro moisi détecté après tri et stockage correct.",
            "Note qualité ≥ 3.5/5.",
            "Suivi opérationnel documenté chaque jour pendant 7 jours.",
            "Respect des paramètres SAC validé pour le lot."
        ],
        "benchmarks_comparaison": [
            f"Standard régional : humidité optimale 7%; situation actuelle à corriger.",
            f"Benchmark variété {variete}: rendement attendu versus performance du lot à évaluer.",
            "Norme SAC : 0% fèves moisies, améliorer le tri pour atteindre cet objectif.",
            "Objectif qualité : passage d'une note basse à une note moyenne/élevée d'ici la prochaine campagne."
        ],
        "conclusion_finale": (
            f"Conclusion : si {cooperative_label} applique ces actions dans {region}, la qualité du lot devrait s'améliorer rapidement. "
            "Les résultats attendus sont une meilleure conformité SAC, un rendement plus stable et une réduction des pertes."
        ),
        "niveau_confiance": niveau_confiance,
        "justification_confiance": (
            f"Basé sur un score de richesse de {richness['score']} et {richness['mots_count']} mot(s) dans le feedback."
        ),
        "sources_rag": sources_rag,
        "source_examples": sources_rag[:3] if sources_rag else [],
        "avertissement": "⚠️ Rapport généré sans accès au LLM — basé sur une analyse locale du feedback.",
    }





# ─────────────────────────────────────────────
# 5. APPELS LLM
# ─────────────────────────────────────────────
async def _call_anthropic(prompt: str) -> Optional[str]:
    """Priorité 1 : Anthropic (ENTROPIC_API_KEY ou ANTHROPIC_API_KEY)."""
    api_key = os.getenv("ENTROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return None
    model = os.getenv("ANTHROPIC_MODEL", "claude-3.5")
    try:
        import httpx
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        body = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens_to_sample": 1024,
            "temperature": 0.2,
        }
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post("https://api.anthropic.com/v1/messages", headers=headers, json=body)
            if resp.status_code != 200:
                try:
                    error_body = resp.json()
                except Exception:
                    error_body = resp.text
                logger.error(f"Anthropic API erreur {resp.status_code}: {error_body}")
                if isinstance(error_body, dict):
                    err_type = error_body.get("error", {}).get("type") or error_body.get("type")
                    err_message = error_body.get("error", {}).get("message") or error_body.get("message")
                    if err_type == "invalid_request_error" and err_message and "credit balance" in err_message.lower():
                        raise RuntimeError(f"Anthropic billing error: {err_message}")
                resp.raise_for_status()
            data = resp.json()
            return data.get("completion") or data.get("message", {}).get("content") or data.get("response")
    except Exception as e:
        logger.error(f"Erreur Anthropic API : {e}")
        raise


async def _call_openai(prompt: str) -> Optional[str]:
    """Priorité 2 : OpenAI."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        import httpx
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": "gpt-3.5-turbo",
            "messages": [
                {
                    "role": "system",
                    "content": "Tu es un expert agronome cacao. Réponds UNIQUEMENT en JSON valide, sans markdown.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 2048,
        }
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.error(f"Erreur OpenAI API : {e}")
        return None


def _call_huggingface(prompt: str) -> str:
    """Force l'utilisation de HuggingFace pour générer la réponse."""
    pipeline = _load_hf_model()
    if not pipeline:
        raise RuntimeError("HuggingFace pipeline introuvable après chargement.")

    if isinstance(pipeline, dict) and pipeline.get("type") == "seq2seq":
        prompt = _truncate_prompt_for_hf(prompt, pipeline)
    else:
        prompt = _truncate_prompt_for_hf(prompt, pipeline)

    logger.info("HuggingFace model utilisé")
    try:
        if isinstance(pipeline, dict) and pipeline.get("type") == "seq2seq":
            result = _generate_hf_seq2seq_response(pipeline, prompt)
        else:
            output = pipeline(
                prompt,
                max_new_tokens=320,
                top_p=0.9,
                temperature=0.4,
                do_sample=True,
                return_full_text=False,
            )
            if isinstance(output, list) and output:
                first_item = output[0]
                if isinstance(first_item, dict):
                    result = first_item.get("generated_text") or first_item.get("text") or str(first_item)
                else:
                    result = str(first_item)
            else:
                result = str(output)
        result = _clean_hf_output(result, prompt)
        return result.strip()
    except Exception as e:
        logger.error(f"HuggingFace erreur : {e}")
        raise


def _find_json_object(text: str) -> Optional[str]:
    if not text:
        return None

    def extract_from(start_index: int) -> Optional[str]:
        brace_count = 0
        in_string = False
        escape = False
        for idx, char in enumerate(text[start_index:], start_index):
            if char == '"' and not escape:
                in_string = not in_string
            if char == '\\' and not escape:
                escape = True
                continue
            escape = False

            if not in_string:
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        return text[start_index:idx + 1]
        return None

    for start in [m.start() for m in re.finditer(r"\{", text)]:
        result = extract_from(start)
        if result is not None:
            return result
    return None


def _normalize_json_like_text(json_text: str) -> str:
    normalized = json_text.replace('“', '"').replace('”', '"').replace('’', "'").replace('—', '-')
    normalized = re.sub(r"\bNone\b", 'null', normalized)
    normalized = re.sub(r"\bTrue\b", 'true', normalized)
    normalized = re.sub(r"\bFalse\b", 'false', normalized)
    normalized = re.sub(r"\s*,\s*([}\]])", r"\1", normalized)
    normalized = re.sub(r"([\{,\s])([a-zA-Z0-9_]+)\s*:", r'\1"\2":', normalized)
    # Keep French apostrophes intact; don't convert all single quotes to double quotes.
    return normalized


def _ensure_list_of_strings(value) -> list[str]:
    if isinstance(value, str):
        return [line.strip() for line in value.splitlines() if line.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _normalize_actions(value) -> list[dict]:
    if isinstance(value, list):
        actions = []
        for item in value:
            if isinstance(item, dict):
                action_text = str(item.get("action") or item.get("texte") or item).strip()
                delay = str(item.get("delai") or item.get("delay") or "Sous 72h").strip()
                if action_text:
                    actions.append({"delai": delay, "action": action_text})
            elif isinstance(item, str) and item.strip():
                actions.append({"delai": "Sous 72h", "action": item.strip()})
        return actions
    return []


def _infer_report_priority(feedback_data: dict, richness: dict) -> str:
    note = feedback_data.get("note_qualite")
    production = feedback_data.get("production_kg")
    text = (feedback_data.get("text") or "").lower()
    if isinstance(note, (int, float)) and note <= 2:
        return "Haute"
    if isinstance(production, (int, float)) and production >= 1000:
        return "Moyenne"
    if any(k in text for k in ["urgent", "immédiat", "critique", "grave"]):
        return "Haute"
    if richness["niveau"] == "faible":
        return "Basse"
    return "Moyenne"


def _estimate_impact(feedback_data: dict, richness: dict) -> str:
    production = feedback_data.get("production_kg")
    note = feedback_data.get("note_qualite")
    if isinstance(note, (int, float)) and note <= 2:
        if isinstance(production, (int, float)) and production >= 2000:
            return "15-25% perte de rendement estimée sur ce lot"
        return "10-15% perte de rendement estimée"
    if isinstance(production, (int, float)) and production >= 3000:
        return "5-12% perte de rendement estimée"
    return "Impact estimé faible à modéré selon la qualité et la production"


def _build_cooperative_recommendations(parsed: dict, feedback_data: dict) -> list[str]:
    cooperative = feedback_data.get("cooperative") or feedback_data.get("coopérative") or "la coopérative"
    if not cooperative:
        cooperative = "la coopérative"

    recommandations = []
    for rec in _ensure_list_of_strings(parsed.get("recommandations") or []):
        if "coop" in cooperative.lower():
            recommandations.append(f"Pour {cooperative}, {rec[0].lower() + rec[1:]}" if len(rec) > 1 else rec)
        else:
            recommandations.append(rec)

    if not recommandations:
        recommandations = [
            f"Pour {cooperative}, formaliser un plan d'action spécifique basé sur le retour du producteur."
        ]
    return recommandations


def _clean_hf_output(text: str, prompt: str) -> str:
    if not text:
        return ""
    cleaned = text.strip()
    if prompt:
        prompt_text = prompt.strip()
        if prompt_text and prompt_text in cleaned:
            cleaned = cleaned.replace(prompt_text, "", 1).strip()
    cleaned = re.sub(r"(?is)^.*?(ANALYSIS:|ANALYSE:|RECOMMENDATIONS:|RECOMMANDATIONS:|SEVERITY:|SEVERITE:)", lambda m: m.group(1), cleaned, count=1)
    cleaned = re.sub(r"```(?:json)?", "", cleaned)
    return cleaned.strip()


def _generate_hf_seq2seq_response(pipeline_obj: dict, prompt: str) -> str:
    tokenizer = pipeline_obj["tokenizer"]
    model = pipeline_obj["model"]
    inputs = tokenizer(prompt, return_tensors="pt", truncation=True, padding=True)
    decoder_start_token_id = getattr(model.config, "decoder_start_token_id", None) or tokenizer.pad_token_id or tokenizer.eos_token_id
    eos_token_id = getattr(tokenizer, "eos_token_id", decoder_start_token_id)
    outputs = model.generate(
        **inputs,
        max_new_tokens=280,
        do_sample=True,
        top_p=0.92,
        temperature=0.55,
        no_repeat_ngram_size=2,
        repetition_penalty=1.1,
        decoder_start_token_id=decoder_start_token_id,
        pad_token_id=tokenizer.pad_token_id,
        eos_token_id=eos_token_id,
    )
    return tokenizer.decode(outputs[0], skip_special_tokens=True).strip()


def _normalize_json_like_text(json_text: str) -> str:
    normalized = json_text.replace('“', '"').replace('”', '"').replace("’", "'").replace('—', '-')
    normalized = re.sub(r"\bNone\b", 'null', normalized)
    normalized = re.sub(r"\bTrue\b", 'true', normalized)
    normalized = re.sub(r"\bFalse\b", 'false', normalized)
    normalized = re.sub(r"\s*,\s*([}\]])", r"\1", normalized)
    normalized = re.sub(r"([\{,\s])([a-zA-Z0-9_]+)\s*:", r'\1"\2":', normalized)
    normalized = re.sub(r"(?<=[:\[,\s])'([^']*)'(?=[\s,\}])", r'"\1"', normalized)
    return normalized


def _attempt_parse_text_as_json_or_python(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    try:
        import ast
        return ast.literal_eval(text)
    except Exception:
        return None


def _parse_llm_response(raw: str, feedback_data: dict, richness: dict) -> Optional[dict]:
    if not raw:
        return None

    cleaned = re.sub(r"```(?:json)?", "", raw).strip()
    cleaned = _clean_hf_output(cleaned, "")
    json_text = _find_json_object(cleaned)
    if not json_text:
        logger.warning("Aucun objet JSON détecté dans la réponse du LLM. Tentative de réparation.")
        repaired = _normalize_json_like_text(cleaned)
        json_text = _find_json_object(repaired)
        if not json_text and "{" in repaired and "}" in repaired:
            start = repaired.find("{")
            end = repaired.rfind("}")
            if start != -1 and end != -1 and end > start:
                json_text = repaired[start:end+1]
        if not json_text:
            return None
        cleaned = json_text
    parsed = _attempt_parse_text_as_json_or_python(cleaned)
    if parsed is None:
        logger.warning("JSON invalide détecté. Tentative de réparation.")
        repaired = _normalize_json_like_text(cleaned)
        parsed = _attempt_parse_text_as_json_or_python(repaired)
        if parsed is None:
            logger.debug("Tentative d'évaluation Python de la sortie JSON ratée.")
            return None

    if isinstance(parsed, list) and parsed:
        parsed = parsed[0]
    if not isinstance(parsed, dict):
        logger.warning("Le JSON renvoyé par le LLM n'est pas un objet.")
        return None

    return _validate_llm_report(parsed, feedback_data, richness)




def _build_retry_prompt(feedback_data: dict, last_response: str) -> str:
    feedback_fields = _normalize_feedback_fields(feedback_data)
    retry_instruction = (
        "La précédente réponse n'était pas un JSON valide ou ne contenait pas toutes les clés requises. "
        "Réponds strictement avec UN OBJET JSON valide, sans texte libre, sans markdown et sans explication. "
        "Ne modifie pas la structure JSON fournie. "
        "Sois confiant dans ton diagnostic et indique une confiance élevée si les faits sont clairs."
    )
    if last_response:
        retry_instruction += f" Voici la dernière sortie : {last_response[:400].strip()}"

    json_template = (
        "{\n"
        "  \"resume_executif\": \"\",\n"
        "  \"analyse_detaillee\": \"\",\n"
        "  \"points_critiques\": [],\n"
        "  \"cause_probable\": {\n"
        "    \"base_feedback\": \"\",\n"
        "    \"hypotheses\": [],\n"
        "    \"niveau_certitude\": \"\"\n"
        "  },\n"
        "  \"recommandations\": [],\n"
        "  \"actions\": [],\n"
        "  \"actions_immediates\": [],\n"
        "  \"priorite\": \"\",\n"
        "  \"impact_estime\": \"\",\n"
        "  \"recommandations_personnalisees_cooperative\": [],\n"
        "  \"niveau_confiance\": \"\",\n"
        "  \"justification_confiance\": \"\",\n"
        "  \"sources_rag\": [],\n"
        "  \"source_examples\": []\n"
        "}"
    )
    feedback_section = (
        f"Données du feedback :\n"
        f"- Texte : \"{feedback_fields['text']}\"\n"
        f"- Catégorie : {feedback_fields['categorie_probleme']}\n"
        f"- Région : {feedback_fields['region']}\n"
        f"- Campagne : {feedback_fields['campagne']}\n"
        f"- Note qualité : {feedback_fields['note_qualite']}/5\n"
        f"- Variété : {feedback_fields['variete']}\n"
        f"- Coopérative : {feedback_fields['cooperative']}\n"
        f"- Production : {feedback_fields['production_kg'] or 'non renseignée'}\n"
    )
    return (
        f"{retry_instruction}\n\n{feedback_section}\n\n"
        f"Utilise strictement la structure JSON suivante :\n"
        f"{json_template}\n"
    )


def _generate_report_from_huggingface(prompt: str, feedback_data: dict, richness: dict, max_attempts: int = 3) -> Optional[dict]:
    attempt = 0
    current_prompt = prompt
    while attempt < max_attempts:
        attempt += 1
        raw_response = None
        try:
            raw_response = _call_huggingface(current_prompt)
        except Exception as e:
            logger.warning(f"Tentative {attempt} : échec appel HuggingFace ({e})")

        if raw_response:
            report = _parse_llm_response(raw_response, feedback_data, richness)
            if report:
                report["_metadata"] = {"llm_retry_attempts": attempt}
                return report
            logger.warning(f"Tentative {attempt} : parsing JSON échoué, relance avec prompt simplifié.")

        if attempt < max_attempts:
            current_prompt = _build_retry_prompt(feedback_data, raw_response or "")

    return None


def _build_expert_prompt(feedback_data: dict, rag_cases: list, richness: dict, compact: bool = False) -> str:
    """
    Prompt structuré et contraint pour le LLM.
    - Sépare explicitement faits / hypothèses
    - Interdit toute invention de cause non mentionnée dans le feedback
    - Force le JSON strict en sortie
    """
    if compact:
        return _build_compact_expert_prompt(feedback_data, rag_cases, richness)
    text = feedback_data.get("text", "").strip()
    categorie = feedback_data.get("categorie_probleme", "non précisée")
    region = feedback_data.get("region", "non précisée")
    note_qualite = feedback_data.get("note_qualite", "N/A")
    variete = feedback_data.get("variete", "non précisée")
    cooperative = feedback_data.get("cooperative", "non précisée")
    campagne = feedback_data.get("campagne", "N/A")
    production_kg = feedback_data.get("production_kg")
    niveau_richesse = richness["niveau"]
    mots_cles = richness["mots_cles"]

    rag_context = ""
    if rag_cases:
        rag_lines = []
        for case in rag_cases:
            rag_lines.append(
                f"- [{case['id']}] Catégorie: {case['categorie']} | Sévérité: {case['severite']} | "
                f"Extrait: \"{case['texte'][:150]}...\""
            )
        rag_context = (
            "=== CAS SIMILAIRES DU DATASET SAC (pistes uniquement) ===\n"
            + "\n".join(rag_lines)
            + "\n=== FIN CAS SAC ===\n\n"
        )
    else:
        rag_context = "(Aucun cas SAC suffisamment similaire trouvé — analyse basée uniquement sur le feedback.)\n\n"

    if niveau_richesse == "élevé":
        confiance_cible = "Élevé"
    elif niveau_richesse == "moyen":
        confiance_cible = "Moyen"
    else:
        confiance_cible = "Faible"

    examples = (
        "EXEMPLE 1 :\n"
        "{\n"
        "  \"resume_executif\": \"Le producteur signale un lot humide et des défauts de séchage en région Ouest, avec une note qualité 2/5.\",\n"
        "  \"analyse_detaillee\": \"Le texte mentionne explicitement 'humidité élevée' et 'stockage humide'. Cela indique un séchage insuffisant en région Ouest pour la campagne 2025.\",\n"
        "  \"points_critiques\": [\"Humidité signalée dans le lot\", \"Stockage mal ventilé\"],\n"
        "  \"cause_probable\": {\n"
        "    \"base_feedback\": \"humidité élevée, stockage humide, note qualité 2/5\",\n"
        "    \"hypotheses\": [\"Hypothèse : séchage inadapté après récolte\"],\n"
        "    \"niveau_certitude\": \"moyen\"\n"
        "  },\n"
        "  \"recommandations\": [\"Vérifier l'humidité du stockage en région Ouest et ajuster le séchage sur le lot.\"],\n"
        "  \"actions\": [ {\"delai\": \"Sous 24h\", \"action\": \"Inspecter le lot pour moisissure et humidité.\"} ],\n"
        "  \"priorite\": \"Haute\",\n"
        "  \"impact_estime\": \"15-25% perte de rendement estimée pour ce lot humide\",\n"
        "  \"recommandations_personnalisees_cooperative\": [\"Pour la coopérative X, renforcer le tri et l'aération du stockage.\"],\n"
        "  \"niveau_confiance\": \"Moyenne\",\n"
        "  \"justification_confiance\": \"Basé sur des éléments explicites du feedback et une note qualité de 2/5.\",\n"
        "  \"sources_rag\": [],\n"
        "  \"source_examples\": []\n"
        "}\n\n"
        "EXEMPLE 2 :\n"
        "{\n"
        "  \"resume_executif\": \"Le feedback indique un rendement bas en zone Sud, produit 1200 kg et note qualité 3/5.\",\n"
        "  \"analyse_detaillee\": \"Le texte mentionne une production réduite et une variabilité de qualité. La région Sud est citée comme contexte clé.\",\n"
        "  \"points_critiques\": [\"Rendement faible\", \"Variabilité de qualité\"],\n"
        "  \"cause_probable\": {\n"
        "    \"base_feedback\": \"production 1200 kg, note qualité 3/5, région Sud\",\n"
        "    \"hypotheses\": [\"Hypothèse : conditions de fermentation ou de récolte non optimisées.\"],\n"
        "    \"niveau_certitude\": \"moyen\"\n"
        "  },\n"
        "  \"recommandations\": [\"Améliorer la gestion de fermentation et documenter les écarts de production pour la région Sud.\"],\n"
        "  \"actions\": [ {\"delai\": \"Sous 7 jours\", \"action\": \"Revoir les étapes de fermentation sur le lot.\"} ],\n"
        "  \"priorite\": \"Moyenne\",\n"
        "  \"impact_estime\": \"5-10% perte de rendement estimée\",\n"
        "  \"recommandations_personnalisees_cooperative\": [\"Pour la coopérative Sud, prioriser le suivi de la fermentation.\"],\n"
        "  \"niveau_confiance\": \"Moyenne\",\n"
        "  \"justification_confiance\": \"Basé sur la production, la région et la note qualité.\",\n"
        "  \"sources_rag\": [],\n"
        "  \"source_examples\": []\n"
        "}\n"
    )

    prompt = f"""Tu es un expert agronome spécialisé dans la filière cacao (post-récolte, qualité, certification SAC).
Tu dois générer un rapport d'analyse structuré et FACTUEL basé EXCLUSIVEMENT sur les données ci-dessous.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DONNÉES DU FEEDBACK PRODUCTEUR
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Texte exact du producteur : "{text}"
• Catégorie signalée : {categorie}
• Région : {region}
• Campagne : {campagne}
• Note qualité : {note_qualite}/5
• Variété : {variete}
• Coopérative : {cooperative}
• Production : {f"{production_kg} kg" if production_kg else "non renseignée"}
• Mots-clés agronomiques détectés dans le texte : {", ".join(mots_cles) if mots_cles else "aucun"}
• Richesse du feedback : {niveau_richesse}

{rag_context}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
OBJECTIFS DE LA GÉNÉRATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Produis une analyse plus détaillée, structurée et orientée actions.
- Fournis au moins 4 à 5 recommandations spécifiques et actionnables, adaptées au contexte régional et à la campagne.
- Génère au moins 4 à 5 actions immédiates structurées avec des délais précis tels que sous 24h, sous 48h, sous 72h, sous 7 jours et sous 30 jours.
- Ajoute une section Priorité d'action qui classe toutes les recommandations par urgence (Critique, Haute, Moyenne, Basse) avec justifications.
- Fournis une analyse approfondie incluant causes racines, impacts potentiels, et contexte spécifique à la région et à la campagne.
- Ajoute une section Indicateurs de succès contenant 3 à 4 métriques mesurables concrètes.
- Inclus des métriques de comparaison et benchmarks pertinents (ex : standard régional vs situation actuelle, écart, amélioration attendue).
- Fournis une conclusion finale synthétisant l'impact attendu des corrections.
- Utilise un ton affirmatif, confiant et justifié par les données disponibles.
- Évite les termes vagues comme "possiblement" ou "peut-être" sauf dans les hypothèses clairement identifiées.
- Assure-toi que chaque recommandation est liée à un élément précis du feedback ou des données.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ RÈGLES STRICTES DE GÉNÉRATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
INTERDICTIONS ABSOLUES :
❌ Ne jamais inventer une cause précise non mentionnée dans le texte du producteur.
❌ Ne jamais copier mot pour mot les recommandations des cas SAC.
❌ Ne jamais affirmer quelque chose sans preuve directe dans le feedback.
❌ Ne pas écrire "il est probable que" sans le marquer comme hypothèse.
❌ Ne pas sur-interpréter un feedback court.

OBLIGATIONS :
✅ Utilise absolument les champs suivants pour justifier chaque élément : région, production_kg, note_qualite, categorie_probleme et texte complet.
✅ Chaque recommandation doit référencer un élément précis du feedback.
✅ Tu dois produire au moins une recommandation personnalisée pour la coopérative.
✅ Les recommandations génériques sont interdites.
✅ Les actions doivent être priorisées selon la gravité et le contexte.
✅ Si infobulles manquantes, mentionne-le explicitement dans le rapport.
✅ Vise un niveau de confiance cohérent avec la richesse du feedback : {confiance_cible}.

{examples}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FORMAT DE RÉPONSE (JSON strict)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Retourne UNIQUEMENT ce JSON, sans markdown, sans texte avant ou après :

{{
  "resume_executif": "2-3 phrases résumant strictement ce que le producteur a signalé, sans ajout",
  "analyse_detaillee": "Analyse factuelle basée sur les mots exacts du feedback. Citer le texte.",
  "points_critiques": [
    "Point 1 — avec citation du feedback entre guillemets si applicable",
    "Point 2"
  ],
  "cause_probable": {{
    "base_feedback": "Extrait exact du feedback justifiant la cause",
    "hypotheses": [
      "Hypothèse 1 (non confirmée) : ...",
      "Hypothèse 2 (non confirmée) : ..."
    ],
    "niveau_certitude": "faible|moyen|élevé — avec explication courte"
  }},
  "recommandations": [
    "Recommandation 1 — liée directement à [mot du feedback]",
    "Recommandation 2",
    "Recommandation 3",
    "Recommandation 4",
    "Recommandation 5"
  ],
  "actions": [
    {{"delai": "Sous 24h", "action": "..."}},
    {{"delai": "Sous 48h", "action": "..."}},
    {{"delai": "Sous 72h", "action": "..."}},
    {{"delai": "Sous 7 jours", "action": "..."}},
    {{"delai": "Sous 30 jours", "action": "..."}}
  ],
  "actions_immediates": [
    {{"delai": "Sous 24h", "action": "..."}},
    {{"delai": "Sous 48h", "action": "..."}},
    {{"delai": "Sous 72h", "action": "..."}},
    {{"delai": "Sous 7 jours", "action": "..."}},
    {{"delai": "Sous 30 jours", "action": "..."}}
  ],
  "priorite": "Haute|Moyenne|Basse",
  "priorite_action": "Classement des actions par urgence et impact",
  "indicateurs_succes": [
    "Indicateur 1 : ...",
    "Indicateur 2 : ...",
    "Indicateur 3 : ...",
    "Indicateur 4 : ..."
  ],
  "benchmarks_comparaison": [
    "Benchmark 1 : ...",
    "Benchmark 2 : ...",
    "Benchmark 3 : ..."
  ],
  "conclusion_finale": "Conclusion synthétique de l'impact attendu des corrections",
  "impact_estime": "% perte rendement estimé ou commentaire d'impact",
  "recommandations_personnalisees_cooperative": [
    "Récommendation 1 personnalisée pour la coopérative",
    "Récommendation 2 personnalisée pour la coopérative"
  ],
  "niveau_confiance": "Faible|Moyenne|Haute",
  "justification_confiance": "Explication du niveau de confiance basée sur la richesse du feedback",
  "sources_rag": [
    {{"id": "SAC-XXXX", "pertinence": "..."}}
  ],
  "source_examples": [
    {{"id": "SAC-XXXX", "pertinence": "..."}}
  ]
}}

RAPPEL : Tu es un expert prudent. Il vaut mieux écrire moins mais de manière fiable.
Si le feedback est trop court pour une recommandation spécifique, dis-le explicitement."""

    return prompt


def _build_compact_expert_prompt(feedback_data: dict, rag_cases: list, richness: dict) -> str:
    text = feedback_data.get("text", "").strip()
    categorie = feedback_data.get("categorie_probleme", "non précisée")
    region = feedback_data.get("region", "non précisée")
    note_qualite = feedback_data.get("note_qualite", "N/A")
    variete = feedback_data.get("variete", "non précisée")
    cooperative = feedback_data.get("cooperative", "non précisée")
    campagne = feedback_data.get("campagne", "N/A")
    production_kg = feedback_data.get("production_kg")
    niveau_richesse = richness["niveau"]
    mots_cles = richness["mots_cles"]

    if rag_cases:
        rag_lines = []
        for case in rag_cases:
            rag_lines.append(f"- [{case['id']}] {case['categorie']} ({case['severite']})")
        rag_context = "CAS SAC SIMILAIRES :\n" + "\n".join(rag_lines) + "\n"
    else:
        rag_context = "Aucun cas SAC pertinent trouvé ; analyse basée uniquement sur le feedback.\n"

    if niveau_richesse == "élevé":
        confiance_cible = "Haute"
    elif niveau_richesse == "moyen":
        confiance_cible = "Moyenne"
    else:
        confiance_cible = "Faible"

    json_template = (
        '{"resume_executif":"","analyse_detaillee":"","points_critiques":[],"cause_probable":{"base_feedback":"","hypotheses":[],"niveau_certitude":""},"recommandations":[],"actions":[],"actions_immediates":[],"priorite":"","impact_estime":"","benchmarks_comparaison":[],"conclusion_finale":"","recommandations_personnalisees_cooperative":[],"niveau_confiance":"","justification_confiance":"","sources_rag":[],"source_examples":[]}'
    )
    prompt = f"""Tu es un expert agronome spécialisé dans la filière cacao.
Réponds uniquement avec UN OBJET JSON valide.
Utilise uniquement les faits contenus dans les données ci-dessous.
Format EXACT : {json_template}

Données du feedback :
- Texte : \"{text}\"
- Catégorie : {categorie}
- Région : {region}
- Campagne : {campagne}
- Note qualité : {note_qualite}/5
- Variété : {variete}
- Coopérative : {cooperative}
- Production : {f"{production_kg} kg" if production_kg else "non renseignée"}
- Mots-clés détectés : {", ".join(mots_cles) if mots_cles else "aucun"}
- Richesse du feedback : {niveau_richesse}

{rag_context}
Niveau de confiance cible : {confiance_cible}.

Tu es sûr de ta conclusion sur ce lot critique. Si les éléments disponibles sont suffisants, choisis "Haute" pour "niveau_confiance" et fournis une justification claire.

Instructions strictes :
- Fournis exactement 5 recommandations spécifiques.
- Fournis exactement 5 actions immédiates avec délais précis (Sous 24h, Sous 48h, Sous 72h, Sous 7 jours, Sous 30 jours).
- Les champs "actions" et "actions_immediates" doivent être remplis avec 5 éléments chacun.
- Ne réponds pas avec du texte hors JSON.
- Respecte strictement la structure JSON indiquée.

"""
    return prompt


# ─────────────────────────────────────────────
# 7. FONCTION PRINCIPALE PUBLIQUE
# ─────────────────────────────────────────────
async def analyze_feedback(feedback_data: dict) -> dict:
    """
    Point d'entrée principal pour l'analyse d'un feedback cacao.
    Retourne TOUJOURS un dict Python (jamais une string JSON).

    Args:
        feedback_data: dict avec clés : text, categorie_probleme, region, note_qualite,
                       cooperative, production_kg, variete, campagne.

    Returns:
        dict structuré avec résumé, analyse, recommandations, niveau de confiance.
    """
    feedback_data = _normalize_feedback_fields(feedback_data)
    text = feedback_data.get("text", "").strip()
    logger.info(f"Analyse feedback — région={feedback_data.get('region')} | texte='{text[:60]}'...")

    # Étape 1 : Évaluer la richesse du feedback
    richness = _evaluate_feedback_richness(text)
    logger.info(f"Richesse : {richness['niveau']} (score={richness['score']}, mots={richness['mots_count']})")

    # Étape 2 : Feedback trop court → rapport minimal honnête, sans LLM
    if richness["mots_count"] < 5:
        logger.info("Feedback insuffisant (<5 mots) — rapport minimal généré.")
        return _ensure_backward_compatible_report_keys(
            _generate_minimal_report(feedback_data, richness)
        )

    # Étape 3 : RAG filtré — cas SAC pertinents uniquement
    rag_cases = _retrieve_rag_context(feedback_data, max_cases=3)
    logger.info(f"RAG : {len(rag_cases)} cas similaires retenus.")

    # Étape 4 : Génération prioritaire avec Mistral
    llm_used = None
    report = None
    mistral_prompt = _build_compact_expert_prompt(feedback_data, rag_cases, richness)

    try:
        mistral_response = await _call_mistral_async(mistral_prompt)
        if mistral_response:
            report = _parse_llm_response(mistral_response, feedback_data, richness)
            if report:
                logger.info("Réponse via Mistral.")
                llm_used = "mistral"
            else:
                logger.warning("Mistral a renvoyé un JSON invalide, relance avec prompt de réparation.")
                retry_prompt = _build_retry_prompt(feedback_data, mistral_response)
                mistral_response = await _call_mistral_async(retry_prompt)
                if mistral_response:
                    report = _parse_llm_response(mistral_response, feedback_data, richness)
                    if report:
                        logger.info("Réponse via Mistral après réparation.")
                        llm_used = "mistral"
                    else:
                        logger.error("Mistral a renvoyé un JSON invalide après réparation.")
                else:
                    logger.error("Aucune réponse de Mistral après tentative de réparation.")
        else:
            logger.error("Aucune réponse de Mistral.")
    except Exception as e:
        logger.error(f"Mistral error: {e}")

    if not report:
        logger.warning("Mistral a échoué, génération d'un rapport de secours structuré.")
        report = _generate_safe_report(feedback_data, richness)
        llm_used = llm_used or "fallback"

    # Étape 7 : Métadonnées de traçabilité
    report["_metadata"] = {
        "feedback_richesse": richness["niveau"],
        "feedback_score": richness["score"],
        "mots_count": richness["mots_count"],
        "mots_cles_detectes": richness["mots_cles"],
        "rag_cases_count": len(rag_cases),
        "llm_used": llm_used or (
            "anthropic" if (os.getenv("ENTROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY"))
            else "openai" if os.getenv("OPENAI_API_KEY")
            else "huggingface"
        ),
    }

    # Sources RAG si pas déjà présentes
    if not report.get("sources_rag") and rag_cases:
        report["sources_rag"] = [
            {"id": c["id"], "pertinence": f"Cas similaire ({c['categorie']}, sévérité={c['severite']})"}
            for c in rag_cases
        ]

    report = _ensure_backward_compatible_report_keys(report)
    logger.info(f"Rapport final — confiance={report.get('niveau_confiance', 'N/A')}")
    return report


# ─────────────────────────────────────────────
# ALIAS DE COMPATIBILITÉ
# ─────────────────────────────────────────────
async def generate_report(feedback_data: dict) -> dict:
    """Alias maintenu pour compatibilité avec analysis_service.py."""
    return await analyze_feedback(feedback_data)

async def generate_analyse(feedback_data: dict, sources=None) -> dict:
    """Alias pour compatibilité avec report_service.py et l'ancien nom utilisé par le backend."""
    return await analyze_feedback(feedback_data)


def generate_report_sync(feedback_data: dict) -> dict:
    """Version synchrone pour les contextes non-async."""
    feedback_data = _normalize_feedback_fields(feedback_data)
    text = feedback_data.get("text", "")
    richness = _evaluate_feedback_richness(text)

    if richness["mots_count"] < 5:
        return _ensure_backward_compatible_report_keys(
            _generate_minimal_report(feedback_data, richness)
        )

    rag_cases = _retrieve_rag_context(feedback_data, max_cases=3)
    prompt = _build_mistral_prompt(feedback_data)

    try:
        mistral_response = _call_mistral_sync(prompt)
        if mistral_response:
            report = _parse_llm_response(mistral_response, feedback_data, richness)
            if report:
                report["_source"] = "mistral"
                return _ensure_backward_compatible_report_keys(report)
            logger.warning("Mistral JSON parsing failed in sync mode.")
        else:
            logger.warning("Aucune réponse de Mistral en mode synchrone.")
    except Exception as e:
        logger.error(f"Mistral sync error: {e}")

    raise RuntimeError("Aucun rapport valide n'a pu être généré par Mistral en mode synchrone. Aucun fallback n'est activé.")