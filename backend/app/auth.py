from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from .data import get_store
from .models import User

SECRET_KEY = "prototype-secret-key"
ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def create_access_token(subject: str) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=8)
    return jwt.encode({"sub": subject, "exp": expires}, SECRET_KEY, algorithm=ALGORITHM)


def authenticate(email: str, password: str) -> User | None:
    for user in get_store()["users"]:
        if user.email.lower() == email.lower() and user.password == password:
            return user
    return None


def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        subject = payload.get("sub")
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc
    user = next((item for item in get_store()["users"] if item.id == subject), None)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if roles and user.role.value not in roles:
            raise HTTPException(status_code=403, detail="Insufficient role privileges")
        return user

    return checker


def public_user(user: User) -> dict:
    data = user.model_dump()
    data.pop("password", None)
    return data

