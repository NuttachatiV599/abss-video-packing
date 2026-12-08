from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.user import User
from ..core.security import verify_password, create_access_token, get_current_user
from .._utils import audit

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str | None = None
    username: str | None = None
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


def _user_payload(u: User) -> dict:
    return {
        "id": u.id, "username": u.username, "email": u.email, "full_name": u.full_name,
        "role": u.role, "badge_code": u.badge_code, "station_id": u.station_id, "active": u.active,
    }


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    login_id = (body.email or body.username or "").lower().strip()
    if not login_id or not body.password:
        raise HTTPException(status_code=400, detail="email/username and password required")

    q = db.query(User).filter((User.email == login_id) | (User.username == login_id))
    user = q.first()
    if not user or not user.active or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="อีเมลหรือรหัสผ่านไม่ถูกต้อง")

    user.last_login_at = datetime.utcnow()
    db.commit()
    audit(db, user.id, "login", {"via": "password"}, ip=request.client.host if request.client else None)

    token = create_access_token(user.username, user.role, user.station_id)
    return TokenOut(access_token=token, user=_user_payload(user))


@router.get("/me", response_model=dict)
def me(user: User = Depends(get_current_user)):
    return _user_payload(user)
