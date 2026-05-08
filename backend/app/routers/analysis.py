from fastapi import APIRouter, Depends
from app.services import analysis_service, auth_service

router = APIRouter()

@router.get("/issues")
async def get_top_issues(current_user = Depends(auth_service.get_current_user)):
    """Return the most frequent quality issues extracted from feedback."""
    return await analysis_service.get_top_quality_issues()

@router.get("/recommendations")
async def get_key_recommendations(current_user = Depends(auth_service.get_current_user)):
    """Return aggregated recommendations from producers."""
    return await analysis_service.get_key_recommendations()
