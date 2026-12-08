from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.user import User
from ..core.security import get_current_user, require_role, hash_password
from .._utils import audit

router = APIRouter(prefix="/users", tags=["users"])


def _user_out(u: User) -> dict:
    return {
        "id": u.id, "username": u.username, "email": u.email, "full_name": u.full_name,
        "role": u.role, "badge_code": u.badge_code, "station_id": u.station_id, "active": u.active,
    }


class UserCreate(BaseModel):
    username: str
    email: str | None = None
    full_name: str = ""
    role: str = "manager"
    badge_code: str | None = None
    station_id: int | None = None
    password: str


class UserPatch(BaseModel):
    email: str | None = None
    full_name: str | None = None
    role: str | None = None
    badge_code: str | None = None
    station_id: int | None = None
    password: str | None = None
    active: bool | None = None


@router.get("")
def list_users(user: User = Depends(require_role("admin", "manager")), db: Session = Depends(get_db)):
    us = db.query(User).order_by(User.id).all()
    return [_user_out(u) for u in us]


@router.post("", status_code=201)
def create_user(body: UserCreate, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(409, "username already exists")
    if body.email and db.query(User).filter(User.email == body.email.lower()).first():
        raise HTTPException(409, "email already in use")
    u = User(
        username=body.username, email=(body.email or "").lower() or None,
        full_name=body.full_name, role=body.role, badge_code=body.badge_code,
        station_id=body.station_id, password_hash=hash_password(body.password),
    )
    db.add(u); db.commit(); db.refresh(u)
    audit(db, user.id, "user_create", {"username": u.username, "role": u.role})
    return _user_out(u)


@router.patch("/{user_id}")
def update_user(user_id: int, body: UserPatch, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    u = db.query(User).get(user_id)
    if not u:
        raise HTTPException(404)
    if body.email is not None:
        u.email = body.email.lower() if body.email else None
    for k in ("full_name", "role", "badge_code", "station_id", "active"):
        v = getattr(body, k)
        if v is not None:
            setattr(u, k, v)
    if body.password:
        u.password_hash = hash_password(body.password)
    db.commit()
    audit(db, user.id, "user_update", {"username": u.username})
    return _user_out(u)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    if user_id == user.id:
        raise HTTPException(400, "cannot delete yourself")
    u = db.query(User).get(user_id)
    if not u:
        raise HTTPException(404)
    audit(db, user.id, "user_delete", {"username": u.username})
    db.delete(u); db.commit()
