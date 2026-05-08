from typing import List

from fastapi import APIRouter, Depends, HTTPException
from app.models import feedback as feedback_models
from app.services import feedback_service, auth_service
import logging

router = APIRouter()

@router.post("/", response_model=feedback_models.FeedbackOut)
async def create_feedback(
    item: feedback_models.FeedbackIn,
    current_user = Depends(auth_service.get_current_user),
):
    """Receive a new feedback entry and store it as pending for later report generation."""
    try:
        user_email = getattr(current_user, "email", None) if current_user else None
        result = await feedback_service.create_feedback(item, user_email)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/producer-id")
async def get_next_producer_id(current_user = Depends(auth_service.get_current_user)):
    """Return the authenticated user's assigned producer ID, or a fresh unique ID if the user has none."""
    try:
        producer_id = None
        if current_user and getattr(current_user, "user_code", None):
            producer_id = current_user.user_code
        if not producer_id:
            producer_id = await feedback_service.get_next_producer_id()
        return {"producer_id": producer_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/", response_model=List[feedback_models.FeedbackOut])
async def get_my_feedbacks(
    page: int = 1,
    limit: int = 20,
    statut: str | None = None,
    current_user = Depends(auth_service.get_current_user)
):
    """Return paginated feedbacks submitted by the currently authenticated user."""
    try:
        user_email = getattr(current_user, "email", None) if current_user else None
        if not user_email:
            return []
        items = await feedback_service.get_feedbacks_for_user(user_email, page=page, limit=limit, statut=statut)
        logging.getLogger(__name__).info(
            f"User {user_email} fetched {len(items)} feedbacks page={page} limit={limit} statut={statut}"
        )
        return [item.dict() for item in items]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/all", response_model=List[feedback_models.FeedbackOut])
async def get_all_feedbacks(
    page: int = 1,
    limit: int = 50,
    region: str | None = None,
    cooperative: str | None = None,
    categorie_probleme: str | None = None,
    note_qualite: float | None = None,
    campagne: str | None = None,
    campaign: str | None = None,
    current_user = Depends(auth_service.get_current_user)
):
    """Return all feedback records for RAG context, with optional filtering."""
    try:
        filters = {
            "region": region,
            "cooperative": cooperative,
            "categorie_probleme": categorie_probleme,
            "note_qualite": note_qualite,
            "campagne": campagne or campaign,
        }
        items = await feedback_service.get_all_feedbacks(page=page, limit=limit, filters=filters)
        logging.getLogger(__name__).info(
            f"All feedbacks fetched: {len(items)} records page={page} limit={limit} filters={filters}"
        )
        return [item.dict() for item in items]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{feedback_id}")
async def delete_feedback(feedback_id: str, current_user = Depends(auth_service.get_current_user)):
    """Delete feedback owned by the current user."""
    try:
        user_email = getattr(current_user, "email", None)
        if not user_email:
            raise HTTPException(status_code=401, detail="Utilisateur non authentifié")

        deleted = await feedback_service.delete_feedback(feedback_id, user_email)
        if not deleted:
            raise HTTPException(status_code=404, detail="Feedback introuvable ou non supprimé")

        return {"detail": "Feedback supprimé avec succès"}
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
