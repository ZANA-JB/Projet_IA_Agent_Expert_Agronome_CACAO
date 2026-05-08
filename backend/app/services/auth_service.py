import logging
import os
from datetime import datetime, timedelta
from typing import Optional

from pydantic import ValidationError
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from app.models import user as user_models
from app.db import db_client
from passlib.context import CryptContext
from jose import JWTError, jwt
from fastapi import HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer

# use pbkdf2_sha256 to avoid native bcrypt installation issues on some systems
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

SECRET_KEY = os.getenv("JWT_SECRET", "change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 1 day

# user persistence
async def get_user_by_email(email: str) -> Optional[user_models.UserInDB]:
    doc = await db_client.db.users.find_one({"email": email})
    if not doc:
        return None
    try:
        return user_models.UserInDB(**doc)
    except ValidationError as exc:
        logging.getLogger(__name__).warning(
            f"Utilisateur trouvé mais le document est mal formé pour UserInDB: {exc}"
        )
        return None


async def get_user_by_username(username: str) -> Optional[user_models.UserInDB]:
    if not username:
        return None
    doc = await db_client.db.users.find_one({"username": username})
    if not doc:
        return None
    try:
        return user_models.UserInDB(**doc)
    except ValidationError as exc:
        logging.getLogger(__name__).warning(
            f"Utilisateur trouvé mais le document est mal formé pour UserInDB: {exc}"
        )
        return None

async def _get_next_user_code() -> str:
    result = await db_client.db.counters.find_one_and_update(
        {"_id": "user_seq"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    seq = int(result.get("seq", 0)) if result else 0
    return f"p-{seq:03d}"

async def get_user_code_by_email(email: str) -> Optional[str]:
    user = await get_user_by_email(email)
    if not user:
        return None
    return getattr(user, "user_code", None) or getattr(user, "producer_id", None)

async def create_user(user: user_models.UserCreate) -> user_models.UserOut:
    hashed = pwd_context.hash(user.password)
    record = user.dict()
    record["hashed_password"] = hashed
    record.pop("password")
    user_code = await _get_next_user_code()
    record["id"] = user_code
    record["user_code"] = user_code
    record["producer_id"] = user_code
    record["created_at"] = datetime.utcnow()

    max_attempts = 5
    for attempt in range(max_attempts):
        try:
            await db_client.db.users.insert_one(record)
            return user_models.UserOut(**record)
        except DuplicateKeyError as exc:
            if "user_code" in str(exc) or "producer_id" in str(exc) or "id" in str(exc):
                user_code = await _get_next_user_code()
                record["id"] = user_code
                record["user_code"] = user_code
                record["producer_id"] = user_code
                continue
            if "email" in str(exc):
                raise HTTPException(status_code=400, detail="Email already registered")
            if "username" in str(exc):
                raise HTTPException(status_code=400, detail="Username already registered")
            raise
    raise HTTPException(status_code=500, detail="Unable to generate a unique producteur ID, please retry.")

# authentication

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

async def authenticate_user(identifier: str, password: str) -> Optional[user_models.UserOut]:
    # identifier can be email or username
    user = await get_user_by_email(identifier)
    if not user:
        user = await get_user_by_username(identifier)
    if not user or not verify_password(password, user.hashed_password):
        return None
    return user


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme)) -> user_models.UserOut:
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = await get_user_by_email(email)
    if user is None:
        raise credentials_exception
    return user_models.UserOut(**user.dict())
