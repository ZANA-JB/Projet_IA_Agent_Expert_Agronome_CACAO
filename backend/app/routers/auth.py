import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from app.models import user as user_models
from app.services import auth_service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])

@router.post("/register", response_model=user_models.UserOut)
async def register(user: user_models.UserCreate):
    existing_email = await auth_service.get_user_by_email(user.email)
    if existing_email:
        raise HTTPException(status_code=400, detail="Email already registered")
    if getattr(user, 'username', None):
        existing_un = await auth_service.get_user_by_username(user.username)
        if existing_un:
            raise HTTPException(status_code=400, detail="Username already registered")
    return await auth_service.create_user(user)

@router.post("/login", response_model=user_models.Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    try:
        user = await auth_service.authenticate_user(form_data.username, form_data.password)
        if not user:
            raise HTTPException(status_code=401, detail="Incorrect credentials")
        access_token = auth_service.create_access_token(data={"sub": user.email, "user_code": user.user_code})
        return {"access_token": access_token, "token_type": "bearer"}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Erreur interne lors du login")
        raise HTTPException(status_code=500, detail="Internal server error")
